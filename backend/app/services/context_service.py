import json
import re


def serialize_sources(sources: list[dict]) -> str:
    return json.dumps(
        [
            {
                "source_id": s["source_id"],
                "document_id": s.get("document_id"),
                "filename": s.get("filename"),
                "page": s.get("page"),
                "text": s["text"],
            }
            for s in sources
        ],
        ensure_ascii=False,
    )


def assemble_context(hits: list[dict], threshold: float, budget: int):
    sources = []
    counts = {
        "retrieved": len(hits),
        "below_threshold": 0,
        "budget_dropped": 0,
        "truncated": 0,
        "duplicate_dropped": 0,
    }
    seen = set()
    for hit in hits:
        if hit["similarity"] < threshold:
            counts["below_threshold"] += 1
            continue
        key = (hit["document_id"], hit["page"], hit["text"])
        if key in seen:
            counts["duplicate_dropped"] += 1
            continue
        seen.add(key)
        candidate = dict(hit, source_id=f"S{len(sources) + 1}")
        if len(serialize_sources(sources + [candidate])) > budget:
            # Keep complete sentence/paragraph prefixes only, never invent a fragment.
            ends = [m.end() for m in re.finditer(r"[.!?](?=\s|$)|\n\s*\n", hit["text"])]
            fitted = None
            for end in reversed(ends):
                shortened = dict(candidate, text=hit["text"][:end].rstrip())
                if "start" in shortened:
                    shortened["end"] = shortened["start"] + len(shortened["text"])
                if len(serialize_sources(sources + [shortened])) <= budget:
                    fitted = shortened
                    break
            if fitted is None:
                counts["budget_dropped"] += 1
                continue
            candidate = fitted
            counts["truncated"] += 1
        sources.append(candidate)
    counts["selected"] = len(sources)
    counts["serialized_chars"] = len(serialize_sources(sources)) if sources else 0
    return sources, counts
