"""Generate fictional portfolio PDFs using the application's existing PyMuPDF dependency."""

import hashlib
import json
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "samples" / "demo"
DOCUMENTS = {
    "approved-security-policy.pdf": [
        (
            "Approved security policy",
            "APPROVED / FICTIONAL DEMO",
            [
                (
                    "Access and monitoring",
                    "Require multi-factor authentication for all administrators. Conduct quarterly security audits. Enable real-time threat monitoring.",
                ),
                (
                    "Recovery requirements",
                    "Maintain encrypted regional backups. Test restoration procedures every quarter. Appoint an independent reviewer for production exercises and retain signed recovery evidence for exactly seven years.",
                ),
            ],
        ),
        (
            "Budget and review date",
            "APPROVED / FICTIONAL DEMO",
            [
                (
                    "Approved allocation",
                    "The approved security budget is 42 million dollars. The review date is June 15, 2026.",
                ),
                (
                    "Scope",
                    "This policy does not identify a selected vendor. It contains no revenue forecast. All organizations, amounts and requirements in this demo pack are fictional.",
                ),
            ],
        ),
    ],
    "proposed-security-revision.pdf": [
        (
            "Proposed security revision",
            "UNAPPROVED / FICTIONAL DEMO",
            [
                (
                    "Proposed changes",
                    "The proposed security budget is 55 million dollars. The proposal recommends monthly audits instead of quarterly audits.",
                ),
                (
                    "Approval status",
                    "This proposal has not been approved. The approved policy budget remains 42 million dollars. Do not interpret this proposal as an approved replacement.",
                ),
            ],
        ),
    ],
    "operations-notes.pdf": [
        (
            "Operations notes",
            "DISTRACTOR / FICTIONAL DEMO",
            [
                (
                    "Marketing",
                    "The marketing budget is 12 million dollars. Campaign planning starts in April.",
                ),
                (
                    "Office operations",
                    "The cafeteria serves seasonal vegetables. Warehouse inventory is counted weekly. The office library contains engineering manuals. These notes do not approve a security budget or select a vendor.",
                ),
            ],
        ),
    ],
}


def generate():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for filename, pages in DOCUMENTS.items():
        with pymupdf.open() as pdf:
            for number, (title, status, sections) in enumerate(pages, 1):
                page = pdf.new_page(width=595, height=842)
                page.draw_rect(pymupdf.Rect(0, 0, 595, 12), color=None, fill=(0.06, 0.57, 0.53))
                page.insert_text(
                    (48, 57), "DOCPILOT / SYNTHETIC DEMO PACK", fontsize=10, color=(0.2, 0.4, 0.42)
                )
                page.insert_text(
                    (48, 104), title, fontsize=23, fontname="hebo", color=(0.06, 0.13, 0.22)
                )
                page.insert_text((48, 132), status, fontsize=10, color=(0.2, 0.4, 0.42))
                top = 190
                for heading, content in sections:
                    page.insert_text((48, top), heading, fontsize=14, fontname="hebo")
                    remaining = page.insert_textbox(
                        pymupdf.Rect(48, top + 22, 547, top + 155),
                        content,
                        fontsize=12,
                        lineheight=1.6,
                    )
                    if remaining < 0:
                        raise ValueError(f"Content overflow: {filename} page {number}")
                    top += 205
                page.draw_line((48, 775), (547, 775), color=(0.8, 0.85, 0.87))
                page.insert_text(
                    (48, 800), f"Fictional portfolio fixture | {number} / {len(pages)}", fontsize=9
                )
            pdf.set_metadata(
                {
                    "title": pages[0][0],
                    "author": "DocPilot synthetic fixtures",
                    "creationDate": "D:20261024000000Z",
                    "modDate": "D:20261024000000Z",
                }
            )
            data = pdf.tobytes(no_new_id=True, garbage=4, deflate=True)
        (OUT / filename).write_bytes(data)
        manifest.append(
            {
                "file": filename,
                "pages": len(pages),
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    generate()
