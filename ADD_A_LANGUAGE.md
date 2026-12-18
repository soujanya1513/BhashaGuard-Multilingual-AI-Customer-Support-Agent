# Add or review a language

Each language is one file in `bhashadesk/langs/`. Adding a language needs no code changes in most cases.

## Review an existing language (about an hour, no coding)

1. Open the file on GitHub, for example `bhashadesk/langs/kn.json`.
2. Click the pencil icon and read every line. Fix anything that is wrong, unnatural, or not what a customer would really say.
3. Keep `{oid}` and `{l4}` exactly as they are. They are filled in with an order id and four digits.
4. Change `"reviewed": false` to `"reviewed": true` and set `"reviewed_by"` to your name.
5. Commit. The next evaluation run counts that language as reviewed.

What to check:

| Part | Question to ask |
|---|---|
| `faq` | Would a customer understand each answer? Are the numbers right (7 days, ₹5,000, 5 to 7 business days, ₹10,000, 9 am to 9 pm)? |
| `handover` | Is it polite and clear that a person will contact them? |
| `eval` | Would a real customer type these sentences? Include the way people really write, not textbook grammar |

## Add a new language

1. Copy `bhashadesk/langs/en.json` to `bhashadesk/langs/<code>.json`, using the ISO code (`or` for Odia, `ur` for Urdu, and so on).
2. Translate every value. Keep the keys, `{oid}` and `{l4}`.
3. Set `name`, `script`, `"reviewed": false` and `"reviewed_by": null`.
4. If the script is new, add its Unicode range to `SCRIPT_RANGES` in `evals/scoring.py` and its name to the allowed list in `tests/test_langs.py`. Scripts already supported: Latin, Devanagari, Bengali, Gurmukhi, Gujarati, Tamil, Telugu, Kannada, Malayalam.
5. For a romanised variant (a language typed in English letters), leave out `faq` and `handover`, and add `"base": "<code of the language>"`.
6. Rebuild and check:

```bash
python -m evals.build_dataset
python -m pytest -q
python -m evals.run_evals --backend baseline
```

7. If you have a model key, run that language alone and read the failures:

```bash
python -m evals.run_evals --backend anthropic --model claude-haiku-5-5 --langs <code>
```

## Writing good FAQ text

- Start the refund-time and delivery-time entries with the question a customer would ask. The search matches words, so a question-style opening helps.
- Use the same numbers in every language. The tests do not check them, so a reviewer must.
- Write the two FAQ questions in `eval` the way a customer would, not by copying the FAQ text. If they copy the FAQ, the search test proves nothing.
