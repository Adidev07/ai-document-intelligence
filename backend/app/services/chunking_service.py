import hashlib
import re

SENTENCE_END = re.compile(r'[.!?](?:["\u201d\u2019\)]*)\s+|\n\s*\n')


def chunk_pages(pages: list[str], size: int, overlap: int):
    if size <= overlap or overlap < 0:
        raise ValueError("Invalid chunk limits")
    seen = set()
    result = []
    for page, text in enumerate(pages, 1):
        start = 0
        while start < len(text):
            end = min(start + size, len(text))
            if end < len(text):
                boundaries = [
                    m.end()
                    for m in SENTENCE_END.finditer(text, start, end)
                    if m.end() >= start + size // 2
                ]
                if boundaries:
                    end = boundaries[-1]
                else:
                    boundaries = [
                        m.start()
                        for m in re.finditer(r"\s+", text[start:end])
                        if m.start() >= size // 2
                    ]
                    if boundaries:
                        end = start + boundaries[-1]
            part = text[start:end].strip()
            digest = hashlib.sha256(part.encode()).hexdigest()
            if part and digest not in seen:
                seen.add(digest)
                left = start + len(text[start:end]) - len(text[start:end].lstrip())
                result.append(
                    {
                        "text": part,
                        "page": page,
                        "chunk_id": f"p{page}-{left}",
                        "start": left,
                        "end": left + len(part),
                    }
                )
            if end == len(text):
                break
            start = max(start + 1, end - overlap)
            # Do not start overlap in the middle of a word. Long words still make progress.
            while (
                start < end
                and start > 0
                and not text[start - 1].isspace()
                and not text[start].isspace()
            ):
                start += 1
            while start < len(text) and text[start].isspace():
                start += 1
    return result
