"""Find the chunks that answer a question (Module 20): keyword search, vector search, and both together."""
import math
import os
from collections import Counter

import numpy as np

from app.llm.chunking import Chunk
from app.llm.client import words


class KeywordIndex:
    """BM25: the classic keyword ranking. Rare words that appear in a chunk count most (given)."""

    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75):
        self.ids = [c.id for c in chunks]
        self.docs = [Counter(words(c.text)) for c in chunks]
        self.lengths = [sum(d.values()) for d in self.docs]
        self.avg = sum(self.lengths) / len(self.lengths)
        df = Counter(w for d in self.docs for w in d)
        n = len(self.docs)
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}
        self.k1, self.b = k1, b

    def search(self, query: str, k: int = 8) -> list[tuple[str, float]]:
        q = words(query)
        scores = []
        for cid, d, length in zip(self.ids, self.docs, self.lengths):
            s = sum(self.idf.get(w, 0) * d[w] * (self.k1 + 1) / (d[w] + self.k1 * (1 - self.b + self.b * length / self.avg))
                    for w in q if w in d)
            scores.append((cid, round(s, 4)))
        return sorted(scores, key=lambda p: (-p[1], p[0]))[:k]


class VectorIndex:
    """Dense vectors: each chunk becomes a list of numbers; similar meaning, nearby vectors (given).

    EMBED_PROVIDER=local (default): TF-IDF + SVD (latent semantic analysis), no network, no key.
    EMBED_PROVIDER=openai: an OpenAI-compatible embeddings endpoint (EMBED_MODEL, LLM_BASE_URL),
    for example Ollama's nomic-embed-text.
    """

    def __init__(self, chunks: list[Chunk], *, local_only: bool = False):
        self.ids = [c.id for c in chunks]
        self.provider = "local" if local_only else os.environ.get("EMBED_PROVIDER", "local")
        texts = [c.text for c in chunks]
        if self.provider == "openai":
            from openai import OpenAI
            self.client = OpenAI(base_url=os.environ.get("LLM_BASE_URL") or None,
                                 api_key=os.environ.get("OPENAI_API_KEY") or "not-needed-locally")
            self.model = os.environ["EMBED_MODEL"]
            self.matrix = self._embed(texts)
        else:
            from sklearn.decomposition import TruncatedSVD
            from sklearn.feature_extraction.text import TfidfVectorizer
            self.tfidf = TfidfVectorizer(tokenizer=words, token_pattern=None, lowercase=False)
            sparse = self.tfidf.fit_transform(texts)
            self.svd = TruncatedSVD(n_components=min(48, len(texts) - 1), random_state=0).fit(sparse)
            self.matrix = self._normalise(self.svd.transform(sparse))

    @staticmethod
    def _normalise(m: np.ndarray) -> np.ndarray:
        norms = np.linalg.norm(m, axis=1, keepdims=True)
        return m / np.where(norms == 0, 1, norms)

    def _embed(self, texts: list[str]) -> np.ndarray:
        data = self.client.embeddings.create(model=self.model, input=texts).data
        return self._normalise(np.array([d.embedding for d in data]))

    def vector(self, text: str) -> np.ndarray:
        if self.provider == "openai":
            return self._embed([text])[0]
        return self._normalise(self.svd.transform(self.tfidf.transform([text])))[0]

    def search(self, query: str, k: int = 8) -> list[tuple[str, float]]:
        sims = self.matrix @ self.vector(query)
        order = sorted(range(len(self.ids)), key=lambda i: (-sims[i], self.ids[i]))[:k]
        return [(self.ids[i], round(float(sims[i]), 4)) for i in order]


def hybrid(keyword: list[tuple[str, float]], vector: list[tuple[str, float]], k: int = 3, c: int = 60) -> list[tuple[str, float]]:
    """Reciprocal rank fusion: each list gives a chunk 1 / (c + rank), rank counting from 1. Add, sort, keep k."""
    # TODO 2: scores = {}; for each list, for rank, (chunk_id, _) in enumerate(list, start=1):
    #     scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (c + rank)
    #   return the k best as (chunk_id, round(score, 4)), highest first; equal scores in chunk_id order.
    scores: dict[str, float] = {}
    for ranking in (keyword, vector):
        for rank, (cid, _) in enumerate(ranking, start=1):
            scores[cid] = scores.get(cid, 0) + 1 / (c + rank)
    return [(cid, round(s, 4)) for cid, s in sorted(scores.items(), key=lambda p: (-p[1], p[0]))[:k]]


def rerank(query: str, chunks: list[Chunk]) -> list[Chunk]:
    """A second, closer look at the few candidates: how many of the question's words each one covers (given).

    Production systems often use a cross-encoder model or an LLM here; the idea is the same.
    """
    q = set(words(query))
    return sorted(chunks, key=lambda ch: -len(q & set(words(ch.text))))   # stable: ties keep the fused order


class Retriever:
    """Keyword + vector search, fused, then reranked (given)."""

    def __init__(self, chunks: list[Chunk], *, local_only: bool = False):
        self.by_id = {c.id: c for c in chunks}
        self.keyword, self.vector = KeywordIndex(chunks), VectorIndex(chunks, local_only=local_only)

    def search(self, query: str, k: int = 3, pool: int = 8) -> list[Chunk]:
        fused = hybrid(self.keyword.search(query, pool), self.vector.search(query, pool), k=pool)
        return rerank(query, [self.by_id[cid] for cid, _ in fused])[:k]
