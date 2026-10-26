import hashlib


class VectorStore:
    def __init__(self, path, embeddings):
        import chromadb

        self.embeddings = embeddings
        name = "chunks-" + hashlib.sha256(embeddings.name.encode()).hexdigest()[:16]
        self.client = chromadb.PersistentClient(path=path)
        self.collection = self.client.get_or_create_collection(
            name, metadata={"hnsw:space": "cosine"}, embedding_function=None
        )

    def delete(self, document_id):
        # Also remove historical model versions when deleting or rebuilding a document.
        for collection in self.client.list_collections():
            name = collection.name if hasattr(collection, "name") else collection
            if name.startswith("chunks-"):
                self.client.get_collection(name, embedding_function=None).delete(
                    where={"document_id": document_id}
                )

    def add(self, doc, chunks):
        for start in range(0, len(chunks), 64):
            self._add_batch(doc, chunks[start : start + 64])

    def _add_batch(self, doc, chunks):
        self.collection.upsert(
            ids=[doc.id + "-" + c["chunk_id"] for c in chunks],
            documents=[c["text"] for c in chunks],
            embeddings=self.embeddings.encode([c["text"] for c in chunks]),
            metadatas=[
                {
                    "workspace_id": doc.workspace_id,
                    "document_id": doc.id,
                    "filename": doc.filename,
                    "page": c["page"],
                    "chunk_id": c["chunk_id"],
                    **{key: c[key] for key in ("start", "end") if key in c},
                }
                for c in chunks
            ],
        )

    def search(self, question, workspace, document_ids, k):
        if not document_ids or not self.collection.count():
            return []
        result = self.collection.query(
            query_embeddings=self.embeddings.encode([question]),
            n_results=min(k, self.collection.count()),
            where={"$and": [{"workspace_id": workspace}, {"document_id": {"$in": document_ids}}]},
            include=["documents", "metadatas", "distances"],
        )
        return [
            dict(m, text=t, similarity=float(1 - d))
            for m, t, d in zip(
                result["metadatas"][0], result["documents"][0], result["distances"][0], strict=True
            )
        ]
