# Engineering review — 24 October 2026

## Scope and verdict

Reviewed the FastAPI routes, SQLite models/startup, Chroma operations, extraction and generation services, React request/state handling, environment configuration and local runner. This is a single-user local application. It is **not ready for an Internet-facing or multi-user deployment**. Workspace IDs select collections; they do not establish user identity or ownership.

Tests use generated PDFs, isolated SQLite/Chroma directories, deterministic lexical embeddings and mock providers. No user document was deleted as part of verification. This review is not a penetration-test certification, exhaustive dependency vulnerability assessment or proof of LLM faithfulness. The optional live-provider test remains skipped.

## Prioritized findings

| Priority | Finding and reproduction | Resolution / evidence |
|---|---|---|
| P1, fixed | A mutation with `Origin: https://attacker.example` created a workspace (201). CORS alone did not reject the mutation. | ASGI origin checks, explicit trusted hosts and cross-site fetch-metadata rejection. Tests verify evil origin 403, allowed origin 201, hostile Host 400. Requests without browser headers are still possible: this is not authentication. |
| P1, fixed | Oversized declared multipart body reached parsing and returned 400 instead of being rejected before parsing. | Pre-parser limit checks both Content-Length and received bytes, including chunked bodies. Upload cap is configured file size plus 64 KiB multipart overhead; other mutation bodies cap at 64 KiB. Regression cases return 413. |
| P1, fixed | Injected file-unlink failure happened after vector removal, leaving an indexed SQL record and an exception. | Commit `deleting` tombstone and assistant redaction first; then clean vectors/files, finally mark deleted. Failure returns 503 and remains hidden from retrieval/preview/reindex. Retry is idempotent. File-failure, vector-failure and startup recovery regressions cover these paths. |
| P1, fixed | Deleted document text remained in saved assistant answers and citations. | Entire referencing assistant messages are redacted within the tombstone transaction; frontend clears matching current evidence immediately. Regression checks removed budget text, empty evidence and preserved unrelated messages. User questions/titles, backups, browser copies and provider copies are not erased. |
| P2, fixed | Missing original PDF caused a server exception during preview. | Missing originals return 410 with recovery guidance; read failures return a safe 503. Preview reads under the mutation lock, preventing an authorization/read/delete race within one process. It buffers the bounded PDF and does not support byte ranges. |
| P2, fixed | LLM generation held the process-wide mutation lock for the provider timeout. | Retrieval remains locked; generation releases it. A blocking provider test proves deletion completes before provider release; deleting a selected source makes the pending answer return 409 with no saved conversation. Already transmitted provider excerpts cannot be recalled. |
| P2, fixed | `create_all` provided no upgrade path for existing databases. | SQLite revisions 1–2 add cleanup metadata, retain legacy workspace rows, and reject newer, incomplete or unrelated schemas. Idempotence and future-version rejection are tested. Migration support is additive and limited; back up before upgrade. No downgrade or PostgreSQL migration is supplied. |
| P2, fixed | Relative configuration paths depended on launch directory; invalid providers could fail late; arbitrary provider exception text could reach API/logs. | Paths anchor to backend, provider/origin/host/limit validation runs at startup, key uses SecretStr, unsupported production/non-SQLite configurations fail. Failure logs expose stage/type/counts rather than raw provider text. A sentinel secret exception is absent from both tested response and captured logs. This does not audit all third-party logging. |
| P2, fixed | Failed question left an optimistic user message, so retry duplicated it; stale async results could replace another workspace/history; polling could overlap; partial upload failure skipped refresh. | Remove failed optimistic turn, guard workspace/refresh/history responses, poll sequentially, refresh in upload finally, label deletion recovery correctly. Service tests cover aborts, empty successes, validation errors and evidence redaction. React race paths were inspected and changed, but have no browser end-to-end regression in this review. |
| P2, improved | Unbounded extracted text and large implicit document sets could drive excessive processing. | Soft per-page/total extracted-character limits and at most 50 selected documents per question; previous-question lookup reads only two user turns. Text-limit and identifier validation tests pass. These limits do not bound native parser allocation before extraction or provide load-test evidence. |

The original five focused reproducers all failed before fixes: cross-origin mutation, pre-parser body limit, unlink failure, missing file and retained assistant evidence. They pass after fixes. Additional tests validate rate-limit Retry-After, workspace-scoped metadata/preview/page/reindex/delete denial, recovery after vector cleanup failure, provider error redaction, migration and concurrency behavior. Existing tests also cover malformed/encrypted/scanned PDFs, duplicate uploads, retrieval filters, citation membership and failure-stage reporting.

## Deployment blockers and remaining work

1. **P1 before external deployment:** implement identity and ownership authorization, HTTPS and an authenticated reverse proxy policy. Current Origin/Host checks mitigate tested browser paths only; local clients can select any workspace. `APP_ENV=production` now fails explicitly. Never run multiple backend workers: locks, rate buckets and ingestion jobs are process-local.
2. **P1 for untrusted files:** move native PDF parsing/rendering into constrained worker processes with CPU, memory and wall-clock limits. Upload bytes and extracted text limits do not make PyMuPDF a sandbox. Add storage quotas, durable ingestion jobs and recovery for crashes between file creation and SQL commit. Such a crash can still leave an orphan upload. Existing cleanup recovery covers committed deletion tombstones, not every power-loss window.
3. **P2 operations:** pin/lock Python runtime dependencies, add repeatable CI and dependency vulnerability scanning, test backups/restores of SQL/uploads/Chroma together, monitor free disk and job failures. `pip check` checks dependency compatibility, not vulnerabilities. No vulnerability-free claim is made. Plaintext local storage and provider retention require an explicit privacy decision.
4. **P2 performance/UX:** ingestion/model embedding still holds the shared lock; long conversations and deletion redaction can scan substantial history. History is unpaginated; conversation lists are limited to 50 without meaningful recency ordering. The UI loads only its first document page. Initial workspace/health bootstrap failure still requires a page reload. Add UI integration tests for delayed requests, initial offline recovery and uploads. No throughput, memory ceiling or browser-race guarantee was measured here.
5. **P2 observability:** application failure metadata avoids raw content in tested paths, but has no correlated request IDs, durable audit trail, metrics sink or tested log rotation. Health reports configuration rather than provider readiness. Dependency logs may behave differently. Native exception details are intentionally omitted from API responses; operators need scoped diagnostics for deeper failures.
6. **RAG:** citation membership does not prove entailment or prevent all prompt injection. See the separate RAG audit and labeled evaluation. No retrieval threshold changed during this review, and no answer-accuracy improvement is claimed.

Deletion is logical plus best-effort physical cleanup. SQLite pages, Chroma persistence, backups, malformed legacy messages and external copies may retain content. It is not verified forensic erasure. Migration and concurrency tests use SQLite and one app process; they do not verify distributed operation, restored production backups or other databases.

## Reproduction and validation

From the project root (Python virtualenv already installed):

```powershell
.venv\Scripts\python.exe -m pytest backend/tests -q --basetemp=data/review-repeat
.venv\Scripts\ruff.exe check backend
.venv\Scripts\python.exe -m pip check
cd frontend
node --test tests/*.test.mjs
node node_modules/typescript/bin/tsc -b
node node_modules/eslint/bin/eslint.js .
node node_modules/vite/bin/vite.js build
```

Frontend service tests require Node with native TypeScript stripping (verified with the installed runtime). They do not mount the React application. Backend tests exercise real SQL/Chroma and generated PDF handling, but use mocked embeddings/providers; live generation is not claimed.

Recorded backend results: **52 passed, 1 skipped** (`data/review-final-04`, 24.15 seconds), Ruff format/check clean, and `pip check` reported no broken requirements. The skipped test requires an optional live LLM. The five original reproducers failed before fixes; the final suite includes 18 new engineering-review cases. Frontend service tests: **4 passed**. TypeScript and ESLint completed without diagnostics; Vite built successfully (14.09 seconds, 420.25 kB JavaScript / 130.25 kB gzip). Build size is not a browser performance benchmark. Git ignore checks confirmed the backend `.env`, runtime database, frontend node_modules and dist are ignored.

Restart the backend to load these changes and apply migrations. Take a consistent backup with the app stopped before upgrading an existing runtime directory; startup migration is not a substitute for a tested restore procedure.
