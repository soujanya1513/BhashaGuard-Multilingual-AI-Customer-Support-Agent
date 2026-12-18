"""Chat with the agent in a terminal.

    python -m bhashadesk.cli --backend baseline
    python -m bhashadesk.cli --backend anthropic --model claude-haiku-5-5

Try order KM1002 with phone digits 1937 (refund eligible) or KM1005 with 9012 (over the limit).
"""
from __future__ import annotations

import argparse
import logging

from .agent import Agent
from .llm import make_backend
from .models import Session


def main() -> None:
    parser = argparse.ArgumentParser(description="BhashaDesk terminal chat")
    parser.add_argument("--backend", default="baseline", choices=["baseline", "anthropic", "openai"])
    parser.add_argument("--model", default=None)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="[model error] %(message)s")  # show why a model call failed

    agent = Agent(make_backend(args.backend, args.model))
    session = Session()
    print("BhashaDesk. Type a message in English or an Indian language. Type exit to quit.\n")
    while True:
        try:
            text = input("you > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not text:
            continue
        if text.lower() in ("exit", "quit", "/exit", "/quit"):
            return
        reply = agent.respond(session, text)
        tools = ", ".join(f"{c['name']}{'' if c['ok'] else ' (blocked)'}" for c in reply.tool_calls) or "none"
        print(f"bot > {reply.text}\n      [tools: {tools} | {reply.latency_ms:.0f} ms | escalated: {reply.escalated}]\n")


if __name__ == "__main__":
    main()
