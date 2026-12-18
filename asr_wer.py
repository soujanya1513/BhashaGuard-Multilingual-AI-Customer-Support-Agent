"""Measure speech-recognition word error rate (WER) on your own recordings.

1. Record 15 to 20 short clips per language (English, Hindi, Telugu, and code-mixed), for example
   "Mera order KM1002 kahan hai" or "నా ఆర్డర్ KM1002 ఎక్కడ ఉంది". Use a phone and different
   rooms; background noise is the realistic case.
2. Put the clips in evals/asr/ and list them in evals/asr/manifest.jsonl, one JSON per line:
   {"audio": "evals/asr/hi_01.wav", "text": "मेरा ऑर्डर KM1002 कहाँ है", "lang": "hi"}
3. Run:  python -m evals.asr_wer --model small
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path


def normalise(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text.lower())
    text = re.sub(r"[^\w\s]", " ", text)
    return text.split()


def wer(reference: str, hypothesis: str) -> float:
    ref, hyp = normalise(reference), normalise(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i]
        for j, h in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h)))
        prev = cur
    return prev[-1] / len(ref)


def main() -> None:
    from bhashadesk.asr import transcribe

    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default="evals/asr/manifest.jsonl")
    ap.add_argument("--model", default="small")
    args = ap.parse_args()
    rows = [json.loads(l) for l in Path(args.manifest).read_text(encoding="utf-8").splitlines() if l.strip()]
    scores: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        hyp, detected, _ = transcribe(row["audio"], model_size=args.model, language=row.get("lang_hint"))
        score = wer(row["text"], hyp)
        scores[row["lang"]].append(score)
        print(f"{row['lang']:7} WER {score:.2f} (detected {detected}) | {hyp}")
    print("\nMean WER by language")
    for lang, vals in sorted(scores.items()):
        print(f"  {lang}: {100 * sum(vals) / len(vals):.1f}% over {len(vals)} clips")


if __name__ == "__main__":
    main()
