# Invoice Extractor API

Turns the text of an Arabic or English invoice into structured JSON, then checks that
the numbers actually add up. Built with FastAPI and Pydantic.

Reading the fields is the easy half. The useful half is validation: every record comes
back with the checks that were run and the reason each one passed or failed, plus a
`needs_review` flag, so a person only has to look at the invoices that do not reconcile.

It runs with no API key. Extraction is rule based. If you set `LLM_API_KEY`, an
OpenAI-compatible model fills only the fields the rules could not find; the validation
step runs on the final record either way.

![Extracting an Arabic invoice in the built-in UI](docs/screenshot.png)

## What it does

- Parses vendor, invoice number, issue and due dates, currency, line items, subtotal,
  tax and total.
- Handles Arabic-Indic digits (`١٢٣`), the Arabic decimal separator (`٫`), tatweel,
  non-breaking spaces and several date layouts (`2026-03-14`, `14/03/2026`,
  `14 March 2026`, `١٤ مارس ٢٠٢٦`).
- Reads line-item tables from fixed-width text, tabs or pipes.
- Uses `Decimal` for money, never floats.
- Runs these checks and reports each one: invoice number, currency, issue date and total
  present; due date not before issue date; line items present; quantity x unit price
  equals each line amount; line items sum to the subtotal; subtotal + tax equals total.
- Provides a web UI at `/`, OpenAPI docs at `/docs`, a file upload endpoint and a CLI.

## Quickstart

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

- UI: <http://127.0.0.1:8000/>
- OpenAPI: <http://127.0.0.1:8000/docs>

Python 3.10+ is required.

## Usage

API:

```bash
curl -s -X POST http://127.0.0.1:8000/extract \
  -H 'Content-Type: application/json' \
  -d '{"text":"ACME LLC\nInvoice No: A-1\nInvoice Date: 2026-01-05\nCurrency: USD\nTotal: 10.00"}'

curl -s -X POST http://127.0.0.1:8000/extract/file -F "file=@samples/invoice_02_ar.txt"
```

Command line:

```bash
python -m app.cli samples/ --summary
python -m app.cli samples/invoice_01_en.txt --pretty
```

Other endpoints: `GET /health`, `GET /schema`. `scripts/sample_run.sh` starts the server
and runs the examples above end to end.

## Sample output

Real output from `bash scripts/sample_run.sh`; the full run is in
[`docs/sample_output.txt`](docs/sample_output.txt).

```
== python -m app.cli samples/ --summary
file                           total  review  vendor
invoice_01_en.txt            1140.00  no      NILE CARE CLINIC
invoice_02_ar.txt            1083.00  no      عيادة النيل للرعاية الصحية
invoice_03_mismatch.txt       400.00  yes     DELTA OFFICE SUPPLIES

== Invoice whose totals do not add up
needs_review: True | confidence: 0.89
failed: totals_reconcile - subtotal 303.00 + tax 15.15 = 318.15, document total 400.00
```

The third invoice is parsed correctly. Its own total is wrong, and the service flags
that instead of passing it through.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

35 tests: amount and date parsing (Arabic digits, separators, impossible dates), field
extraction on the English and Arabic samples, the VAT registration number not being read
as a tax amount, total rows not becoming line items, mismatched totals flagged with a
reason, API validation and file upload.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLM_API_KEY` | empty | Enables gap filling with a model. |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | Any OpenAI-compatible endpoint. |
| `LLM_MODEL` | `gpt-4o-mini` | Model name sent to the endpoint. |
| `LLM_TIMEOUT` | `30` | Seconds before the call is dropped and rules-only output is kept. |

## Design notes

**Rules first, model second.** Rules are deterministic and testable. The model is only
asked about fields the rules left empty, and it never overwrites a value the rules found.
If the call fails, the rule-based record is returned and `extracted_with` stays `rules`.

**Validation as the product.** A parser can read every number correctly and still produce
a wrong record because the document does not add up. Returning named checks with reasons
makes the output reviewable, not just a pass/fail flag.

**Day-first dates.** `01/02/2026` is read as 1 February, the usual layout on Egyptian and
Gulf invoices. ISO dates are detected first.

## Limitations

- Input is plain text (`.txt`/`.md`). There is no PDF or image OCR; run OCR first.
- Table detection relies on columns separated by two or more spaces, tabs or pipes.
- Currency detection finds the first known code or symbol, so multi-currency invoices are
  not handled.
- Rules cover the label wordings in `app/rules.py`; unusual layouts will need new patterns.
- The sample invoices are fictional.

## Project structure

```
.
├── app/
│   ├── main.py        # FastAPI app and routes
│   ├── models.py      # Invoice, LineItem, ValidationCheck
│   ├── normalize.py   # digits, amounts, dates
│   ├── rules.py       # field and table extraction
│   ├── validate.py    # consistency checks
│   ├── llm.py         # optional OpenAI-compatible client
│   ├── service.py     # rules -> optional LLM -> validation
│   ├── cli.py         # command line entry point
│   └── static/        # single-page UI
├── samples/           # three fictional invoices
├── tests/
├── scripts/sample_run.sh
└── docs/
```

## License

MIT, see [LICENSE](LICENSE).

Abdulrahman Kassem
