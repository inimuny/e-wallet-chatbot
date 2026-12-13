import asyncio
import contextlib
import json
import logging
import time
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI
from fastembed import SparseTextEmbedding
from langchain_classic.storage import LocalFileStore
from langchain_classic.storage.encoder_backed import EncoderBackedStore
from langchain_core.documents import Document
from langchain_deepseek import ChatDeepSeek
from langchain_huggingface import HuggingFaceEndpointEmbeddings
from qdrant_client import QdrantClient

from backend.core.config import (
    EMBEDDING_MODEL,
    HF_LLM_MODEL,
    HF_VLM_MODEL,
    QDRANT_PATH,
    RERANKER_MODEL,
    SPARSE_MODEL,
    STORE_PATH,
)
from backend.services.llm import get_llm_model, get_vlm_model
from backend.services.retrieval import get_dense_embedding_model, get_reranker
from backend.tools.schemas import ConversationTurn, TelecomPackage

logger = logging.getLogger(__name__)


@dataclass
class AppState:
    dense_model: HuggingFaceEndpointEmbeddings | None = None
    sparse_model: SparseTextEmbedding | None = None
    qdrant_client: QdrantClient | None = None
    store: EncoderBackedStore[str, Document] | None = None
    llm: ChatDeepSeek | None = None
    vlm: ChatDeepSeek | None = None
    load_task: asyncio.Task[None] | None = None

    # Init progress tracking
    is_ready: bool = False
    current_loading_step: str = "Starting server..."
    loaded_components: list[str] = field(default_factory=list)
    init_listeners: list[asyncio.Queue[dict[str, Any]]] = field(default_factory=list)

    # Cached static data
    telecom_packages: list[TelecomPackage] = field(default_factory=list)
    nav_map: dict[str, Any] = field(default_factory=dict)


app_state = AppState()


def _broadcast_init_event(event: str, payload: dict[str, str]) -> None:
    msg = {"event": event, "data": json.dumps(payload)}
    for q in list(app_state.init_listeners):
        with contextlib.suppress(asyncio.QueueFull):
            q.put_nowait(msg)


def notify_init_step(step_name: str):
    app_state.current_loading_step = step_name
    _broadcast_init_event("loading", {"text": step_name})


def notify_component_loaded(comp_name: str):
    if comp_name not in app_state.loaded_components:
        app_state.loaded_components.append(comp_name)
    _broadcast_init_event("loaded", {"component": comp_name})


def notify_init_complete():
    app_state.is_ready = True
    app_state.current_loading_step = ""
    _broadcast_init_event("complete", {"text": "System ready."})


def notify_init_error(err_msg: str):
    _broadcast_init_event("error", {"text": f"Error: {err_msg}"})


class SessionManager:
    """Quản lý phiên hội thoại với giới hạn bộ nhớ LRU và dọn dẹp ma trận tương quan cũ."""

    def __init__(self, max_sessions: int = 500, max_turns_per_session: int = 50):
        self.max_sessions = max_sessions
        self.max_turns_per_session = max_turns_per_session
        self.conversations: OrderedDict[str, list[ConversationTurn]] = OrderedDict()
        self.relevance_matrices: dict[str, dict[tuple[int, int], float]] = {}

    def ensure_session(self, session_id: str):
        if session_id in self.conversations:
            self.conversations.move_to_end(session_id)
            return

        # Dọn dẹp session cũ nhất nếu vượt quá giới hạn
        if len(self.conversations) >= self.max_sessions:
            oldest_id, _ = self.conversations.popitem(last=False)
            self.relevance_matrices.pop(oldest_id, None)

        self.conversations[session_id] = []
        self.relevance_matrices[session_id] = {}

    def get_recent_turns(
        self, session_id: str, limit: int = 10
    ) -> list[ConversationTurn]:
        self.ensure_session(session_id)
        return list(self.conversations[session_id][-limit:])

    def get_relevance_matrix(self, session_id: str) -> dict[tuple[int, int], float]:
        self.ensure_session(session_id)
        return dict(self.relevance_matrices[session_id])

    def save_turn(
        self,
        session_id: str,
        user_query: str,
        agent_output: str,
        scored_messages: list[dict[str, Any]],
    ):
        self.ensure_session(session_id)
        past_turns = self.conversations[session_id]
        r_matrix = self.relevance_matrices[session_id]

        new_turn_id = (past_turns[-1].id + 1) if past_turns else 1

        # Lưu lại u_i làm r_ij cho các query sau (đối xứng)
        for item in scored_messages:
            past_id = item["turn_id"]
            u_score = item["u_i"]
            r_matrix[(new_turn_id, past_id)] = u_score
            r_matrix[(past_id, new_turn_id)] = u_score

        # Cắt tỉa các khóa quá cũ trong r_matrix để tránh rò rỉ RAM (chỉ giữ turn trong phạm vi 20 turn gần nhất)
        cutoff_id = new_turn_id - 20
        stale_keys = [k for k in r_matrix if k[0] < cutoff_id or k[1] < cutoff_id]
        for sk in stale_keys:
            r_matrix.pop(sk, None)

        past_turns.append(
            ConversationTurn(
                id=new_turn_id, user_query=user_query, agent_output=agent_output
            )
        )

        # Giữ số lượt hội thoại không vượt quá max_turns_per_session
        if len(past_turns) > self.max_turns_per_session:
            self.conversations[session_id] = past_turns[-self.max_turns_per_session :]


session_manager = SessionManager()


async def load_models_background():
    logger.info("Loading AI Models into memory...")
    try:
        notify_init_step(f"Loading Dense Embedding ({EMBEDDING_MODEL})...")
        app_state.dense_model = await asyncio.to_thread(get_dense_embedding_model)
        notify_component_loaded(f"Dense Embedding: {EMBEDDING_MODEL}")

        notify_init_step(f"Loading Sparse Embedding ({SPARSE_MODEL})...")
        app_state.sparse_model = await asyncio.to_thread(
            SparseTextEmbedding, model_name=SPARSE_MODEL
        )
        notify_component_loaded(f"Sparse Embedding: {SPARSE_MODEL}")

        get_reranker()
        notify_init_step(f"Loading Reranker ({RERANKER_MODEL})...")
        notify_component_loaded(f"Reranker: {RERANKER_MODEL}")

        notify_init_step(f"Connecting LLM ({HF_LLM_MODEL})...")
        if app_state.llm is None:
            app_state.llm = await asyncio.to_thread(get_llm_model)

        notify_component_loaded(f"LLM: {HF_LLM_MODEL}")

        notify_init_step(f"Connecting VLM ({HF_VLM_MODEL})...")
        if app_state.vlm is None:
            app_state.vlm = await asyncio.to_thread(get_vlm_model)

        notify_component_loaded(f"VLM: {HF_VLM_MODEL}")

        notify_init_complete()
        logger.info("All models loaded successfully!")
    except Exception as e:
        logger.exception("CRITICAL ERROR: Failed to load models")
        notify_init_error(str(e))
        raise


@asynccontextmanager
async def lifespan(app: FastAPI):
    t0_start = time.time()
    notify_init_step("Connecting Knowledge Base...")
    for attempt in range(10):
        try:
            app_state.qdrant_client = QdrantClient(path=QDRANT_PATH)
            break
        except (RuntimeError, OSError) as e:
            if attempt < 9 and (
                "already accessed by another instance" in str(e)
                or "Permission denied" in str(e)
            ):
                await asyncio.sleep(1)
            else:
                raise

    fs = LocalFileStore(STORE_PATH)
    app_state.store = EncoderBackedStore[str, Document](
        store=fs,
        key_encoder=str,
        value_serializer=lambda doc: json.dumps(doc.model_dump()).encode("utf-8"),
        value_deserializer=lambda bytes_data: Document(
            **json.loads(bytes_data.decode("utf-8"))
        ),
    )
    notify_component_loaded("Knowledge Base: Qdrant")

    # Cache dữ liệu tĩnh vào app_state
    try:
        from backend.tools.app_navigation import load_navigation_map
        from backend.tools.telecom_packages import load_package_data

        app_state.telecom_packages = load_package_data()
        app_state.nav_map = load_navigation_map()
    except (OSError, ValueError, TypeError) as e:
        logger.warning("Failed to pre-cache telecom/nav data: %s", e)

    app_state.load_task = asyncio.create_task(load_models_background())
    logger.info(
        "Hệ thống khởi động HTTP server hoàn tất trong %.2fs. Đang nạp mô hình AI dưới nền...",
        time.time() - t0_start,
    )

    yield

    if app_state.qdrant_client:
        app_state.qdrant_client.close()
