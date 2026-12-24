"""Embeddings service supporting Google Gemini embeddings, HuggingFace SentenceTransformers, and deterministic fallback."""

import hashlib
import math
import re
from threading import Lock
import requests


class _HashedTrigramEmbedder:
    """Deterministic pure-Python normalized vector embedder used in offline/restricted environments."""

    dim = 384

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.dim
            cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
            tokens = cleaned.split()
            features = list(tokens)
            for tok in tokens:
                if len(tok) >= 3:
                    features.extend(tok[i : i + 3] for i in range(len(tok) - 2))
            for feat in features:
                digest = hashlib.sha256(feat.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:4], "little") % self.dim
                sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


class EmbeddingService:
    """Manages Gemini text-embedding-004, SentenceTransformer, and pure-Python vector fallback."""

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        local_only: bool = False,
        gemini_api_key: str = "",
        gemini_embedding_model: str = "text-embedding-004",
    ):
        self.model_name = model_name
        self.local_only = local_only
        self.gemini_api_key = (gemini_api_key or "").strip()
        self.gemini_embedding_model = gemini_embedding_model or "text-embedding-004"
        self._model = None
        self._fallback = _HashedTrigramEmbedder()
        self._backend = "uninitialized"
        self._lock = Lock()

    def _has_valid_gemini_key(self) -> bool:
        key = self.gemini_api_key
        if not key or "your_gemini_api_key" in key.lower() or key.lower().startswith("changeme"):
            return False
        return len(key) >= 16

    @property
    def backend_name(self) -> str:
        self._ensure_loaded()
        return self._backend

    def _ensure_loaded(self) -> None:
        if self._backend != "uninitialized":
            return
        with self._lock:
            if self._backend != "uninitialized":
                return
            if not self.local_only and self._has_valid_gemini_key():
                # Verify Gemini embedding endpoint once cleanly
                test_vec = self._embed_with_gemini(["HAYA MART"])
                if test_vec is not None:
                    self._backend = f"gemini:{self.gemini_embedding_model}"
                    return
            try:
                import torch  # noqa: F401
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(
                    self.model_name, local_files_only=self.local_only
                )
                self._backend = f"sentence-transformers:{self.model_name}"
            except Exception:
                self._model = None
                self._backend = "hashed-trigram-fallback"

    def _embed_with_gemini(self, texts: list[str]) -> list[list[float]] | None:
        if not self._has_valid_gemini_key() or not texts:
            return None
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.gemini_embedding_model}:batchEmbedContents"
            requests_payload = [
                {
                    "model": f"models/{self.gemini_embedding_model}",
                    "content": {"parts": [{"text": t[:2000]}]},
                }
                for t in texts
            ]
            # Gemini batchEmbedContents supports up to 100 items per call
            all_vecs: list[list[float]] = []
            for start in range(0, len(requests_payload), 50):
                batch = requests_payload[start : start + 50]
                resp = requests.post(
                    url,
                    params={"key": self.gemini_api_key},
                    json={"requests": batch},
                    timeout=3,
                )
                if resp.status_code != 200:
                    return None
                embeddings = resp.json().get("embeddings", [])
                if len(embeddings) != len(batch):
                    return None
                all_vecs.extend(e["values"] for e in embeddings)
            return all_vecs
        except Exception:
            return None

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self._ensure_loaded()
        if self._backend.startswith("gemini:"):
            vecs = self._embed_with_gemini(texts)
            if vecs is not None:
                return vecs
        if self._model is not None:
            vectors = self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            return [v.tolist() for v in vectors]
        return self._fallback.embed(texts)

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]
