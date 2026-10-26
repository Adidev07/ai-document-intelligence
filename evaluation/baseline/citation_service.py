import re

INSUFFICIENT = "I could not find sufficient evidence in the uploaded documents."


def validate_answer(answer, sources):
    ids = set(re.findall(r"\[(S\d+)\]", answer))
    known = {s["source_id"]: s for s in sources}
    if not ids or not ids <= known.keys():
        return INSUFFICIENT, []
    return answer, [known[key] for key in known if key in ids]
