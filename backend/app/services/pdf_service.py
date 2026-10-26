import re

import pymupdf


class PDFValidationError(ValueError):
    pass


def render_page(path, page_number: int) -> bytes:
    with pymupdf.open(path) as pdf:
        if not 1 <= page_number <= len(pdf):
            raise ValueError("Page not found")
        page = pdf[page_number - 1]
        scale = min(1.4, 1800 / max(page.rect.width, page.rect.height, 1))
        return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")


def extract(
    data: bytes, max_pages: int, max_text_chars: int = 2_000_000, max_page_chars: int = 100_000
):
    try:
        pdf = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise PDFValidationError("Malformed PDF") from exc
    with pdf:
        if pdf.is_encrypted:
            raise PDFValidationError("Encrypted PDFs are not supported")
        if not 0 < len(pdf) <= max_pages:
            raise PDFValidationError(f"PDF must contain 1–{max_pages} pages")
        # Preserve line/paragraph structure; sort simple layouts by physical position.
        # Complex multi-column reading order still requires layout-specific evaluation.
        pages = []
        total = 0
        for page in pdf:
            text = normalize_text(page.get_text(sort=True))
            total += len(text)
            if len(text) > max_page_chars or total > max_text_chars:
                raise PDFValidationError(
                    "Extracted text exceeds configured processing limits. Split this PDF into smaller documents."
                )
            pages.append(text)
    if not any(pages):
        raise PDFValidationError("No extractable text. Scanned PDFs require OCR.")
    return pages


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00ad", "")
    lines = [re.sub(r"[^\S\n]+", " ", line).strip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
