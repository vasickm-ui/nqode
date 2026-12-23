# Expense claim pipeline

Reads `claims.csv`, the PDFs in `documents/` and `policy.md`. For each claim it decides the category,
the amount in EUR and `APPROVED` / `REJECTED` / `MANUAL_REVIEW`, with a short reason. It writes
the result to `results.csv`.

## How to run

```bash
python -m venv .venv
.venv\Scripts\activate              # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

1. Get a free API key at <https://aistudio.google.com/api-keys>.
2. Copy `.env.example` to `.env` and set `GEMINI_API_KEY=...` (`.env` is git-ignored).
3. Run:

```bash
python main.py --check-gemini       # optional: test the key (1 request)
python main.py                      # process all claims -> results.csv
python -m unittest discover tests   # policy rule tests, no API calls
```

## Model

**Gemini `gemini-flash-lite-latest`**:

- It reads PDFs directly, so no OCR or PDF parser is needed.
- It can return JSON that follows a fixed schema.
- Its free tier (about 15 requests/minute, 500/day) is enough: one run uses 40 requests.

## How it works

1. **AI extracts facts.** Each PDF and its claim go to Gemini in one request. The model returns
   JSON with the line items (amount, category, alcohol), the total, the document type, the number
   of nights, the client name, whether the business purpose is clear and whether the expense is
   personal. The model does not make the decision.
2. **Duplicates.** Found in code: same file content, same file name, or same invoice number.
3. **Code decides.** [rules.py](expense_pipeline/rules.py) applies the 10 policy rules:
   - **Category:** the category with the largest total.
   - **Decision:** any rejection reason gives `REJECTED`; otherwise anything that needs a check gives
     `MANUAL_REVIEW`; otherwise `APPROVED`.
   - **Reason:** for `MANUAL_REVIEW` it says what the reviewer should check.

Limits like 30 / 80 / 120 / 200 EUR are exact rules, so code checks them, not the model. This
makes the results repeatable and testable.

**Reliability:**
- At most 12 requests per minute.
- HTTP 429, 503 and network errors are retried with backoff.
- A document that still fails gets `MANUAL_REVIEW`, and the run continues.
- AI answers are cached in `cache/`, so a re-run costs no requests.

**Where the policy is unclear, I chose:**
- Claimed amount differs from the document: `MANUAL_REVIEW`.
- Receipt with only alcohol: `REJECTED`. Alcohol mixed with other items: `MANUAL_REVIEW`.
- No clear business purpose: `MANUAL_REVIEW`. Personal expense: `REJECTED`.
- Client meal without the client's name: `MANUAL_REVIEW`.
- Category `other`, or an unreadable document: `MANUAL_REVIEW`.

**Result of the committed run:** 23 approved, 12 manual review, 5 rejected.

## With more time

- Ask the model for a confidence score and send uncertain extractions to review.
- Convert non-EUR documents with the official exchange rate.
- Check that the line items add up to the total.
- Build a simple web UI that shows the PDF next to the decision.

## Bonus: preventing regressions

- **Rules:** unit tests (`tests/test_rules.py`) run on every commit.
- **Prompt or model:** keep a golden set of documents with decisions checked by a person; these 40
  are a start. When the prompt or the model changes, re-run the golden set in CI, compare every field
  and decision, and block the change if accuracy drops. A wrong `APPROVED` costs money, so it
  counts more than an unnecessary `MANUAL_REVIEW`.
- **Model version:** pin it in production instead of using `-latest`.
