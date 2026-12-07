"""Knowledge-base retrieval for agent assist and the self-service bot.

TF-IDF over title (boosted), tags and content with cosine similarity. The
index is rebuilt whenever an article changes, which at knowledge-base sizes
(hundreds of articles) takes milliseconds.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


@dataclass(frozen=True)
class Doc:
    id: str
    title: str
    category: str
    content: str
    tags: tuple[str, ...] = ()


class KnowledgeIndex:
    def __init__(self) -> None:
        self._docs: list[Doc] = []
        self._vectorizer: TfidfVectorizer | None = None
        self._matrix = None
        self._lock = threading.Lock()

    def rebuild(self, docs: list[Doc]) -> None:
        with self._lock:
            self._docs = list(docs)
            if not docs:
                self._vectorizer, self._matrix = None, None
                return
            corpus = [f"{d.title} {d.title} {' '.join(d.tags)} {d.category} {d.content}" for d in docs]
            vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")
            self._matrix = vec.fit_transform(corpus)
            self._vectorizer = vec

    def __len__(self) -> int:
        return len(self._docs)

    def search(self, query: str, k: int = 3, min_score: float = 0.1) -> list[tuple[Doc, float]]:
        with self._lock:
            if not self._vectorizer or not query.strip():
                return []
            sims = cosine_similarity(self._vectorizer.transform([query]), self._matrix)[0]
            ranked = sims.argsort()[::-1][:k]
            return [(self._docs[i], round(float(sims[i]), 4)) for i in ranked if sims[i] >= min_score]


index = KnowledgeIndex()
