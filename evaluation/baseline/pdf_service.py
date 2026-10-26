import re

import pymupdf


def render_page(path, page_number: int) -> bytes:
    with pymupdf.open(path) as pdf:
        if not 1 <= page_number <= len(pdf):
            raise ValueError("Page not found")
        page = pdf[page_number - 1]
        scale = min(1.4, 1800 / max(page.rect.width, page.rect.height, 1))
        return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")


def extract(data: bytes, max_pages: int):
    try:
        pdf = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ValueError("Malformed PDF") from exc
    with pdf:
        if pdf.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported")
        if not 0 < len(pdf) <= max_pages:
            raise ValueError(f"PDF must contain 1–{max_pages} pages")
        pages = [re.sub(r"\s+", " ", page.get_text()).strip() for page in pdf]
    if not any(pages):
        raise ValueError("No extractable text. Scanned PDFs require OCR.")
    return pages
