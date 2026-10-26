"""Offline labeled retrieval evaluation using real Chroma and deterministic test embeddings.
This measures plumbing/lexical fixture retrieval, NOT production semantic or LLM quality.
"""

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "tests"))
from app.core.config import Settings
from app.services.embedding_service import Embeddings
from app.services.llm_service import LLM
from app.services.rag_service import ask
from app.services.vector_store import VectorStore
from test_workflows import TestEmbeddings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--real",
        action="store_true",
        help="Use configured embeddings and LLM; downloads weights if needed",
    )
    args = parser.parse_args()
    settings = Settings(_env_file=ROOT / "backend" / ".env") if args.real else None
    data = json.loads((Path(__file__).parent / "dataset.json").read_text())
    scores = []
    started = time.perf_counter()
    (ROOT / "data").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "data", ignore_cleanup_errors=True) as tmp:
        store = VectorStore(
            tmp, Embeddings(settings.embedding_model) if settings else TestEmbeddings()
        )
        for name, pages in data["documents"].items():
            store.add(
                SimpleNamespace(id=name, workspace_id="evaluation", filename=name + ".pdf"),
                [{"text": text, "page": i, "chunk_id": str(i)} for i, text in enumerate(pages, 1)],
            )
        for case in data["cases"]:
            hits = store.search(case["question"], "evaluation", list(data["documents"]), 3)
            threshold = settings.relevance_threshold if settings else 0.15
            predicted = [
                f"{h['document_id']}:{h['page']}" for h in hits if h["similarity"] >= threshold
            ]
            expected = set(case["relevant"])
            correct = len(set(predicted) & expected)
            scores.append(
                {
                    "id": case["id"],
                    "precision_at_3": correct / 3,
                    "recall_at_3": correct / len(expected) if expected else None,
                    "mrr": next((1 / (i + 1) for i, x in enumerate(predicted) if x in expected), 0),
                    "insufficient_match": (not predicted) == (not expected),
                    "retrieved": predicted,
                }
            )
            if settings:
                scores[-1]["generated_response"] = ask(
                    case["question"],
                    "evaluation",
                    list(data["documents"]),
                    store,
                    LLM(settings),
                    settings,
                )
    report = {
        "mode": "configured embeddings and real LLM; review answers manually"
        if settings
        else "offline lexical fixture; no real LLM",
        "cases": scores,
        "mean_precision_at_3": sum(c["precision_at_3"] for c in scores) / len(scores),
        "mean_recall_at_3": sum(c["recall_at_3"] for c in scores if c["recall_at_3"] is not None)
        / sum(c["recall_at_3"] is not None for c in scores),
        "mean_reciprocal_rank": sum(c["mrr"] for c in scores) / len(scores),
        "empty_retrieval_match_rate": sum(c["insufficient_match"] for c in scores) / len(scores),
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "citation_faithfulness": "not evaluated: requires human review",
        "answer_correctness": "not evaluated: requires real model and human reference review",
        "token_usage": None,
    }
    path = Path(__file__).parent / ("results-real.json" if settings else "results.json")
    path.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
