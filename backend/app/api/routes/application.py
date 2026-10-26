import hashlib
import json
import logging
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import (
    BackgroundTasks,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ...core.config import Settings
from ...core.http_security import LocalRequestGuard
from ...db.migrations import migrate
from ...db.models import Conversation, Document, Message, Workspace
from ...schemas.api import AnswerOut, AskInput, DocumentOut, WorkspaceInput, WorkspaceOut
from ...services.chunking_service import chunk_pages
from ...services.deletion_service import finish_delete, redact_evidence
from ...services.embedding_service import Embeddings
from ...services.llm_service import LLM
from ...services.pdf_service import PDFValidationError, extract, render_page
from ...services.rag_service import PipelineStageError, ask
from ...services.retrieval_service import retrieval_query
from ...services.vector_store import VectorStore

logger = logging.getLogger(__name__)


def document_json(d):
    return {
        key: getattr(d, key)
        for key in (
            "id",
            "workspace_id",
            "filename",
            "status",
            "error",
            "warning",
            "pages",
            "chunks",
            "size",
            "progress",
            "created_at",
            "cleanup_attempts",
            "deleted_at",
        )
    }


def create_app(settings=None, store=None, llm=None):
    settings = settings or Settings()
    engine = create_engine(
        settings.database_url,
        connect_args={"check_same_thread": False}
        if settings.database_url.startswith("sqlite")
        else {},
        **({"poolclass": StaticPool} if ":memory:" in settings.database_url else {}),
    )

    @event.listens_for(engine, "connect")
    def sqlite_pragmas(connection, record):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=5000")

    migrate(engine)
    session = sessionmaker(engine, expire_on_commit=False)
    lock = threading.RLock()
    vector = store or VectorStore(settings.vector_db_path, Embeddings(settings.embedding_model))
    provider = llm or LLM(settings)
    with session.begin() as db:
        if not db.scalar(select(Workspace)):
            db.add(Workspace(id="default", name="Personal workspace"))
        for d in db.scalars(
            select(Document).where(Document.status.in_(["uploaded", "processing"]))
        ):
            d.status, d.error = "failed", "Processing interrupted. Reindex to retry."

    @asynccontextmanager
    async def lifespan(app):
        with lock, session() as db:
            for d in db.scalars(select(Document).where(Document.status == "deleting")):
                finish_delete(db, d, vector, path_for(d.id))
        yield
        engine.dispose()

    app = FastAPI(title="DocPilot · Document Intelligence", version="1.0.0", lifespan=lifespan)
    app.add_middleware(
        LocalRequestGuard,
        frontend_origin=settings.frontend_origin,
        max_upload_mb=settings.max_upload_mb,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    @app.exception_handler(Exception)
    async def unexpected(request, exc):
        logger.error("request_failed error_type=%s", type(exc).__name__)
        return JSONResponse(
            status_code=500, content={"detail": "Unexpected server error. Check backend logs."}
        )

    def workspace(db, workspace_id):
        w = db.get(Workspace, workspace_id)
        if not w:
            raise HTTPException(404, "Workspace not found")
        return w

    def document(db, document_id, workspace_id, allow_deleting=False):
        workspace(db, workspace_id)
        d = db.get(Document, document_id)
        if (
            not d
            or d.workspace_id != workspace_id
            or d.status == "deleted"
            or (d.status == "deleting" and not allow_deleting)
        ):
            raise HTTPException(404, "Document not found in workspace")
        return d

    def path_for(document_id):
        return Path(settings.upload_dir) / f"{document_id}.pdf"

    def existing_path(document_id):
        path = path_for(document_id)
        if not path.is_file():
            raise HTTPException(
                410, "Stored PDF is missing. Delete the record and upload the original PDF again."
            )
        return path

    def ingest(document_id):
        with lock, session() as db:
            d = db.get(Document, document_id)
            if not d or d.status in {"deleted", "deleting"}:
                return
            try:
                d.status, d.progress, d.error = "processing", 10, None
                db.commit()
                vector.delete(d.id)
                pages = extract(
                    path_for(d.id).read_bytes(),
                    settings.max_pages,
                    settings.max_text_chars,
                    settings.max_page_chars,
                )
                chunks = chunk_pages(pages, settings.chunk_size, settings.chunk_overlap)
                d.pages, d.progress = len(pages), 45
                empty = sum(not p for p in pages)
                d.warning = (
                    f"{empty} pages contain no text; OCR may be required." if empty else None
                )
                db.commit()
                vector.add(d, chunks)
                d.status, d.progress, d.chunks = "indexed", 100, len(chunks)
                db.commit()
            except Exception as exc:
                db.rollback()
                logger.error(
                    "ingestion_failed document_id=%s error_type=%s", document_id, type(exc).__name__
                )
                d = db.get(Document, document_id)
                d.status, d.error = (
                    "failed",
                    str(exc)
                    if isinstance(exc, PDFValidationError)
                    else "Indexing failed. Check model installation and backend logs, then retry.",
                )
                db.commit()

    @app.get("/api/v1/health")
    def health():
        return {
            "status": "ok",
            "mode": "single-user-local",
            "embedding_model": settings.embedding_model,
            "llm_provider": settings.llm_provider,
            "llm_model": settings.llm_model,
        }

    @app.get("/api/v1/workspaces", response_model=list[WorkspaceOut])
    def workspaces():
        with session() as db:
            return [{"id": w.id, "name": w.name} for w in db.scalars(select(Workspace))]

    @app.post("/api/v1/workspaces", status_code=201, response_model=WorkspaceOut)
    def create_workspace(body: WorkspaceInput):
        if not body.name.strip():
            raise HTTPException(422, "Workspace name cannot be blank")
        with session.begin() as db:
            w = Workspace(name=body.name.strip())
            db.add(w)
            db.flush()
            return {"id": w.id, "name": w.name}

    @app.post("/api/v1/documents/upload", status_code=202, response_model=DocumentOut)
    def upload(
        background: BackgroundTasks, workspace_id: str = Form(...), file: UploadFile = File(...)
    ):
        with lock, session() as db:
            workspace(db, workspace_id)
            if not (file.filename or "").lower().endswith(".pdf") or file.content_type not in (
                "application/pdf",
                "application/octet-stream",
            ):
                raise HTTPException(415, "Upload a PDF file with a PDF MIME type")
            data = file.file.read(settings.max_upload_mb * 1024 * 1024 + 1)
            if len(data) > settings.max_upload_mb * 1024 * 1024:
                raise HTTPException(413, "PDF exceeds configured upload limit")
            if not data.startswith(b"%PDF-"):
                raise HTTPException(415, "Invalid PDF signature")
            try:
                extract(data, settings.max_pages, settings.max_text_chars, settings.max_page_chars)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            digest = hashlib.sha256(data).hexdigest()
            existing = db.scalar(
                select(Document).where(
                    Document.workspace_id == workspace_id,
                    Document.sha256 == digest,
                    Document.status != "deleted",
                )
            )
            if existing:
                raise HTTPException(409, "This PDF already exists. Use reindex to retry.")
            d = Document(
                id=str(uuid4()),
                workspace_id=workspace_id,
                filename=(file.filename or "document.pdf").replace("\\", "/").split("/")[-1][:180],
                sha256=digest,
                size=len(data),
            )
            db.add(d)
            try:
                path_for(d.id).write_bytes(data)
                db.commit()
            except Exception:
                db.rollback()
                path_for(d.id).unlink(missing_ok=True)
                raise
            background.add_task(ingest, d.id)
            return document_json(d)

    @app.get("/api/v1/documents", response_model=list[DocumentOut])
    def documents(
        workspace_id: str, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)
    ):
        with session() as db:
            workspace(db, workspace_id)
            return [
                document_json(d)
                for d in db.scalars(
                    select(Document)
                    .where(Document.workspace_id == workspace_id, Document.status != "deleted")
                    .order_by(Document.created_at.desc())
                    .offset(offset)
                    .limit(limit)
                )
            ]

    @app.get("/api/v1/documents/{document_id}", response_model=DocumentOut)
    @app.get("/api/v1/documents/{document_id}/status", response_model=DocumentOut)
    def metadata(document_id: str, workspace_id: str):
        with session() as db:
            return document_json(document(db, document_id, workspace_id, allow_deleting=True))

    @app.get("/api/v1/documents/{document_id}/preview")
    def preview(document_id: str, workspace_id: str):
        with lock, session() as db:
            document(db, document_id, workspace_id)
            try:
                data = existing_path(document_id).read_bytes()
            except FileNotFoundError as exc:
                raise HTTPException(410, "Stored PDF is missing.") from exc
            except OSError as exc:
                raise HTTPException(
                    503, "Stored PDF is unavailable. Check storage and retry."
                ) from exc
            return Response(
                data,
                media_type="application/pdf",
                headers={
                    "Content-Disposition": "inline",
                    "X-Content-Type-Options": "nosniff",
                    "Content-Security-Policy": "sandbox",
                    "Cache-Control": "no-store",
                },
            )

    @app.get("/api/v1/documents/{document_id}/pages/{page_number}")
    def page_image(document_id: str, page_number: int, workspace_id: str):
        with lock, session() as db:
            document(db, document_id, workspace_id)
            try:
                png = render_page(existing_path(document_id), page_number)
            except ValueError as exc:
                raise HTTPException(404, "Page not found") from exc
            return Response(
                png,
                media_type="image/png",
                headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
            )

    @app.delete("/api/v1/documents/{document_id}")
    def delete(document_id: str, workspace_id: str):
        with lock, session() as db:
            workspace(db, workspace_id)
            d = db.get(Document, document_id)
            if not d or d.workspace_id != workspace_id:
                raise HTTPException(404, "Document not found in workspace")
            if d.status == "deleted":
                return {"status": "deleted"}
            d.status, d.progress, d.error = "deleting", 0, None
            redact_evidence(db, d)
            db.commit()
            if not finish_delete(db, d, vector, path_for(d.id)):
                raise HTTPException(503, "Deletion incomplete. Retry deletion to finish cleanup.")
            return {"status": "deleted"}

    @app.post(
        "/api/v1/documents/{document_id}/reindex", status_code=202, response_model=DocumentOut
    )
    def reindex(document_id: str, workspace_id: str, background: BackgroundTasks):
        with lock, session() as db:
            d = document(db, document_id, workspace_id)
            existing_path(d.id)
            if d.status in ("uploaded", "processing"):
                raise HTTPException(409, "Document is already processing")
            d.status, d.progress, d.error = "uploaded", 0, None
            db.commit()
            background.add_task(ingest, d.id)
            return document_json(d)

    @app.get("/api/v1/conversations")
    def conversations(workspace_id: str):
        with session() as db:
            workspace(db, workspace_id)
            return [
                {"id": c.id, "title": c.title}
                for c in db.scalars(
                    select(Conversation).where(Conversation.workspace_id == workspace_id).limit(50)
                )
            ]

    @app.get("/api/v1/conversations/{conversation_id}")
    def history(conversation_id: str, workspace_id: str):
        with session() as db:
            c = db.get(Conversation, conversation_id)
            if not c or c.workspace_id != workspace_id:
                raise HTTPException(404, "Conversation not found")
            return [
                {"role": m.role, **json.loads(m.content)}
                for m in db.scalars(
                    select(Message).where(Message.conversation_id == c.id).order_by(Message.id)
                )
            ]

    @app.post("/api/v1/chat/ask", response_model=AnswerOut)
    def question(body: AskInput):
        if not body.question.strip():
            raise HTTPException(422, "Question cannot be blank")
        started = time.monotonic()
        with session() as db:
            workspace(db, body.workspace_id)
            query = select(Document.id).where(
                Document.workspace_id == body.workspace_id, Document.status == "indexed"
            )
            if body.document_ids is not None:
                query = query.where(Document.id.in_(body.document_ids))
            allowed = set(db.scalars(query.limit(settings.max_question_documents + 1)))
            if len(allowed) > settings.max_question_documents:
                raise HTTPException(
                    422, f"Select at most {settings.max_question_documents} documents per question."
                )
            if body.document_ids is not None and not set(body.document_ids) <= allowed:
                raise HTTPException(404, "Selected document is unavailable in this workspace")
            ids = body.document_ids if body.document_ids is not None else list(allowed)
            c = db.get(Conversation, body.conversation_id) if body.conversation_id else None
            if body.conversation_id and (not c or c.workspace_id != body.workspace_id):
                raise HTTPException(404, "Conversation not found in workspace")
            previous = (
                list(
                    db.scalars(
                        select(Message)
                        .where(Message.conversation_id == c.id, Message.role == "user")
                        .order_by(Message.id.desc())
                        .limit(2)
                    )
                )
                if c
                else []
            )
            previous.reverse()
            # Only previous user questions inform retrieval. Previous generated answers are never evidence.
            contextual_question = body.question
            if previous:
                contextual_question = (
                    "Previous questions: "
                    + " | ".join(json.loads(m.content)["answer"] for m in previous[-2:])
                    + "\nCurrent question: "
                    + body.question
                )
            try:
                result = ask(
                    contextual_question,
                    body.workspace_id,
                    ids,
                    LockedRetrieval(),
                    provider,
                    settings,
                    retrieval_question=retrieval_query(
                        body.question, [json.loads(m.content)["answer"] for m in previous[-2:]]
                    ),
                )
            except PipelineStageError as exc:
                logger.error(
                    "rag_failed stage=%s error_type=%s diagnostics=%s",
                    exc.stage,
                    type(exc.__cause__).__name__,
                    exc.diagnostics,
                )
                raise HTTPException(
                    503, str(exc), headers={"X-RAG-Failure-Stage": exc.stage}
                ) from exc
            except RuntimeError as exc:
                raise HTTPException(
                    503, "Question processing unavailable. Check backend logs."
                ) from exc
            with lock:
                current = set(
                    db.scalars(
                        select(Document.id).where(
                            Document.id.in_(ids),
                            Document.workspace_id == body.workspace_id,
                            Document.status == "indexed",
                        )
                    )
                )
                if current != set(ids):
                    raise HTTPException(
                        409, "Document collection changed while generating. Retry the question."
                    )
                if c is None:
                    c = Conversation(workspace_id=body.workspace_id, title=body.question[:80])
                    db.add(c)
                    db.flush()
                turn_id = f"{time.time_ns()}-{uuid4()}"
                db.add(
                    Message(
                        id=f"{turn_id}-0",
                        conversation_id=c.id,
                        role="user",
                        content=json.dumps({"answer": body.question}),
                    )
                )
                db.add(
                    Message(
                        id=f"{turn_id}-1",
                        conversation_id=c.id,
                        role="assistant",
                        content=json.dumps(result),
                    )
                )
                db.commit()
                return dict(
                    result,
                    conversation_id=c.id,
                    retrieval={
                        "top_k": settings.retrieval_top_k,
                        "threshold": settings.relevance_threshold,
                        "latency_ms": round((time.monotonic() - started) * 1000),
                    },
                )

    class LockedRetrieval:
        def search(self, *args):
            with lock:
                return vector.search(*args)

    return app
