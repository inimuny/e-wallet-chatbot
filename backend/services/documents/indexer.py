import logging
import os
import re
import time
import uuid
from typing import Any

import pandas as pd
from langchain_core.documents import Document
from langchain_core.exceptions import LangChainException
from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)
from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import ApiException, ResponseHandlingException

from backend.core.config import COLLECTION_NAME
from backend.services.documents.catalog import determine_category
from backend.services.documents.excel import validate_faq_dataframe

logger = logging.getLogger(__name__)

_QDRANT_DELETE_ERRORS = (
    ApiException,
    ResponseHandlingException,
    ValueError,
    RuntimeError,
    OSError,
)


def init_splitters() -> tuple[
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
    RecursiveCharacterTextSplitter,
]:
    """Khởi tạo các bộ chia tài liệu Markdown."""
    headers_to_split_on = [
        ("#", "H1"),
        ("##", "H2"),
        ("###", "H3"),
    ]
    markdown_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=headers_to_split_on, strip_headers=False
    )
    parent_splitter = RecursiveCharacterTextSplitter(chunk_size=3000, chunk_overlap=200)
    child_splitter = RecursiveCharacterTextSplitter(chunk_size=300, chunk_overlap=30)
    return markdown_splitter, parent_splitter, child_splitter


def split_markdown_documents_with_tables(
    docs: list[Document], max_rows: int = 10
) -> list[Document]:
    """Tách các bảng Markdown dài giữ nguyên header."""
    new_docs: list[Document] = []
    for doc in docs:
        lines = doc.page_content.split("\n")
        i = 0
        current_text: list[str] = []
        while i < len(lines):
            line = lines[i].strip()
            if line.startswith("|") and line.endswith("|") and i + 1 < len(lines):
                next_line = lines[i + 1].strip()
                if (
                    next_line.startswith("|")
                    and next_line.endswith("|")
                    and re.match(r"^\|[\s\-\|:]+\|$", next_line)
                ):
                    if current_text:
                        text = "\n".join(current_text).strip()
                        if text:
                            new_docs.append(
                                Document(page_content=text, metadata=doc.metadata)
                            )
                        current_text = []

                    header = lines[i]
                    separator = lines[i + 1]
                    i += 2
                    rows = []
                    while (
                        i < len(lines)
                        and lines[i].strip().startswith("|")
                        and lines[i].strip().endswith("|")
                    ):
                        rows.append(lines[i])
                        i += 1

                    for j in range(0, len(rows), max_rows):
                        chunk_rows = rows[j : j + max_rows]
                        table_chunk = [header, separator] + chunk_rows
                        new_docs.append(
                            Document(
                                page_content="\n".join(table_chunk),
                                metadata=doc.metadata,
                            )
                        )
                    continue
            current_text.append(lines[i])
            i += 1

        if current_text:
            text = "\n".join(current_text).strip()
            if text:
                new_docs.append(Document(page_content=text, metadata=doc.metadata))
    return new_docs


def _embed_dense_batched(
    dense_model: Any, texts: list[str], batch_size: int = 32
) -> list[list[float]]:
    """Tạo dense embeddings theo batch có retry ngắn hạn."""
    dense_vectors: list[list[float]] = []
    for b_idx in range(0, len(texts), batch_size):
        batch = texts[b_idx : b_idx + batch_size]
        for attempt in range(3):
            try:
                vectors = dense_model.embed_documents(batch)
                dense_vectors.extend(vectors)
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(2**attempt)
    return dense_vectors


def index_single_markdown_file(
    filepath: str,
    stored_path_key: str,
    client: QdrantClient,
    store: Any,
    dense_model: Any,
    sparse_model: Any,
    markdown_splitter: MarkdownHeaderTextSplitter,
    parent_splitter: RecursiveCharacterTextSplitter,
    child_splitter: RecursiveCharacterTextSplitter,
) -> tuple[list[str], list[str]]:
    """Xử lý và index một file Markdown."""
    filename = os.path.basename(filepath)
    category = determine_category(stored_path_key)
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    normalized_lines = []
    for line in content.split("\n"):
        stripped = line.lstrip()
        if stripped.startswith(("# ", "## ", "### ")):
            normalized_lines.append(stripped)
        else:
            normalized_lines.append(line)
    content = "\n".join(normalized_lines)

    md_docs = markdown_splitter.split_text(content)
    md_docs = split_markdown_documents_with_tables(md_docs, max_rows=10)
    parent_chunks = parent_splitter.split_documents(md_docs)

    parent_docs: list[Document] = []
    for doc in parent_chunks:
        headers = [doc.metadata[h] for h in ("H1", "H2", "H3") if h in doc.metadata]
        heading_context = " > ".join(headers)
        raw_text = (
            f"[{heading_context}]\n\n{doc.page_content}"
            if heading_context
            else doc.page_content
        )
        meta: dict[str, Any] = {
            "file_path": stored_path_key,
            "filename": filename,
            "category": category,
        }
        screen_m = re.search(
            r"required_screen_id`?\)?:\s*`?([A-Z0-9_]+)`?", doc.page_content
        )
        if screen_m:
            meta["required_screen_id"] = screen_m.group(1)

        parent_docs.append(Document(page_content=raw_text, metadata=meta))

    doc_ids = [str(uuid.uuid4()) for _ in parent_docs]

    child_items: list[tuple[str, str]] = []
    for parent_id, parent_doc in zip(doc_ids, parent_docs):
        for sub_doc in child_splitter.split_documents([parent_doc]):
            child_items.append((parent_id, sub_doc.page_content))

    if not child_items:
        if doc_ids:
            store.mset(list(zip(doc_ids, parent_docs)))
        return doc_ids, []

    all_texts = [item[1] for item in child_items]
    dense_vectors = _embed_dense_batched(dense_model, all_texts)
    sparse_results = list(sparse_model.embed(all_texts))

    points = []
    point_ids = []
    for (pid, text), dense_vec, sparse_res in zip(
        child_items, dense_vectors, sparse_results
    ):
        child_id = str(uuid.uuid4())
        points.append(
            models.PointStruct(
                id=child_id,
                payload={
                    "page_content": text,
                    "metadata": {
                        "doc_id": pid,
                        "file_path": stored_path_key,
                        "filename": filename,
                        "category": category,
                    },
                },
                vector={
                    "dense": dense_vec,
                    "sparse": models.SparseVector(
                        indices=sparse_res.indices.tolist(),
                        values=sparse_res.values.tolist(),
                    ),
                },
            )
        )
        point_ids.append(child_id)

    if points:
        client.upload_points(collection_name=COLLECTION_NAME, points=points)
    if doc_ids:
        store.mset(list(zip(doc_ids, parent_docs)))

    return doc_ids, point_ids


def index_single_excel_file(
    filepath: str,
    stored_path_key: str,
    client: QdrantClient,
    store: Any,
    dense_model: Any,
    sparse_model: Any,
) -> tuple[list[str], list[str]]:
    """
    Xử lý và index một file Excel Q&A:
    - Row-level chunking: Mỗi dòng (1 cặp Q&A) là 1 chunk độc lập.
    - Vector Embedding: Chỉ tạo cho cột Câu hỏi (hoặc Câu hỏi + Từ khóa).
    """
    filename = os.path.basename(filepath)
    category = determine_category(stored_path_key)
    df = pd.read_excel(filepath).fillna("")

    q_col, a_col, kw_col = validate_faq_dataframe(df)

    parent_docs: list[Document] = []
    child_items: list[tuple[str, str, str, str, int]] = []

    for row_num, (_, row) in enumerate(df.iterrows(), start=1):
        q_text = str(row[q_col]).strip()
        a_text = str(row[a_col]).strip()
        kw_text = str(row[kw_col]).strip() if kw_col else ""

        if not q_text and not a_text:
            continue

        parent_id = str(uuid.uuid4())
        embed_text = f"{q_text} ({kw_text})" if kw_text else q_text
        raw_text = (
            f"[Hỏi & Đáp - {filename} - Dòng {row_num}]\n"
            f"Câu hỏi: {q_text}\nCâu trả lời: {a_text}"
        )

        parent_doc = Document(
            page_content=raw_text,
            metadata={
                "file_path": stored_path_key,
                "filename": filename,
                "category": category,
                "row_idx": row_num,
                "question": q_text,
                "answer": a_text,
                "type": "qa_excel",
            },
        )
        parent_docs.append(parent_doc)
        child_items.append((parent_id, embed_text, q_text, a_text, row_num))

    if not child_items:
        return [], []

    all_texts = [item[1] for item in child_items]
    dense_vectors = _embed_dense_batched(dense_model, all_texts)
    sparse_results = list(sparse_model.embed(all_texts))

    points = []
    point_ids = []
    doc_ids = [item[0] for item in child_items]

    for (pid, embed_text, q_text, a_text, row_idx), dense_vec, sparse_res in zip(
        child_items, dense_vectors, sparse_results
    ):
        child_id = str(uuid.uuid4())
        points.append(
            models.PointStruct(
                id=child_id,
                payload={
                    "page_content": embed_text,
                    "metadata": {
                        "doc_id": pid,
                        "file_path": stored_path_key,
                        "filename": filename,
                        "category": category,
                        "row_idx": row_idx,
                        "question": q_text,
                        "answer": a_text,
                        "type": "qa_excel",
                    },
                },
                vector={
                    "dense": dense_vec,
                    "sparse": models.SparseVector(
                        indices=sparse_res.indices.tolist(),
                        values=sparse_res.values.tolist(),
                    ),
                },
            )
        )
        point_ids.append(child_id)

    if points:
        client.upload_points(collection_name=COLLECTION_NAME, points=points)
    if doc_ids:
        store.mset(list(zip(doc_ids, parent_docs)))

    return doc_ids, point_ids


def index_file(
    filepath: str,
    stored_path_key: str,
    client: QdrantClient,
    store: Any,
    dense_model: Any,
    sparse_model: Any,
    splitters: tuple[
        MarkdownHeaderTextSplitter,
        RecursiveCharacterTextSplitter,
        RecursiveCharacterTextSplitter,
    ]
    | None = None,
) -> tuple[list[str], list[str]]:
    """Điều phối index cho một file bất kỳ (.xlsx/.xls hoặc .md)."""
    if stored_path_key.lower().endswith((".xlsx", ".xls")):
        return index_single_excel_file(
            filepath, stored_path_key, client, store, dense_model, sparse_model
        )

    markdown_splitter, parent_splitter, child_splitter = (
        splitters if splitters is not None else init_splitters()
    )
    return index_single_markdown_file(
        filepath,
        stored_path_key,
        client,
        store,
        dense_model,
        sparse_model,
        markdown_splitter,
        parent_splitter,
        child_splitter,
    )


def delete_file_from_index(
    rel_path: str, file_info: dict[str, Any], client: QdrantClient, store: Any
) -> None:
    """Xóa dữ liệu một file khỏi database và store."""
    doc_ids = file_info.get("doc_ids", [])
    point_ids = file_info.get("point_ids", [])

    if doc_ids and store:
        try:
            store.mdelete(doc_ids)
        except (LangChainException, OSError) as e:
            logger.warning("[DocIndexer] Lỗi xóa parent docs %s: %s", rel_path, e)

    if point_ids and client:
        try:
            client.delete(
                collection_name=COLLECTION_NAME,
                points_selector=models.PointIdsList(points=point_ids),
            )
        except _QDRANT_DELETE_ERRORS as e:
            logger.warning("[DocIndexer] Lỗi xóa points theo ID %s: %s", rel_path, e)

    if client:
        try:
            client.delete(
                collection_name=COLLECTION_NAME,
                points_selector=models.FilterSelector(
                    filter=models.Filter(
                        must=[
                            models.FieldCondition(
                                key="metadata.file_path",
                                match=models.MatchValue(value=rel_path),
                            )
                        ]
                    )
                ),
            )
        except _QDRANT_DELETE_ERRORS as e:
            logger.debug(
                "[DocIndexer] Bỏ qua xóa points theo filter cho %s: %s", rel_path, e
            )
