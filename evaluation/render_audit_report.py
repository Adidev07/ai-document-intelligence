"""Render the actual machine-readable audit; does not run or invent any metrics."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    data = json.loads((ROOT / "evaluation" / "audit-results.json").read_text(encoding="utf-8"))
    before, after = data["baseline"], data["improved"]
    config = data["configuration"]
    lines = [
        "# RAG pipeline audit — October 24, 2026",
        "",
        "This report is generated from an executed controlled audit. It is not an answer-accuracy benchmark.",
        "",
        "## Controls and reproduction",
        "",
        f"Both variants use {config['model']}, cosine threshold **{config['threshold']}**, top-k **{config['top_k']}**, chunk size **{config['chunk_size']}**, overlap **{config['overlap']}** and context budget **{config['context_chars']}**. No threshold or model tuning was performed.",
        "The corpus has three synthetic documents with eleven total pages, including eight distractor pages; six labeled questions cover exact facts, boundaries, comparisons, dates, absent evidence and a false premise.",
        "The frozen baseline extraction/chunk/context behavior is in `evaluation/baseline/`. Both variants share the same production embedding/vector-store code to isolate text and context changes. Score-rounding behavior is tested separately at the exact cutoff.",
        "Corpus and baseline SHA-256 hashes, Python/dependency versions, complete chunks, scores and assembled contexts are recorded in `evaluation/audit-results.json`.",
        "",
        "```powershell",
        r".\.venv\Scripts\python.exe evaluation\audit_pipeline.py --offline",
        r".\.venv\Scripts\python.exe evaluation\render_audit_report.py",
        r".\.venv\Scripts\python.exe -m pytest backend\tests -q",
        "```",
        "Cached model weights are required for `--offline`; omit it to allow a first model download. The provider probe only checks the configured local service; it does not generate answers.",
        "",
        "## Stage-level results",
        "",
        "| Metric | Baseline | Improved |",
        "|---|---:|---:|",
    ]
    for key in before["metrics"]:
        lines.append(f"| {key} | {before['metrics'][key]:.4f} | {after['metrics'][key]:.4f} |")
    lines += [
        "",
        "### Controlled ablations",
        "",
        "| Only this stage changed | Full-span recall in context | Correct physical reading order |",
        "|---|---:|---|",
    ]
    for label, variant in data.get("ablations", {}).items():
        lines.append(
            f"| {label} | {variant['metrics']['context_evidence_span_recall']:.4f} | {variant['layout_probe']['reading_order_correct']} |"
        )
    lines += [
        "",
        "Evidence-span recall requires the full labeled phrase in a retrieved chunk, not just the right document/page. Page precision uses coarse page labels; it is not a semantic relevance judgment. Recall excludes the no-answer case. MRR includes the negative case as zero.",
        "Both variants retrieved the expected pages, but the original chunk boundary lost the full recovery requirement. This is a **chunking failure**, not proof of an embedding or ANN failure.",
        "Page precision regressed; the full-span recall gain is a tradeoff, not a claim of universal retrieval improvement. The old partial overlapping chunks received coarse relevant-page credit without containing the complete requirement. Distractors still pass the fixed cutoff. Do not hide this precision result or tune the threshold on these six examples.",
        "",
        "## Findings and implemented changes",
        "",
        "| Stage | Finding | Change / interpretation |",
        "|---|---|---|",
        f"| Extraction | Reversed-insertion PDF reading-order probe: {before['layout_probe']['reading_order_correct']} → {after['layout_probe']['reading_order_correct']}; line structure: {before['layout_probe']['line_structure_retained']} → {after['layout_probe']['line_structure_retained']} | Extract with physical sorting and preserve lines/paragraphs. Complex layouts remain a limitation. |",
        "| Chunking | Whole evidence sentence crossed the old chunk boundary; overlap began inside words | Prefer sentence/paragraph ends; align overlap to words; store exact normalized-page text offsets in vector metadata and citations. These are not PDF bounding boxes. Chunk size and overlap stay fixed. |",
        f"| Embeddings | {after['embedding']['dimension']} dimensions, finite vectors; {after['embedding']['silently_truncated_chunk_count']} over-length chunks in this fixture | No observed vector-contract failure. Added batch shape, finite and nonzero validation; failures identify the embeddings stage. |",
        "| Retrieval | Rounded score 0.29996 became 0.3000 before comparison | Preserve full precision. The fixed 0.30 cutoff now excludes it. This is a numerical correction, not threshold calibration. |",
        "| Context | Text-only budget omitted source framing and could cut a sentence | Budget the actual serialized source records; keep whole sentence prefixes; skip non-fitting evidence with explicit diagnostics. |",
        "| Prompt | Source IDs omitted document identity, making comparisons harder to ground | Supply JSON records with trusted IDs, filenames, pages and text; separate untrusted evidence from the user question. Provider-payload tests verify the actual HTTP request. |",
        "| Citation validation | Membership alone can accept an unsupported claim with a valid ID | Preserved conservative unknown-ID rejection; added distinct diagnostics for refusal, missing/unknown citations and invalid formats. No semantic faithfulness claim is made. |",
        "| Observability | An embedding/index error could be confused with provider failure | Typed stage errors and `X-RAG-Failure-Stage` distinguish embeddings, retrieval and generation. Success diagnostics expose filter/budget counts and stage durations without copying document text into logs. |",
        "",
        "### Conversation-history probe",
        "",
        f"The current question survives MiniLM tokenization: **{before['history_probe']['current_question_survives_tokenization']} → {after['history_probe']['current_question_survives_tokenization']}**. Correct budget-page rank: **{before['history_probe']['gold_page_rank']} → {after['history_probe']['gold_page_rank']}**.",
        "The old code prepended two long unrelated questions, so truncation could remove the actual current question. Standalone retrieval now embeds only the current question. Referential queries put the current question first and append limited previous user-question context. Generation still receives conversation context, and previous assistant answers never become evidence. This rule is conservative, not general coreference resolution.",
        "",
        "### Tight context-budget probe",
        "",
        f"Budget: {data['context_budget_probe']['budget']} characters. Old actual prompt-context length: **{data['context_budget_probe']['baseline']['actual_context_chars']}**; new length: **{data['context_budget_probe']['improved']['actual_context_chars']}**. Complete sentence ending: **{data['context_budget_probe']['baseline']['complete_sentence_end']} → {data['context_budget_probe']['improved']['complete_sentence_end']}**.",
        "The budget covers source records, not the system prompt, user question or exact LLM tokens. Those require provider-specific tokenizer/context-window evaluation.",
        "",
        "## Retrieved chunks inspected",
        "",
    ]
    for case in after["cases"]:
        lines += [
            f"### {case['id']}: {case['question']}",
            "",
            f"Full-span coverage: {next(c for c in before['cases'] if c['id'] == case['id'])['context_evidence_span_recall']} → {case['context_evidence_span_recall']}.",
            "",
        ]
        for hit in case["retrieved"]:
            decision = "included" if hit["similarity"] >= config["threshold"] else "below threshold"
            lines += [
                f"**{hit['filename']}, page {hit['page']}, {hit['chunk_id']}** — cosine {hit['similarity']:.6f}; {decision}.",
                "",
                "> " + hit["text"][:450].replace("\n", "\n> "),
                "",
            ]
    inspection = ROOT / "data" / "sample-index-inspection.json"
    if inspection.exists():
        live = json.loads(inspection.read_text(encoding="utf-8"))
        lines += [
            "## Existing sample index inspection",
            "",
            "The previously generated fictional sample PDF was queried directly from the persisted index. Full local excerpts are in ignored `data/sample-index-inspection.json`; no real user documents were copied into this report.",
            "",
        ]
        for question in live["questions"]:
            lines += [f"**{question['question']}**", ""]
            for hit in question["raw_hits"]:
                lines += [
                    f"- {hit['filename']} p. {hit['page']}: {hit['similarity']:.6f}; {'included' if hit['similarity'] >= live['threshold'] else 'below threshold'}."
                ]
            lines += [""]
    lines += [
        "## Generation and remaining risks",
        "",
        "Provider probe: `" + json.dumps(data["provider_probe"]) + "`.",
        "No real LLM answers were scored. A provider connection failure originates in generation infrastructure, not extraction or retrieval. Prompt serialization, source metadata and HTTP payloads are tested deterministically; behavior and injection resistance require a reachable model and reviewed outputs.",
        "An unsupported claim with a known citation ID passes the current membership check. This is explicitly reproduced by the audit. Citation entailment, uncited mixed claims and answer correctness need a separate manually labeled claim-level evaluation; do not interpret valid IDs as verified support.",
        "The absent question may still retrieve semantically adjacent text: inspect its raw scores above. No cutoff adjustment was made. Calibrate thresholds only against a held-out corpus with precision/recall, abstention and supported-claim metrics.",
        "Other limits: scanned PDFs need OCR; complex tables/columns and line-end hyphenation need layout fixtures; page-local chunks cannot contain a single cross-page span; long chunks/questions can exceed model token limits outside this corpus; model-name-only collection identity does not pin a model revision; summaries remain retrieval-limited.",
        "The audit is small and synthetic. Runtime timings include indexing, caching and library initialization, so elapsed time is not a controlled latency benchmark. Expand the labeled corpus before claiming general improvement.",
        "One concurrent local model-inspection process failed with Windows OSError 1455 (paging file too small). This was an embedding-model load/resource failure, not a text, retrieval or prompting error. Serial inspection succeeded. Run real-model audit commands sequentially on memory-limited hosts. No OS memory settings were changed.",
        "",
        "## Applying the changes",
        "",
        "Restart the backend. Existing documents retain their current stored chunks until reindexed; use the document reindex action to apply the extraction/chunking changes. Indexes were not bulk-rebuilt or mixed with the audit corpus. The audit used temporary isolated vector databases.",
        "The retrieval threshold, top-k, embedding model, chunk-size and overlap configuration files were not modified.",
        "",
    ]
    path = ROOT / "docs" / "rag-audit.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
