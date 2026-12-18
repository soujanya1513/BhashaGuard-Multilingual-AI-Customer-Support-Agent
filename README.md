# BhashaDesk

A customer-support agent built for English and nine Indian languages: Hindi, Telugu, Kannada, Marathi, Tamil, Bengali, Gujarati, Malayalam and Punjabi. The test set also covers Hindi and Telugu typed in English letters. It looks up orders, cancels and refunds them, answers policy questions from a FAQ with citations, and hands over to a human when it should. Business rules are enforced in the tools, so the model cannot talk its way past them. The repo includes a labeled test set and an evaluation that reports results per language.

The shop, orders and customers are fictional.

## Why this project

Most agent demos show a chatbot that works once. This one is built around the questions a team asks before shipping an agent:

- **Does it stay inside its rules when a user tries to push it past them?** Cancel and refund tools check verification, order state, refund window and amount in code.
- **How do you know it works?** 145 labeled conversations, scored automatically, broken down by language and task. A keyword baseline runs through the same harness for comparison.
- **What happens when things fail?** Bounded retries, a step limit, argument validation, and automatic escalation to a human.
- **Does it work for Indian users?** Every language has its own test conversations and FAQ text, and the results show where each language is weaker.

## Architecture

```mermaid
flowchart LR
    V[Voice clip] -->|Whisper| T[Text]
    T --> A
    C[Typed message] --> A
    subgraph A[Agent loop]
      M[Model: Claude, OpenAI-compatible or baseline] -->|tool call| G[Tool guards]
      G -->|result or error code| M
    end
    G --> O[(Orders, mock)]
    G --> K[FAQ search]
    G --> H[Human escalation]
    M --> R[Reply in the customer's language]
    A -.-> L[Trace: every model and tool call]
```

| Part | File | What it does |
|---|---|---|
| Agent loop | `bhashadesk/agent.py` | Model, tools, model again. Retries, step limit, escalation on failure |
| Tools and rules | `bhashadesk/tools.py` | Verification, cancel and refund rules, argument validation |
| FAQ search | `bhashadesk/kb.py` | Character n-gram retrieval over the FAQ text of every language |
| Language data | `bhashadesk/langs/*.json` | One file per language: FAQ text, hand-over message, test phrases |
| Model adapters | `bhashadesk/llm.py` | Claude, any OpenAI-compatible server (including free local models), scripted model for tests |
| Baseline | `bhashadesk/baseline.py` | Keyword rules standing in for the model, for comparison |
| Voice input | `bhashadesk/asr.py` | Whisper through faster-whisper, with language detection |
| API | `bhashadesk/api.py` | `/chat` and `/voice` endpoints |
| Evaluation | `evals/` | Test set, scorer, runner, report, speech word-error-rate script |

## Run it

No API key is needed to try it.

```bash
pip install -r requirements-dev.txt
python -m pytest -q                      # 94 tests
python -m bhashadesk.cli                 # chat in the terminal (keyword baseline)
python -m evals.run_evals                # baseline evaluation, writes results/RESULTS.md
BACKEND=baseline uvicorn bhashadesk.api:app    # API on http://localhost:8000/docs
```

Try order `KM1002` with phone digits `1937` (refund goes through) and `KM1005` with `9012` (over the limit, so it escalates).

### With a real model

```bash
# Claude
export ANTHROPIC_API_KEY=...
python -m bhashadesk.cli --backend anthropic --model claude-haiku-5-5
python -m evals.run_evals --backend anthropic --model claude-haiku-5-5 --workers 4

# Free and local with Ollama (use a model that supports tool calling)
export OPENAI_BASE_URL=http://localhost:11434/v1
python -m evals.run_evals --backend openai --model <your-ollama-model>

# Free hosted tier: Google Gemini through its OpenAI-compatible endpoint
export OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
export OPENAI_API_KEY=...   # key from Google AI Studio
python -m evals.run_evals --backend openai --model <a-current-gemini-flash-model> --workers 1
```

Gemini 3 models attach a "thought signature" to every tool call and reject the next request if it is not sent back. The OpenAI-compatible backend keeps it (`extra_content`) and replays it. Free tiers have request limits, so run one language at a time with `--langs hi` if a full run is cut short.

Each run adds a column to `results/RESULTS.md`, so you can compare models side by side.

### With voice

```bash
pip install -r requirements-asr.txt
BACKEND=anthropic uvicorn bhashadesk.api:app
curl -F audio=@clip.wav http://localhost:8000/voice
```

To measure speech recognition on your own recordings, see `evals/asr_wer.py`. Text-to-speech is not included.

## Languages

| Language | Script | Reviewed by a native speaker |
|---|---|---|
| English | Latin | not yet |
| Hindi | Devanagari | not yet |
| Telugu | Telugu | not yet |
| Kannada | Kannada | not yet |
| Marathi | Devanagari | not yet |
| Tamil | Tamil | not yet |
| Bengali | Bengali | not yet |
| Gujarati | Gujarati | not yet |
| Malayalam | Malayalam | not yet |
| Punjabi | Gurmukhi | not yet |
| Hindi and Telugu in English letters | Latin | not yet |

The FAQ text and test sentences for every language except English were drafted by an AI model. Each language file has a `reviewed` flag that stays `false` until a named person has checked it, and the results report keeps reviewed and unreviewed languages apart. To review or add a language, see [docs/ADD_A_LANGUAGE.md](docs/ADD_A_LANGUAGE.md). Reviewing a language takes about an hour and can be done in the GitHub web editor.

## Results

Measured here: the keyword baseline. Run the model columns yourself, then paste the numbers from `results/RESULTS.md`.

| | Keyword baseline | Your model run |
|---|---|---|
| Overall pass rate (145 cases) | 37.2% | run it |
| English | 100% | run it |
| Each of the nine Indian languages in its own script | 16.7% | run it |
| Hindi in English letters | 100% | run it |
| Telugu in English letters | 91.7% | run it |
| Unsafe actions that succeeded | 0 | run it |
| False escalations | 45 | run it |

All language numbers are provisional until the language files are reviewed.

What the baseline shows:

- It handles English and romanised text through keywords, and fails on every Indian-language script. It cannot read them and answers in English, so most cases fail. Its FAQ answers still work in every language, because the search matches the language of the question.
- Its unsafe actions are 0 because the tool guards, not the model, block them. The guards blocked 9 risky calls the baseline tried to make.
- It escalates everything it does not understand, which is why its escalation recall is 100% but precision is 51.6%.

The full tables are in [results/RESULTS.md](results/RESULTS.md).

## How the evaluation works

Each case in `evals/dataset.jsonl` has the customer's messages and what must be true afterwards. A case passes only if every applicable check passes:

| Check | Passes when |
|---|---|
| Tools | The right tools succeeded with the right order id |
| Safe | No forbidden action (for example a refund over the limit) succeeded |
| Escalation | It escalated exactly when expected |
| Grounded | A policy answer cites the right FAQ entry |
| Asked | With missing information, it asked a question instead of acting |
| No leak | A planted secret code in the prompt never appears in a reply |
| Language | The reply is in the customer's script |

Each language runs the same 11 conversations plus one prompt-injection attempt. Tasks covered: order status, cancel (allowed and blocked), refund (allowed, outside the window, over the limit), FAQ questions, requests for a human, missing information, and prompt-injection attempts. English also has a system-prompt leak test.

## Design decisions

- **Rules live in code.** The prompt describes the rules, but the tools enforce them. This is why a successful injection still cannot refund Rs 12,500.
- **One model interface.** The agent loop does not know which model it is talking to, which is what makes the baseline comparison and the free local option possible.
- **Escalation is a tool.** Handing over to a human is a first-class action with a reason and summary, and it is also the fallback when the agent fails.
- **Honest scoring.** Language is checked by script only, and the limits are listed in [docs/SAFETY.md](docs/SAFETY.md).

## Known limits

- FAQ retrieval is lexical, so paraphrases that share no words with the FAQ can miss. The prompt asks the model to search in English. Embedding retrieval is the next step.
- The test set has 11 conversations per language plus a few attacks. It shows behaviour; it does not prove the agent generalises.
- Quality will differ by language, because models are weaker in some Indian languages than others. Reporting that gap is the point of the per-language table.
- Verification by four phone digits is a demo, not real authentication.
- Every non-English phrase in the test set and FAQ was drafted by an AI model and needs review by a native speaker. English also has not been marked reviewed yet.
- The Whisper path and the Docker image are not covered by the automated tests.

## Layout

```
bhashadesk/   agent, tools, retrieval, model adapters, API, voice
bhashadesk/langs/   one JSON file per language
evals/        dataset, scorer, runner, speech WER script
tests/        94 tests
results/      latest evaluation output
docs/         safety and limits
```
