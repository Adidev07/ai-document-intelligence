# Portfolio preparation verification — 26 October 2026

This record separates checks performed during portfolio preparation from the historical engineering review and historical UI capture.

| Check | Observed result | Scope |
|---|---|---|
| Real MiniLM/Chroma audit with `--offline --defaults` | Completed; baseline and improved metric dictionaries and corpus SHA-256 exactly matched the original saved audit | Synthetic three-document, eleven-page, six-query corpus; no LLM answers |
| Portfolio summary generation and `--check` | Passed | Markdown summary matches the saved portfolio audit; raw report hash included |
| Backend `pytest backend/tests -q --basetemp=data/portfolio-verification-26` | **52 passed, 1 skipped**, 31.62 seconds | Generated PDFs, real SQLite/Chroma, lexical test vectors and mocked generation; optional live-LLM test skipped |
| Frontend `node --test tests/*.test.mjs` | **4 passed** | HTTP helper and assistant-evidence redaction; not React/browser E2E |
| TypeScript `tsc -b` and ESLint | Completed without diagnostics | Installed frontend dependencies; no UI code changed for portfolio preparation |
| Ruff check and format check of backend/evaluation/scripts | Passed; 38 files formatted | Includes new sample generator and result summarizer |
| Sample regeneration | All three PDFs and manifest hashes reproduced identically | Four fictional pages; SHA-256 values in `samples/demo/manifest.json` |
| PDF inspection | All four pages rendered and visually inspected during preparation; no clipped content observed | Subsequent regeneration had identical bytes; not a PDF security audit |
| Documentation links | **43** relative links resolved | Root README, samples/evaluation READMEs and docs; remote URLs/anchors not verified |
| Historical screenshot | Image inspected; 1264 × 1188 pixels; JPEG signature | Corrected misleading `.png` extension to `.jpg` without modifying image bytes |
| Fresh browser screenshots | **Not captured** | Browser inventory showed connection errors and browser policy denied tab access; no workaround attempted |
| Live generated-answer demo | **Not verified** | Default provider availability probe returned unreachable; setup/runbook is supplied, not a fabricated success |

Recorded runtimes: Python 3.12.14 and Node v24.22.1 on the local Windows environment. Embedding/package versions are in `evaluation/portfolio-audit-results.json`. Exact weight revision and hardware are not pinned, so timing/bitwise reproducibility across machines is not claimed.

The unchanged application had a successful Vite build during the earlier engineering review; it was not rebuilt for documentation-only portfolio work. See [engineering review](engineering-review.md), [generated stage results](evaluation-results.md), [demo runbook](demo.md), and [screenshot provenance](screenshots.md).
