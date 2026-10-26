from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_ROOT / ".env", extra="ignore")
    app_env: str = "development"
    frontend_origin: str = "http://localhost:5173"
    allowed_hosts: list[str] = ["localhost", "127.0.0.1"]
    database_url: str = "sqlite:///./data/document_assistant.db"
    vector_db_path: str = "./data/chroma"
    upload_dir: str = "./data/uploads"
    max_upload_mb: int = 20
    max_pages: int = 300
    max_text_chars: int = 2_000_000
    max_page_chars: int = 100_000
    chunk_size: int = 1000
    chunk_overlap: int = 150
    retrieval_top_k: int = 5
    relevance_threshold: float = 0.30
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    llm_provider: Literal["ollama", "openai-compatible"] = "ollama"
    llm_model: str = "llama3.2"
    llm_base_url: str = "http://localhost:11434"
    llm_api_key: SecretStr = SecretStr("")
    context_chars: int = 12000
    max_response_tokens: int = 800
    max_question_documents: int = 50

    @model_validator(mode="after")
    def validate_limits(self):
        if self.app_env not in {"development", "test"}:
            raise ValueError(
                "Only single-user local development/test operation is supported. Production requires authentication and a deployment security review."
            )
        if not self.allowed_hosts or any("*" in host or "/" in host for host in self.allowed_hosts):
            raise ValueError("Specify explicit allowed hosts; wildcard host access is unsupported")
        for label, value in [
            ("FRONTEND_ORIGIN", self.frontend_origin),
            ("LLM_BASE_URL", self.llm_base_url),
        ]:
            parsed = urlsplit(value)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError(
                    f"{label} must be an HTTP(S) URL without credentials, query or fragment"
                )
            if label == "FRONTEND_ORIGIN" and parsed.path not in {"", "/"}:
                raise ValueError("FRONTEND_ORIGIN must not include a path")
        self.frontend_origin = self.frontend_origin.rstrip("/")
        if not self.embedding_model.strip() or not self.llm_model.strip():
            raise ValueError("Model names cannot be blank")
        if self.llm_provider == "openai-compatible" and not self.llm_api_key.get_secret_value():
            raise ValueError("LLM_API_KEY is required for the configured compatible provider")
        if not 1 <= self.max_question_documents <= 50 or not 1 <= self.retrieval_top_k <= 50:
            raise ValueError("Document and retrieval limits must be between 1 and 50")
        for field in ["upload_dir", "vector_db_path"]:
            value = Path(getattr(self, field)).expanduser()
            setattr(
                self, field, str((value if value.is_absolute() else BACKEND_ROOT / value).resolve())
            )
        url = make_url(self.database_url)
        if url.get_backend_name() != "sqlite":
            raise ValueError(
                "The built-in migrations support SQLite only. PostgreSQL requires a separately tested migration/deployment path."
            )
        if url.database and url.database != ":memory:":
            database = Path(url.database).expanduser()
            database = (database if database.is_absolute() else BACKEND_ROOT / database).resolve()
            database.parent.mkdir(parents=True, exist_ok=True)
            self.database_url = url.set(database=str(database)).render_as_string(
                hide_password=False
            )
        if not -1 <= self.relevance_threshold <= 1:
            raise ValueError("Cosine similarity threshold must be between -1 and 1")
        if not 0 <= self.chunk_overlap < self.chunk_size or self.chunk_size < 100:
            raise ValueError("Require 0 <= overlap < chunk size and chunk size >= 100")
        if (
            min(
                self.max_upload_mb,
                self.max_pages,
                self.retrieval_top_k,
                self.context_chars,
                self.max_response_tokens,
                self.max_text_chars,
                self.max_page_chars,
            )
            < 1
        ):
            raise ValueError("Limits must be positive")
        Path(self.upload_dir).mkdir(parents=True, exist_ok=True)
        Path(self.vector_db_path).mkdir(parents=True, exist_ok=True)
        return self
