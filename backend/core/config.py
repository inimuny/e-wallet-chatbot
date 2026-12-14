import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Persistent storage directories
DATA_DIR = os.path.join(BASE_DIR, "data")
QDRANT_PATH = os.path.join(DATA_DIR, "qdrant")
STORE_PATH = os.path.join(DATA_DIR, "parent_store")
DOCS_DIR = os.path.join(BASE_DIR, "docs")

# Qdrant collection name
COLLECTION_NAME = "knowledge"

# Knowledge categories
CATEGORIES = ("knowledge", "faq", "telecom", "navigation")

# Categorized subdirectories
KNOWLEDGE_DIR = os.path.join(DOCS_DIR, "knowledge")
FAQ_DIR = os.path.join(DOCS_DIR, "faq")
TELECOM_DIR = os.path.join(DOCS_DIR, "telecom")
NAVIGATION_DIR = os.path.join(DOCS_DIR, "navigation")

# State & metadata tracking
ENV_FILE = os.path.join(BASE_DIR, ".env")
STATE_FILE = os.path.join(DATA_DIR, "file_state.json")

# Load environment variables (.env & Windows Registry)
import backend.core.env  # noqa: F401

# Specific domain knowledge & derived cache files
TELECOM_PACKAGES_FILE = os.path.join(DATA_DIR, "goi_cuoc.json")
NAVIGATION_MAP_FILE = os.path.join(NAVIGATION_DIR, "navigation_map.json")

# Model identifiers & endpoints
HF_LLM_MODEL = "inclusionAI/Ling-3.0-flash:fastest"
HF_VLM_MODEL = "inclusionAI/Ling-3.0-flash-VL:fastest"
EMBEDDING_MODEL = "google/embeddinggemma-300m"
SPARSE_MODEL = "Qdrant/bm25"
RERANKER_MODEL = "jev-latest"
HF_ROUTER_BASE_URL = "https://router.huggingface.co/v1"

# Networking configuration (loaded from .env with defaults)
HOST = "127.0.0.1"
BACKEND_PORT = int(os.getenv("BACKEND_PORT", "8000").strip())
FRONTEND_PORT = int(os.getenv("FRONTEND_PORT", "3000").strip())

# Create directories if not existing
for _dir_path in [
    DATA_DIR,
    QDRANT_PATH,
    STORE_PATH,
    DOCS_DIR,
    KNOWLEDGE_DIR,
    FAQ_DIR,
    TELECOM_DIR,
    NAVIGATION_DIR,
]:
    os.makedirs(_dir_path, exist_ok=True)
