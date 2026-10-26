import json
import logging
from datetime import UTC, datetime

from sqlalchemy import select

from ..db.models import Conversation, Message

logger = logging.getLogger(__name__)


def redact_evidence(db, document):
    messages = db.scalars(
        select(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Conversation.workspace_id == document.workspace_id, Message.role == "assistant")
    )
    for message in messages:
        try:
            payload = json.loads(message.content)
        except (ValueError, TypeError):
            continue
        sources = (payload.get("sources") or []) + (payload.get("citations") or [])
        if any(s.get("document_id") == document.id for s in sources if isinstance(s, dict)):
            message.content = json.dumps(
                {
                    "answer": "This answer was removed because a source document was deleted.",
                    "sources": [],
                    "citations": [],
                    "insufficient_evidence": True,
                    "redacted": True,
                }
            )


def finish_delete(db, document, vector, path):
    document.cleanup_attempts += 1
    db.commit()
    try:
        vector.delete(document.id)
        path.unlink(missing_ok=True)
    except Exception as exc:
        logger.error(
            "document_cleanup_failed document_id=%s error_type=%s", document.id, type(exc).__name__
        )
        document.error = "Deletion incomplete. Retry deletion to finish cleanup."
        db.commit()
        return False
    document.status = "deleted"
    document.chunks = 0
    document.progress = 0
    document.error = None
    document.deleted_at = datetime.now(UTC).isoformat()
    db.commit()
    return True
