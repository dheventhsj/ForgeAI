"""Dependency-light BM25 plus character n-gram retrieval with stable source references."""

from __future__ import annotations

import math
import re
from collections import Counter

from forgeai.ingestion import Chunk

TOKEN_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)


def tokens(text: str) -> list[str]:
    return [t.lower() for t in TOKEN_RE.findall(text)]


def _grams(text: str) -> set[str]:
    normalized = " " + " ".join(tokens(text)) + " "
    return {normalized[i : i + 3] for i in range(max(0, len(normalized) - 2))}


class HybridRetriever:
    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks
        self.docs = [Counter(tokens(c.text)) for c in chunks]
        self.avg_len = sum(sum(d.values()) for d in self.docs) / max(1, len(self.docs))
        self.df = Counter(term for doc in self.docs for term in doc)
        self.grams = [_grams(c.text) for c in chunks]

    def search(self, query: str, top_k: int = 4) -> list[tuple[Chunk, float]]:
        qt = tokens(query)
        if not self.chunks or not qt:
            return []
        qg = _grams(query)
        scored = []
        n = len(self.docs)
        for i, (chunk, frequencies) in enumerate(zip(self.chunks, self.docs)):
            length = sum(frequencies.values()) or 1
            bm25 = 0.0
            for term in set(qt):
                tf = frequencies[term]
                if tf:
                    idf = math.log(1 + (n - self.df[term] + 0.5) / (self.df[term] + 0.5))
                    bm25 += idf * (tf * 2.2) / (tf + 1.2 * (0.25 + 0.75 * length / max(1, self.avg_len)))
            overlap = len(qg & self.grams[i]) / max(1, len(qg | self.grams[i]))
            score = bm25 / max(1.0, len(set(qt)) ** 0.5) + overlap * 1.5
            scored.append((chunk, score))
        return sorted(scored, key=lambda row: row[1], reverse=True)[:top_k]

