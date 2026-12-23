# Expense claim pipeline

An AI pipeline that reads employee expense claims (`claims.csv`) and the attached PDF invoices
and receipts (`documents/`). For every claim it decides the expense category, the amount in EUR and a
decision (`APPROVED`, `REJECTED` or `MANUAL_REVIEW`) according to the company policy (`policy.md`).
It writes the result to `results.csv`.

## How to run

Requirements: Python 3.10+.

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
```

### API key

1. Create a free key at <https://aistudio.google.com/api-keys> (no credit card needed).
2. Copy `.env.example` to `.env` and set `GEMINI_API_KEY=<your key>`.
   `.env` is in `.gitignore`, so the key never reaches the repository.

Check that the key works (one request):

```bash
python main.py --check-gemini
```

### Run the pipeline

Put `claims.csv` in the project root and the PDFs in `documents/`, then:

```bash
python main.py                       # writes results.csv
python main.py --claims other.csv --documents other_docs --output out.csv
```

Unit tests for the policy rules (no API calls):

```bash
python -m unittest discover tests
```

## AI model

**Google Gemini, `gemini-flash-lite-latest`** (configurable with `GEMINI_MODEL` in `.env`).

- It reads PDF files directly (text and scanned images), so the pipeline needs no separate PDF parser or OCR step.
- It supports **structured output**: the response must match a JSON schema (a Pydantic model), so the
  answer can always be parsed and the categories are restricted to the allowed values.
- The free tier allows about 15 requests per minute and 500 per day. One run of 40 documents uses
  40 requests. The larger Flash models allow only about 20 requests per day, which is not enough for one run.
- It is fast and cheap. The task is extraction, not complex reasoning, so a small model is enough.

## How the pipeline arrives at its results

```
claims.csv ─┐
documents/ ─┼─> 1. AI extraction (Gemini, 1 request per PDF) ─> facts (JSON, cached)
policy.md  ─┘                                                       │
                2. duplicate detection (local) ─────────────────────┤
                3. policy rules (deterministic Python) ─────────────┴─> results.csv
```

1. **AI extraction** ([extractor.py](expense_pipeline/extractor.py)). The PDF, the claim (employee,
   amount, description) and the policy go to Gemini in one request. The model returns *facts*, not a
   decision:
   - line items, each with its amount, category and an alcohol flag;
   - totals and currency;
   - document type (invoice, receipt, credit note);
   - transport type (public transport or taxi) and number of nights;
   - whether it was a client meal, and the client name;
   - whether the business purpose is clear and whether the expense is personal.

   Temperature is 0 and the output must follow the schema.
2. **Duplicate detection** ([pipeline.py](expense_pipeline/pipeline.py)). A claim is a duplicate if
   another claim has a PDF with the same content (SHA-256), the same file name, or the same
   vendor + document number + total.
3. **Policy rules** ([rules.py](expense_pipeline/rules.py)). Plain Python code applies the
   ten policy rules to the facts:
   - **Category:** the category with the largest total across line items.
   - **Amount:** the document total in EUR.
   - **Decision:** any rejection reason gives `REJECTED`. Otherwise any reason for review gives
     `MANUAL_REVIEW`. Otherwise the claim is `APPROVED`.
   - **Reasoning:** built from the rules that fired. For `MANUAL_REVIEW` it always says what the
     reviewer should check.

**Why the AI does not make the decision:** limits such as 30, 80, 120 and 200 EUR are exact
comparisons. Small models are unreliable at those. Keeping the rules in code makes decisions
reproducible and explainable, and lets unit tests cover them. The AI does what code cannot:
read and understand unstructured documents.

### How unclear policy cases are interpreted

| Situation | Decision |
|---|---|
| Claimed amount differs from the document (rule 8) | MANUAL_REVIEW: could be a typo, a person should check |
| Only alcohol on the receipt (rule 5) | REJECTED |
| Alcohol together with other items | MANUAL_REVIEW: approve only the amount without alcohol |
| Personal expense (rule 6) | REJECTED |
| Business purpose not clear (rule 7) | MANUAL_REVIEW: ask the employee |
| Client meal ≤ 80 EUR without the client's name | MANUAL_REVIEW: ask for the name |
| Meal over the limit, taxi without business purpose, hotel > 120 EUR/night | REJECTED |
| Accommodation without the number of nights | MANUAL_REVIEW |
| Category `other` (no policy rule) | MANUAL_REVIEW |
| Non-EUR document with no EUR amount stated | MANUAL_REVIEW |
| Missing or unreadable PDF, AI failure after all retries | MANUAL_REVIEW |

### Rate limits and errors

- **Rate limit:** [gemini_client.py](expense_pipeline/gemini_client.py) spaces requests to
  `REQUESTS_PER_MINUTE` (default 12, below the free limit of about 15).
- **Retries:** HTTP 429, 5xx (503) and network errors are retried with exponential backoff
  (5 s, 10 s, 20 s, 40 s).
- **Failed documents:** if a document still fails after all retries, it gets `MANUAL_REVIEW` and the
  run continues. A bad key stops the run at once with a clear message.
- **Cache:** every AI answer is saved in `cache/`. The cache key is the PDF hash, the claim, the model
  and the prompt version. Re-running the pipeline costs no requests, and an interrupted run continues
  where it stopped.

## What I would improve with more time

- **Confidence:** ask the model for a confidence score per field, and send low-confidence extractions
  to manual review.
- **Currency:** convert non-EUR documents to EUR with the official exchange rate on the document date.
- **Partial approval:** approve the part of a mixed receipt without alcohol automatically, instead of
  sending it to review.
- **Verification:** check that the line items add up to the total; a mismatch suggests a bad
  extraction.
- **Context:** use the employee's other claims, e.g. hotel nights matching travel dates, or several
  claims split to stay under a limit.
- **Interface:** a small web UI for the reviewer, showing the PDF next to the extracted facts and the
  decision.
- **Throughput:** run requests concurrently within the rate limit, or use the Gemini Batch API for
  large volumes.

## Bonus: protecting against regressions

1. **Golden dataset:** keep a set of real (anonymised) documents with the expected category, amount
   and decision, checked by a person. These 40 documents, reviewed by a manager, are a good start.
2. **Two layers of tests:**
   - The **rules** are tested with unit tests on hand-written facts (`tests/test_rules.py`). They
     are fast, free and run on every commit.
   - **Extraction** is tested by running the model on the golden set. Each field (category, amount,
     alcohol, nights...) is compared with the expected value, and the final decision is compared too.
3. **Run on every change:** CI runs the evaluation whenever the prompt, the schema
   (`PROMPT_VERSION`) or the model changes. It reports accuracy per field and per decision, and
   lists the claims whose decision changed. The change is blocked if accuracy drops below the
   current baseline.
4. **Weight the errors:** an `APPROVED` that should have been `REJECTED` costs the company money.
   That is worse than an unnecessary `MANUAL_REVIEW`, so it counts more in the score.
5. **Pin the model:** use a fixed model version in production instead of `-latest`. A silent model
   update then cannot change results without passing the evaluation first.
