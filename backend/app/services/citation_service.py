import re

INSUFFICIENT = "I could not find sufficient evidence in the uploaded documents."


def validate_answer(answer, sources):
    if not isinstance(answer, str):
        return INSUFFICIENT, []
    ids = set(re.findall(r"\[(S\d+)\]", answer))
    known = {s["source_id"]: s for s in sources}
    if not ids or not ids <= known.keys():
        return INSUFFICIENT, []
    return answer, [known[key] for key in known if key in ids]


def citation_status(answer, sources):
    if not isinstance(answer, str):
        return "invalid_answer_format"
    ids = set(re.findall(r"\[(S\d+)\]", answer))
    if not ids:
        return "model_refusal" if INSUFFICIENT in answer else "missing_citations"
    if not ids <= {s["source_id"] for s in sources}:
        return "unknown_source_ids"
    return "citation_ids_valid"
