import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from app.core.config import Settings
from app.db.migrations import migrate
from app.db.models import Base
from app.main import create_app
from app.services.pdf_service import PDFValidationError, extract
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from test_workflows import MockLLM, make_pdf, upload
from test_workflows import setup as setup


def test_cross_origin_mutation_is_rejected(setup):
    client, _, _ = setup
    response = client.post(
        "/api/v1/workspaces",
        json={"name": "Injected"},
        headers={"Origin": "https://attacker.example"},
    )
    assert response.status_code == 403
    assert all(w["name"] != "Injected" for w in client.get("/api/v1/workspaces").json())


def test_upload_body_limit_precedes_multipart_parsing(setup):
    client, _, settings = setup
    response = client.post(
        "/api/v1/documents/upload",
        content=b"x",
        headers={
            "Content-Type": "multipart/form-data; boundary=missing",
            "Content-Length": str(settings.max_upload_mb * 1024 * 1024 + 65537),
        },
    )
    assert response.status_code == 413


def test_failed_delete_is_hidden_and_retryable(setup, monkeypatch):
    client, store, _ = setup
    doc = upload(client).json()["id"]
    original = Path.unlink

    def fail(path, *args, **kwargs):
        if path.name == doc + ".pdf":
            raise OSError("simulated disk failure")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail)
    response = client.delete(f"/api/v1/documents/{doc}?workspace_id=default")
    assert response.status_code == 503
    state = client.get(f"/api/v1/documents/{doc}/status?workspace_id=default").json()
    assert state["status"] == "deleting"
    assert store.collection.count() == 0
    assert client.get(f"/api/v1/documents/{doc}/preview?workspace_id=default").status_code == 404
    monkeypatch.setattr(Path, "unlink", original)
    assert client.delete(f"/api/v1/documents/{doc}?workspace_id=default").status_code == 200
    assert client.delete(f"/api/v1/documents/{doc}?workspace_id=default").status_code == 200


def test_missing_pdf_returns_useful_error_not_server_exception(setup):
    client, _, settings = setup
    doc = upload(client).json()["id"]
    (Path(settings.upload_dir) / (doc + ".pdf")).unlink()
    assert client.get(f"/api/v1/documents/{doc}/preview?workspace_id=default").status_code == 410
    assert client.get(f"/api/v1/documents/{doc}/pages/1?workspace_id=default").status_code == 410


def test_deleted_evidence_is_removed_from_saved_assistant_messages(setup):
    client, _, _ = setup
    doc = upload(client).json()["id"]
    answer = client.post(
        "/api/v1/chat/ask",
        json={"workspace_id": "default", "question": "What is the budget allocation?"},
    ).json()
    assert answer["citations"]
    client.delete(f"/api/v1/documents/{doc}?workspace_id=default")
    history = client.get(
        f"/api/v1/conversations/{answer['conversation_id']}?workspace_id=default"
    ).json()
    assistant = next(m for m in history if m["role"] == "assistant")
    assert assistant.get("redacted") is True
    assert "42 million" not in json.dumps(assistant)


def test_host_origin_and_chunked_guards(setup):
    client, _, _ = setup
    assert client.get("/api/v1/workspaces", headers={"Host": "evil.example"}).status_code == 400
    assert (
        client.post(
            "/api/v1/workspaces",
            json={"name": "Allowed"},
            headers={"Origin": "http://localhost:5173"},
        ).status_code
        == 201
    )
    assert (
        client.post("/api/v1/workspaces", content=iter([b"x" * 40000, b"x" * 40000])).status_code
        == 413
    )
    assert (
        client.post(
            "/api/v1/workspaces", json={"name": "Cross"}, headers={"Sec-Fetch-Site": "cross-site"}
        ).status_code
        == 403
    )


def test_text_resource_limits():
    with pytest.raises(PDFValidationError, match="text"):
        extract(make_pdf("Long text on page"), 10, max_page_chars=5)


def test_migration_preserves_legacy_rows_and_is_repeatable(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE documents DROP COLUMN cleanup_attempts"))
        conn.execute(text("ALTER TABLE documents DROP COLUMN deleted_at"))
        conn.execute(text("INSERT INTO workspaces VALUES ('legacy','Saved workspace')"))
    migrate(engine)
    migrate(engine)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT name FROM workspaces")).scalar() == "Saved workspace"
        assert conn.execute(text("SELECT MAX(version) FROM schema_migrations")).scalar() == 2
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO schema_migrations VALUES (999,'future')"))
    with pytest.raises(RuntimeError, match="newer"):
        migrate(engine)
    engine.dispose()


@pytest.mark.parametrize(
    "options",
    [
        {"app_env": "production"},
        {"allowed_hosts": ["*"]},
        {"llm_provider": "unknown"},
        {"frontend_origin": "https://example.com/path"},
    ],
)
def test_invalid_configuration_rejected(options, tmp_path):
    with pytest.raises(ValueError):
        Settings(
            _env_file=None,
            upload_dir=str(tmp_path / "u"),
            vector_db_path=str(tmp_path / "v"),
            **options,
        )


def test_generation_does_not_block_mutations_and_rejects_deleted_evidence(setup):
    client, store, settings = setup
    doc = upload(client).json()["id"]
    entered, release = threading.Event(), threading.Event()

    class BlockingLLM(MockLLM):
        def answer(self, question, sources):
            entered.set()
            assert release.wait(10)
            return super().answer(question, sources)

    with TestClient(create_app(settings, store, BlockingLLM())) as other:
        with ThreadPoolExecutor(max_workers=2) as pool:
            answer = pool.submit(
                other.post,
                "/api/v1/chat/ask",
                json={"workspace_id": "default", "question": "What is the budget allocation?"},
            )
            try:
                assert entered.wait(5)
                deletion = pool.submit(
                    other.delete, f"/api/v1/documents/{doc}?workspace_id=default"
                )
                assert deletion.result(timeout=3).status_code == 200
            finally:
                release.set()
            assert answer.result(timeout=5).status_code == 409
        assert other.get("/api/v1/conversations?workspace_id=default").json() == []


def test_provider_errors_do_not_expose_exception_text(setup, caplog):
    client, store, settings = setup
    upload(client)

    class BrokenLLM:
        def answer(self, *args):
            raise RuntimeError("SECRET-provider-token-and-document-text")

    with TestClient(create_app(settings, store, BrokenLLM())) as other:
        response = other.post(
            "/api/v1/chat/ask",
            json={"workspace_id": "default", "question": "What is the budget allocation?"},
        )
        assert response.status_code == 503
        assert response.headers["X-RAG-Failure-Stage"] == "generation"
        assert "SECRET" not in response.text
        assert "SECRET" not in caplog.text


def test_failed_vector_cleanup_recovers_on_restart(setup, monkeypatch):
    client, store, settings = setup
    doc = upload(client).json()["id"]
    original = store.delete

    def fail(*args):
        raise OSError("simulated vector failure")

    monkeypatch.setattr(store, "delete", fail)
    assert client.delete(f"/api/v1/documents/{doc}?workspace_id=default").status_code == 503
    assert (
        client.get(f"/api/v1/documents/{doc}/status?workspace_id=default").json()["status"]
        == "deleting"
    )
    assert (Path(settings.upload_dir) / (doc + ".pdf")).exists()
    monkeypatch.setattr(store, "delete", original)
    with TestClient(create_app(settings, store, MockLLM())) as restarted:
        assert restarted.get("/api/v1/documents?workspace_id=default").json() == []
    assert not (Path(settings.upload_dir) / (doc + ".pdf")).exists()
    assert store.collection.count() == 0


def test_other_workspace_cannot_mutate_or_open_document(setup):
    client, _, settings = setup
    doc = upload(client).json()["id"]
    other = client.post("/api/v1/workspaces", json={"name": "Other"}).json()["id"]
    for suffix in ["", "/status", "/preview", "/pages/1"]:
        assert (
            client.get(f"/api/v1/documents/{doc}{suffix}?workspace_id={other}").status_code == 404
        )
    assert client.delete(f"/api/v1/documents/{doc}?workspace_id={other}").status_code == 404
    assert client.post(f"/api/v1/documents/{doc}/reindex?workspace_id={other}").status_code == 404
    assert (Path(settings.upload_dir) / (doc + ".pdf")).exists()


def test_rate_limit_has_retry_guidance(setup):
    client, _, _ = setup
    responses = [client.post("/api/v1/workspaces", json={"name": "Bounded"}) for _ in range(31)]
    assert responses[-1].status_code == 429
    assert responses[-1].headers["Retry-After"] == "60"


def test_question_identifiers_and_unknown_options_are_validated(setup):
    client, _, _ = setup
    base = {"workspace_id": "default", "question": "Which recommendations?"}
    for extra in [
        {"workspace_id": "../default"},
        {"document_ids": ["x" * 129]},
        {"retrieval_threshold": 0},
    ]:
        assert client.post("/api/v1/chat/ask", json={**base, **extra}).status_code == 422
