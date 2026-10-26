# Verification — October 23, 2026

## RAG audit follow-up — October 24, 2026

The final expanded suite passed **34 tests, with 1 optional real-LLM test skipped**, in 17.21 seconds. Ruff lint and format checks passed for all 32 Python files. No frontend code changed during this audit.

The production MiniLM/Chroma audit was executed with baseline, improved and extraction-only/chunking-only/context-only variants. Full evidence-span recall improved from 0.80 to 1.00, while coarse raw page precision fell from 0.2333 to 0.2000. Both outcomes are reported; this is not an overall accuracy claim. The threshold remained 0.30. Real persisted sample-index inspection also completed, including an unrelated query with all evidence below threshold.

See [the full audit](rag-audit.md), `evaluation/audit-results.json`, and the reproduction commands in `evaluation/README.md`. The runtime now distinguishes embedding, retrieval and generation failures and exposes context selection/citation diagnostics. Existing indexes require explicit reindexing to apply the new extraction/chunk boundaries.

Ollama was unreachable during the probe. Real answer correctness, prompt-injection resistance and semantic citation support were not evaluated. A separate concurrent inspection hit Windows paging-file error 1455; serial inspection succeeded. No system memory settings or retrieval thresholds were changed.

The original verification results below are retained as historical records.

## Actual checks

| Check | Result |
|---|---|
| Backend pytest | **14 passed, 1 skipped**, final run 27.77 seconds |
| Ruff lint and formatting | Passed; all reported findings fixed |
| TypeScript `tsc -b` | Passed |
| ESLint | Passed |
| Vite production build | Passed; see final frontend build terminal output |
| Dependency compatibility | `pip check`: no broken requirements |
| Running API documentation | OpenAPI returned 200 with typed answer schema and page-preview endpoint |
| Real Sentence Transformers model | Downloaded MiniLM and generated **384-dimensional** vectors |
| Live upload through browser | Sample PDF accepted, **2 pages / 2 chunks**, indexed at 100% |
| Live empty collection question | Correct insufficient-evidence response, conversation saved |
| Live indexed-document question | Correct **503 provider-unavailable** response; Ollama not running |
| PDF page viewer | Real image loaded; next-page control opened page 2 |
| Responsive layout | No horizontal overflow at viewport widths 1280 and 390 pixels |

The skipped test requires `RUN_LLM_TESTS=1` and a reachable configured LLM. Real generated-answer correctness, prompt-injection resistance, per-claim faithfulness and real-provider token usage were **not verified**. Do not read the mocked test suite as an accuracy benchmark.

Tests exercise generated PDFs, real SQLite and Chroma, deterministic test embeddings, mocked LLM answers, validation failures, duplicate uploads, metadata, exact source pages, citation membership, deletion, reindexing, failure recovery, unknown citations, provider errors and workspace isolation.

Windows sandbox networking blocked Python's socketpair during TestClient event-loop creation. Final integration tests ran outside that sandbox using a project-local temporary directory. Initial installation used `--no-compile` to avoid slow bytecode generation in the synchronized folder. These are execution-environment details, not application requirements.

## Offline fixture retrieval evaluation

Actual results are in `evaluation/results.json`. Six labeled cases, deterministic lexical test vectors, real Chroma, k=3:

- Mean Precision@3: **0.5556** (fixed denominator 3).
- Mean Recall@3: **1.0** over cases with relevant labels.
- MRR: **0.8333**.
- Empty-retrieval expectation match: **5/6**.

The absent-question case returned an irrelevant lexical hash collision. This illustrates why retrieval metrics and factual support differ. These results do not measure the production MiniLM model, an LLM, answer correctness or citation faithfulness. The `--real` evaluation path is implemented but not executed because no LLM service was available.

## Remaining setup

`backend/.env` has placeholder-free local defaults, no API keys. Start Ollama and install `llama3.2`, or configure a compatible provider URL/model/key. Backend and frontend development servers were started at loopback ports 8000 and 5173. A fictional sample PDF and its runtime index are present locally and ignored by Git.

![Verified document workspace](workspace-screenshot.jpg)
