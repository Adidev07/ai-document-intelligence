"""Read-only evidence inspection for an existing local workspace. No LLM calls.
Pass --output data/... to keep potentially sensitive excerpts out of version control.
"""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.core.config import Settings
from app.services.context_service import assemble_context
from app.services.embedding_service import Embeddings
from app.services.vector_store import VectorStore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--document-id", required=True)
    parser.add_argument("--question", action="append", required=True)
    parser.add_argument(
        "--output", required=True, help="Local path; use ignored data/ for private excerpts"
    )
    args = parser.parse_args()
    settings = Settings(_env_file=ROOT / "backend" / ".env")
    url = make_url(settings.database_url)
    if url.get_backend_name() != "sqlite":
        raise ValueError("This local inspection utility supports SQLite only")
    database = Path(url.database)
    database = database if database.is_absolute() else ROOT / "backend" / database
    with sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True) as db:
        row = db.execute(
            "SELECT id,filename FROM documents WHERE id=? AND workspace_id=? AND status=?",
            (args.document_id, args.workspace, "indexed"),
        ).fetchone()
        if not row:
            raise ValueError("Indexed document not found in the selected workspace")
    vector_path = Path(settings.vector_db_path)
    if not vector_path.is_absolute():
        vector_path = ROOT / "backend" / vector_path
    store = VectorStore(str(vector_path), Embeddings(settings.embedding_model))
    results = []
    for question in args.question:
        hits = store.search(question, args.workspace, [args.document_id], settings.retrieval_top_k)
        sources, counts = assemble_context(
            hits, settings.relevance_threshold, settings.context_chars
        )
        results.append(
            {
                "question": question,
                "raw_hits": hits,
                "context_sources": sources,
                "diagnostics": counts,
            }
        )
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            {
                "document": row[1],
                "threshold": settings.relevance_threshold,
                "model": settings.embedding_model,
                "questions": results,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(output)


if __name__ == "__main__":
    main()
