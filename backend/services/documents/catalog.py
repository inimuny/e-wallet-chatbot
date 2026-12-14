import hashlib
import json
import logging
import os
from typing import Any

from backend.core.config import (
    NAVIGATION_MAP_FILE,
    STATE_FILE,
    TELECOM_PACKAGES_FILE,
)
from backend.core.state import app_state
from backend.services.documents.excel import (
    EXCEL_ERRORS,
    convert_telecom_excel_to_json,
    list_telecom_excel_files,
)

logger = logging.getLogger(__name__)


def get_file_hash(filepath: str) -> str:
    """Tính mã MD5 hash của file."""
    hasher = hashlib.md5()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def load_state() -> dict[str, Any]:
    """Đọc file state lưu thông tin hash và id các chunk đã index."""
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError) as e:
            logger.error("[DocCatalog] Lỗi đọc state: %s", e)
    return {}


def save_state(state: dict[str, Any]) -> None:
    """Lưu state vào file."""
    content = json.dumps(state, ensure_ascii=False, indent=2)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        f.write(content)


def determine_category(relative_path: str) -> str:
    """Xác định category dựa trên đường dẫn thư mục con."""
    norm = relative_path.replace("\\", "/").lower()
    if norm.startswith("knowledge/"):
        return "knowledge"
    if norm.startswith("faq/"):
        return "faq"
    if norm.startswith("telecom/"):
        return "telecom"
    if norm.startswith("navigation/"):
        return "navigation"

    # Fallback theo tên file nếu ở thư mục gốc
    fname = os.path.basename(norm)
    if fname.startswith("goi_cuoc"):
        return "telecom"
    if fname.endswith((".xlsx", ".xls")):
        return "faq"
    if fname == os.path.basename(NAVIGATION_MAP_FILE) or fname.endswith(".json"):
        return "navigation"
    return "knowledge"


def is_indexable_doc(relative_path: str) -> bool:
    """
    Kiểm tra file có hợp lệ để index vào vector database Qdrant hay không.
    - knowledge/: Tài liệu Markdown (.md)
    - faq/: Bảng hỏi đáp Excel (.xlsx, .xls)
    - navigation/: Hướng dẫn tác vụ Markdown (.md)
    Loại trừ thư mục telecom/, file json và file state.
    """
    norm = relative_path.replace("\\", "/").lower()
    fname = os.path.basename(norm)

    if fname == os.path.basename(STATE_FILE):
        return False
    if norm.startswith("telecom/") or fname.startswith("goi_cuoc."):
        return False
    if norm.endswith(".json"):
        return False

    if norm.startswith("faq/") or fname.endswith((".xlsx", ".xls")):
        return norm.endswith((".xlsx", ".xls"))

    return norm.endswith(".md")


def refresh_domain_caches(rel_path: str = "") -> None:
    """Đồng bộ lại cache gói cước và sơ đồ điều hướng khi file tương ứng thay đổi."""
    lower = rel_path.replace("\\", "/").lower()
    if not lower or lower.startswith("telecom/") or "goi_cuoc" in lower:
        telecom_files = list_telecom_excel_files()
        if telecom_files:
            try:
                convert_telecom_excel_to_json(None, TELECOM_PACKAGES_FILE)
            except EXCEL_ERRORS as e:
                logger.warning(
                    "[DocCatalog] Lỗi đồng bộ Excel sang JSON cho gói cước: %s", e
                )
        elif os.path.exists(TELECOM_PACKAGES_FILE):
            try:
                os.remove(TELECOM_PACKAGES_FILE)
            except OSError as e:
                logger.warning("[DocCatalog] Không thể xóa cache gói cước cũ: %s", e)

        from backend.tools.telecom_packages import load_package_data

        app_state.telecom_packages = load_package_data()

    if not lower or lower.startswith("navigation/") or "navigation_map" in lower:
        from backend.tools.app_navigation import load_navigation_map

        app_state.nav_map = load_navigation_map()
