"""Request tracing. Every model call and tool call is recorded with timing and token
counts so a single conversation can be replayed and costed."""
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path


class Trace:
    def __init__(self, session_id: str):
        self.trace_id = uuid.uuid4().hex[:12]
        self.session_id = session_id
        self.events: list[dict] = []
        self._t0 = time.perf_counter()

    def add(self, kind: str, **fields) -> None:
        self.events.append({"t_ms": round((time.perf_counter() - self._t0) * 1000, 1), "kind": kind, **fields})

    def totals(self) -> dict:
        llm = [e for e in self.events if e["kind"] == "llm"]
        return {
            "llm_calls": len(llm),
            "tool_calls": sum(1 for e in self.events if e["kind"] == "tool"),
            "tokens_in": sum(e.get("tokens_in", 0) for e in llm),
            "tokens_out": sum(e.get("tokens_out", 0) for e in llm),
            "latency_ms": round((time.perf_counter() - self._t0) * 1000, 1),
        }

    def flush(self) -> None:
        """Append this trace to $TRACE_DIR/traces.jsonl when TRACE_DIR is set."""
        directory = os.getenv("TRACE_DIR")
        if not directory:
            return
        Path(directory).mkdir(parents=True, exist_ok=True)
        record = {"trace_id": self.trace_id, "session_id": self.session_id, **self.totals(), "events": self.events}
        with open(Path(directory) / "traces.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
