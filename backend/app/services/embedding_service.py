import math


class EmbeddingError(RuntimeError):
    pass


class Embeddings:
    def __init__(self, model: str):
        self.name = model
        self.model = None

    def encode(self, texts: list[str]):
        if not texts:
            return []
        try:
            if self.model is None:
                from sentence_transformers import SentenceTransformer

                self.model = SentenceTransformer(self.name)
            vectors = self.model.encode(texts, normalize_embeddings=True).tolist()
            if len(vectors) != len(texts) or not vectors or not vectors[0]:
                raise ValueError("Embedding batch shape mismatch")
            dimension = len(vectors[0])
            for vector in vectors:
                if (
                    len(vector) != dimension
                    or not all(math.isfinite(x) for x in vector)
                    or not any(vector)
                ):
                    raise ValueError("Invalid embedding vector")
            return vectors
        except Exception as exc:
            raise EmbeddingError(
                "Embedding generation failed. Check the local model installation and backend logs."
            ) from exc
