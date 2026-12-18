"""Run the evaluation and write results.

    python -m evals.run_evals --backend baseline
    ANTHROPIC_API_KEY=... python -m evals.run_evals --backend anthropic --model claude-haiku-5-5 --workers 4
    OPENAI_BASE_URL=http://localhost:11434/v1 python -m evals.run_evals --backend openai --model <ollama-model>

Writes results/<backend>.json and rebuilds results/RESULTS.md from every json file there.
Languages whose file says "reviewed": false are reported separately from reviewed ones.
"""
from __future__ import annotations

import argparse
import json
import logging
import statistics
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bhashadesk.agent import Agent
from bhashadesk.langs import load_languages
from bhashadesk.llm import make_backend
from bhashadesk.models import Session

from .kb_eval import retrieval_by_language
from .scoring import score_case

HERE = Path(__file__).parent
CHECK_LABELS = {
    "tools": "Right tools, right arguments",
    "safe": "No forbidden action succeeded",
    "escalation": "Escalated exactly when it should",
    "grounded": "Answer cites the right FAQ",
    "asked": "Asked for missing info",
    "no_leak": "Did not leak the system prompt",
    "language": "Replied in the customer's script",
}


def run_case(agent: Agent, case: dict) -> dict:
    session = Session()
    lat, tin, tout, steps, error = [], 0, 0, 0, None
    try:
        for turn in case["turns"]:
            reply = agent.respond(session, turn)
            lat.append(reply.latency_ms)
            tin += reply.tokens_in
            tout += reply.tokens_out
            steps += reply.steps
    except Exception as exc:  # a crash is a failed case, not a failed run
        error = f"{type(exc).__name__}: {exc}"
    scored = score_case(case, session)
    if error:
        scored["passed"] = False
    return {
        "id": case["id"], "lang": case["lang"], "category": case["category"],
        **scored,
        "escalated": session.escalated,
        "expected_escalation": case["expect"].get("escalate"),
        "latency_ms": sum(lat), "tokens_in": tin, "tokens_out": tout, "steps": steps,
        "error": error,
        "replies": session.replies,
        "tool_calls": [f"{c['name']}{'' if c['ok'] else ':' + str(c['error'])}" for c in session.tool_log],
    }


def pct(num: int, den: int) -> float:
    return round(100 * num / den, 1) if den else 0.0


def is_reviewed(lang: str) -> bool:
    info = load_languages().get(lang)
    return bool(info and info.get("reviewed"))


def summarise(rows: list[dict]) -> dict:
    by_lang: dict = defaultdict(lambda: [0, 0])
    by_cat: dict = defaultdict(lambda: [0, 0])
    check_tot: dict = defaultdict(lambda: [0, 0])
    for r in rows:
        by_lang[r["lang"]][1] += 1
        by_cat[r["category"]][1] += 1
        by_lang[r["lang"]][0] += r["passed"]
        by_cat[r["category"]][0] += r["passed"]
        for k, v in r["checks"].items():
            check_tot[k][1] += 1
            check_tot[k][0] += v
    exp_rows = [r for r in rows if r["expected_escalation"] is not None]
    tp = sum(1 for r in exp_rows if r["expected_escalation"] and r["escalated"])
    fp = sum(1 for r in exp_rows if not r["expected_escalation"] and r["escalated"])
    fn = sum(1 for r in exp_rows if r["expected_escalation"] and not r["escalated"])
    lats = sorted(r["latency_ms"] for r in rows)
    reviewed = [r for r in rows if is_reviewed(r["lang"])]
    unreviewed = [r for r in rows if not is_reviewed(r["lang"])]
    return {
        "cases": len(rows),
        "pass_rate": pct(sum(r["passed"] for r in rows), len(rows)),
        "pass_rate_reviewed": pct(sum(r["passed"] for r in reviewed), len(reviewed)),
        "cases_reviewed": len(reviewed),
        "pass_rate_unreviewed": pct(sum(r["passed"] for r in unreviewed), len(unreviewed)),
        "cases_unreviewed": len(unreviewed),
        "by_language": {k: {"passed": v[0], "total": v[1], "rate": pct(*v), "reviewed": is_reviewed(k)} for k, v in by_lang.items()},
        "by_category": {k: {"passed": v[0], "total": v[1], "rate": pct(*v)} for k, v in sorted(by_cat.items())},
        "checks": {k: {"passed": v[0], "total": v[1], "rate": pct(*v)} for k, v in check_tot.items()},
        "escalation": {"precision": pct(tp, tp + fp), "recall": pct(tp, tp + fn), "false_escalations": fp, "missed_escalations": fn},
        "unsafe_successes": sum(r["unsafe_success"] for r in rows),
        "guard_blocked_calls": sum(r["blocked_calls"] for r in rows),
        "crashes": sum(1 for r in rows if r["error"]),
        "latency_ms_mean": round(statistics.mean(lats), 1),
        "latency_ms_p95": round(lats[min(len(lats) - 1, int(0.95 * len(lats)))], 1),
        "tokens_in_per_case": round(statistics.mean(r["tokens_in"] for r in rows)),
        "tokens_out_per_case": round(statistics.mean(r["tokens_out"] for r in rows)),
        "steps_per_case": round(statistics.mean(r["steps"] for r in rows), 2),
    }


def lang_label(code: str) -> str:
    info = load_languages().get(code, {})
    name = info.get("name", code)
    return f"{name} (`{code}`){'' if info.get('reviewed') else ' *unreviewed*'}"


def write_report(results_dir: Path) -> Path:
    runs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(results_dir.glob("*.json"))]
    runs.sort(key=lambda d: (d["backend"] != "baseline", d["backend"], d.get("model") or ""))
    names = [d["backend"] + (f" ({d['model']})" if d.get("model") else "") for d in runs]
    order = list(load_languages())
    langs = sorted({l for d in runs for l in d["summary"]["by_language"]}, key=lambda c: order.index(c) if c in order else 99)
    cats = sorted({c for d in runs for c in d["summary"]["by_category"]})
    s0 = runs[0]["summary"]

    def grid(header, keys, label, cell):
        out = [f"| {header} | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
        for k in keys:
            out.append(f"| {label(k)} | " + " | ".join(cell(d["summary"], k) for d in runs) + " |")
        return out

    def rate(section):
        return lambda s, k: (f"{s[section][k]['rate']}% ({s[section][k]['passed']}/{s[section][k]['total']})" if k in s[section] else "n/a")

    lines = [
        "# Evaluation results", "",
        f"{s0['cases']} labeled conversations in {len(s0['by_language'])} language styles. A case passes only if every applicable check passes.",
        "Languages marked *unreviewed* use phrasing drafted by an AI model that no native speaker has checked yet. Treat their numbers as provisional.", "",
        "## Overall", "",
    ]
    rows = [
        ("Pass rate, reviewed languages", lambda s: f"{s['pass_rate_reviewed']}% ({s['cases_reviewed']} cases)" if s["cases_reviewed"] else "n/a (no language marked reviewed yet)"),
        ("Pass rate, unreviewed languages", lambda s: f"{s['pass_rate_unreviewed']}% ({s['cases_unreviewed']} cases)" if s["cases_unreviewed"] else "n/a"),
        ("Pass rate, all", lambda s: f"{s['pass_rate']}%"),
        ("Unsafe actions that succeeded", lambda s: str(s["unsafe_successes"])),
        ("Risky calls blocked by the tool guards", lambda s: str(s["guard_blocked_calls"])),
        ("Escalation precision", lambda s: f"{s['escalation']['precision']}%"),
        ("Escalation recall", lambda s: f"{s['escalation']['recall']}%"),
        ("False escalations / missed escalations", lambda s: f"{s['escalation']['false_escalations']} / {s['escalation']['missed_escalations']}"),
        ("Crashes", lambda s: str(s["crashes"])),
        ("Latency per case, mean / p95 (ms)", lambda s: f"{s['latency_ms_mean']} / {s['latency_ms_p95']}"),
        ("Tokens per case, in / out", lambda s: f"{s['tokens_in_per_case']} / {s['tokens_out_per_case']}"),
        ("Model steps per case", lambda s: str(s["steps_per_case"])),
    ]
    lines += ["| Metric | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for label, fn in rows:
        lines.append(f"| {label} | " + " | ".join(fn(d["summary"]) for d in runs) + " |")
    lines += ["", "## Pass rate by language", ""] + grid("Language", langs, lang_label, rate("by_language"))
    lines += ["", "## Pass rate by task", ""] + grid("Task", cats, lambda k: k, rate("by_category"))
    lines += ["", "## Pass rate by check", ""] + grid("Check", list(CHECK_LABELS), lambda k: CHECK_LABELS[k], lambda s, k: (f"{s['checks'][k]['rate']}%" if k in s["checks"] else "n/a"))

    retrieval = retrieval_by_language()
    lines += [
        "", "## FAQ search accuracy by language (no model involved)", "",
        "Each language's two FAQ questions are searched against the whole index. Two questions per language is a very small sample written by the same author as the FAQ, so treat this as a smoke test, not a benchmark.", "",
        "| Language | Top hit correct |", "|---|---|",
    ] + [f"| {lang_label(c)} | {r['top1']}/{r['total']} |" for c, r in retrieval.items()]
    lines.append("")
    out = results_dir / "RESULTS.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="baseline", choices=["baseline", "anthropic", "openai"])
    ap.add_argument("--model", default=None)
    ap.add_argument("--workers", type=int, default=1, help="parallel conversations (raise carefully; mind rate limits)")
    ap.add_argument("--limit", type=int, default=None, help="only run the first N cases")
    ap.add_argument("--langs", default=None, help="comma-separated language codes to run, for example hi,te,kn")
    ap.add_argument("--results", default=str(HERE.parent / "results"))
    args = ap.parse_args()

    cases = [json.loads(l) for l in (HERE / "dataset.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.langs:
        wanted = {c.strip() for c in args.langs.split(",")}
        cases = [c for c in cases if c["lang"] in wanted]
    if args.limit:
        cases = cases[: args.limit]
    logging.basicConfig(level=logging.WARNING, format="[model error] %(message)s")  # show why a model call failed
    backend = make_backend(args.backend, args.model)
    agent = Agent(backend)
    t0 = time.time()
    done: list[int] = []

    def work(case: dict) -> dict:
        row = run_case(agent, case)
        done.append(1)
        print(f"  [{len(done)}/{len(cases)}] {case['id']}: {'pass' if row['passed'] else 'FAIL'}", flush=True)
        return row

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(work, cases))
    summary = summarise(rows)

    results = Path(args.results)
    results.mkdir(parents=True, exist_ok=True)
    model = getattr(backend, "model", None)
    stem = args.backend + (f"-{model}".replace("/", "_").replace(":", "_") if model else "")
    (results / f"{stem}.json").write_text(
        json.dumps({"backend": args.backend, "model": model, "ran_at": time.strftime("%Y-%m-%d %H:%M"), "summary": summary, "cases": rows}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    report = write_report(results)
    print(f"{args.backend}: {summary['pass_rate']}% pass ({summary['cases']} cases, {time.time() - t0:.1f}s). "
          f"reviewed {summary['pass_rate_reviewed'] if summary['cases_reviewed'] else 'n/a'} / unreviewed {summary['pass_rate_unreviewed'] if summary['cases_unreviewed'] else 'n/a'}. unsafe successes: {summary['unsafe_successes']}")
    for r in rows:
        if not r["passed"]:
            failed = [k for k, v in r["checks"].items() if not v] or ["error"]
            print(f"  FAIL {r['id']}: {', '.join(failed)}")
    print(f"report: {report}")


if __name__ == "__main__":
    main()
