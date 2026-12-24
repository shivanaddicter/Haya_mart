"""ChromaDB vector store integration with LangChain text splitting and product sync."""

import json
import math
import os
from threading import Lock
from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.ai.embeddings import EmbeddingService
from app.ai.product_service import fetch_all_active_products, product_to_document_text


class _PersistentJsonVectorFallback:
    """Persistent cosine-similarity fallback if native ChromaDB DLLs are blocked by OS policy."""

    def __init__(self, index_file: str | None = None):
        self._index_file = index_file
        self._docs: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if self._index_file and os.path.exists(self._index_file):
            try:
                with open(self._index_file, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                    if isinstance(data, dict):
                        self._docs = data
            except Exception:
                self._docs = {}

    def _save(self) -> None:
        if not self._index_file:
            return
        os.makedirs(os.path.dirname(self._index_file), exist_ok=True)
        with open(self._index_file, "w", encoding="utf-8") as fh:
            json.dump(self._docs, fh)

    def count(self) -> int:
        return len(self._docs)

    def upsert(self, ids, embeddings, documents, metadatas):
        for i, doc_id in enumerate(ids):
            self._docs[doc_id] = {
                "embedding": embeddings[i],
                "document": documents[i],
                "metadata": metadatas[i],
            }
        self._save()

    def delete(self, where=None):
        if not where or "product_id" not in where:
            return
        pid = where["product_id"]
        to_del = [k for k, v in self._docs.items() if v["metadata"].get("product_id") == pid]
        for k in to_del:
            del self._docs[k]
        if to_del:
            self._save()

    def query(self, query_embeddings, n_results=8):
        if not self._docs:
            return {"documents": [[]], "metadatas": [[]], "distances": [[]]}
        q = query_embeddings[0]
        scored = []
        for entry in self._docs.values():
            e = entry["embedding"]
            dot = sum(a * b for a, b in zip(q, e))
            na = math.sqrt(sum(a * a for a in q)) or 1.0
            nb = math.sqrt(sum(b * b for b in e)) or 1.0
            sim = dot / (na * nb)
            scored.append((1.0 - sim, entry["document"], entry["metadata"]))
        scored.sort(key=lambda x: x[0])
        top = scored[:n_results]
        return {
            "documents": [[t[1] for t in top]],
            "metadatas": [[t[2] for t in top]],
            "distances": [[t[0] for t in top]],
        }


class ProductVectorStore:
    """Synchronizes MySQL product catalog into ChromaDB chunks for semantic RAG retrieval."""

    COLLECTION_NAME = "haya_mart_products"

    def __init__(
        self,
        persist_directory: str,
        embedding_service: EmbeddingService,
        ephemeral: bool = False,
    ):
        self.persist_directory = persist_directory
        self.embedding_service = embedding_service
        self.ephemeral = ephemeral
        self._client = None
        self._collection = None
        self._backend = "uninitialized"
        self._lock = Lock()
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=550,
            chunk_overlap=70,
            separators=["\n\n", "\n", ". ", " ", ""],
        )

    @property
    def backend_name(self) -> str:
        self._ensure_collection()
        return self._backend

    def _ensure_collection(self) -> None:
        if self._collection is not None:
            return
        with self._lock:
            if self._collection is not None:
                return
            try:
                import chromadb

                if self.ephemeral:
                    self._client = chromadb.EphemeralClient()
                    self._backend = "chromadb-ephemeral"
                else:
                    os.makedirs(self.persist_directory, exist_ok=True)
                    self._client = chromadb.PersistentClient(path=self.persist_directory)
                    self._backend = "chromadb-persistent"
                self._collection = self._client.get_or_create_collection(
                    name=self.COLLECTION_NAME,
                    metadata={"hnsw:space": "cosine"},
                )
            except Exception:
                self._client = None
                index_file = None if self.ephemeral else os.path.join(self.persist_directory, "vectors_index.json")
                self._collection = _PersistentJsonVectorFallback(index_file=index_file)
                self._backend = "persistent-cosine-fallback" if not self.ephemeral else "in-memory-cosine-fallback"

    def count(self) -> int:
        self._ensure_collection()
        return int(self._collection.count())

    def _reset_collection(self) -> None:
        self._ensure_collection()
        if self._client is not None:
            try:
                self._client.delete_collection(self.COLLECTION_NAME)
            except Exception:
                pass
            self._collection = self._client.get_or_create_collection(
                name=self.COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )
        else:
            index_file = None if self.ephemeral else os.path.join(self.persist_directory, "vectors_index.json")
            if index_file and os.path.exists(index_file):
                os.remove(index_file)
            self._collection = _PersistentJsonVectorFallback(index_file=index_file)

    def _build_chunks_for_product(self, product) -> tuple[list[str], list[str], list[dict]]:
        full_text = product_to_document_text(product)
        chunks = self._splitter.split_text(full_text) or [full_text]
        ids: list[str] = []
        docs: list[str] = []
        metas: list[dict] = []
        cat_name = product.category.name if product.category else "General"
        for idx, chunk in enumerate(chunks):
            ids.append(f"prod_{product.id}_chunk_{idx}")
            docs.append(chunk)
            metas.append(
                {
                    "product_id": int(product.id),
                    "sku": str(product.sku),
                    "name": str(product.name),
                    "category": str(cat_name),
                    "chunk_index": idx,
                }
            )
        return ids, docs, metas

    def reindex_all_products(self) -> dict:
        """Fetch all active products from MySQL, split into chunks, embed, and store in ChromaDB."""
        self._reset_collection()
        products = fetch_all_active_products()
        all_ids: list[str] = []
        all_docs: list[str] = []
        all_metas: list[dict] = []

        for product in products:
            ids, docs, metas = self._build_chunks_for_product(product)
            all_ids.extend(ids)
            all_docs.extend(docs)
            all_metas.extend(metas)

        if all_docs:
            embeddings = self.embedding_service.embed_documents(all_docs)
            batch_size = 100
            for start in range(0, len(all_docs), batch_size):
                end = start + batch_size
                self._collection.upsert(
                    ids=all_ids[start:end],
                    embeddings=embeddings[start:end],
                    documents=all_docs[start:end],
                    metadatas=all_metas[start:end],
                )

        return {
            "products_indexed": len(products),
            "chunks_indexed": len(all_docs),
            "vector_backend": self._backend,
            "embedding_backend": self.embedding_service.backend_name,
        }

    def upsert_product(self, product) -> None:
        """Synchronize a single product record into ChromaDB after create/update."""
        self._ensure_collection()
        self.delete_product(product.id)
        if not product.is_active:
            return
        ids, docs, metas = self._build_chunks_for_product(product)
        if docs:
            embeddings = self.embedding_service.embed_documents(docs)
            self._collection.upsert(
                ids=ids,
                embeddings=embeddings,
                documents=docs,
                metadatas=metas,
            )

    def delete_product(self, product_id: int) -> None:
        """Remove a product's chunks from ChromaDB."""
        self._ensure_collection()
        try:
            self._collection.delete(where={"product_id": int(product_id)})
        except Exception:
            pass

    def similarity_search(self, query: str, top_k: int = 5) -> list[dict]:
        """Retrieve top distinct product IDs and matching snippets from ChromaDB."""
        self._ensure_collection()
        total_chunks = self.count()
        if total_chunks == 0:
            return []

        q_vec = self.embedding_service.embed_query(query)
        n_results = min(max(top_k * 3, top_k), total_chunks)
        raw = self._collection.query(query_embeddings=[q_vec], n_results=n_results)

        docs = (raw.get("documents") or [[]])[0]
        metas = (raw.get("metadatas") or [[]])[0]
        distances = (raw.get("distances") or [[]])[0]

        seen_ids: set[int] = set()
        matches: list[dict] = []
        for doc, meta, dist in zip(docs, metas, distances):
            pid = meta.get("product_id")
            if pid is None or pid in seen_ids:
                continue
            seen_ids.add(int(pid))
            matches.append(
                {
                    "product_id": int(pid),
                    "snippet": doc,
                    "score": round(max(0.0, 1.0 - float(dist)), 4),
                }
            )
            if len(matches) >= top_k:
                break
        return matches
