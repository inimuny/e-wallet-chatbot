from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field

# ==========================================
# TOOL ARGUMENT SCHEMAS
# ==========================================


class SearchGeneralKnowledgeArgs(BaseModel):
    query: str = Field(
        ...,
        description="Câu hỏi hoặc từ khóa cần tìm kiếm về hướng dẫn sử dụng, chính sách chung về ví điện tử.",
    )


class SearchTelecomPackagesArgs(BaseModel):
    package_name: str | None = Field(
        None, description="Tên gói cước điện thoại (ví dụ: YOLO90_12T, BIG, D169G)."
    )
    price_min: float | None = Field(None, description="Giá tiền tối thiểu (VNĐ).")
    price_max: float | None = Field(None, description="Giá tiền tối đa (VNĐ).")
    cycle_days_min: int | None = Field(
        None,
        description="Chu kỳ tối thiểu (tính bằng ngày). QUY ĐỔI BẮT BUỘC: 1 tuần = 7 ngày, 1 tháng = 30 ngày, 1 năm = 360 ngày.",
    )
    cycle_days_max: int | None = Field(
        None,
        description="Chu kỳ tối đa (tính bằng ngày). QUY ĐỔI BẮT BUỘC: 1 tuần = 7 ngày, 1 tháng = 30 ngày, 1 năm = 360 ngày.",
    )
    data_gb_per_day_min: float | None = Field(
        None, description="Dung lượng data tối thiểu mỗi ngày (GB)."
    )
    data_gb_per_day_max: float | None = Field(
        None, description="Dung lượng data tối đa mỗi ngày (GB)."
    )


class ResolveIntentArgs(BaseModel):
    query: str = Field(
        ...,
        description="Câu hỏi hoặc yêu cầu hiện tại của người dùng đang bị mơ hồ hoặc không chắc chắn.",
    )
    uncertainty_reason: str = Field(
        ...,
        description="Lý do chi tiết vì sao bạn không chắc chắn người dùng muốn gì (VD: câu hỏi có nhiều cách hiểu, thiếu chủ ngữ/thực thể tham chiếu).",
    )


class GuideAppTaskArgs(BaseModel):
    task_query: str = Field(
        ...,
        description="Mô tả tác vụ hoặc hành động người dùng muốn thực hiện trên ứng dụng VNPT Money (ví dụ: 'cách mua gói data', 'cách nạp tiền điện thoại', 'xem lịch sử giao dịch').",
    )
    current_screen: str | None = Field(
        None,
        description="Mã hoặc tên màn hình hiện tại người dùng đang đứng (ví dụ: 'HOME'/'Trang chủ' nếu đang ở trang chủ, hoặc tên màn hình cụ thể đang mở). Không phải là màn hình đích cần hướng dẫn tới. Có thể để trống nếu không rõ.",
    )


class GetTransactionHistoryArgs(BaseModel):
    query: str | None = Field(
        None,
        description="Nội dung yêu cầu tra cứu lịch sử giao dịch cá nhân hoặc loại giao dịch cần tra cứu (ví dụ: 'chuyển tiền', 'nhận tiền', 'gần đây'). Có thể để trống.",
    )


# ==========================================
# STANDARDIZED TYPED DOMAIN & RESULT MODELS
# ==========================================


@dataclass
class ToolResultItem:
    """Mô hình dữ liệu chuẩn hóa cho mỗi kết quả thực thi của Tool lưu trong retrieved_context."""

    tool: str
    context_block: str
    tool_log: str = ""
    data: Any = None


class TelecomPackage(BaseModel):
    """Mô hình dữ liệu gói cước viễn thông chuẩn hóa."""

    package_name: str
    price_vnd: float = 0.0
    cycle_days: int = 0
    data_gb_per_day: float = 0.0


class TransactionRecord(BaseModel):
    """Mô hình bản ghi lịch sử giao dịch cá nhân."""

    date: str
    action: str
    amount: str
    target: str
    content: str
    type: str
    description: str


class TransactionHistoryResult(BaseModel):
    """Mô hình kết quả trả về của tool tra cứu lịch sử giao dịch."""

    status: str
    transactions: list[TransactionRecord] = Field(default_factory=list)
    data_text: str | None = None


class KnowledgeChunk(BaseModel):
    """Mô hình chunk tài liệu tri thức trả về từ tìm kiếm kiến thức chung."""

    source: str
    score: float
    content: str


class SearchResultItem(BaseModel):
    """Mô hình kết quả Hybrid Search và Rerank từ Qdrant & Parent Document Store."""

    parent_id: str
    score: float
    source: str
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class ConversationTurn(BaseModel):
    """Mô hình một lượt hội thoại lưu trữ trong SessionManager."""

    id: int
    user_query: str
    agent_output: str


class HistoryEvalResult(BaseModel):
    """Mô hình kết quả đánh giá liên quan lịch sử hội thoại từ HistoryScorer."""

    scored_messages: list[dict[str, Any]] = Field(default_factory=list)
    valid_context: list[dict[str, Any]] = Field(default_factory=list)
    context_text: str = ""
    debug_text: str = ""
