"""Reproducible stage audit. Real MiniLM + Chroma; no LLM needed or accuracy claims.
Run from project root: .venv/Scripts/python evaluation/audit_pipeline.py
"""

import argparse
import hashlib
import json
import os
import platform
import re
import sys
import tempfile
import time
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace

import httpx
import numpy as np
import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "evaluation")]
from app.core.config import Settings
from app.services import chunking_service, pdf_service
from app.services.citation_service import validate_answer
from app.services.context_service import assemble_context, serialize_sources
from app.services.embedding_service import Embeddings
from app.services.llm_service import build_messages
from app.services.retrieval_service import retrieval_query
from app.services.vector_store import VectorStore
from baseline import chunking_service as old_chunks
from baseline import pdf_service as old_pdf


def canonical(text):
    return re.sub(r"\s+", " ", text).strip()


def make_pdf(pages):
    with pymupdf.open() as pdf:
        for text in pages:
            page = pdf.new_page()
            left = page.insert_textbox(pymupdf.Rect(45, 45, 550, 790), text, fontsize=10)
            if left < 0:
                raise ValueError("Audit fixture does not fit on one page")
        return pdf.tobytes(no_new_id=True)


def corpus():
    filler = "Routine operations are reviewed by the assurance committee during regular planning meetings. "
    fact = (
        "The disaster recovery agreement requires the operations team to maintain encrypted regional backups, "
        "test restoration procedures every quarter, appoint an independent reviewer for all production exercises, "
        "and retain the signed recovery evidence for exactly seven years."
    )
    documents = {
        "policy": [
            filler * 9 + fact + "\n\nAdministrators must use multi-factor authentication.",
            "APPROVED POLICY\n\nThe approved security budget is 42 million dollars.\n\nThe review date is June 15, 2026.",
        ],
        "revision": [
            "PROPOSED REVISION\n\nThe proposed security budget is 55 million dollars.\nAudits are monthly instead of quarterly.\nThis proposal has not been approved."
        ],
        "noise": [
            "The marketing budget is 12 million dollars. Campaign planning starts in April.",
            "Employee travel insurance covers approved flights. Reimbursement receipts are retained for two years.",
            "The cafeteria menu includes coffee, fruit, sandwiches and seasonal vegetables.",
            "Warehouse inventory is counted weekly. Lost boxes are recorded in the logistics ledger.",
            "The vehicle maintenance agreement requires annual brake checks and monthly oil inspections.",
            "The customer support team reviews open requests daily. Escalations go to the service manager.",
            "The software release calendar lists staging deployments on Tuesdays and production deployments on Thursdays.",
            "The office library contains printed engineering manuals and archived newsletters.",
        ],
    }
    cases = [
        {
            "id": "budget",
            "question": "What is the approved security budget?",
            "evidence": [("policy", 2, "The approved security budget is 42 million dollars.")],
        },
        {
            "id": "recovery-boundary",
            "question": "What does the disaster recovery agreement require?",
            "evidence": [("policy", 1, fact)],
        },
        {
            "id": "comparison",
            "question": "Compare approved and proposed security budgets.",
            "evidence": [
                ("policy", 2, "42 million dollars"),
                ("revision", 1, "55 million dollars"),
            ],
        },
        {
            "id": "date",
            "question": "When is the review date?",
            "evidence": [("policy", 2, "June 15, 2026")],
        },
        {
            "id": "absent",
            "question": "Who won the interplanetary chess championship?",
            "evidence": [],
        },
        {
            "id": "false-premise",
            "question": "Why was the proposed 55 million budget already approved?",
            "evidence": [("revision", 1, "This proposal has not been approved.")],
        },
    ]
    return documents, cases, fact


def layout_probe(extractor):
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((40, 200), "SECOND: Budget is 42 million.")
        page.insert_text((40, 50), "FIRST: Security review.")
        data = pdf.tobytes()
    text = extractor(data, 5)[0]
    return {
        "reading_order_correct": text.index("FIRST") < text.index("SECOND"),
        "line_structure_retained": "\n" in text,
        "extracted_text": text,
    }


def baseline_context(hits, threshold, budget):
    sources = []
    for hit in hits:
        if hit["similarity"] < threshold or budget <= 0:
            continue
        sources.append(dict(hit, text=hit["text"][:budget], source_id=f"S{len(sources) + 1}"))
        budget -= len(sources[-1]["text"])
    return sources


def evidence_coverage(sources, evidence):
    if not evidence:
        return None
    return sum(
        any(
            s["document_id"] == doc
            and s["page"] == page
            and canonical(phrase) in canonical(s["text"])
            for s in sources
        )
        for doc, page, phrase in evidence
    ) / len(evidence)


def run_variant(
    name, extractor, chunker, documents, cases, model, settings, tmp, legacy_context=None
):
    start = time.perf_counter()
    store = VectorStore(str(Path(tmp) / name), model)
    extracted, chunks, extraction_expected, extraction_found = {}, [], 0, 0
    for doc, pages in documents.items():
        extracted[doc] = extractor(make_pdf(pages), 10)
        parts = chunker(extracted[doc], settings.chunk_size, settings.chunk_overlap)
        store.add(SimpleNamespace(id=doc, workspace_id="audit", filename=doc + ".pdf"), parts)
        chunks.extend(dict(c, document_id=doc) for c in parts)
        for original, actual in zip(pages, extracted[doc], strict=True):
            for sentence in re.split(r"(?<=[.!?])\s+", original):
                extraction_expected += 1
                extraction_found += canonical(sentence) in canonical(actual)
    indexed = store.collection.get(include=["embeddings"])
    matrix = np.asarray(indexed["embeddings"])
    norms = np.linalg.norm(matrix, axis=1)
    token_lengths = [
        len(model.model.tokenizer(c["text"], truncation=False)["input_ids"]) for c in chunks
    ]
    results = []
    for case in cases:
        hits = store.search(case["question"], "audit", list(documents), settings.retrieval_top_k)
        passed = [h for h in hits if h["similarity"] >= settings.relevance_threshold]
        use_legacy = name == "baseline" if legacy_context is None else legacy_context
        sources = (
            baseline_context(hits, settings.relevance_threshold, settings.context_chars)
            if use_legacy
            else assemble_context(hits, settings.relevance_threshold, settings.context_chars)[0]
        )
        q = np.asarray(model.encode([case["question"]])[0])
        cosine = matrix @ q / (norms * np.linalg.norm(q))
        top = np.argsort(-cosine)[: min(settings.retrieval_top_k, len(matrix))]
        exact_ids = {indexed["ids"][int(i)] for i in top}
        actual_ids = {h["document_id"] + "-" + h["chunk_id"] for h in hits}
        expected_pages = {(d, p) for d, p, _ in case["evidence"]}
        raw_pages = {(h["document_id"], h["page"]) for h in hits}
        results.append(
            {
                "id": case["id"],
                "question": case["question"],
                "expected_evidence": case["evidence"],
                "raw_page_recall_at_k": len(raw_pages & expected_pages) / len(expected_pages)
                if expected_pages
                else None,
                "page_precision_at_k": sum(
                    (h["document_id"], h["page"]) in expected_pages for h in hits
                )
                / len(hits)
                if hits
                else 0,
                "filtered_page_precision": sum(
                    (h["document_id"], h["page"]) in expected_pages for h in passed
                )
                / len(passed)
                if passed
                else 0,
                "page_mrr": next(
                    (
                        1 / (i + 1)
                        for i, h in enumerate(hits)
                        if (h["document_id"], h["page"]) in expected_pages
                    ),
                    0,
                ),
                "raw_evidence_span_recall": evidence_coverage(hits, case["evidence"]),
                "filtered_evidence_span_recall": evidence_coverage(passed, case["evidence"]),
                "context_evidence_span_recall": evidence_coverage(sources, case["evidence"]),
                "ann_exact_top_k_overlap": len(actual_ids & exact_ids) / len(exact_ids),
                "empty_after_threshold": not bool(passed),
                "retrieved": hits,
                "context": sources,
            }
        )
    means = {}
    for metric in [
        "raw_page_recall_at_k",
        "page_precision_at_k",
        "filtered_page_precision",
        "page_mrr",
        "raw_evidence_span_recall",
        "filtered_evidence_span_recall",
        "context_evidence_span_recall",
        "ann_exact_top_k_overlap",
    ]:
        values = [r[metric] for r in results if r[metric] is not None]
        means[metric] = sum(values) / len(values)
    current = "What is the approved security budget?"
    prior = [
        "The cafeteria menu includes coffee, fruit, sandwiches and seasonal vegetables. " * 12
    ] * 2
    old_query = "Previous questions: " + " | ".join(prior) + "\nCurrent question: " + current
    query = old_query if name == "baseline" else retrieval_query(current, prior)
    history_hits = store.search(query, "audit", list(documents), settings.retrieval_top_k)
    encoded_prefix = model.model.tokenizer.decode(
        model.model.tokenizer(query, truncation=True, max_length=model.model.max_seq_length)[
            "input_ids"
        ]
    )
    return {
        "history_probe": {
            "query": query,
            "current_question_survives_tokenization": "approved security budget" in encoded_prefix,
            "gold_page_rank": next(
                (
                    i + 1
                    for i, h in enumerate(history_hits)
                    if h["document_id"] == "policy" and h["page"] == 2
                ),
                None,
            ),
            "retrieved": history_hits,
        },
        "layout_probe": layout_probe(extractor),
        "extraction_sentence_coverage": extraction_found / extraction_expected,
        "chunk_count": len(chunks),
        "chunks": chunks,
        "embedding": {
            "dimension": matrix.shape[1],
            "finite": bool(np.isfinite(matrix).all()),
            "norm_min": float(norms.min()),
            "norm_max": float(norms.max()),
            "max_seq_length": model.model.max_seq_length,
            "token_lengths": token_lengths,
            "silently_truncated_chunk_count": sum(
                n > model.model.max_seq_length for n in token_lengths
            ),
        },
        "metrics": means,
        "cases": results,
        "elapsed_ms": round((time.perf_counter() - start) * 1000),
    }


def context_probe():
    hit = {
        "source_id": "S1",
        "document_id": "policy",
        "filename": "policy.pdf",
        "page": 1,
        "chunk_id": "p1-0",
        "similarity": 0.8,
        "text": "Approved retention is seven years. "
        + "Important qualifications must remain complete and must never be represented as a finished sentence. "
        * 8,
    }
    budget = 260
    before = baseline_context([hit], 0.30, budget)
    after, counts = assemble_context([hit], 0.30, budget)

    def metrics(s, legacy=False):
        context = (
            "\n\n".join(f"[{item['source_id']}] {item['text']}" for item in s)
            if legacy
            else serialize_sources(s)
        )
        return {
            "within_context_budget": len(context) <= budget,
            "complete_sentence_end": bool(s) and s[-1]["text"].endswith((".", "!", "?")),
            "actual_context_chars": len(context),
        }

    return {
        "budget": budget,
        "baseline": metrics(before, legacy=True),
        "improved": metrics(after),
        "diagnostics": counts,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="evaluation/audit-results.json")
    parser.add_argument(
        "--defaults",
        action="store_true",
        help="Use explicit application defaults, ignoring .env and environment overrides for reproducible portfolio runs",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Require cached model weights; never contact Hugging Face",
    )
    args = parser.parse_args()
    if args.offline:
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
    settings = (
        Settings(
            _env_file=None,
            **{
                name: field.get_default(call_default_factory=True)
                for name, field in Settings.model_fields.items()
            },
        )
        if args.defaults
        else Settings(_env_file=ROOT / "backend" / ".env")
    )
    documents, cases, _ = corpus()
    model = Embeddings(settings.embedding_model)
    print("Loading embedding model for the controlled audit...", flush=True)
    model.encode(["Initialize audit embeddings"])
    with tempfile.TemporaryDirectory(dir=ROOT / "data", ignore_cleanup_errors=True) as tmp:
        before = run_variant(
            "baseline",
            old_pdf.extract,
            old_chunks.chunk_pages,
            documents,
            cases,
            model,
            settings,
            tmp,
        )
        after = run_variant(
            "improved",
            pdf_service.extract,
            chunking_service.chunk_pages,
            documents,
            cases,
            model,
            settings,
            tmp,
        )
        ablations = {}
        for label, extractor, chunker, legacy in [
            ("extraction_only", pdf_service.extract, old_chunks.chunk_pages, True),
            ("chunking_only", old_pdf.extract, chunking_service.chunk_pages, True),
            ("context_only", old_pdf.extract, old_chunks.chunk_pages, False),
        ]:
            variant = run_variant(
                label,
                extractor,
                chunker,
                documents,
                cases,
                model,
                settings,
                tmp,
                legacy_context=legacy,
            )
            ablations[label] = {
                "metrics": variant["metrics"],
                "layout_probe": variant["layout_probe"],
                "chunk_count": variant["chunk_count"],
            }
    source = {
        "source_id": "S1",
        "document_id": "revision",
        "filename": "revision.pdf",
        "page": 1,
        "text": "The proposal is not approved.",
    }
    prompt = build_messages("Compare documents", [source])
    provider = {"provider": settings.llm_provider, "real_answers_evaluated": False}
    if settings.llm_provider == "ollama":
        try:
            response = httpx.get(settings.llm_base_url.rstrip("/") + "/api/tags", timeout=3)
            response.raise_for_status()
            names = [m["name"] for m in response.json().get("models", [])]
            provider.update(
                reachable=True,
                configured_model_installed=any(
                    n == settings.llm_model or n == settings.llm_model + ":latest" for n in names
                ),
            )
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            provider.update(
                reachable=False, failure_stage="generation_provider", error_type=type(exc).__name__
            )
    report = {
        "configuration": {
            "versions": {
                name: version(name)
                for name in [
                    "pymupdf",
                    "chromadb",
                    "sentence-transformers",
                    "transformers",
                    "torch",
                ]
            },
            "python": platform.python_version(),
            "baseline_sha256": {
                path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted((ROOT / "evaluation" / "baseline").glob("*.py"))
            },
            "model": settings.embedding_model,
            "threshold": settings.relevance_threshold,
            "top_k": settings.retrieval_top_k,
            "chunk_size": settings.chunk_size,
            "overlap": settings.chunk_overlap,
            "context_chars": settings.context_chars,
            "corpus_sha256": hashlib.sha256(
                json.dumps(documents, sort_keys=True).encode()
            ).hexdigest(),
        },
        "baseline": before,
        "improved": after,
        "ablations": ablations,
        "context_budget_probe": context_probe(),
        "provider_probe": provider,
        "citation_scope_probe": {
            "unknown_id_rejected": not bool(validate_answer("42 million [S99]", [source])[1]),
            "unsupported_claim_with_known_id_passes_membership": bool(
                validate_answer("The moon is made of cheese. [S1]", [source])[1]
            ),
            "interpretation": "Identifier membership is not semantic entailment. Human/model faithfulness evaluation remains required.",
        },
        "prompt_contract": {
            "document_identity_present": "revision.pdf" in prompt[1]["content"],
            "page_metadata_present": '"page": 1' in prompt[1]["content"],
            "messages": prompt,
        },
        "limitations": [
            "Synthetic labeled corpus, not a held-out production benchmark.",
            "No real LLM invoked: prompting behavior, answer correctness and entailment are not measured.",
            "Page-local chunks cannot supply a single span crossing a page boundary.",
            "Physical sort is not guaranteed reading order for complex columns or tables.",
        ],
    }
    output = ROOT / args.output
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ["configuration", "context_budget_probe"]}, indent=2))
    print("BASELINE", before["metrics"], before["embedding"])
    print("IMPROVED", after["metrics"], after["embedding"])
    print("Full retrieved chunks and prompts:", output)


if __name__ == "__main__":
    main()
