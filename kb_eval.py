"""FAQ retrieval accuracy by language, measured with the search alone (no model).

For each language, the two FAQ test questions are searched against the whole index and
the top hit is compared with the expected FAQ entry. This isolates the retrieval step.
In the real agent the model is told to search in English, which avoids most misses.
"""
from __future__ import annotations

from bhashadesk.kb import KnowledgeBase
from bhashadesk.langs import load_languages

QUESTIONS = [("faq_refund_time", "FAQ-2"), ("faq_cod", "FAQ-5")]


def retrieval_by_language() -> dict[str, dict]:
    kb = KnowledgeBase()
    out: dict[str, dict] = {}
    for code, info in load_languages().items():
        phrases = info.get("eval")
        if not phrases:
            continue
        hits = 0
        for key, expected in QUESTIONS:
            results = kb.search(phrases[key])
            hits += bool(results and results[0]["id"] == expected)
        out[code] = {"top1": hits, "total": len(QUESTIONS)}
    return out


if __name__ == "__main__":
    for code, r in retrieval_by_language().items():
        print(f"{code:7} {r['top1']}/{r['total']}")
