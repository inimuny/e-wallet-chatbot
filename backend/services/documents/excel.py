import io
import json
import os
import zipfile

import pandas as pd
from openpyxl.utils.exceptions import InvalidFileException

from backend.core.config import TELECOM_DIR, TELECOM_PACKAGES_FILE

EXCEL_ERRORS = (
    OSError,
    ValueError,
    TypeError,
    KeyError,
    zipfile.BadZipFile,
    InvalidFileException,
)
REQUIRED_TELECOM_COLUMNS = ("ten_goi", "gia_vnd", "chu_ky_d", "trung_binh_ngay")
_TELECOM_NUMERIC_COLUMNS = ("gia_vnd", "chu_ky_d", "trung_binh_ngay")


def find_qa_columns(
    df: pd.DataFrame, allow_fallback: bool = True
) -> tuple[str | None, str | None, str | None]:
    """
    Tự động nhận diện cột Câu hỏi, Câu trả lời và Từ khóa trong file Excel.
    Hỗ trợ cả tiếng Việt có dấu, không dấu và tiếng Anh.
    """
    cols = list(df.columns)
    q_col, a_col, kw_col = None, None, None
    for c in cols:
        c_clean = str(c).lower().strip().replace("_", " ").replace("-", " ")
        if (
            c_clean == "q"
            or any(
                term in c_clean
                for term in ["question", "câu hỏi", "cau hoi", "hỏi", "hoi"]
            )
        ) and not q_col:
            q_col = c
        elif (
            c_clean == "a"
            or any(
                term in c_clean
                for term in [
                    "answer",
                    "câu trả lời",
                    "cau tra loi",
                    "trả lời",
                    "tra loi",
                    "đáp",
                    "dap",
                ]
            )
        ) and not a_col:
            a_col = c
        elif (
            any(term in c_clean for term in ["keyword", "từ khóa", "tu khoa", "tags"])
            and not kw_col
        ):
            kw_col = c

    if allow_fallback and (not q_col or not a_col) and len(cols) >= 2:
        q_col = cols[0]
        a_col = cols[1]

    return q_col, a_col, kw_col


def validate_telecom_dataframe(df: pd.DataFrame) -> None:
    """Kiểm tra schema cơ bản cho bảng gói cước viễn thông."""
    if df.empty:
        raise ValueError("File Excel gói cước không có dòng dữ liệu nào.")

    cols = {str(c).strip() for c in df.columns}
    missing = [col for col in REQUIRED_TELECOM_COLUMNS if col not in cols]
    if missing:
        raise ValueError(
            "File Excel gói cước thiếu các cột bắt buộc: "
            + ", ".join(missing)
            + f". Yêu cầu tối thiểu: {', '.join(REQUIRED_TELECOM_COLUMNS)}."
        )

    for row_num, record in enumerate(df.to_dict(orient="records"), start=2):
        name = str(record.get("ten_goi", "")).strip()
        if not name:
            raise ValueError(f"Dòng {row_num} thiếu giá trị cột 'ten_goi'.")
        for num_col in _TELECOM_NUMERIC_COLUMNS:
            val = record.get(num_col, "")
            if val == "" or pd.isna(val):
                continue
            try:
                float(val)
            except (ValueError, TypeError) as e:
                raise ValueError(
                    f"Dòng {row_num} có giá trị không hợp lệ ở cột '{num_col}': {val!r}."
                ) from e


def validate_faq_dataframe(df: pd.DataFrame) -> tuple[str, str, str | None]:
    """Kiểm tra schema cho bảng Excel hỏi đáp (FAQ) và trả về (q_col, a_col, kw_col)."""
    if df.empty:
        raise ValueError("File Excel FAQ không có dòng dữ liệu nào.")

    q_col, a_col, kw_col = find_qa_columns(df, allow_fallback=False)
    if not q_col or not a_col:
        raise ValueError(
            "File Excel FAQ phải có cột Câu hỏi (question / câu hỏi / q) và Câu trả lời (answer / câu trả lời / a). "
            f"Các cột hiện tại: {[str(c) for c in df.columns]}."
        )

    has_valid_row = any(
        str(row[q_col]).strip() and str(row[a_col]).strip() for _, row in df.iterrows()
    )
    if not has_valid_row:
        raise ValueError(
            "File Excel FAQ không có cặp Câu hỏi - Câu trả lời hợp lệ nào."
        )

    return q_col, a_col, kw_col


def validate_excel_bytes(content_bytes: bytes, category: str) -> None:
    """Validate nội dung file Excel tải lên trước khi ghi đĩa."""
    try:
        df = pd.read_excel(io.BytesIO(content_bytes)).fillna("")
    except EXCEL_ERRORS as e:
        raise ValueError(f"Không thể đọc file Excel hợp lệ: {e}") from e

    if category == "telecom":
        validate_telecom_dataframe(df)
    elif category == "faq":
        validate_faq_dataframe(df)


def list_telecom_excel_files(telecom_dir: str = TELECOM_DIR) -> list[str]:
    """Liệt kê toàn bộ file Excel gói cước (.xlsx/.xls) trong thư mục telecom."""
    if not os.path.exists(telecom_dir):
        return []
    return [
        os.path.join(telecom_dir, fname)
        for fname in sorted(os.listdir(telecom_dir))
        if fname.lower().endswith((".xlsx", ".xls"))
        and os.path.isfile(os.path.join(telecom_dir, fname))
    ]


def convert_telecom_excel_to_json(
    excel_path: str | None = None, json_path: str = TELECOM_PACKAGES_FILE
) -> int:
    """Chuyển đổi dữ liệu gói cước từ 1 file Excel cụ thể hoặc toàn bộ Excel trong docs/telecom/ sang JSON."""
    if excel_path is not None:
        if not os.path.exists(excel_path):
            raise FileNotFoundError(f"Không tìm thấy file Excel tại '{excel_path}'")
        source_files = [excel_path]
    else:
        source_files = list_telecom_excel_files(TELECOM_DIR)
        if not source_files:
            raise FileNotFoundError(
                f"Không tìm thấy file Excel gói cước nào trong '{TELECOM_DIR}'"
            )

    json_data = []
    pkg_idx = 1
    for src_path in source_files:
        df = pd.read_excel(src_path).fillna("")
        validate_telecom_dataframe(df)
        for record in df.to_dict(orient="records"):
            metadata: dict[str, int | str] = {}
            for raw_col, val in record.items():
                col = str(raw_col)
                if col == "gia_vnd" and val != "":
                    try:
                        metadata[col] = int(float(val))
                    except (ValueError, TypeError):
                        metadata[col] = str(val)
                elif isinstance(val, float) and val.is_integer():
                    metadata[col] = str(int(val))
                else:
                    metadata[col] = str(val) if val != "" else ""

            json_data.append({"id": f"pkg_{pkg_idx:03d}", "metadata": metadata})
            pkg_idx += 1

    os.makedirs(os.path.dirname(os.path.abspath(json_path)), exist_ok=True)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(json_data, f, ensure_ascii=False, indent=2)
    return len(json_data)
