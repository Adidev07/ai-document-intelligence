# DocPilot · AI Document Intelligence Assistant

A local PDF question-answering application built with **React, TypeScript, FastAPI, SQLite, Chroma and Sentence Transformers**. Upload text-based documents, inspect retrieved evidence, ask a configured LLM for source-linked answers, and open the cited PDF page.

The engineering focus is making RAG failures inspectable: extraction, chunking, retrieval, context selection, provider errors and citation checks are evaluated separately. This is a **single-user local portfolio project**, not a production multi-user service.

[Demo walkthrough](docs/demo.md) · [Architecture](docs/architecture.md) · [RAG mathematics](docs/rag-workflow.md) · [Evaluation](docs/evaluation-results.md) · [Interview guide](docs/interview-guide.md) · [Engineering review](docs/engineering-review.md)

![Actual DocPilot workspace showing an indexed two-page fictional PDF](docs/workspace-screenshot.jpg)

*Historical application capture, 23 October 2026: indexed PDF and page viewer. It does not show a verified generated answer. See [screenshot provenance and capture checklist](docs/screenshots.md). Processing graphics are UI presentation, not measured throughput.*

## What it does

- Validates and stores PDFs under UUID filenames; shows indexing progress, OCR guidance and recoverable errors.
- Creates page-local, sentence-aware chunks with normalized-text offsets and overlapping context.
- Retrieves normalized MiniLM vectors through workspace/document-filtered Chroma cosine search.
- Builds a bounded source context, calls Ollama or a configured compatible API, and checks citation identifiers.
- Persists conversations and evidence; supports reindexing and retryable deletion with assistant-evidence redaction.
- Exposes stage timings and counts, an inspectable evaluation corpus, failure regressions and documented tradeoffs.

There is no OCR, reranker, hybrid search, streaming, fine-tuning, exact PDF text highlighting or user authentication. A citation ID being valid does not prove the cited text supports the answer.

## Architecture

```mermaid
flowchart LR
  PDF[PDF upload] --> Guard[Request and PDF validation]
  Guard --> Text[PyMuPDF normalized page text]
  Text --> Chunk[Sentence-aware overlapping chunks]
  Chunk --> Embed[Normalized MiniLM embeddings]
  Embed --> Vectors[(Chroma cosine index)]
  Question[Question and workspace] --> Scope[SQL indexed-document scope]
  Scope --> Query[Focused query embedding]
  Query --> Search[Filtered top-k search]
  Vectors --> Search
  Search --> Context[Threshold and serialized context budget]
  Context --> LLM[Ollama or compatible API]
  LLM --> Check[Citation ID and source-state checks]
  Check --> Answer[Answer with page-linked evidence]
  Check --> SQL[(SQLite conversations)]
```

[Detailed architecture](docs/architecture.md) covers persistence, deletion recovery, locks and trust boundaries. [RAG workflow](docs/rag-workflow.md) explains the vector math, overlap, prompting and citation limitations with examples.

## Evidence-backed project metrics

These are diagnostic results, not answer-accuracy claims. The real-model audit uses **3 synthetic documents, 11 pages and 6 labeled questions**, MiniLM embeddings and real Chroma; it does not generate LLM answers.

| Metric | Frozen baseline | Improved pipeline |
|---|---:|---:|
| Full evidence-span recall in assembled context | 0.8000 | 1.0000 |
| Raw page recall at k=5 | 1.0000 | 1.0000 |
| Coarse page precision at k=5 | 0.2333 | 0.2000 |
| Page MRR, including the negative case | 0.8333 | 0.8333 |
| ANN/exhaustive top-k overlap on this fixture | 1.0000 | 1.0000 |

**Tradeoff:** improved boundaries recovered a complete requirement, but page precision regressed. The cosine threshold stayed **0.30**; it was not tuned on these examples. Six synthetic questions are not a held-out production benchmark. No real-model answer correctness, citation entailment or user productivity score is available.

The recorded engineering check passed **52 backend tests with one optional live-LLM test skipped**, plus **4 frontend service tests**; the portfolio rerun reproduced those counts. Those backend tests use real SQLite/Chroma/PDFs with lexical test embeddings and mock generation. They are separate from the real-MiniLM audit. [Results](docs/evaluation-results.md) and the [portfolio verification record](docs/portfolio-verification.md) distinguish each kind of evidence.

## Run locally

Windows setup below; Linux/macOS use `python3.12 -m venv .venv` and `.venv/bin/python` instead of `.venv\Scripts\python.exe`. The recorded backend environment is Windows/Python 3.12.14; cross-platform installation was not reverified. Use Node 24+ for the native TypeScript frontend service tests, and pnpm for the checked-in frontend lockfile.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
# On a fresh checkout only; preserve an existing .env:
if (-not (Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
cd frontend
pnpm install --frozen-lockfile
cd ..
```

The Python requirements file specifies version ranges; `backend/requirements-lock.txt` records the tested environment, not a portable guarantee. Cached model weights are needed for offline embeddings; first use may download them. Torch and embedding packages need substantial disk/memory. See [demo preflight](docs/demo.md) before an interview.

For local generation, install Ollama and the configured model:

```powershell
ollama pull llama3.2
ollama serve
```

Do not start a second Ollama service if one is already running. In separate terminals from the project root:

```powershell
# Terminal A
cd backend
..\.venv\Scripts\python.exe run.py
```

```powershell
# Terminal B
cd frontend
pnpm dev
```

Open [DocPilot](http://localhost:5173) and [FastAPI docs](http://127.0.0.1:8000/docs). The frontend proxies `/api` to port 8000. The backend runner binds loopback, uses one worker and disables proxy-header trust. Health reports configuration; it does not establish model readiness.

**Without a reachable LLM:** indexing, evidence inspection, deterministic tests and the real-embedding stage audit still work. A question with evidence returns a provider error; no fabricated answer is substituted. Empty evidence returns an insufficient-evidence response without a provider call.

## Demo documents

Three fictional PDFs are included in [samples/demo](samples/README.md): an approved security policy, an unapproved revision and unrelated operations notes. Regenerate them with:

```powershell
.venv\Scripts\python.exe scripts\create_demo_samples.py
```

Ask for the approved $42 million budget, compare it with the unapproved $55 million proposal, find the seven-year recovery-evidence requirement, and test the unsupported vendor question. [Demo instructions](docs/demo.md) give page expectations, scope controls and a five-minute narration. Presentation samples are separate from the longer controlled evaluation corpus.

## Reproduce the checks

From the project root, with dependencies installed:

```powershell
.venv\Scripts\python.exe -m pytest backend\tests -q --basetemp=data/portfolio-tests
.venv\Scripts\python.exe -m ruff check backend evaluation scripts
.venv\Scripts\python.exe evaluation\audit_pipeline.py --offline --defaults --output evaluation/portfolio-audit-results.json
.venv\Scripts\python.exe evaluation\summarize_portfolio.py
cd frontend
pnpm test
pnpm lint
pnpm build
```

`--offline` needs cached weights; omit it to permit a model download. `--defaults` ignores local configuration overrides. The audit writes a fresh synthetic report and does not modify user indexes or call an LLM for answers. Run model audits sequentially on memory-limited machines. [Evaluation guide](evaluation/README.md) covers existing-index inspection, the older lexical evaluation and optional real-answer evaluation.

## Configuration and defaults

Edit `backend/.env` and restart. Relative `.env` and storage paths are anchored to `backend`, independent of the launch directory. Keep credentials server-side and out of Git.

| Setting | Default / meaning |
|---|---|
| `LLM_PROVIDER`, `LLM_MODEL` | `ollama`, `llama3.2`; alternatively `openai-compatible` |
| `LLM_BASE_URL`, `LLM_API_KEY` | `http://localhost:11434`; compatible APIs need a `/v1` base and key |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2`; 384 dimensions in the recorded audit |
| `CHUNK_SIZE`, `CHUNK_OVERLAP` | 1000 / 150 characters, with boundary alignment |
| `RETRIEVAL_TOP_K`, `RELEVANCE_THRESHOLD` | 5 / 0.30 cosine similarity; similarity is not confidence |
| `CONTEXT_CHARS`, `MAX_RESPONSE_TOKENS` | 12000 serialized source characters / 800 output tokens |
| Upload and extraction limits | 20 MiB file, 300 pages, 2M extracted characters total, 100K per page |
| `MAX_QUESTION_DOCUMENTS` | 50 indexed documents per question |
| `DATABASE_URL`, `UPLOAD_DIR`, `VECTOR_DB_PATH` | Local SQLite, PDF files and Chroma data |
| `FRONTEND_ORIGIN`, `ALLOWED_HOSTS` | Local browser-origin/Host guard configuration; not authentication |

## Repository map

```text
backend/app/api/routes/      HTTP orchestration and document lifecycle
backend/app/core/           configuration, request guards
backend/app/db/             SQL tables and SQLite migrations
backend/app/services/       PDF, chunk, embed, retrieve, context, LLM, citations, deletion
backend/tests/              workflow, stage-audit and engineering regressions
frontend/src/               workspace UI, page viewer, chat, source panel and HTTP helper
frontend/tests/             service-level Node tests, not browser E2E
samples/demo/               fictional presentation PDFs and SHA-256 manifest
scripts/                    sample generators
evaluation/                corpus, frozen baseline, runners and retrieved-chunk reports
docs/                      architecture, math, demo, metrics, interviews and reviews
```

## Limits and responsible claims

All workspaces belong to one local operator. SQL/Chroma workspace filters and tested Origin/Host checks do not provide multi-user security. `APP_ENV=production` is deliberately unsupported. Native PDF parsing runs in-process despite byte/text caps. Ingestion is an in-process background task, and vector/index operations use a process-local lock; there is no durable queue or distributed concurrency.

Storage is not encrypted by the application. Compatible providers receive questions and retrieved excerpts. Deletion hides the document, redacts referencing assistant messages and retries physical cleanup; it does not erase user questions/titles, backups or provider copies and is not forensic erasure. Back up SQLite, uploads and Chroma consistently before migration. Only SQLite migrations are implemented.

Sorted extraction is imperfect for columns/tables; scans require external OCR; page-local chunks split cross-page facts. Summaries cover retrieved context, not necessarily the whole document. Citation membership does not establish faithfulness, and prompt rules do not prove injection resistance. No production-scale throughput or p95 latency has been measured.

See the [prioritized engineering review](docs/engineering-review.md) for remaining deployment work, [historical verification](docs/verification.md) for earlier checks and [interview guide](docs/interview-guide.md) for honest talking points and next-step tradeoffs.
