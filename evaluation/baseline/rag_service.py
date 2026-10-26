from .citation_service import INSUFFICIENT, validate_answer


def ask(question, workspace, ids, store, llm, settings):
    hits = store.search(question, workspace, ids, settings.retrieval_top_k)
    sources = []
    remaining = settings.context_chars
    for hit in hits:
        if hit["similarity"] < settings.relevance_threshold or remaining <= 0:
            continue
        hit = dict(hit, text=hit["text"][:remaining], source_id=f"S{len(sources) + 1}")
        remaining -= len(hit["text"])
        sources.append(hit)
    if not sources:
        return {
            "answer": INSUFFICIENT,
            "citations": [],
            "sources": [],
            "insufficient_evidence": True,
        }
    answer, citations = validate_answer(llm.answer(question, sources), sources)
    return {
        "answer": answer,
        "citations": citations,
        "sources": sources,
        "insufficient_evidence": not bool(citations),
    }
