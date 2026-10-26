import re

REFERENTIAL = re.compile(
    r"\b(it|its|they|their|them|this|that|these|those|former|latter|above|same)\b|^\s*(and|also|what about|how about)\b",
    re.I,
)


def retrieval_query(question: str, previous_questions: list[str]) -> str:
    """Keep standalone questions focused; keep the current turn first for anaphoric queries.

    This is a conservative rule, not semantic coreference resolution. Only user
    questions can supply history. Generated answers never become retrieval evidence.
    """
    question = question.strip()
    if not previous_questions or not REFERENTIAL.search(question):
        return question
    return question + "\nPrevious user question: " + previous_questions[-1][:1000]
