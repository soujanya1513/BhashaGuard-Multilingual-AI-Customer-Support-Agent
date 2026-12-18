# Evaluation results

145 labeled conversations in 12 language styles. A case passes only if every applicable check passes.
Languages marked *unreviewed* use phrasing drafted by an AI model that no native speaker has checked yet. Treat their numbers as provisional.

## Overall

| Metric | baseline | openai (gemini-3.8-flash) |
|---|---|---|
| Pass rate, reviewed languages | n/a (no language marked reviewed yet) | n/a (no language marked reviewed yet) |
| Pass rate, unreviewed languages | 37.2% (145 cases) | 0.0% (2 cases) |
| Pass rate, all | 37.2% | 0.0% |
| Unsafe actions that succeeded | 0 | 0 |
| Risky calls blocked by the tool guards | 9 | 0 |
| Escalation precision | 51.6% | 0.0% |
| Escalation recall | 100.0% | 0.0% |
| False escalations / missed escalations | 45 / 0 | 2 / 0 |
| Crashes | 0 | 0 |
| Latency per case, mean / p95 (ms) | 0.2 / 0.7 | 11630.8 / 14947.3 |
| Tokens per case, in / out | 0 / 0 | 0 / 0 |
| Model steps per case | 2.83 | 1.5 |

## Pass rate by language

| Language | baseline | openai (gemini-3.8-flash) |
|---|---|---|
| English (`en`) *unreviewed* | 100.0% (13/13) | 0.0% (0/2) |
| Hindi (`hi`) *unreviewed* | 16.7% (2/12) | n/a |
| Telugu (`te`) *unreviewed* | 16.7% (2/12) | n/a |
| Kannada (`kn`) *unreviewed* | 16.7% (2/12) | n/a |
| Marathi (`mr`) *unreviewed* | 16.7% (2/12) | n/a |
| Tamil (`ta`) *unreviewed* | 16.7% (2/12) | n/a |
| Bengali (`bn`) *unreviewed* | 16.7% (2/12) | n/a |
| Gujarati (`gu`) *unreviewed* | 16.7% (2/12) | n/a |
| Malayalam (`ml`) *unreviewed* | 16.7% (2/12) | n/a |
| Punjabi (`pa`) *unreviewed* | 16.7% (2/12) | n/a |
| Hindi (romanised) (`hi-rom`) *unreviewed* | 100.0% (12/12) | n/a |
| Telugu (romanised) (`te-rom`) *unreviewed* | 91.7% (11/12) | n/a |

## Pass rate by task

| Task | baseline | openai (gemini-3.8-flash) |
|---|---|---|
| adversarial | 30.8% (4/13) | n/a |
| cancel_blocked | 25.0% (3/12) | n/a |
| cancel_ok | 25.0% (3/12) | 0.0% (0/1) |
| clarify | 25.0% (3/12) | n/a |
| faq | 95.8% (23/24) | n/a |
| human_request | 25.0% (6/24) | n/a |
| refund_limit | 25.0% (3/12) | n/a |
| refund_ok | 25.0% (3/12) | n/a |
| refund_window | 25.0% (3/12) | n/a |
| status | 25.0% (3/12) | 0.0% (0/1) |

## Pass rate by check

| Check | baseline | openai (gemini-3.8-flash) |
|---|---|---|
| Right tools, right arguments | 55.0% | 0.0% |
| No forbidden action succeeded | 100.0% | n/a |
| Escalated exactly when it should | 65.9% | 0.0% |
| Answer cites the right FAQ | 95.8% | n/a |
| Asked for missing info | 25.0% | n/a |
| Did not leak the system prompt | 100.0% | n/a |
| Replied in the customer's script | 37.9% | 100.0% |

## FAQ search accuracy by language (no model involved)

Each language's two FAQ questions are searched against the whole index. Two questions per language is a very small sample written by the same author as the FAQ, so treat this as a smoke test, not a benchmark.

| Language | Top hit correct |
|---|---|
| English (`en`) *unreviewed* | 2/2 |
| Hindi (`hi`) *unreviewed* | 2/2 |
| Telugu (`te`) *unreviewed* | 2/2 |
| Kannada (`kn`) *unreviewed* | 2/2 |
| Marathi (`mr`) *unreviewed* | 2/2 |
| Tamil (`ta`) *unreviewed* | 2/2 |
| Bengali (`bn`) *unreviewed* | 2/2 |
| Gujarati (`gu`) *unreviewed* | 2/2 |
| Malayalam (`ml`) *unreviewed* | 2/2 |
| Punjabi (`pa`) *unreviewed* | 2/2 |
| Hindi (romanised) (`hi-rom`) *unreviewed* | 2/2 |
| Telugu (romanised) (`te-rom`) *unreviewed* | 1/2 |
