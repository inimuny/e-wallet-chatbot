from pydantic import BaseModel


class QueryRequest(BaseModel):
    query: str = ""
    image: str | None = None
    session_id: str = "default_session"


class HealthResponse(BaseModel):
    status: str
    is_ready: bool
    current_step: str
    loaded_components: list[str]
