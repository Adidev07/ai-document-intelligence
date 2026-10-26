# Architecture and implementation boundaries

DocPilot is one local FastAPI process plus a React/Vite client. The local operator owns all workspaces; there are no user identities. This diagram describes implemented components, not a proposed distributed system.

```mermaid
flowchart TB
  subgraph Browser[React and TypeScript browser client]
    UI[Library / workspace / conversation / sources]
    Viewer[PNG page viewer and original PDF link]
  end
  subgraph Process[FastAPI - one local process]
    Guard[Trusted Host / Origin / body limits / rate guard]
    Routes[Validated API and workspace-scoped SQL lookups]
    Ingest[In-process background ingestion]
    Extract[PyMuPDF: sorted page text and normalization]
    Chunk[Page-local sentence-aware chunks and offsets]
    Embed[Lazy MiniLM embedding service]
    Retrieve[Workspace and document filters / cosine top-k]
    Context[Threshold / deduplicate / serialized character budget]
    Generate[LLM HTTP adapter]
    Validate[Citation identifier validation]
    Delete[Committed tombstone / redact assistant evidence / retry cleanup]
  end
  subgraph Local[Local persistent storage]
    SQL[(SQLite: workspaces / documents / conversations / messages)]
    Files[(UUID-named PDF files)]
    Chroma[(Chroma: model-specific collection)]
  end
  Provider[Ollama or configured compatible API]
  UI --> Guard --> Routes
  Routes --> SQL
  Routes --> Files
  Files --> Viewer
  Routes --> Ingest --> Extract --> Chunk --> Embed --> Chroma
  Routes --> Retrieve
  Retrieve --> Embed
  Retrieve --> Chroma
  Retrieve --> Context --> Generate --> Validate --> UI
  Generate --> Provider
  Validate --> SQL
  Routes --> Delete
  Delete --> SQL
  Delete --> Files
  Delete --> Chroma
```

## Lifecycle and data contracts

1. Upload checks workspace existence, extension/MIME/signature, byte/page/text limits and PDF extraction. UUID storage names avoid using the supplied filename as a path. SHA-256 detects duplicate bytes within a workspace. SQL records progress and errors.
2. A FastAPI background task extracts again and indexes page-local chunks. Each has normalized-page character offsets, a page number and deterministic chunk ID. Exact duplicate chunk text within a document is suppressed. Offsets are not PDF coordinates; complex reading order remains imperfect.
3. MiniLM creates normalized embeddings for both chunks and queries. Chroma uses cosine distance and metadata filters. A hash of the configured model name selects the collection; this does **not** pin a model-weight revision. Changing the model requires explicit reindexing.
4. SQL resolves only indexed documents in the requested workspace. Retrieval uses those IDs and the workspace filter. Context assigns S1/S2 labels to selected evidence; generation cannot choose trusted filenames or page numbers. The backend returns excerpts and metadata alongside the generated answer.
5. Conversation messages store JSON answer/evidence snapshots. Retrieval history uses at most two previous user questions, never previous generated answers as evidence. Explicit questions embed the current question alone; a small referential-query rule can append bounded prior-question context. This is not general coreference resolution.
6. Deletion first commits a `deleting` state and redacts referencing assistant messages. Physical vector/file cleanup follows; failure is retryable and startup retries committed tombstones. User questions/titles and provider copies remain. This is not forensic erasure.

## Concurrency, failures and tradeoffs

The process-local reentrant lock protects vector access and mutations. Ingestion can block other operations while loading/encoding embeddings. LLM generation releases the lock; a final SQL check rejects an answer if its selected source set is no longer indexed. A concurrency regression verifies deletion during generation produces 409 without saving the answer. In-flight provider excerpts cannot be revoked.

SQLite migrations track revisions 1-2 and reject future schemas. Interrupted ingestion becomes failed on startup; it needs explicit reindexing. Background tasks are not durable jobs. Do not run multiple workers: process locks and rate counters do not coordinate across processes.

Origin/Host checks and workspace filters are tested safeguards for local use, not user authentication. Native PDF parsing is in-process and needs resource isolation before hostile-file deployment. SQLite, uploads and Chroma require a consistent backup. See [engineering review](engineering-review.md) for remaining risks and exact verification scope.

## Code map

| Concern | Implementation |
|---|---|
| HTTP orchestration and locking | `backend/app/api/routes/application.py` |
| Configuration / body and origin guard | `backend/app/core/config.py`, `http_security.py` |
| SQL tables / migrations | `backend/app/db/models.py`, `migrations.py` |
| Extract / chunk / embed / retrieve | `backend/app/services/pdf_service.py`, `chunking_service.py`, `embedding_service.py`, `vector_store.py` |
| Context / prompt / citation checks | `backend/app/services/context_service.py`, `llm_service.py`, `citation_service.py`, `rag_service.py` |
| Deletion recovery | `backend/app/services/deletion_service.py` |
| UI / rendering / HTTP helper | `frontend/src/main.tsx`, `components/AnswerMessage.tsx`, `services/api.ts` |

See [RAG mathematics and workflow](rag-workflow.md) and [interview guide](interview-guide.md).
