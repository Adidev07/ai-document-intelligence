# How this RAG pipeline works

RAG retrieves evidence at question time and supplies it to a language model. Uploading a PDF does not train or fine-tune this model. DocPilot keeps the document text, vectors and source metadata outside the LLM.

## Embeddings and vector similarity

The configured Sentence Transformers model maps text to a vector: `e(text) ∈ R^384` for the verified MiniLM model. The dimensions are learned features, not named fields such as “budget” or “security.” Related language often points in similar directions, but a close vector is not proof that a passage answers a question or that its claims are true.

The service asks for L2 normalization:

```text
||x||₂ = sqrt(sum(xᵢ²))
x̂ = x / ||x||₂
cosine(q, d) = (q · d) / (||q||₂ ||d||₂)
             = q̂ · d̂                 for unit vectors
Chroma cosine distance = 1 - cosine similarity
application similarity = 1 - returned distance
```

For a two-dimensional illustration, `q=(1,0)` and `d=(0.8,0.6)` are unit vectors. Their dot product is 0.8 and cosine distance is 0.2. This says their directions are close; it does **not** mean an 80% probability of a correct answer. This illustration is not an actual MiniLM output. Cosine can range from -1 to 1.

Indexing and querying must use the same model and preprocessing conventions. Equal vector dimensions alone do not imply compatible embedding spaces. DocPilot validates finite/nonzero vectors and batch shape, and separates collections by a hash of the configured model name. Weight revision pinning remains future work. The real-model audit also compares approximate search with exhaustive cosine ranking; perfect overlap on this tiny fixture is not a large-corpus ANN guarantee.

## Why chunks overlap

The default maximum chunk size is **1000 characters**, with a target **150-character overlap**. These are not token counts. The chunker prefers sentence/paragraph ends in the latter half of the window, falls back to whitespace, and aligns the next start to a word boundary. Actual size and overlap therefore vary.

```text
Page text:     [ introduction ... recovery requirement ... retention rule ]
Chunk A:      [ introduction ... recovery requirement ]
Chunk B:                         [ recovery requirement ... retention rule ]
                                  < shared context >
```

Overlap gives a boundary fact another chance to stay intact in one retrievable passage. It costs extra vectors, repeated context and potentially lower diversity. It does not guarantee that every long fact fits. Chunks never cross pages, so a sentence spanning pages cannot occur in a single chunk. Exact duplicate text is indexed once per document and attributed to its first occurrence.

In the six-question controlled audit, full-span recall improved from **0.80 to 1.00**, while coarse page precision regressed from **0.2333 to 0.2000**. The chunking-only ablation recovered the missing span. Chunk size, overlap setting, model, k and threshold stayed fixed; the gain came from boundary handling. This is a small synthetic result, not evidence that overlap always improves retrieval.

## From question to generated answer

1. **Resolve scope.** Validate the workspace, conversation and selected indexed document IDs in SQLite. At most 50 documents are allowed per question. Workspace selection is not user authorization.
2. **Build the retrieval query.** An explicit question uses its own text. A conservative referential-query rule can append limited prior user-question context. Placing the current question first avoids losing it to embedding-tokenizer truncation. Previous assistant text is never evidence.
3. **Search.** Embed the query and ask Chroma for up to five nearest chunks, filtered by both workspace and selected document IDs. No BM25 hybrid search or reranker is implemented.
4. **Assemble evidence.** Keep scores at or above the unchanged **0.30** cosine cutoff, deduplicate, and assign stable labels within this response (`S1`, `S2`, ...). The **12000-character** budget measures serialized source records, including framing. It can keep a whole-sentence prefix or drop a non-fitting passage. It excludes the system prompt/question and is not an exact LLM context-token limit.
5. **Handle no evidence.** Return the standard insufficient-evidence answer without calling a provider. Related but unanswerable passages may still pass the threshold; a nonempty result does not establish answerability.
6. **Generate.** Send system instructions and JSON source records containing IDs, filenames, pages and excerpts to Ollama or a configured compatible HTTP endpoint. Temperature is zero; default output limit is 800 tokens, timeout 120 seconds. These settings do not guarantee determinism or truth. The prompt treats PDF content as untrusted data, which is a mitigation rather than a proof against prompt injection.
7. **Validate and persist.** Parse citation identifiers, reject missing or unknown IDs, and attach trusted metadata. Check that selected documents are still indexed before saving the question and response. A deletion during generation returns 409. Success diagnostics report counts and stage timings; stage failures are distinguishable from insufficient evidence.

## What citation validation proves

With supplied sources `{S1, S2}`, the backend accepts identifiers only if the answer contains at least one `[S<number>]` and all parsed identifiers belong to that set. Missing citations or `[S99]` cause a standard insufficient-evidence response. Metadata and page links come from indexed records, not generated page labels. Source labels are local to one answer.

An answer such as “The moon is made of cheese. [S1]” can still pass if S1 exists. The validator does not check entailment, whether every paragraph has a citation, whether a quote is exact, or whether other text invents facts. This limitation is explicitly probed in the audit. Semantic faithfulness requires separately labeling claims against their cited excerpts; no such score is claimed here.

## Evaluation interpretation

For each query with labeled relevant pages `R` and retrieved pages/chunks `H`:

```text
Recall@k = relevant gold pages found / number of gold pages
Audit page precision = chunks on relevant gold pages / retrieved chunks
MRR = mean(1 / rank of first relevant result), or 0 if none
Full-span recall = gold evidence phrases fully present / gold phrases
```

Consult runner definitions for denominators: the real audit uses k=5 and coarse page labels; the older lexical evaluation uses a fixed denominator of 3, even when fewer hits are returned. The real audit divides by the number of returned chunks (five on this corpus), and filtered precision divides by the surviving count. Negative cases contribute zero reciprocal rank and are excluded from recall when there is no gold evidence. Full-span coverage normalizes whitespace. Context-span recall repeats that coverage check after filtering/budgeting. A correct page can still contain a chunk missing the actual requirement, which is why page recall alone hid the boundary defect.

Six synthetic questions, known fixtures and manual labels are a diagnostic suite, not a held-out generalization benchmark. Do not compare the lexical fixture's scores with MiniLM as if only the model differed. No production-scale p95 latency, answer accuracy, citation entailment, token-cost or user-impact metric has been measured. See [evaluation instructions](../evaluation/README.md) and [complete retrieved chunks](rag-audit.md).
