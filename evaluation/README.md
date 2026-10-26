# Evaluation

## Portfolio reproduction

The portfolio run is saved separately in [portfolio-audit-results.json](portfolio-audit-results.json); [readable results](../docs/evaluation-results.md) are generated directly from it. From the project root:

```powershell
.venv\Scripts\python.exe evaluation\audit_pipeline.py --offline --defaults --output evaluation/portfolio-audit-results.json
.venv\Scripts\python.exe evaluation\summarize_portfolio.py
.venv\Scripts\python.exe evaluation\summarize_portfolio.py --check
```

`--defaults` supplies explicit application defaults, ignoring local settings overrides; `--offline` needs cached model weights. The corpus is synthetic and indexes are temporary, separate from user records. The audit probes configured local provider availability but never generates LLM answers. Exact model-weight revisions and hardware are not pinned; compare stage metrics rather than demanding identical timings or file hashes across hosts. The sample PDFs in `samples/demo/` are presentation fixtures, not this evaluation corpus.


## Stage audit with the production embedding model

Run these commands sequentially from the project root (cached model weights are required for `--offline`):

```powershell
.\.venv\Scripts\python.exe evaluation\audit_pipeline.py --offline
.\.venv\Scripts\python.exe evaluation\render_audit_report.py
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

The executed report is [docs/rag-audit.md](../docs/rag-audit.md). `audit-results.json` retains complete real-model retrieved chunks, cosine scores, context sources, source labels, dependency versions and fixture/baseline hashes. It uses generated PDFs, distractor pages and separate temporary Chroma stores. It measures extraction reading order/structure, full evidence-span coverage, page precision/recall, MRR, ANN versus exhaustive cosine ranking, vector norms/dimensions, token truncation, conversation query contamination, context budget integrity and prompt contracts. The retrieval threshold stays fixed at 0.30. No real answer-accuracy or entailment score is claimed.

To inspect an existing indexed document locally, use `inspect_index.py --workspace WORKSPACE_ID --document-id DOCUMENT_ID --question "Your question" --output data/inspection.json`. Multiple `--question` arguments are supported. This reads the existing SQLite/Chroma records and does not call an LLM. Keep private excerpts under the ignored `data/` directory. Run real-model commands one at a time on memory-limited hosts.

Old documents need explicit reindexing to apply extraction/chunking improvements. Their vectors are not silently rewritten by the audit. Runtime responses now expose stage durations, selection counts and citation-validation outcomes in `diagnostics`; 503 responses identify the failing stage in `X-RAG-Failure-Stage`.

## Original lightweight evaluation

From the project root: `.venv\Scripts\python.exe evaluation\evaluate.py`.

For real model evaluation run `.venv\Scripts\python.exe evaluation\evaluate.py --real` after configuring `backend/.env` and starting Ollama. This downloads embeddings if absent, generates actual responses, and writes `results-real.json` for manual claim review. Provider failures terminate the run rather than being scored as answers.

The runner uses real Chroma with explicitly labeled deterministic lexical test vectors. It writes `results.json`, reporting Precision@3 (fixed denominator 3), recall where labels exist, MRR and empty-evidence matching. It does not establish quality of MiniLM embeddings or a configured LLM. Latency includes index setup.

`dataset.json` includes reviewed fixture expectations and manual adversarial cases. Backend tests automate malformed, scanned, repeated, encrypted, oversized, empty and incorrect source-ID cases. A false premise can still retrieve relevant text; retrieval success does not mean the premise is supported.

For production evaluation replace TestEmbeddings with Embeddings(settings.embedding_model), run an installed LLM on the same corpus, and manually label every answer claim for correctness and source entailment. Record model, prompt, dataset revision and hardware. Citation validity is membership in supplied evidence; faithfulness means the text actually supports the claim. They must be scored separately. No LLM accuracy or faithfulness score is claimed by this project.
