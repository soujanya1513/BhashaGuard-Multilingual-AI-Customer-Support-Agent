"""Small retrieval index over the FAQ.

Character n-grams (2 to 4) with TF-IDF and cosine similarity. It has no dependencies,
works for English, Devanagari and Telugu script, and needs no model download.
Romanised Hindi or Telugu will match poorly, so the agent is told to rewrite the
query in English before searching.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

from .data import FAQ


def _grams(text: str) -> Counter:
    text = unicodedata.normalize("NFC", text.lower())
    out: Counter = Counter()
    for word in re.split(r"[\s,.;:!?()\[\]\"'।]+", text):
        if not word:
            continue
        padded = f" {word} "
        for n in (2, 3, 4):
            for i in range(len(padded) - n + 1):
                out[padded[i : i + n]] += 1
    return out


class KnowledgeBase:
    def __init__(self, faq: dict[str, dict[str, str]] | None = None):
        faq = faq or FAQ
        self.entries: list[tuple[str, str, Counter]] = []  # (doc id, text, grams)
        for doc_id, variants in faq.items():
            for text in variants.values():
                self.entries.append((doc_id, text, _grams(text)))
        n = len(self.entries)
        df: Counter = Counter()
        for _, _, g in self.entries:
            df.update(g.keys())
        self.idf = {k: math.log((1 + n) / (1 + v)) + 1 for k, v in df.items()}
        self.vectors = [self._vec(g) for _, _, g in self.entries]

    def _vec(self, grams: Counter) -> dict[str, float]:
        vec = {k: (1 + math.log(c)) * self.idf.get(k, 1.0) for k, c in grams.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {k: v / norm for k, v in vec.items()}

    def search(self, query: str, k: int = 3, min_score: float = 0.08) -> list[dict]:
        qv = self._vec(_grams(query))
        best: dict[str, tuple[float, str]] = {}
        for (doc_id, text, _), vec in zip(self.entries, self.vectors):
            score = sum(w * vec.get(g, 0.0) for g, w in qv.items())
            if score > best.get(doc_id, (0.0, ""))[0]:
                best[doc_id] = (score, text)
        ranked = sorted(best.items(), key=lambda kv: kv[1][0], reverse=True)
        return [
            {"id": doc_id, "text": text, "score": round(score, 3)}
            for doc_id, (score, text) in ranked[:k]
            if score >= min_score
        ]
