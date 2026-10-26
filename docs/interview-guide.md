# Interview guide

## A truthful project introduction

“I built a local PDF question-answering app with React, FastAPI, SQLite and Chroma. It extracts page-aware text, indexes normalized MiniLM embeddings, retrieves scoped evidence and asks a configured LLM to answer with source IDs. I added stage diagnostics and a reproducible synthetic evaluation. Sentence-aware chunk boundaries recovered a missing evidence span: full-span recall went from 0.80 to 1.00 on six questions, while page precision got worse. I also reproduced and fixed deletion consistency, request handling and concurrency defects. It is a single-user portfolio app; I have not established real-model answer accuracy or production readiness.”

Adapt the wording to work you can personally explain. Do not describe the app as trained on private PDFs, hallucination-free, multi-tenant secure or deployed at scale.

## Questions and implementation-grounded answer points

| Interview question | Answer points to explain and defend |
|---|---|
| Why RAG rather than fine-tuning? | Documents change; retrieval supplies current excerpts with provenance without changing model weights. Fine-tuning is not implemented. RAG still depends on retrieval and generation quality. |
| What is an embedding mathematically? | Learned text-to-vector mapping; MiniLM produced 384 dimensions in the real audit. Normalize by L2 norm; cosine becomes a dot product for unit vectors. Directions approximate semantic relatedness, not factual support. |
| Why cosine distance? | Chroma collection is configured for cosine; application converts distance to similarity as `1-distance`. Same model for questions/documents. A 0.30 cutoff is a heuristic, not a calibrated confidence probability. |
| Why chunk overlap? | Preserve local context around boundaries; current defaults are 1000/150 characters with sentence and word alignment. Extra storage and duplicate evidence are costs. Page boundaries still divide text. |
| How did you locate a RAG failure? | Inspect extraction, offsets, actual top-k text/scores, post-filter/context text and final citation status separately. The right page was retrieved while the full recovery requirement was split. Stage-only ablations implicated chunking. |
| Did your retrieval metrics all improve? | No. Span recall 0.80→1.00, page precision 0.2333→0.2000 and MRR unchanged at 0.8333. Report both gains and regressions; threshold remained 0.30. Six synthetic questions are too small for broad claims. |
| Does a valid citation guarantee a grounded answer? | No. Validation checks parsed ID membership. An unsupported claim with a valid ID passes. Need per-claim entailment review and an evaluation rubric. |
| How are workspaces isolated? | SQL document/conversation checks and Chroma workspace/document filters; tested cross-workspace endpoints deny mismatches. All workspaces belong to one local operator. IDs and filters are not authentication. |
| What happens if deletion fails halfway? | Commit tombstone and assistant redaction first; hide deleting documents; retry vectors/files; startup resumes cleanup. User questions, backups and provider copies remain. Not forensic erasure. |
| What if a user deletes evidence during generation? | Generation releases mutation lock. Before persistence, recheck selected indexed IDs; return 409 if changed. Concurrency test blocks the provider and verifies deletion completes first, with no saved answer. |
| Why not multiple Uvicorn workers? | Locks, rate buckets and background work are process-local. Distributed jobs/locks and transactional boundaries would need redesign. Current runner uses one loopback worker. |
| How do you handle conversation history? | Read two previous user questions; focused retrieval rule for references; never promote generated assistant responses to evidence. Not a general conversation-memory or coreference system. |
| How does the context budget work? | Count serialized JSON source records, preserve sentence prefixes where possible. Not exact token budgeting; question/system content also consume model context. |
| What are the hardest PDF cases? | Scans need OCR; tables/columns may have wrong reading order; page-local chunks split cross-page sentences. Native parser runs in-process despite upload/text caps. |
| What did your tests actually verify? | Last engineering run: 52 passed/1 optional live-LLM skipped; real SQLite/Chroma/PDFs with lexical embeddings and mock generation. Four frontend service tests; no new browser E2E test. Real MiniLM stage audit is separate. |
| What would you change for production? | Identity/ownership, isolated PDF workers, durable queue, storage quotas, backups/restore drills, secrets/observability, distributed concurrency, dependency scanning and CI. Add held-out retrieval and claim-faithfulness evaluation before tuning. |
| Why not add a reranker immediately? | It may improve precision but adds latency/dependencies. Establish labeled retrieval failures and a held-out evaluation first. It is not currently implemented. |
| Can model-name fingerprinting guarantee reproducibility? | No. It separates configured names but does not pin weight revisions. Persist exact revisions, preprocessing version and corpus hashes for stronger reproducibility. |

## Whiteboard exercise

Trace an upload through SQL status, UUID file, normalized page text, `(page,start,end)` chunk metadata, unit vectors and Chroma. Trace a question through SQL scope, top-k, threshold, serialized context, provider payload, citation membership and persistence. Then inject three failures: bad PDF, absent provider and file unlink failure. Explain their different HTTP/error states and recovery paths.

## Honest portfolio bullets

- Built a React/FastAPI PDF RAG application with page-linked evidence, persistent conversations, workspace-scoped retrieval and recoverable deletion.
- Created a real-MiniLM/Chroma stage evaluation on three synthetic documents and six labeled questions; improved full-span evidence recall from 0.80 to 1.00 while documenting a page-precision regression.
- Added 18 engineering regression cases covering request guards, cleanup recovery, configuration, workspace scope and concurrent source deletion; the recorded backend suite passed 52 tests with one optional live-LLM test skipped.

Avoid claims of “100% accuracy,” measured user productivity gains, proven prompt-injection resistance, production scale or real-model answer faithfulness. The project does not have evidence for them.
