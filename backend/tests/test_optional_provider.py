import os
from pathlib import Path

import pytest


@pytest.mark.skipif(os.getenv("RUN_LLM_TESTS") != "1", reason="Opt-in real configured LLM test")
def test_real_provider():
    from app.core.config import Settings
    from app.services.citation_service import validate_answer
    from app.services.llm_service import LLM

    sources = [{"source_id": "S1", "text": "The budget is 42 million dollars."}]
    answer = LLM(Settings(_env_file=Path(__file__).resolve().parents[1] / ".env")).answer(
        "What is the budget?", sources
    )
    checked, citations = validate_answer(answer, sources)
    assert "42" in checked and citations
