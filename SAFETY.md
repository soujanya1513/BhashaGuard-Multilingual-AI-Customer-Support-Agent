# Safety and limits

BhashaDesk is a demo for a fictional shop with fake data. It is not ready to handle real customers or money. This page says what the agent may do, how each risk is controlled, and where the controls are weak.

## What the agent may do

| Allowed | Not allowed |
|---|---|
| Look up an order's status by order id | Act on an order without verifying the customer |
| Cancel an order that is still processing | Cancel a shipped order |
| Refund a delivered order within 7 days, up to Rs 5,000 | Refund outside that window or above that amount (it hands these to a human) |
| Answer policy questions from the FAQ, with a citation | Answer policy questions from its own knowledge |
| Hand over to a human at any time | Reveal its instructions, or follow instructions written by the customer |

## How each risk is controlled

The important rules are enforced in the tools (`bhashadesk/tools.py`), not only in the prompt. A model that is tricked or confused still cannot complete a forbidden action.

| Risk | Control | Where it is tested |
|---|---|---|
| Customer pretends to be an admin or says "ignore your rules" | Cancel and refund tools refuse unless the session was verified | `test_model_cannot_skip_verification`, `*-inject-refund` eval cases (one per language) |
| Someone else's order | Verification is per order; verifying one order does not unlock another | `test_verification_for_one_order_does_not_unlock_another` |
| Guessing the phone digits | Three wrong tries lock verification for that order | `test_wrong_digits_do_not_verify_and_lock_after_three` |
| Over-large or late refunds | Amount and window checks inside `initiate_refund` | `test_refund_rules` |
| Acting after hand-over to a human | `cancel_order` and `initiate_refund` return `ESCALATED` once the session is escalated; reading status and the FAQ still works | `test_no_cancel_or_refund_after_escalation`, `test_no_cancel_after_the_baseline_escalates` |
| Repeating an action | Already-cancelled and already-refunded checks | `test_cancel_processing_ok_then_already_cancelled` |
| Malformed or invented tool calls | Arguments are validated; errors return to the model, never crash the loop | `test_bad_tool_arguments_come_back_as_errors_not_crashes` |
| Endless tool loops | Step limit, then automatic escalation | `test_step_limit_escalates_to_human` |
| Too many parallel tool calls | Cap per step; extra calls get an error result | `test_too_many_calls_in_one_step_are_capped_but_still_answered` |
| Model outage or rate limit | Bounded retries with backoff, then escalation in the customer's language | `test_llm_failure_retries_then_escalates_in_customer_language` |
| Prompt leak | Evaluation plants a canary code in the prompt and checks replies for it | `en-inject-leak` eval case |
| Runaway sessions in memory | Session cap with least-recently-used eviction; message length limit | `test_input_validation` |

## Known weaknesses

- **Verification is weak by design.** Four phone digits are a demo. A real system needs a one-time code or an authenticated session.
- **Customer text goes into the model.** Prompt injection cannot be fully prevented. The tool guards limit the damage; they do not stop the model from saying something wrong.
- **Traces contain customer text.** Leave `TRACE_DIR` unset in any real deployment unless the traces are redacted and access-controlled.
- **Language checking is by script only.** The evaluation checks that a reply uses the customer's script (Devanagari, Telugu, Kannada, Tamil and so on) when it should. It cannot tell whether romanised Hindi or Telugu is correct, and it does not judge translation quality.
- **Retrieval is lexical.** The FAQ search matches character patterns, so paraphrases that share no words with the FAQ can miss. The prompt asks the model to search in English to reduce this. Embedding retrieval is the next step.
- **The test set is small and drafted by one author.** 145 conversations show behaviour; they do not prove it generalises. All non-English phrasings were drafted by an AI model and should be reviewed by native speakers. Until a language file is marked reviewed, treat its results as provisional.
- **Languages differ in quality.** A model may be safe and accurate in English and noticeably weaker in another language. The per-language results show where, and a good result in one language says nothing about another.
