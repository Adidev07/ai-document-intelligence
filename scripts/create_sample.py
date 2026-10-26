from pathlib import Path

import pymupdf

target = Path(__file__).resolve().parents[1] / "data" / "sample-security-report.pdf"
target.parent.mkdir(exist_ok=True)
with pymupdf.open() as pdf:
    pages = [
        "SECURITY REVIEW 2026\n\nRecommendations\n\nRequire multi-factor authentication for all administrators.\nConduct quarterly security audits.\nEnable real-time threat monitoring.\n\nThis is a fictional sample document for testing.",
        "SECURITY REVIEW 2026\n\nBudget and timeline\n\nThe approved security budget is 42 million dollars.\nThe review date is June 15, 2026.\n\nThe document contains no vendor selection or revenue forecasts.",
    ]
    for text in pages:
        page = pdf.new_page()
        page.insert_text((65, 80), text, fontsize=13)
    pdf.save(target)
print(target)
