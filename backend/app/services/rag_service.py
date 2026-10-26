from time import perf_counter

from .citation_service import INSUFFICIENT, citation_status, validate_answer
from .context_service import assemble_context
from .embedding_service import EmbeddingError


class PipelineStageError(RuntimeError):
    def __init__(self, stage, message, diagnostics):
        super().__init__(message)
        self.stage = stage
        self.diagnostics = diagnostics


def ask(question, workspace, ids, store, llm, settings, retrieval_question=None):
    started = perf_counter()
    try:
        hits = store.search(
            retrieval_question or question, workspace, ids, settings.retrieval_top_k
        )
    except EmbeddingError as exc:
        raise PipelineStageError(
            "embeddings", str(exc), {"retrieval_ms": round((perf_counter() - started) * 1000, 2)}
        ) from exc
    except Exception as exc:
        raise PipelineStageError(
            "retrieval",
            "Retrieval failed. Check the embedding model and vector index.",
            {"retrieval_ms": round((perf_counter() - started) * 1000, 2)},
        ) from exc
    retrieval_ms = (perf_counter() - started) * 1000
    sources, counts = assemble_context(hits, settings.relevance_threshold, settings.context_chars)
    diagnostics = {
        "retrieval_ms": round(retrieval_ms, 2),
        "context": counts,
        "validation": "no_evidence",
        "generation_ms": 0.0,
    }
    if not sources:
        return {
            "answer": INSUFFICIENT,
            "citations": [],
            "sources": [],
            "insufficient_evidence": True,
            "diagnostics": diagnostics,
        }
    started = perf_counter()
    try:
        raw_answer = llm.answer(question, sources)
    except Exception as exc:
        diagnostics["generation_ms"] = round((perf_counter() - started) * 1000, 2)
        diagnostics["validation"] = "not_run"
        message = "LLM unavailable. Check provider configuration and backend logs."
        raise PipelineStageError("generation", message, diagnostics) from exc
    diagnostics["generation_ms"] = round((perf_counter() - started) * 1000, 2)
    answer, citations = validate_answer(raw_answer, sources)
    diagnostics["validation"] = citation_status(raw_answer, sources)
    return {
        "answer": answer,
        "citations": citations,
        "sources": sources,
        "insufficient_evidence": not bool(citations),
        "diagnostics": diagnostics,
    }
