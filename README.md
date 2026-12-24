# Morolo

[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

Finds Aadhaar, PAN and driving licence numbers, names, emails and phone numbers in PDFs,
Word files and scans, scores the risk, and produces a redacted copy.

Organisations keep thousands of documents holding Indian IDs, and general-purpose tools miss
many Indian formats. Morolo validates Aadhaar checksums, reads scanned pages, and **scans its
own output again: if personal data is still detectable, it refuses to release the file.**

![Original and redacted text side by side](docs/images/document.png)

[Watch the one-minute demo](docs/demo.mp4)

## Quick start

You need Docker with Compose v2 and about 3 GB of free memory.

```bash
git clone https://github.com/idhanx/Morolo.git && cd Morolo
./setup.sh
```

This generates secrets, builds the images and starts everything. Open <http://localhost:3000>,
create an account and try a built-in sample. All samples are synthetic.
`python3 scripts/smoke_test.py` checks the running system from upload to download.

If a port is taken, add `FRONTEND_PORT=` or `BACKEND_PORT=` to `.env` and run `./setup.sh` again.

## Results

A value counts as *leaked* if it is still readable after redaction.

| Test set (synthetic) | Values | ID numbers leaked | All values leaked |
|---|---|---|---|
| Typed text, held out | 418 | **0 of 221** | 2.9% (12, all names) |
| Degraded scans, held out | 150 | **1 of 72** | 6.0% (9: 1 PAN, 8 names) |

On typed text, micro F1 is 0.978 for exact span and type. With spaCy's large model
(`SPACY_MODEL=en_core_web_lg`) it is 0.994 and leakage falls to 0.5%.

How far to trust these numbers:

- The documents are synthetic. The held-out templates were not used for tuning, but the same
  person wrote them and the rules, so expect worse results on real documents.
- On scans, OCR misread another 10 of the 150 values. Those come out garbled, and parts may
  still be readable.

Reproduce them with `python -m eval.evaluate_detection --split final` and
`python -m eval.evaluate_scans`. CI fails if any ID number leaks from the typed set.

## How it works

```mermaid
flowchart LR
    UI[Next.js] --> API[FastAPI]
    AI[AI assistant] --> MCP[MCP server] --> API
    API --> DB[(PostgreSQL)]
    API --> S3[(Files: volume or S3)]
    API --> Q[Redis] --> W[Celery worker]
    W --> DB
    W --> S3
    W -.optional.-> OM[OpenMetadata]
```

1. **Extract.** Typed text is read directly. Each page with little text or a large image goes
   through Tesseract. Word tables, headers and embedded images are included.
2. **Detect.** Presidio and spaCy, plus custom recognisers for Indian formats. Extra patterns
   that tolerate misread characters run only on OCR text.
3. **Score.** Types are weighted (Aadhaar highest) and combined into LOW, MEDIUM, HIGH or CRITICAL.
4. **Redact.** Mask the middle, replace with `[REDACTED]`, or substitute fake values. Every
   repeat of a value is removed and the result is scanned again.

Design choices:

| Choice | Reason |
|---|---|
| The redacted file is a new PDF of the text | Hidden layers and metadata cannot carry over. Layout is lost. |
| Fake Aadhaar numbers fail the checksum | They can never be someone's real number |
| Another user's document returns 404, not 403 | It does not reveal that the document exists |
| Tasks are safe to run twice | A crashed worker's job is simply run again |

## Security

- Every document belongs to one user, and every document route checks the owner.
- Status responses never contain document text. Viewing text and downloading are audited.
- The server refuses to start with a missing, short or published JWT secret.
- Deleting a document removes its files, text, detections and audit entries.
- Uploads are checked for type, size and page count, and requests are rate limited.

Not included: encryption at rest, virus scanning, HTTPS (use a reverse proxy) and password reset.

## Limits

- Detection is not perfect, and names are the weakest type. **Have a person review the output
  before sharing it.** Morolo helps with privacy work; it does not make anyone compliant with
  the DPDP Act or any other law.
- Text in Indian scripts can be read, but detection is built for English and the redacted PDF
  cannot display those scripts.
- Passports, voter IDs, addresses, bank details, faces and signatures are not detected.

## Optional: OpenMetadata

Morolo can register each document in [OpenMetadata](https://open-metadata.org) 1.3 with tags, risk
score and a lineage link from original to redacted copy. It needs about 2 GB more memory.

```bash
docker compose --profile openmetadata up -d
```

Sign in at <http://localhost:8585> (admin / admin), copy the token from Settings → Bots →
ingestion-bot, add it to `.env` as `OM_TOKEN=...`, and run `./setup.sh` again.

## API

Interactive documentation is at <http://localhost:8000/docs>.

| Route | Purpose |
|---|---|
| `POST /auth/register`, `POST /auth/login` | Get a token |
| `POST /upload`, `POST /samples/{name}` | Add a document |
| `GET /documents`, `GET /status/{id}` | List documents, follow progress |
| `GET /risk-score/{id}`, `GET /documents/{id}/entities` | Risk and detections, without values |
| `GET /documents/{id}/text` | Original and redacted text |
| `POST /redact`, `GET /documents/{id}/download` | Redact and download |
| `GET /audit/{id}`, `DELETE /documents/{id}` | History, delete |

AI assistants can query your documents through the [MCP server](mcp-server/README.md).

## Development

Needs Python 3.11, Tesseract, Poppler and an empty PostgreSQL database.

```bash
python3.11 -m venv .venv && .venv/bin/pip install -r requirements-dev.lock
export TEST_DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/morolo_test
.venv/bin/python -m pytest              # API tests are skipped without a database
.venv/bin/ruff check .

cd frontend && npm ci && npm test
```

[render.yaml](render.yaml) describes a public demo that accepts only the built-in samples.

Started at Code Coalescence 2025, an OpenMetadata hackathon. Built on
[Presidio](https://github.com/microsoft/presidio), [spaCy](https://spacy.io) and
[Tesseract](https://github.com/tesseract-ocr/tesseract).
Licensed under [MIT](LICENSE).
