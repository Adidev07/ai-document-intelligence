# Frozen pre-audit behavior

These modules preserve extraction, chunking, context assembly, prompting and citation behavior from before the RAG audit. They are evaluation fixtures, not a second application. Formatting changes do not alter their behavior. `audit_pipeline.py` uses the frozen extraction/chunking functions and the documented old context algorithm with the same current production embedding/vector backend for controlled comparisons. Report hashes identify the baseline used in each run.
