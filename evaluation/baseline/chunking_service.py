import hashlib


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
                boundary = text.rfind(" ", start + size // 2, end)
                if boundary > start:
                    end = boundary
            part = text[start:end].strip()
            digest = hashlib.sha256(part.encode()).hexdigest()
            if part and digest not in seen:
                seen.add(digest)
                result.append({"text": part, "page": page, "chunk_id": f"p{page}-{start}"})
            if end == len(text):
                break
            start = max(start + 1, end - overlap)
    return result
