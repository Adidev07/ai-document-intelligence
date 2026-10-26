from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Identifier = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")]


class WorkspaceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)


class WorkspaceOut(BaseModel):
    id: str
    name: str


class AskInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=4000)
    workspace_id: Identifier
    document_ids: list[Identifier] | None = Field(default=None, max_length=50)
    conversation_id: Identifier | None = None


class DocumentOut(BaseModel):
    id: str
    workspace_id: str
    filename: str
    status: Literal["uploaded", "processing", "indexed", "failed", "deleting", "deleted"]
    cleanup_attempts: int = 0
    deleted_at: str | None = None
    error: str | None
    warning: str | None
    pages: int
    chunks: int
    size: int
    progress: int
    created_at: str


class SourceOut(BaseModel):
    start: int | None = None
    end: int | None = None
    source_id: str = Field(pattern=r"^S\d+$")
    document_id: str
    workspace_id: str
    filename: str
    page: int = Field(ge=1)
    chunk_id: str
    text: str
    similarity: float


class RetrievalOut(BaseModel):
    top_k: int
    threshold: float
    latency_ms: int


class AnswerOut(BaseModel):
    diagnostics: dict = Field(default_factory=dict)
    answer: str
    citations: list[SourceOut]
    sources: list[SourceOut]
    insufficient_evidence: bool
    conversation_id: str
    retrieval: RetrievalOut
