# Five-minute technical demo

This is a runbook, not a claim that a live generated-answer demo has been verified. The saved stage audit does not call an LLM. The historical browser check observed provider-unavailable behavior. Use only the fictional sample pack for public recordings.

## Before the interview

1. Follow the root README installation. Use Python 3.12 and the frontend lockfile; confirm enough disk/memory for Torch and MiniLM. Warm the embedding cache before presenting. Do not upgrade dependencies immediately before the demo.
2. Preserve existing data and `.env`. On a fresh checkout copy `.env.example`; otherwise review the existing configuration without showing secrets on screen. Start the backend and frontend in separate terminals. API health only proves the API is responding.
3. For live generation, run Ollama, pull `llama3.2`, and test the model separately with `ollama run llama3.2 "Reply with ready"`. Match backend `LLM_PROVIDER`, `LLM_MODEL` and `LLM_BASE_URL`. This command is a preflight instruction, not a recorded success. A compatible remote provider receives question/source text; use fictional data and keep its key server-side.
4. Generate samples with `.venv\Scripts\python.exe scripts\create_demo_samples.py`. Three PDFs and their manifest are already in `samples/demo/`. Create a dedicated workspace through the workspace selector's create option. Upload all three PDFs and wait for indexed status. The pack has four pages in total; chunk counts depend on actual extraction/chunking and should be observed rather than invented.
5. Test the exact questions below. Inspect citations and actual excerpts yourself; do not rehearse an expected answer as though the app generated it. If the model fails, use the fallback path and show the evaluation honestly.

## Narration and expected evidence

| Time | Action | Explain / verify |
|---|---|---|
| 0:00–0:40 | Show library and indexed PDFs | React UI, FastAPI, SQLite metadata, UUID files and Chroma vectors. Explain single-user local scope. |
| 0:40–1:30 | Open approved policy; ask “What is the approved security budget?” | Expected evidence: approved policy page 2, $42 million. Open the actual cited page; compare answer text with the excerpt. |
| 1:30–2:20 | Ask across the workspace: “Compare the approved and proposed budgets and audit schedules.” | Approved policy pages 1–2: $42m/quarterly; unapproved revision page 1: proposed $55m/monthly. Explain why document identity and approval status matter. |
| 2:20–3:00 | Ask “Which vendor was selected?” | No vendor is selected in the documents. Related evidence may be retrieved; a valid ID does not justify inventing a vendor. Inspect behavior rather than promise refusal. |
| 3:00–4:00 | Show the RAG diagram and results | Unit vectors/cosine, overlap, top-k, unchanged cutoff, bounded context. Explain full-span recall gain **and** precision regression. |
| 4:00–5:00 | Show failure tests and roadmap | Retryable deletion, missing-file response and deletion-during-generation regression; explain missing auth, parser isolation and durable jobs. |

**Scope detail:** clicking a PDF restricts the next question to that document. Navigating to the library or creating a new conversation does not clear selection. To reset document selection, switch to another workspace and back; before sending, confirm the composer no longer says it is asking the selected PDF. The API method below is unambiguous for all-document scope.

## Explicit API demonstration

With the backend running, use PowerShell to obtain the demo workspace ID. Replace `YOUR_DEMO_WORKSPACE_ID` with the returned ID; do not accidentally use a private workspace.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/workspaces
$demoWorkspaceId = 'YOUR_DEMO_WORKSPACE_ID'
$payload = @{
  workspace_id = $demoWorkspaceId
  question = 'Compare the approved and proposed budgets and audit schedules.'
} | ConvertTo-Json
$answer = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/chat/ask -ContentType 'application/json' -Body $payload
$answer.answer
$answer.sources | Select-Object source_id, filename, page, similarity, text
$answer.diagnostics | ConvertTo-Json -Depth 8
```

Omitting `document_ids` queries the indexed workspace documents (maximum 50); an explicit empty array means no selected evidence. A 503 is a real failure, not an empty-evidence refusal. The response header `X-RAG-Failure-Stage` identifies typed retrieval/generation failures. Do not show private source text in a public terminal.

## Provider unavailable: credible fallback

Keep the error visible long enough to explain it; do not substitute a hardcoded response. Demonstrate the PDF viewer, indexing status and empty-workspace refusal. Then show `evaluation/portfolio-audit-results.json`, including actual retrieved chunks, scores and context for the six labeled questions. Explain that real MiniLM retrieval is verified separately from unavailable live generation. Run the audit before the interview; loading weights can be slow.

```powershell
.venv\Scripts\python.exe evaluation\audit_pipeline.py --offline --defaults --output evaluation/portfolio-audit-results.json
.venv\Scripts\python.exe evaluation\summarize_portfolio.py
```

For a genuinely empty-evidence example, create a second empty workspace. Ask a question there and show the standard insufficient-evidence response. It does not require a provider.

## Screenshots and recording

Use [capture checklist](screenshots.md). Do not include `.env`, API keys, private workspace names or user documents. Capture a live answer only after verifying the real source and provider behavior. No deletion is required for the public demo; use regression-test evidence for destructive failure paths. Existing user data should remain untouched.

Troubleshooting: a blank initial workspace list after backend startup can require a page reload; reindex an interrupted/failed document; externally OCR scans first; match the model name and URL on a provider error. Changing the embedding model requires reindexing. Stop with Ctrl+C in the terminals when finished; do not delete runtime directories to reset the demo.
