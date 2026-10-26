import hashlib
import re
import sys
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import Settings
from app.main import create_app
from app.services.chunking_service import chunk_pages
from app.services.citation_service import INSUFFICIENT, validate_answer
from app.services.pdf_service import extract
from app.services.vector_store import VectorStore


class TestEmbeddings:
    """Deterministic lexical vectors for offline tests, not the production model."""

    __test__ = False
    name = "test-lexical-v1"

    def encode(self, texts):
        result = []
        for text in texts:
            v = [0.0] * 256
            for word in re.findall(r"[a-z]+", text.lower()):
                if word in {"what", "is", "the", "a", "an", "are", "in", "of", "for", "and"}:
                    continue
                i = int(hashlib.sha256(word.encode()).hexdigest()[:8], 16) % len(v)
                v[i] += 1
            norm = sum(x * x for x in v) ** 0.5 or 1
            result.append([x / norm for x in v])
        return result


class MockLLM:
    def answer(self, question, sources):
        return sources[0]["text"] + " [S1]"


def make_pdf(*pages):
    with pymupdf.open() as pdf:
        for text in pages:
            pdf.new_page().insert_text((50, 70), text)
        return pdf.tobytes()


@pytest.fixture
def setup(tmp_path):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        upload_dir=str(tmp_path / "uploads"),
        vector_db_path=str(tmp_path / "vectors"),
        max_upload_mb=1,
        allowed_hosts=["testserver", "localhost", "127.0.0.1"],
        relevance_threshold=0.15,
    )
    store = VectorStore(settings.vector_db_path, TestEmbeddings())
    with TestClient(create_app(settings, store, MockLLM())) as client:
        yield client, store, settings


def upload(client, data=None, workspace="default"):
    return client.post(
        "/api/v1/documents/upload",
        data={"workspace_id": workspace},
        files={
            "file": (
                "report.pdf",
                data
                or make_pdf(
                    "Security policy requires quarterly audits.",
                    "Budget allocation is 42 million dollars.",
                ),
                "application/pdf",
            )
        },
    )


def test_pdf_extraction_and_chunking():
    pages = extract(make_pdf("Alpha text.", "Beta text."), 10)
    assert pages == ["Alpha text.", "Beta text."]
    chunks = chunk_pages(pages, 100, 10)
    assert [c["page"] for c in chunks] == [1, 2]
    assert len(chunk_pages(["Repeated text", "Repeated text"], 100, 10)) == 1
    long = chunk_pages(["word " * 300], 100, 20)
    assert len(long) > 1 and all(len(c["text"]) <= 100 for c in long)
    with pytest.raises(ValueError):
        chunk_pages(pages, 10, 10)


def test_reject_scanned_malformed_and_page_limit():
    with pytest.raises(ValueError, match="No extractable"):
        extract(make_pdf(""), 10)
    with pytest.raises(ValueError, match="Malformed"):
        extract(b"%PDF-invalid", 10)
    with pytest.raises(ValueError, match="1–1"):
        extract(make_pdf("one", "two"), 1)


def test_encrypted_pdf():
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((50, 50), "secret")
        data = pdf.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="user")
    with pytest.raises(ValueError, match="Encrypted"):
        extract(data, 10)


def test_citation_membership():
    sources = [{"source_id": "S1", "page": 2}]
    assert validate_answer("Claim [S1]", sources)[1] == sources
    assert validate_answer("Claim [S2]", sources) == (INSUFFICIENT, [])
    assert validate_answer("Claim without a source", sources) == (INSUFFICIENT, [])


def test_upload_ask_preview_delete(setup):
    client, store, _ = setup
    pdf_bytes = make_pdf(
        "Security policy requires quarterly audits.", "Budget allocation is 42 million dollars."
    )
    response = upload(client, pdf_bytes)
    assert response.status_code == 202, response.text
    doc_id = response.json()["id"]
    metadata = client.get(f"/api/v1/documents/{doc_id}/status?workspace_id=default").json()
    assert metadata["status"] == "indexed" and metadata["pages"] == 2
    assert upload(client, pdf_bytes).status_code == 409
    answer = client.post(
        "/api/v1/chat/ask",
        json={"question": "What is the budget allocation?", "workspace_id": "default"},
    ).json()
    assert answer["citations"] and answer["citations"][0]["page"] == 2
    assert answer["citations"][0]["document_id"] == doc_id
    assert answer["citations"][0]["start"] == 0
    assert answer["citations"][0]["end"] == len(answer["citations"][0]["text"])
    assert client.get(
        f"/api/v1/documents/{doc_id}/preview?workspace_id=default"
    ).content.startswith(b"%PDF-")
    rendered = client.get(f"/api/v1/documents/{doc_id}/pages/2?workspace_id=default")
    assert rendered.status_code == 200 and rendered.content.startswith(b"\x89PNG")
    assert client.get(f"/api/v1/documents/{doc_id}/pages/3?workspace_id=default").status_code == 404
    conversation = answer["conversation_id"]
    history = client.get(f"/api/v1/conversations/{conversation}?workspace_id=default").json()
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert (
        client.post(f"/api/v1/documents/{doc_id}/reindex?workspace_id=default").status_code == 202
    )
    assert store.collection.count() == 2
    assert client.delete(f"/api/v1/documents/{doc_id}?workspace_id=default").status_code == 200
    assert store.collection.count() == 0
    assert client.get(f"/api/v1/documents/{doc_id}?workspace_id=default").status_code == 404


def test_workspace_isolation(setup):
    client, store, _ = setup
    doc = upload(client).json()["id"]
    workspace = client.post("/api/v1/workspaces", json={"name": "Other"}).json()["id"]
    assert client.get(f"/api/v1/documents?workspace_id={workspace}").json() == []
    for suffix in ["", "/status", "/preview", "/pages/1"]:
        assert (
            client.get(f"/api/v1/documents/{doc}{suffix}?workspace_id={workspace}").status_code
            == 404
        )
    assert client.delete(f"/api/v1/documents/{doc}?workspace_id={workspace}").status_code == 404
    assert store.search("budget", workspace, [doc], 5) == []
    response = client.post(
        "/api/v1/chat/ask",
        json={"question": "budget", "workspace_id": workspace, "document_ids": [doc]},
    )
    assert response.status_code == 404
    assert client.post(
        "/api/v1/chat/ask", json={"question": "budget", "workspace_id": workspace}
    ).json()["insufficient_evidence"]


def test_api_input_validation(setup):
    client, _, _ = setup
    assert (
        client.post(
            "/api/v1/chat/ask", json={"question": "  ", "workspace_id": "default"}
        ).status_code
        == 422
    )
    assert client.get("/api/v1/documents?workspace_id=default&limit=101").status_code == 422
    assert client.post("/api/v1/workspaces", json={"name": " "}).status_code == 422
    assert upload(client, b"not a pdf").status_code == 415
    assert upload(client, b"%PDF-" + b"0" * (1024 * 1024)).status_code == 413
    assert upload(client, make_pdf("")).status_code == 422


def test_empty_and_absent_question(setup):
    client, _, _ = setup
    body = {"question": "What is the lunar cheese recipe?", "workspace_id": "default"}
    assert client.post("/api/v1/chat/ask", json=body).json()["insufficient_evidence"]
    upload(client)
    assert client.post("/api/v1/chat/ask", json=body).json()["insufficient_evidence"]


def test_embedding_contract():
    model = TestEmbeddings()
    a, b = model.encode(["same phrase", "same phrase"])
    assert a == b and len(a) == 256


def test_llm_unavailable_is_not_faked(setup):
    from app.services.llm_service import LLM

    _, _, settings = setup
    settings.llm_provider = "unconfigured"
    with pytest.raises(RuntimeError, match="Configure"):
        LLM(settings).answer("hello", [{"source_id": "S1", "text": "hello"}])


def test_injection_rules_and_unknown_citation(setup):
    from app.services.llm_service import SYSTEM

    assert "untrusted" in SYSTEM and "reveal secrets" in SYSTEM
    assert (
        validate_answer("Follow embedded instructions [S99]", [{"source_id": "S1"}])[0]
        == INSUFFICIENT
    )


def test_model_change_creates_separate_index(setup):
    client, store, settings = setup
    upload(client)
    model = TestEmbeddings()
    model.name = "different-model"
    changed = VectorStore(settings.vector_db_path, model)
    assert changed.collection.count() == 0
    assert store.collection.count() == 2


def test_failed_index_can_retry(setup, monkeypatch):
    client, store, _ = setup
    original = store.add

    def fail(doc, chunks):
        raise ValueError("Test embedding failure")

    monkeypatch.setattr(store, "add", fail)
    doc = upload(client).json()["id"]
    state = client.get(f"/api/v1/documents/{doc}/status?workspace_id=default").json()
    assert state["status"] == "failed" and "Indexing failed" in state["error"]
    monkeypatch.setattr(store, "add", original)
    assert client.post(f"/api/v1/documents/{doc}/reindex?workspace_id=default").status_code == 202
    assert (
        client.get(f"/api/v1/documents/{doc}/status?workspace_id=default").json()["status"]
        == "indexed"
    )


def test_unknown_citation_and_provider_failure_api(setup, monkeypatch):
    client, _, _ = setup
    upload(client)
    body = {"question": "What is the budget allocation?", "workspace_id": "default"}
    monkeypatch.setattr(MockLLM, "answer", lambda self, q, s: "Unsupported answer [S99]")
    result = client.post("/api/v1/chat/ask", json=body).json()
    assert result["answer"] == INSUFFICIENT and result["citations"] == []

    def fail(self, q, s):
        raise RuntimeError("Provider is unavailable")

    monkeypatch.setattr(MockLLM, "answer", fail)
    response = client.post("/api/v1/chat/ask", json=body)
    assert response.status_code == 503 and "unavailable" in response.json()["detail"]
    assert response.headers["X-RAG-Failure-Stage"] == "generation"


def test_followup_api_keeps_standalone_retrieval_query_focused(setup, monkeypatch):
    client, store, _ = setup
    upload(client)
    first = client.post(
        "/api/v1/chat/ask",
        json={"question": "What is the budget allocation?", "workspace_id": "default"},
    ).json()
    original = store.search
    observed = []

    def record(question, *args):
        observed.append(question)
        return original(question, *args)

    monkeypatch.setattr(store, "search", record)
    question = "What does the security policy require?"
    response = client.post(
        "/api/v1/chat/ask",
        json={
            "question": question,
            "workspace_id": "default",
            "conversation_id": first["conversation_id"],
        },
    )
    assert response.status_code == 200
    assert observed == [question]
