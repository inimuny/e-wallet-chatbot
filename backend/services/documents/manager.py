import asyncio
import contextlib
import os
import time
from typing import Any

import openpyxl
import pandas as pd

from backend.core.config import CATEGORIES, DOCS_DIR, STATE_FILE
from backend.core.state import app_state
from backend.services.documents.catalog import (
    determine_category,
    get_file_hash,
    is_indexable_doc,
    load_state,
    refresh_domain_caches,
    save_state,
)
from backend.services.documents.excel import (
    EXCEL_ERRORS,
    find_qa_columns,
    validate_excel_bytes,
    validate_faq_dataframe,
    validate_telecom_dataframe,
)
from backend.services.documents.indexer import (
    delete_file_from_index,
    index_file,
    init_splitters,
)

# Lock đồng bộ hóa các thao tác index tránh xung đột tài nguyên
indexing_lock = asyncio.Lock()


class DocumentManager:
    """Service quản lý và cập nhật tài liệu đa thư mục trong docs/."""

    def format_size(self, size_bytes: int) -> str:
        """Đổi kích thước bytes sang chuỗi hiển thị dễ đọc."""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        if size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        return f"{size_bytes / (1024 * 1024):.1f} MB"

    def scan_all_files(self) -> list[dict[str, Any]]:
        """Quét toàn bộ file trong docs/ bao gồm các thư mục con."""
        results = []
        if not os.path.exists(DOCS_DIR):
            return results

        for root, _, files in os.walk(DOCS_DIR):
            for fname in sorted(files):
                if fname == os.path.basename(STATE_FILE):
                    continue
                fpath = os.path.join(root, fname)
                rel_path = os.path.relpath(fpath, DOCS_DIR).replace("\\", "/")
                results.append(
                    {
                        "full_path": fpath,
                        "relative_path": rel_path,
                        "filename": fname,
                        "category": determine_category(rel_path),
                    }
                )
        return results

    def resolve_file_path(self, identifier: str) -> str | None:
        """Tìm đường dẫn tuyệt đối của file theo relative_path hoặc filename với cơ chế chống Path Traversal."""
        cleaned = identifier.replace("\\", "/").strip("/")
        abs_docs = os.path.abspath(DOCS_DIR)

        direct = os.path.abspath(os.path.join(DOCS_DIR, cleaned))
        if (
            os.path.commonpath([abs_docs, direct]) == abs_docs
            and os.path.exists(direct)
            and os.path.isfile(direct)
        ):
            return direct

        fname = os.path.basename(cleaned)
        for sub in CATEGORIES:
            cand = os.path.abspath(os.path.join(DOCS_DIR, sub, fname))
            if (
                os.path.commonpath([abs_docs, cand]) == abs_docs
                and os.path.exists(cand)
                and os.path.isfile(cand)
            ):
                return cand
        return None

    def list_documents(self) -> list[dict[str, Any]]:
        """Lấy danh sách toàn bộ tài liệu phân nhóm theo category kèm trạng thái index."""
        state = load_state()
        all_files = self.scan_all_files()
        docs = []

        for item in all_files:
            fpath = item["full_path"]
            rel_path = item["relative_path"]
            fname = item["filename"]
            category = item["category"]

            stat = os.stat(fpath)
            size = stat.st_size
            mtime = stat.st_mtime

            lower = fname.lower()
            if lower.endswith(".md"):
                ftype = "markdown"
            elif lower.endswith((".xlsx", ".xls")):
                ftype = "excel"
            elif lower.endswith(".json"):
                ftype = "json"
            else:
                ftype = "other"

            is_idxable = is_indexable_doc(rel_path)
            state_info = state.get(rel_path)
            is_indexed = bool(state_info and is_idxable)
            chunk_count = len(state_info.get("doc_ids", [])) if state_info else 0

            row_count = None
            if ftype == "excel":
                try:
                    with contextlib.closing(
                        openpyxl.load_workbook(fpath, read_only=True)
                    ) as wb:
                        sheet = wb.active
                        if sheet is not None:
                            row_count = max(0, (sheet.max_row or 1) - 1)
                except EXCEL_ERRORS:
                    row_count = None

            docs.append(
                {
                    "filename": fname,
                    "relative_path": rel_path,
                    "category": category,
                    "file_type": ftype,
                    "size_bytes": size,
                    "size_formatted": self.format_size(size),
                    "modified_at": mtime,
                    "modified_at_str": time.strftime(
                        "%Y-%m-%d %H:%M:%S", time.localtime(mtime)
                    ),
                    "is_indexable": is_idxable,
                    "is_indexed": is_indexed,
                    "chunk_count": chunk_count,
                    "row_count": row_count,
                }
            )

        return docs

    def get_document_content(self, identifier: str) -> dict[str, Any]:
        """Đọc nội dung chi tiết của một tài liệu."""
        filepath = self.resolve_file_path(identifier)
        if not filepath:
            raise FileNotFoundError(f"Không tìm thấy file: {identifier}")

        rel_path = os.path.relpath(filepath, DOCS_DIR).replace("\\", "/")
        fname = os.path.basename(filepath)
        category = determine_category(rel_path)
        lower = fname.lower()

        if lower.endswith((".xlsx", ".xls")):
            df = pd.read_excel(filepath).fillna("")
            cols = [str(c) for c in df.columns]
            rows = [{str(c): str(r[c]) for c in cols} for _, r in df.iterrows()]
            q_col, a_col, kw_col = find_qa_columns(
                df, allow_fallback=(category == "faq")
            )
            return {
                "type": "excel",
                "filename": fname,
                "relative_path": rel_path,
                "category": category,
                "columns": cols,
                "rows": rows,
                "total_rows": len(rows),
                "is_qa": bool(category == "faq" and q_col and a_col),
                "q_col": q_col,
                "a_col": a_col,
                "kw_col": kw_col,
            }

        with open(filepath, "r", encoding="utf-8") as f:
            text = f.read()
        return {
            "type": "text",
            "filename": fname,
            "relative_path": rel_path,
            "category": category,
            "content": text,
        }

    async def save_document_content(
        self, identifier: str, data: dict[str, Any]
    ) -> dict[str, Any]:
        """Lưu nội dung chỉnh sửa của file và tự động re-index."""
        filepath = self.resolve_file_path(identifier)
        if not filepath:
            raise FileNotFoundError(f"Không tìm thấy file: {identifier}")

        fname = os.path.basename(filepath)
        rel_path = os.path.relpath(filepath, DOCS_DIR).replace("\\", "/")
        category = determine_category(rel_path)
        lower = fname.lower()

        def _write_file() -> None:
            if lower.endswith((".xlsx", ".xls")):
                rows = data.get("rows", [])
                cols = data.get("columns", [])
                if not cols and rows:
                    cols = list(rows[0].keys())
                df = pd.DataFrame(rows, columns=cols if cols else None).fillna("")
                if category == "telecom":
                    validate_telecom_dataframe(df)
                elif category == "faq":
                    validate_faq_dataframe(df)
                df.to_excel(filepath, index=False)
            else:
                content = data.get("content", "")
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(content)

        await asyncio.to_thread(_write_file)

        index_result = await self.index_single_document(rel_path)
        await asyncio.to_thread(refresh_domain_caches, rel_path)

        return {
            "message": f"Đã lưu và cập nhật index cho {rel_path}",
            "relative_path": rel_path,
            "filename": fname,
            "index_result": index_result,
        }

    async def upload_file(
        self, filename: str, content_bytes: bytes, category: str | None = None
    ) -> dict[str, Any]:
        """Lưu file tải lên vào đúng subfolder category và tự động index an toàn."""
        clean_name = os.path.basename(filename.replace("\\", "/"))
        target_sub = (
            category if category in CATEGORIES else determine_category(clean_name)
        )

        target_dir = os.path.abspath(os.path.join(DOCS_DIR, target_sub))
        os.makedirs(target_dir, exist_ok=True)
        dest_filepath = os.path.join(target_dir, clean_name)

        if clean_name.lower().endswith((".xlsx", ".xls")):
            await asyncio.to_thread(validate_excel_bytes, content_bytes, target_sub)

        def _write() -> None:
            with open(dest_filepath, "wb") as f:
                f.write(content_bytes)

        await asyncio.to_thread(_write)

        rel_path = f"{target_sub}/{clean_name}"
        index_result = await self.index_single_document(rel_path)
        await asyncio.to_thread(refresh_domain_caches, rel_path)

        return {
            "message": f"Đã tải lên vào '{target_sub}/' và cập nhật index",
            "filename": clean_name,
            "relative_path": rel_path,
            "category": target_sub,
            "index_result": index_result,
        }

    async def delete_document(self, identifier: str) -> dict[str, Any]:
        """Xóa file khỏi thư mục và un-index khỏi database."""
        filepath = self.resolve_file_path(identifier)
        if not filepath:
            raise FileNotFoundError(f"Không tìm thấy file: {identifier}")

        rel_path = os.path.relpath(filepath, DOCS_DIR).replace("\\", "/")
        fname = os.path.basename(filepath)

        async with indexing_lock:
            state = await asyncio.to_thread(load_state)
            client = app_state.qdrant_client
            store = app_state.store

            if rel_path in state:
                if client and store:
                    await asyncio.to_thread(
                        delete_file_from_index, rel_path, state[rel_path], client, store
                    )
                del state[rel_path]

            await asyncio.to_thread(save_state, state)

            if os.path.exists(filepath):
                await asyncio.to_thread(os.remove, filepath)

        await asyncio.to_thread(refresh_domain_caches, rel_path)

        return {
            "message": f"Đã xóa thành công {rel_path}",
            "relative_path": rel_path,
            "filename": fname,
        }

    async def index_single_document(self, identifier: str) -> dict[str, Any]:
        """Index một tài liệu cụ thể bằng in-process models và client."""
        filepath = self.resolve_file_path(identifier)
        if not filepath:
            return {"status": "error", "reason": f"Không tìm thấy file: {identifier}"}

        rel_path = os.path.relpath(filepath, DOCS_DIR).replace("\\", "/")
        fname = os.path.basename(filepath)

        if not is_indexable_doc(rel_path):
            return {
                "status": "skipped",
                "reason": f"File {rel_path} không thuộc diện vector index (dữ liệu gói cước hoặc json).",
            }

        if app_state.load_task and not app_state.load_task.done():
            await app_state.load_task

        client = app_state.qdrant_client
        store = app_state.store
        dense_model = app_state.dense_model
        sparse_model = app_state.sparse_model

        if not client or not store or not dense_model or not sparse_model:
            return {
                "status": "error",
                "reason": "Các thành phần AI chưa sẵn sàng để index.",
            }

        async with indexing_lock:
            state = await asyncio.to_thread(load_state)
            if rel_path in state:
                await asyncio.to_thread(
                    delete_file_from_index, rel_path, state[rel_path], client, store
                )
                del state[rel_path]

            doc_ids, point_ids = await asyncio.to_thread(
                index_file,
                filepath,
                rel_path,
                client,
                store,
                dense_model,
                sparse_model,
            )

            file_hash = await asyncio.to_thread(get_file_hash, filepath)
            state[rel_path] = {
                "hash": file_hash,
                "doc_ids": doc_ids,
                "point_ids": point_ids,
                "category": determine_category(rel_path),
                "updated_at": time.time(),
            }
            await asyncio.to_thread(save_state, state)

        return {
            "status": "success",
            "relative_path": rel_path,
            "filename": fname,
            "chunks_count": len(doc_ids),
            "points_count": len(point_ids),
        }

    async def sync_all_documents(self) -> dict[str, Any]:
        """Đồng bộ toàn bộ các thay đổi trong docs/ (thêm mới, chỉnh sửa, xóa) qua các subfolder."""
        if app_state.load_task and not app_state.load_task.done():
            await app_state.load_task

        client = app_state.qdrant_client
        store = app_state.store
        dense_model = app_state.dense_model
        sparse_model = app_state.sparse_model

        if not client or not store or not dense_model or not sparse_model:
            return {"status": "error", "reason": "Các thành phần AI chưa sẵn sàng."}

        async with indexing_lock:

            def _scan_and_hash() -> tuple[dict[str, Any], dict[str, dict[str, str]]]:
                st = load_state()
                files = self.scan_all_files()
                curr: dict[str, dict[str, str]] = {}
                for item in files:
                    if is_indexable_doc(item["relative_path"]):
                        curr[item["relative_path"]] = {
                            "hash": get_file_hash(item["full_path"]),
                            "full_path": item["full_path"],
                        }
                return st, curr

            state, current_files = await asyncio.to_thread(_scan_and_hash)
            saved_keys = set(state.keys())

            added_keys = [k for k in current_files if k not in saved_keys]
            deleted_keys = [k for k in saved_keys if k not in current_files]
            modified_keys = [
                k
                for k in current_files
                if k in saved_keys and current_files[k]["hash"] != state[k].get("hash")
            ]

            for k in deleted_keys:
                await asyncio.to_thread(
                    delete_file_from_index, k, state[k], client, store
                )
                del state[k]

            splitters = init_splitters()
            for k in modified_keys:
                await asyncio.to_thread(
                    delete_file_from_index, k, state[k], client, store
                )
                doc_ids, point_ids = await asyncio.to_thread(
                    index_file,
                    current_files[k]["full_path"],
                    k,
                    client,
                    store,
                    dense_model,
                    sparse_model,
                    splitters,
                )
                state[k] = {
                    "hash": current_files[k]["hash"],
                    "doc_ids": doc_ids,
                    "point_ids": point_ids,
                    "category": determine_category(k),
                    "updated_at": time.time(),
                }

            for k in added_keys:
                doc_ids, point_ids = await asyncio.to_thread(
                    index_file,
                    current_files[k]["full_path"],
                    k,
                    client,
                    store,
                    dense_model,
                    sparse_model,
                    splitters,
                )
                state[k] = {
                    "hash": current_files[k]["hash"],
                    "doc_ids": doc_ids,
                    "point_ids": point_ids,
                    "category": determine_category(k),
                    "indexed_at": time.time(),
                }

            await asyncio.to_thread(save_state, state)
            await asyncio.to_thread(refresh_domain_caches)

        return {
            "status": "success",
            "added": added_keys,
            "modified": modified_keys,
            "deleted": deleted_keys,
            "total_changes": len(added_keys) + len(modified_keys) + len(deleted_keys),
        }


doc_manager = DocumentManager()
