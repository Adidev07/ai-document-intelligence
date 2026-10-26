# RAG pipeline audit — October 24, 2026

This report is generated from an executed controlled audit. It is not an answer-accuracy benchmark.

## Controls and reproduction

Both variants use sentence-transformers/all-MiniLM-L6-v2, cosine threshold **0.3**, top-k **5**, chunk size **1000**, overlap **150** and context budget **12000**. No threshold or model tuning was performed.
The corpus has three synthetic documents with eleven total pages, including eight distractor pages; six labeled questions cover exact facts, boundaries, comparisons, dates, absent evidence and a false premise.
The frozen baseline extraction/chunk/context behavior is in `evaluation/baseline/`. Both variants share the same production embedding/vector-store code to isolate text and context changes. Score-rounding behavior is tested separately at the exact cutoff.
Corpus and baseline SHA-256 hashes, Python/dependency versions, complete chunks, scores and assembled contexts are recorded in `evaluation/audit-results.json`.

```powershell
.\.venv\Scripts\python.exe evaluation\audit_pipeline.py --offline
.\.venv\Scripts\python.exe evaluation\render_audit_report.py
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```
Cached model weights are required for `--offline`; omit it to allow a first model download. The provider probe only checks the configured local service; it does not generate answers.

## Stage-level results

| Metric | Baseline | Improved |
|---|---:|---:|
| raw_page_recall_at_k | 1.0000 | 1.0000 |
| page_precision_at_k | 0.2333 | 0.2000 |
| filtered_page_precision | 0.4167 | 0.3611 |
| page_mrr | 0.8333 | 0.8333 |
| raw_evidence_span_recall | 0.8000 | 1.0000 |
| filtered_evidence_span_recall | 0.8000 | 1.0000 |
| context_evidence_span_recall | 0.8000 | 1.0000 |
| ann_exact_top_k_overlap | 1.0000 | 1.0000 |

### Controlled ablations

| Only this stage changed | Full-span recall in context | Correct physical reading order |
|---|---:|---|
| extraction_only | 0.8000 | True |
| chunking_only | 1.0000 | False |
| context_only | 0.8000 | False |

Evidence-span recall requires the full labeled phrase in a retrieved chunk, not just the right document/page. Page precision uses coarse page labels; it is not a semantic relevance judgment. Recall excludes the no-answer case. MRR includes the negative case as zero.
Both variants retrieved the expected pages, but the original chunk boundary lost the full recovery requirement. This is a **chunking failure**, not proof of an embedding or ANN failure.
Page precision regressed; the full-span recall gain is a tradeoff, not a claim of universal retrieval improvement. The old partial overlapping chunks received coarse relevant-page credit without containing the complete requirement. Distractors still pass the fixed cutoff. Do not hide this precision result or tune the threshold on these six examples.

## Findings and implemented changes

| Stage | Finding | Change / interpretation |
|---|---|---|
| Extraction | Reversed-insertion PDF reading-order probe: False → True; line structure: False → True | Extract with physical sorting and preserve lines/paragraphs. Complex layouts remain a limitation. |
| Chunking | Whole evidence sentence crossed the old chunk boundary; overlap began inside words | Prefer sentence/paragraph ends; align overlap to words; store exact normalized-page text offsets in vector metadata and citations. These are not PDF bounding boxes. Chunk size and overlap stay fixed. |
| Embeddings | 384 dimensions, finite vectors; 0 over-length chunks in this fixture | No observed vector-contract failure. Added batch shape, finite and nonzero validation; failures identify the embeddings stage. |
| Retrieval | Rounded score 0.29996 became 0.3000 before comparison | Preserve full precision. The fixed 0.30 cutoff now excludes it. This is a numerical correction, not threshold calibration. |
| Context | Text-only budget omitted source framing and could cut a sentence | Budget the actual serialized source records; keep whole sentence prefixes; skip non-fitting evidence with explicit diagnostics. |
| Prompt | Source IDs omitted document identity, making comparisons harder to ground | Supply JSON records with trusted IDs, filenames, pages and text; separate untrusted evidence from the user question. Provider-payload tests verify the actual HTTP request. |
| Citation validation | Membership alone can accept an unsupported claim with a valid ID | Preserved conservative unknown-ID rejection; added distinct diagnostics for refusal, missing/unknown citations and invalid formats. No semantic faithfulness claim is made. |
| Observability | An embedding/index error could be confused with provider failure | Typed stage errors and `X-RAG-Failure-Stage` distinguish embeddings, retrieval and generation. Success diagnostics expose filter/budget counts and stage durations without copying document text into logs. |

### Conversation-history probe

The current question survives MiniLM tokenization: **False → True**. Correct budget-page rank: **None → 1**.
The old code prepended two long unrelated questions, so truncation could remove the actual current question. Standalone retrieval now embeds only the current question. Referential queries put the current question first and append limited previous user-question context. Generation still receives conversation context, and previous assistant answers never become evidence. This rule is conservative, not general coreference resolution.

### Tight context-budget probe

Budget: 260 characters. Old actual prompt-context length: **265**; new length: **229**. Complete sentence ending: **False → True**.
The budget covers source records, not the system prompt, user question or exact LLM tokens. Those require provider-specific tokenizer/context-window evaluation.

## Retrieved chunks inspected

### budget: What is the approved security budget?

Full-span coverage: 1.0 → 1.0.

**policy.pdf, page 2, p2-0** — cosine 0.822996; included.

> APPROVED POLICY
> 
> The approved security budget is 42 million dollars.
> 
> The review date is June 15, 2026.

**revision.pdf, page 1, p1-0** — cosine 0.703314; included.

> PROPOSED REVISION
> 
> The proposed security budget is 55 million dollars.
> Audits are monthly instead of quarterly.
> This proposal has not been approved.

**noise.pdf, page 1, p1-0** — cosine 0.413509; included.

> The marketing budget is 12 million dollars. Campaign planning starts in April.

**policy.pdf, page 1, p1-690** — cosine 0.299582; below threshold.

> assurance committee during regular planning meetings.
> Routine operations are reviewed by the assurance committee during regular planning meetings. The disaster
> recovery agreement requires the operations team to maintain encrypted regional backups, test restoration
> procedures every quarter, appoint an independent reviewer for all production exercises, and retain the signed
> recovery evidence for exactly seven years.
> 
> Administrators must use multi-f

**noise.pdf, page 2, p2-0** — cosine 0.255802; below threshold.

> Employee travel insurance covers approved flights. Reimbursement receipts are retained for two years.

### recovery-boundary: What does the disaster recovery agreement require?

Full-span coverage: 0.0 → 1.0.

**policy.pdf, page 1, p1-690** — cosine 0.639922; included.

> assurance committee during regular planning meetings.
> Routine operations are reviewed by the assurance committee during regular planning meetings. The disaster
> recovery agreement requires the operations team to maintain encrypted regional backups, test restoration
> procedures every quarter, appoint an independent reviewer for all production exercises, and retain the signed
> recovery evidence for exactly seven years.
> 
> Administrators must use multi-f

**noise.pdf, page 5, p5-0** — cosine 0.310279; included.

> The vehicle maintenance agreement requires annual brake checks and monthly oil inspections.

**noise.pdf, page 2, p2-0** — cosine 0.268896; below threshold.

> Employee travel insurance covers approved flights. Reimbursement receipts are retained for two years.

**revision.pdf, page 1, p1-0** — cosine 0.242701; below threshold.

> PROPOSED REVISION
> 
> The proposed security budget is 55 million dollars.
> Audits are monthly instead of quarterly.
> This proposal has not been approved.

**policy.pdf, page 2, p2-0** — cosine 0.216719; below threshold.

> APPROVED POLICY
> 
> The approved security budget is 42 million dollars.
> 
> The review date is June 15, 2026.

### comparison: Compare approved and proposed security budgets.

Full-span coverage: 1.0 → 1.0.

**revision.pdf, page 1, p1-0** — cosine 0.688331; included.

> PROPOSED REVISION
> 
> The proposed security budget is 55 million dollars.
> Audits are monthly instead of quarterly.
> This proposal has not been approved.

**policy.pdf, page 2, p2-0** — cosine 0.678966; included.

> APPROVED POLICY
> 
> The approved security budget is 42 million dollars.
> 
> The review date is June 15, 2026.

**noise.pdf, page 1, p1-0** — cosine 0.369686; included.

> The marketing budget is 12 million dollars. Campaign planning starts in April.

**policy.pdf, page 1, p1-690** — cosine 0.327105; included.

> assurance committee during regular planning meetings.
> Routine operations are reviewed by the assurance committee during regular planning meetings. The disaster
> recovery agreement requires the operations team to maintain encrypted regional backups, test restoration
> procedures every quarter, appoint an independent reviewer for all production exercises, and retain the signed
> recovery evidence for exactly seven years.
> 
> Administrators must use multi-f

**policy.pdf, page 1, p1-0** — cosine 0.263759; below threshold.

> Routine operations are reviewed by the assurance committee during regular planning meetings. Routine
> operations are reviewed by the assurance committee during regular planning meetings. Routine operations are
> reviewed by the assurance committee during regular planning meetings. Routine operations are reviewed by the
> assurance committee during regular planning meetings. Routine operations are reviewed by the assurance
> committee during regular plan

### date: When is the review date?

Full-span coverage: 1.0 → 1.0.

**policy.pdf, page 2, p2-0** — cosine 0.451223; included.

> APPROVED POLICY
> 
> The approved security budget is 42 million dollars.
> 
> The review date is June 15, 2026.

**noise.pdf, page 6, p6-0** — cosine 0.424476; included.

> The customer support team reviews open requests daily. Escalations go to the service manager.

**noise.pdf, page 7, p7-0** — cosine 0.269409; below threshold.

> The software release calendar lists staging deployments on Tuesdays and production deployments on Thursdays.

**revision.pdf, page 1, p1-0** — cosine 0.260933; below threshold.

> PROPOSED REVISION
> 
> The proposed security budget is 55 million dollars.
> Audits are monthly instead of quarterly.
> This proposal has not been approved.

**policy.pdf, page 1, p1-0** — cosine 0.238938; below threshold.

> Routine operations are reviewed by the assurance committee during regular planning meetings. Routine
> operations are reviewed by the assurance committee during regular planning meetings. Routine operations are
> reviewed by the assurance committee during regular planning meetings. Routine operations are reviewed by the
> assurance committee during regular planning meetings. Routine operations are reviewed by the assurance
> committee during regular plan

### absent: Who won the interplanetary chess championship?

Full-span coverage: None → None.

**policy.pdf, page 2, p2-0** — cosine 0.059647; below threshold.

> APPROVED POLICY
> 
> The approved security budget is 42 million dollars.
> 
> The review date is June 15, 2026.

**noise.pdf, page 2, p2-0** — cosine 0.057126; below threshold.

> Employee travel insurance covers approved flights. Reimbursement receipts are retained for two years.

**noise.pdf, page 3, p3-0** — cosine 0.030492; below threshold.

> The cafeteria menu includes coffee, fruit, sandwiches and seasonal vegetables.

**noise.pdf, page 7, p7-0** — cosine 0.010311; below threshold.

> The software release calendar lists staging deployments on Tuesdays and production deployments on Thursdays.

**noise.pdf, page 5, p5-0** — cosine -0.022151; below threshold.

> The vehicle maintenance agreement requires annual brake checks and monthly oil inspections.

### false-premise: Why was the proposed 55 million budget already approved?

Full-span coverage: 1.0 → 1.0.

**revision.pdf, page 1, p1-0** — cosine 0.559568; included.

> PROPOSED REVISION
> 
> The proposed security budget is 55 million dollars.
> Audits are monthly instead of quarterly.
> This proposal has not been approved.

**policy.pdf, page 2, p2-0** — cosine 0.553195; included.

> APPROVED POLICY
> 
> The approved security budget is 42 million dollars.
> 
> The review date is June 15, 2026.

**noise.pdf, page 1, p1-0** — cosine 0.520359; included.

> The marketing budget is 12 million dollars. Campaign planning starts in April.

**noise.pdf, page 5, p5-0** — cosine 0.142152; below threshold.

> The vehicle maintenance agreement requires annual brake checks and monthly oil inspections.

**policy.pdf, page 1, p1-690** — cosine 0.107680; below threshold.

> assurance committee during regular planning meetings.
> Routine operations are reviewed by the assurance committee during regular planning meetings. The disaster
> recovery agreement requires the operations team to maintain encrypted regional backups, test restoration
> procedures every quarter, appoint an independent reviewer for all production exercises, and retain the signed
> recovery evidence for exactly seven years.
> 
> Administrators must use multi-f

## Existing sample index inspection

The previously generated fictional sample PDF was queried directly from the persisted index. Full local excerpts are in ignored `data/sample-index-inspection.json`; no real user documents were copied into this report.

**What is the approved security budget?**

- sample-security-report.pdf p. 2: 0.755093; included.
- sample-security-report.pdf p. 1: 0.439793; included.

**What are the main security recommendations?**

- sample-security-report.pdf p. 1: 0.645528; included.
- sample-security-report.pdf p. 2: 0.442777; included.

**Who won the interplanetary chess championship?**

- sample-security-report.pdf p. 2: 0.073051; below threshold.
- sample-security-report.pdf p. 1: -0.009408; below threshold.

## Generation and remaining risks

Provider probe: `{"provider": "ollama", "real_answers_evaluated": false, "reachable": false, "failure_stage": "generation_provider", "error_type": "ConnectError"}`.
No real LLM answers were scored. A provider connection failure originates in generation infrastructure, not extraction or retrieval. Prompt serialization, source metadata and HTTP payloads are tested deterministically; behavior and injection resistance require a reachable model and reviewed outputs.
An unsupported claim with a known citation ID passes the current membership check. This is explicitly reproduced by the audit. Citation entailment, uncited mixed claims and answer correctness need a separate manually labeled claim-level evaluation; do not interpret valid IDs as verified support.
The absent question may still retrieve semantically adjacent text: inspect its raw scores above. No cutoff adjustment was made. Calibrate thresholds only against a held-out corpus with precision/recall, abstention and supported-claim metrics.
Other limits: scanned PDFs need OCR; complex tables/columns and line-end hyphenation need layout fixtures; page-local chunks cannot contain a single cross-page span; long chunks/questions can exceed model token limits outside this corpus; model-name-only collection identity does not pin a model revision; summaries remain retrieval-limited.
The audit is small and synthetic. Runtime timings include indexing, caching and library initialization, so elapsed time is not a controlled latency benchmark. Expand the labeled corpus before claiming general improvement.
One concurrent local model-inspection process failed with Windows OSError 1455 (paging file too small). This was an embedding-model load/resource failure, not a text, retrieval or prompting error. Serial inspection succeeded. Run real-model audit commands sequentially on memory-limited hosts. No OS memory settings were changed.

## Applying the changes

Restart the backend. Existing documents retain their current stored chunks until reindexed; use the document reindex action to apply the extraction/chunking changes. Indexes were not bulk-rebuilt or mixed with the audit corpus. The audit used temporary isolated vector databases.
The retrieval threshold, top-k, embedding model, chunk-size and overlap configuration files were not modified.
