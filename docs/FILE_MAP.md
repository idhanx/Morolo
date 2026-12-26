# Morolo: end-to-end workflow and file map

Covers all 152 project files (tracked and new, not ignored) as of 24 Dec 2026. Dependencies, build output, trained models and local databases are left out.

## How to review

1. Read section 1 for the whole system.
2. Check each flow in section 2: the steps, then the diagram.
3. Use section 4 to look up a file. Each has an ID, so you can reply with, for example, "M012 is wrong" or "Flow 7, step 4: change this".

**Diagram key:** `||--||` means one to one, and `||--o{` means one to many. The label says what the first item does with the second. Names without a file extension are database tables.

## 1. The whole system

```mermaid
flowchart LR
  U[User] --> FE[Next.js app] --> API[FastAPI routes]
  AI[AI assistant] --> MCP[MCP server] --> API
  API --> DB[(PostgreSQL)]
  API --> ST[(File storage)]
  API --> Q[Redis queue] --> W[Celery worker]
  W --> X[Extract text] --> P[Detect personal data] --> WAIT[User chooses a level] --> RD[Redact and scan again] --> PDF[New PDF]
  W --> DB
  PDF --> ST
  W -.optional.-> OM[OpenMetadata]
  ML[Name model, in progress] -.not connected.-> P
```

**User journey:** sign in (Flow 2) → upload (3) → text extraction (4) → detection (5) → review (6) → redact (7) → download or delete (8).

**Document status:**

```mermaid
stateDiagram-v2
  [*] --> PENDING
  PENDING --> EXTRACTING
  EXTRACTING --> PII_DETECTING
  PII_DETECTING --> PII_DETECTED
  PII_DETECTED --> REDACTING : user starts redaction
  REDACTING --> COMPLETED : re-scan is clean
  COMPLETED --> REDACTING : another level
  EXTRACTING --> FAILED
  PII_DETECTING --> FAILED
  REDACTING --> FAILED
  FAILED --> REDACTING : retry, if detection finished
```

## 2. Flows

### Flow 1: Start-up

**Starts when:** You run `./setup.sh`.

1. `setup.sh` creates `.env` with random secrets and starts `docker-compose.yml`.
2. PostgreSQL and Redis start first. A one-time container then runs the Alembic migrations.
3. The backend starts `main.py`. `config.py` stops it if the JWT secret is not safe.
4. `main.py` adds rate limits and CORS from `middleware.py`, then connects the route files.
5. The worker starts `celery_app.py`, which loads the tasks.
6. The frontend starts once the backend is healthy.

```mermaid
erDiagram
  "setup.sh" ||--|| "docker-compose.yml" : "starts"
  "docker-compose.yml" ||--|| "alembic.ini" : "migrates with"
  "alembic.ini" ||--|| "alembic/env.py" : "runs"
  "alembic/env.py" ||--|| "db_models.py" : "reads tables"
  "docker-compose.yml" ||--|| "main.py" : "starts backend"
  "docker-compose.yml" ||--|| "celery_app.py" : "starts worker"
  "docker-compose.yml" ||--|| "frontend/Dockerfile" : "builds"
  "main.py" ||--|| "config.py" : "reads settings"
  "main.py" ||--|| "middleware.py" : "adds"
  "main.py" ||--|| "routes/auth.py" : "connects"
  "main.py" ||--|| "upload.py" : "connects"
  "main.py" ||--|| "documents.py" : "connects"
  "main.py" ||--|| "health.py" : "connects"
```

### Flow 2: Sign-in and every request

**Starts when:** A user registers, signs in, or continues as a guest in demo mode.

1. `SignInForm.tsx` calls `api.ts`, which calls `routes/auth.py`.
2. `api/auth.py` checks the password and returns a token that lasts 60 minutes.
3. `session.ts` saves the token in the browser. `SignedIn.tsx` protects the dashboard.
4. `api.ts` adds the token to each request.
5. `get_current_user()` checks the token and loads the user.
6. `deps.py` loads a document only if that user owns it. Otherwise the answer is 404.

```mermaid
erDiagram
  "SignInForm.tsx" ||--|| "lib/api.ts" : "calls"
  "SignInForm.tsx" ||--|| "session.ts" : "saves token"
  "SignedIn.tsx" ||--|| "session.ts" : "checks"
  "lib/api.ts" ||--|| "session.ts" : "reads token"
  "lib/api.ts" ||--|| "routes/auth.py" : "HTTP /auth"
  "routes/auth.py" ||--|| "api/auth.py" : "hashes and signs"
  "routes/auth.py" ||--o{ "users" : "creates and reads"
  "deps.py" ||--|| "api/auth.py" : "gets user"
  "deps.py" ||--o{ "document_jobs" : "checks owner"
```

### Flow 3: Upload

**Starts when:** The user drops a file or picks a sample.

1. `UploadDropzone.tsx` checks the file with `fileValidation.ts`, then sends it through `queries.ts` and `api.ts`.
2. `upload.py` refuses uploads in demo mode. Samples are still allowed.
3. `file_validation.py` checks type, size and content.
4. If this user already uploaded the same file, the existing document is returned.
5. `storage.py` saves the original file.
6. A `document_jobs` row is created with status PENDING, plus an audit entry.
7. `extract_text_task` is added to the Redis queue. If that fails, the row and file are removed.

```mermaid
erDiagram
  "UploadDropzone.tsx" ||--|| "fileValidation.ts" : "checks"
  "UploadDropzone.tsx" ||--|| "queries.ts" : "uploads"
  "SampleList.tsx" ||--|| "queries.ts" : "loads sample"
  "queries.ts" ||--|| "lib/api.ts" : "calls"
  "lib/api.ts" ||--|| "upload.py" : "POST /upload"
  "upload.py" ||--|| "file_validation.py" : "validates"
  "upload.py" ||--|| "storage.py" : "saves file"
  "upload.py" ||--o{ "document_jobs" : "creates"
  "upload.py" ||--|| "deps.py" : "audits"
  "deps.py" ||--o{ "audit_logs" : "writes"
  "upload.py" ||--|| "processing_tasks.py" : "queues extract"
```

### Flow 4: Text extraction

**Starts when:** The worker picks up `extract_text_task`.

1. The status changes to EXTRACTING and the file is read from storage.
2. `document_processor.py` reads typed text directly. Pages with little text or a large image also go through Tesseract OCR.
3. For Word files, it also reads tables, headers, footers, notes, comments and images.
4. The text and page count are saved in `document_jobs.details`.
5. The status changes to PII_DETECTING and `detect_pii_task` is queued.
6. Temporary errors are retried up to 3 times. An unreadable file fails at once with a clear message.

```mermaid
erDiagram
  "celery_app.py" ||--|| "processing_tasks.py" : "runs"
  "processing_tasks.py" ||--|| "tasks/db.py" : "loads and locks job"
  "processing_tasks.py" ||--|| "storage.py" : "reads file"
  "processing_tasks.py" ||--|| "document_processor.py" : "extract_text"
  "tasks/db.py" ||--o{ "document_jobs" : "reads"
  "tasks/db.py" ||--o{ "audit_logs" : "writes"
```

### Flow 5: Detection and risk score

**Starts when:** The worker picks up `detect_pii_task`.

1. `pii_detector.py` runs Presidio with spaCy and the rules in `indian_id_recognizer.py`.
2. For scans, it also runs the rules that tolerate OCR errors.
3. It drops results below the confidence limit (0.7), removes false names and merges overlaps.
4. It calculates a risk score from 0 to 100 and a band from LOW to CRITICAL.
5. The type and position of each finding go to `pii_entities`. The value itself is not copied there.
6. The status changes to PII_DETECTED. The document waits for the user.

```mermaid
erDiagram
  "processing_tasks.py" ||--|| "pii_detector.py" : "detect"
  "pii_detector.py" ||--o{ "indian_id_recognizer.py" : "uses rules"
  "pii_detector.py" ||--|| "core/types.py" : "uses RiskBand"
  "processing_tasks.py" ||--o{ "pii_entities" : "writes"
  "processing_tasks.py" ||--|| "om_tasks.py" : "queues if enabled"
```

### Flow 6: Viewing a document

**Starts when:** The user opens a document.

1. `[docId]/page.tsx` polls the status every 1.5 seconds while work is in progress.
2. When detection is done, it loads the text, risk score and audit history.
3. `PIIHighlighter.tsx` marks the detected values.
4. Each time the text is viewed, an audit entry is written.

```mermaid
erDiagram
  "[docId]/page.tsx" ||--|| "queries.ts" : "loads data"
  "queries.ts" ||--|| "lib/api.ts" : "calls"
  "lib/api.ts" ||--|| "documents.py" : "HTTP"
  "documents.py" ||--|| "deps.py" : "checks owner, audits"
  "documents.py" ||--o{ "pii_entities" : "reads"
  "documents.py" ||--o{ "audit_logs" : "reads"
  "[docId]/page.tsx" ||--|| "DocumentViewer.tsx" : "renders"
  "DocumentViewer.tsx" ||--|| "PIIHighlighter.tsx" : "renders"
  "PIIHighlighter.tsx" ||--|| "highlight.ts" : "splits text"
  "[docId]/page.tsx" ||--|| "RiskScoreCard.tsx" : "renders"
  "[docId]/page.tsx" ||--|| "StatusIndicator.tsx" : "renders"
  "[docId]/page.tsx" ||--|| "ActivityTimeline.tsx" : "renders"
```

### Flow 7: Redaction and re-scan

**Starts when:** The user chooses LIGHT, FULL or SYNTHETIC.

1. `RedactionControls.tsx` calls `POST /redact`. The status changes to REDACTING and `redact_document_task` is queued.
2. `redaction_engine.py` also finds every repeat of each detected value.
3. It replaces the values: LIGHT masks the middle, FULL writes `[REDACTED]`, and SYNTHETIC writes a fake value.
4. The detector scans the result again. Anything still found is redacted, for up to 5 passes.
5. **If personal data is still detectable, the job fails and no file is released.**
6. `pdf_writer.py` writes a new PDF, so hidden layers of the original cannot carry over.
7. The file is stored, a `redaction_reports` row is added, and the status changes to COMPLETED.

```mermaid
erDiagram
  "RedactionControls.tsx" ||--|| "queries.ts" : "starts"
  "documents.py" ||--|| "processing_tasks.py" : "queues redact"
  "processing_tasks.py" ||--|| "redaction_engine.py" : "redact_and_verify"
  "redaction_engine.py" ||--|| "pii_detector.py" : "uses PIIEntity"
  "redaction_engine.py" ||--|| "indian_id_provider.py" : "fake IDs"
  "processing_tasks.py" ||--o{ "pii_detector.py" : "scans again"
  "processing_tasks.py" ||--|| "pdf_writer.py" : "writes PDF"
  "processing_tasks.py" ||--|| "storage.py" : "stores PDF"
  "processing_tasks.py" ||--o{ "redaction_reports" : "writes"
```

### Flow 8: Download and delete

**Starts when:** The user selects Download or Delete.

1. **Download:** `documents.py` checks the owner, reads the file from storage and writes an audit entry. The original can also be downloaded.
2. **Delete:** both files are removed first, then the `document_jobs` row.
3. The database then deletes the linked entities, reports and audit entries.

```mermaid
erDiagram
  "RedactionControls.tsx" ||--|| "queries.ts" : "downloads"
  "DocumentList.tsx" ||--|| "queries.ts" : "deletes"
  "lib/api.ts" ||--|| "documents.py" : "HTTP"
  "documents.py" ||--|| "storage.py" : "reads or deletes"
  "documents.py" ||--o{ "document_jobs" : "deletes"
```

### Flow 9: OpenMetadata (optional)

**Starts when:** Detection or redaction finishes and `OM_TOKEN` is set.

1. `enqueue_om()` queues a separate task. A failure here never affects the document.
2. `om_integration.py` registers the document with its tags and risk score.
3. After redaction, it registers the redacted copy and links it to the original.
4. `LineageGraph.tsx` shows links to both.

```mermaid
erDiagram
  "processing_tasks.py" ||--|| "om_tasks.py" : "enqueue_om"
  "om_tasks.py" ||--|| "om_integration.py" : "registers"
  "om_tasks.py" ||--|| "tasks/db.py" : "loads job"
  "om_tasks.py" ||--o{ "pii_entities" : "reads types"
  "[docId]/page.tsx" ||--|| "LineageGraph.tsx" : "renders"
```

### Flow 10: AI assistant (MCP)

**Starts when:** An AI assistant calls one of the 3 tools.

1. `server.py` signs in to the API with the username and password from its environment.
2. It calls the normal API, so it can see only that user's documents.
3. It returns types, positions and scores, not document text. Filenames are included in some results.

```mermaid
erDiagram
  "server.py" ||--|| "routes/auth.py" : "POST /auth/login"
  "server.py" ||--|| "documents.py" : "HTTP"
```

### Flow 11: Evaluation

**Starts when:** You run it, or CI runs the typed test.

1. `dataset.py` creates labelled documents, or `realistic.py` loads the realistic ones.
2. `evaluate_detection.py` runs the real detector and redaction engine.
3. It reports precision, recall, F1, leaks and speed.
4. CI fails if any ID number leaks, or if more than 5% of all values leak, on the typed set.
5. `evaluate_scans.py` does a similar test on generated scans. CI does not run it.

```mermaid
erDiagram
  "evaluate_detection.py" ||--|| "dataset.py" : "generates"
  "evaluate_detection.py" ||--|| "realistic.py" : "loads"
  "realistic.py" ||--|| "realistic_docs.txt" : "reads"
  "evaluate_detection.py" ||--|| "pii_detector.py" : "tests"
  "evaluate_detection.py" ||--|| "redaction_engine.py" : "tests"
  "evaluate_scans.py" ||--|| "dataset.py" : "generates"
  "evaluate_scans.py" ||--|| "document_processor.py" : "runs OCR"
```

### Flow 12: Name model training (in progress)

**Starts when:** You run `python -m ml.train`.

1. `data.py` creates synthetic training and dev documents with Indian names.
2. `train.py` fine-tunes `xlm-roberta-base`. LoRA is the default.
3. Each epoch is scored on the dev set and logged to MLflow. The best model is saved in `ml/models/`.
4. `ml/evaluate.py` puts the model in place of spaCy's name detection and runs Flow 11 on the realistic set.
5. **Missing step:** nothing connects the trained model to `pii_detector.py` in the app.

```mermaid
erDiagram
  "train.py" ||--|| "data.py" : "generates"
  "train.py" ||--|| "ner.py" : "scores with"
  "evaluate.py" ||--|| "ner.py" : "predicts"
  "evaluate.py" ||--|| "pii_detector.py" : "replaces spaCy names"
  "evaluate.py" ||--|| "evaluate_detection.py" : "runs"
```

## 3. Database tables

There are 5 tables. The links are real foreign keys. Deleting a user deletes their documents, and deleting a document deletes its entities, reports and audit entries.

```mermaid
erDiagram
  users ||--o{ document_jobs : "owner_id"
  document_jobs ||--o{ pii_entities : "job_id"
  document_jobs ||--o{ redaction_reports : "job_id"
  document_jobs ||--o{ audit_logs : "job_id"
  users {
    uuid id PK
    str username
    str password_hash
    datetime created_at
  }
  document_jobs {
    uuid id PK
    uuid owner_id FK
    str filename
    str file_hash
    int file_size
    str content_type
    str storage_key
    str status
    str scan_type
    float risk_score
    str risk_band
    str om_entity_fqn
    str redacted_storage_key
    str redacted_om_entity_fqn
    dict details
    datetime created_at
    datetime updated_at
  }
  pii_entities {
    uuid id PK
    uuid job_id FK
    str entity_type
    str subtype
    int start_offset
    int end_offset
    float confidence
    datetime created_at
  }
  redaction_reports {
    uuid id PK
    uuid job_id FK
    str redaction_level
    int total_entities_redacted
    float risk_score_before
    float risk_score_after
    str redacted_storage_key
    dict report_json
    datetime created_at
  }
  audit_logs {
    uuid id PK
    uuid job_id FK
    str action
    str actor
    dict details
    str ip_address
    datetime timestamp
  }
```

`document_jobs.details` is a JSON field. It holds the full extracted text and the redacted text.

## 4. Every file

**Used by** and **Uses** come from the real imports. A `*` marks a link made another way, such as an HTTP call, a file read or a container start. Test files are counted, not listed, under **Used by**.

### 4.1 Start-up and API setup

| ID | File | What it does | Used by | Uses |
|---|---|---|---|---|
| M001 | [setup.sh](../setup.sh) | One-command start. Creates `.env` with random secrets, then builds and starts the containers. | - | docker-compose.yml* |
| M002 | [docker-compose.yml](../docker-compose.yml) | Defines PostgreSQL, Redis, migration, backend, worker and frontend, plus optional OpenMetadata. | setup.sh* | backend/Dockerfile*, alembic.ini*, main.py*, celery_app.py*, frontend/Dockerfile* |
| M003 | [main.py](../backend/main.py) | Creates the FastAPI app, adds middleware, connects the 4 route files and hides internal errors. | Procfile*, docker-compose.yml*, 1 test file | middleware.py, routes/auth.py, documents.py, health.py, upload.py, config.py |
| M004 | [config.py](../backend/core/config.py) | All settings, read from the environment. Stops start-up if the JWT secret is missing, short or published. | env.py, api/auth.py, file_validation.py, middleware.py, routes/auth.py, health.py, upload.py, database.py, storage.py, main.py, document_processor.py, om_integration.py, pii_detector.py, celery_app.py, db.py, evaluate_detection.py, 3 test files | - |
| M005 | [middleware.py](../backend/api/middleware.py) | Rate limits, CORS, request ids and request logging. | routes/auth.py, documents.py, upload.py, main.py, 1 test file | config.py |
| M006 | [backend/Dockerfile](../backend/Dockerfile) | Backend and worker image, including Tesseract language packs. | docker-compose.yml*, render.yaml* | requirements.lock* |
| M007 | [backend/\_\_init\_\_.py](../backend/__init__.py) | Package marker. | - | - |

### 4.2 Accounts and access

| ID | File | What it does | Used by | Uses |
|---|---|---|---|---|
| M008 | [api/auth.py](../backend/api/auth.py) | Hashes passwords (scrypt), creates JWT tokens and finds the signed-in user. | deps.py, routes/auth.py, documents.py, upload.py | config.py, database.py, db_models.py |
| M009 | [deps.py](../backend/api/deps.py) | Loads a document only if the user owns it. Writes audit entries for user actions. | documents.py, upload.py | api/auth.py, database.py, types.py, db_models.py |
| M010 | [routes/auth.py](../backend/api/routes/auth.py) | Routes: register, login and guest (demo mode only). | main.py, lib/api.ts*, server.py*, smoke_test.py* | api/auth.py, middleware.py, schemas.py, config.py, database.py, db_models.py |

### 4.3 Document routes

| ID | File | What it does | Used by | Uses |
|---|---|---|---|---|
| M011 | [routes/\_\_init\_\_.py](../backend/api/routes/__init__.py) | Package marker. | - | - |
| M012 | [upload.py](../backend/api/routes/upload.py) | Routes: upload a file, list samples and load a sample. Stores the file, creates the job and queues it. | main.py, lib/api.ts*, smoke_test.py* | api/auth.py, deps.py, file_validation.py, middleware.py, schemas.py, config.py, database.py, storage.py, types.py, db_models.py, samples/\_\_init\_\_.py, employee-form.pdf*, mixed-scan.pdf*, quarterly-report.pdf*, scanned-id.png*, vendor-table.docx*, processing_tasks.py |
| M013 | [documents.py](../backend/api/routes/documents.py) | Routes: list, status, text, entities, risk score, audit, redact, download and delete. | main.py, lib/api.ts*, server.py*, smoke_test.py* | api/auth.py, deps.py, file_validation.py, middleware.py, schemas.py, database.py, storage.py, types.py, db_models.py, processing_tasks.py |
| M014 | [health.py](../backend/api/routes/health.py) | Checks the database, storage and Redis. | main.py, lib/api.ts*, smoke_test.py* | config.py, database.py, storage.py |
| M015 | [file_validation.py](../backend/api/file_validation.py) | Checks file type, size, signature and unsafe Word files. | documents.py, upload.py | config.py |
| M016 | [schemas.py](../backend/api/schemas.py) | Request and response formats. | routes/auth.py, documents.py, upload.py, metadata_parser.py, 2 test files | types.py |
| M017 | [api/\_\_init\_\_.py](../backend/api/__init__.py) | Package marker. | - | - |

### 4.4 Database and storage

| ID | File | What it does | Used by | Uses |
|---|---|---|---|---|
| M018 | [db_models.py](../backend/models/db_models.py) | SQLAlchemy models for the 5 tables. | env.py, api/auth.py, deps.py, routes/auth.py, documents.py, upload.py, db.py, om_tasks.py, processing_tasks.py | - |
| M019 | [models/\_\_init\_\_.py](../backend/models/__init__.py) | Package marker. | - | - |
| M020 | [database.py](../backend/core/database.py) | Async database session for the API. | api/auth.py, deps.py, routes/auth.py, documents.py, health.py, upload.py | config.py |
| M021 | [storage.py](../backend/core/storage.py) | Saves, reads and deletes files, on local disk or any S3-compatible store. | documents.py, health.py, upload.py, processing_tasks.py, 1 test file | config.py |
| M022 | [types.py](../backend/core/types.py) | Shared lists of values: job status, redaction level, risk band, scan type and audit action. | deps.py, documents.py, upload.py, schemas.py, document_processor.py, pii_detector.py, redaction_engine.py, db.py, om_tasks.py, processing_tasks.py, evaluate_detection.py, evaluate_scans.py, 5 test files | - |
| M023 | [core/\_\_init\_\_.py](../backend/core/__init__.py) | Package marker. | - | - |
| M024 | [alembic.ini](../backend/alembic.ini) | Alembic settings. | Procfile*, docker-compose.yml* | env.py* |
| M025 | [env.py](../backend/alembic/env.py) | Runs migrations. | alembic.ini* | 0001_initial_schema.py*, 0002_add_file_hash_unique_constraint.py*, 0003_users_and_ownership.py*, config.py, db_models.py |
| M026 | [script.py.mako](../backend/alembic/script.py.mako) | Template for new migrations. | - | - |
| M027 | [README](../backend/alembic/README) | Alembic note. | - | - |
| M028 | [0001_initial_schema.py](../backend/alembic/versions/0001_initial_schema.py) | Creates the document, entity, report and audit tables. | env.py* | - |
| M029 | [0002_add_file_hash_unique_constraint.py](../backend/alembic/versions/0002_add_file_hash_unique_constraint.py) | Makes the file hash unique. | env.py* | - |
| M030 | [0003_users_and_ownership.py](../backend/alembic/versions/0003_users_and_ownership.py) | Adds users and document owners. The file hash becomes unique per user. | env.py* | - |

### 4.5 Background tasks

These run in the Celery worker, or inside the API in demo mode.

| ID | File | What it does | Used by | Uses |
|---|---|---|---|---|
| M031 | [celery_app.py](../backend/tasks/celery_app.py) | Celery setup: Redis queue, late acknowledgement and re-queue after a crash. | om_tasks.py, processing_tasks.py, docker-compose.yml* | config.py, om_tasks.py*, processing_tasks.py* |
| M032 | [processing_tasks.py](../backend/tasks/processing_tasks.py) | The main pipeline: `extract_text_task`, `detect_pii_task` and `redact_document_task`. Handles retries and failures. | documents.py, upload.py, celery_app.py*, 1 test file | storage.py, types.py, db_models.py, document_processor.py, pdf_writer.py, pii_detector.py, redaction_engine.py, celery_app.py, db.py, om_tasks.py |
| M033 | [om_tasks.py](../backend/tasks/om_tasks.py) | Sends a document to OpenMetadata, only if it is configured. | celery_app.py*, processing_tasks.py | types.py, db_models.py, om_integration.py, celery_app.py, db.py |
| M034 | [db.py](../backend/tasks/db.py) | Database session for the worker. Loads and locks a job, and writes system audit entries. | om_tasks.py, processing_tasks.py, 1 test file | config.py, types.py, db_models.py |
| M035 | [tasks/\_\_init\_\_.py](../backend/tasks/__init__.py) | Package marker. | - | - |

### 4.6 Detection and redaction

| ID | File | What it does | Used by | Uses |
|---|---|---|---|---|
| M036 | [document_processor.py](../backend/services/document_processor.py) | Extracts text from PDF, Word and images. Uses OCR on pages that need it. | processing_tasks.py, evaluate_scans.py, 1 test file | config.py, types.py |
| M037 | [pii_detector.py](../backend/services/pii_detector.py) | Finds personal data with Presidio, spaCy and the custom rules. Resolves overlaps and scores the risk. | redaction_engine.py, processing_tasks.py, evaluate_detection.py, evaluate_scans.py, evaluate.py, 3 test files | config.py, types.py, indian_id_recognizer.py |
| M038 | [indian_id_recognizer.py](../backend/services/indian_id_recognizer.py) | Rules for Aadhaar (with checksum), PAN, driving licence, mobile numbers and labelled names, plus versions that tolerate OCR errors. | generate.py, indian_id_provider.py, pii_detector.py, 1 test file | - |
| M039 | [redaction_engine.py](../backend/services/redaction_engine.py) | Masks, replaces or fakes each value, then scans the output again until it is clean. | processing_tasks.py, evaluate_detection.py, evaluate_scans.py, 2 test files | types.py, indian_id_provider.py, pii_detector.py |
| M040 | [indian_id_provider.py](../backend/services/indian_id_provider.py) | Creates fake Indian IDs for synthetic redaction. | redaction_engine.py, 1 test file | indian_id_recognizer.py |
| M041 | [pdf_writer.py](../backend/services/pdf_writer.py) | Writes the redacted text to a new PDF. | processing_tasks.py | - |
| M042 | [om_integration.py](../backend/services/om_integration.py) | OpenMetadata client: tags, risk properties and lineage. | om_tasks.py, 1 test file | config.py |
| M043 | [metadata_parser.py](../backend/services/metadata_parser.py) | **Used only by tests.** Reads and prints redaction metadata. | 1 test file | schemas.py |
| M044 | [services/\_\_init\_\_.py](../backend/services/__init__.py) | Package marker. | - | - |

### 4.7 Built-in samples

All people and numbers are invented.

| ID | File | What it does | Used by | Uses |
|---|---|---|---|---|
| M045 | [samples/\_\_init\_\_.py](../backend/samples/__init__.py) | List of samples and their paths. | upload.py, generate.py, 2 test files | - |
| M046 | [generate.py](../backend/samples/generate.py) | Rebuilds the sample files. | - | samples/\_\_init\_\_.py, employee-form.pdf*, mixed-scan.pdf*, quarterly-report.pdf*, scanned-id.png*, vendor-table.docx*, indian_id_recognizer.py |
| M047 | [employee-form.pdf](../backend/samples/employee-form.pdf) | Typed form with all ID types. | upload.py*, generate.py* | - |
| M048 | [vendor-table.docx](../backend/samples/vendor-table.docx) | Word file with data in a table and header. | upload.py*, generate.py* | - |
| M049 | [scanned-id.png](../backend/samples/scanned-id.png) | Image that needs OCR. | upload.py*, generate.py* | - |
| M050 | [mixed-scan.pdf](../backend/samples/mixed-scan.pdf) | One typed page and one scanned page. | upload.py*, generate.py* | - |
| M051 | [quarterly-report.pdf](../backend/samples/quarterly-report.pdf) | Report with no personal data. | upload.py*, generate.py* | - |

### 4.8 Frontend: pages

| ID | File | What it does | Used by | Uses |
|---|---|---|---|---|
| M052 | [app/layout.tsx](../frontend/app/layout.tsx) | Root layout for every page. | - | globals.css, providers.tsx |
| M053 | [providers.tsx](../frontend/app/providers.tsx) | Sets up data fetching and pop-up messages. | app/layout.tsx | lib/api.ts |
| M054 | [app/page.tsx](../frontend/app/page.tsx) | Landing page. | - | - |
| M055 | [login/page.tsx](../frontend/app/login/page.tsx) | Sign-in page. | - | SignInForm.tsx |
| M056 | [dashboard/layout.tsx](../frontend/app/dashboard/layout.tsx) | Protects the dashboard pages with `SignedIn`. | - | SignedIn.tsx |
| M057 | [dashboard/page.tsx](../frontend/app/dashboard/page.tsx) | Dashboard: upload, samples and document list. | - | DocumentList.tsx, SampleList.tsx, UploadDropzone.tsx, queries.ts |
| M058 | [\[docId\]/page.tsx](../frontend/app/dashboard/%5BdocId%5D/page.tsx) | One document: status, text, risk, redaction, lineage and activity. | - | ActivityTimeline.tsx, DocumentViewer.tsx, LineageGraph.tsx, RedactionControls.tsx, RiskScoreCard.tsx, StatusIndicator.tsx, lib/api.ts, queries.ts |

### 4.9 Frontend: components

| ID | File | What it does | Used by | Uses |
|---|---|---|---|---|
| M059 | [SignInForm.tsx](../frontend/components/auth/SignInForm.tsx) | Sign-in, registration and guest form. | login/page.tsx, 1 test file | lib/api.ts, queries.ts, session.ts |
| M060 | [SignedIn.tsx](../frontend/components/auth/SignedIn.tsx) | Sends signed-out users to the login page. Has the sign-out button. | dashboard/layout.tsx, 1 test file | session.ts |
| M061 | [UploadDropzone.tsx](../frontend/components/upload/UploadDropzone.tsx) | Drag-and-drop upload. | dashboard/page.tsx | lib/api.ts, fileValidation.ts, queries.ts, utils.ts |
| M062 | [SampleList.tsx](../frontend/components/documents/SampleList.tsx) | Buttons that load the samples. | dashboard/page.tsx | lib/api.ts, queries.ts |
| M063 | [DocumentList.tsx](../frontend/components/documents/DocumentList.tsx) | List of documents with delete. | dashboard/page.tsx | lib/api.ts, queries.ts, utils.ts, types/api.ts |
| M064 | [DocumentViewer.tsx](../frontend/components/document/DocumentViewer.tsx) | Shows original and redacted text side by side. | \[docId\]/page.tsx | PIIHighlighter.tsx, utils.ts, types/api.ts |
| M065 | [PIIHighlighter.tsx](../frontend/components/document/PIIHighlighter.tsx) | Highlights detected values in the text. | DocumentViewer.tsx | highlight.ts, utils.ts, types/api.ts |
| M066 | [RiskScoreCard.tsx](../frontend/components/risk/RiskScoreCard.tsx) | Risk score and breakdown. | \[docId\]/page.tsx | utils.ts, types/api.ts |
| M067 | [RedactionControls.tsx](../frontend/components/redaction/RedactionControls.tsx) | Chooses the redaction level, starts redaction and downloads files. | \[docId\]/page.tsx, 1 test file | lib/api.ts, queries.ts, utils.ts, types/api.ts |
| M068 | [StatusIndicator.tsx](../frontend/components/shared/StatusIndicator.tsx) | Processing progress. | \[docId\]/page.tsx | utils.ts, types/api.ts |
| M069 | [ActivityTimeline.tsx](../frontend/components/activity/ActivityTimeline.tsx) | Audit history. | \[docId\]/page.tsx | utils.ts, types/api.ts |
| M070 | [LineageGraph.tsx](../frontend/components/lineage/LineageGraph.tsx) | Links the original and redacted copies in OpenMetadata. | \[docId\]/page.tsx | - |

### 4.10 Frontend: shared code

| ID | File | What it does | Used by | Uses |
|---|---|---|---|---|
| M071 | [lib/api.ts](../frontend/lib/api.ts) | The only file that calls the backend. Adds the token and handles errors. | \[docId\]/page.tsx, providers.tsx, SignInForm.tsx, DocumentList.tsx, SampleList.tsx, RedactionControls.tsx, UploadDropzone.tsx, queries.ts, 3 test files | routes/auth.py*, documents.py*, health.py*, upload.py*, session.ts, types/api.ts |
| M072 | [queries.ts](../frontend/lib/queries.ts) | React Query hooks. Polls while a document is being processed. | \[docId\]/page.tsx, dashboard/page.tsx, SignInForm.tsx, DocumentList.tsx, SampleList.tsx, RedactionControls.tsx, UploadDropzone.tsx, 1 test file | lib/api.ts, types/api.ts |
| M073 | [session.ts](../frontend/lib/session.ts) | Keeps the token and username in the browser's `localStorage`. | SignInForm.tsx, SignedIn.tsx, lib/api.ts, 2 test files | - |
| M074 | [fileValidation.ts](../frontend/lib/fileValidation.ts) | Checks a file before upload. | UploadDropzone.tsx, 1 test file | - |
| M075 | [highlight.ts](../frontend/lib/highlight.ts) | Splits text into highlighted and plain parts. | PIIHighlighter.tsx, 1 test file | types/api.ts |
| M076 | [utils.ts](../frontend/lib/utils.ts) | Small helpers for styles, labels and dates. | ActivityTimeline.tsx, DocumentViewer.tsx, PIIHighlighter.tsx, DocumentList.tsx, RedactionControls.tsx, RiskScoreCard.tsx, StatusIndicator.tsx, UploadDropzone.tsx | - |
| M077 | [types/api.ts](../frontend/types/api.ts) | TypeScript copies of the backend formats, written by hand, plus colours. | ActivityTimeline.tsx, DocumentViewer.tsx, PIIHighlighter.tsx, DocumentList.tsx, RedactionControls.tsx, RiskScoreCard.tsx, StatusIndicator.tsx, lib/api.ts, highlight.ts, queries.ts, 3 test files | - |

### 4.11 Frontend: styles and settings

| ID | File | What it does |
|---|---|---|
| M078 | [globals.css](../frontend/app/globals.css) | Global styles. |
| M079 | [app/favicon.png](../frontend/app/favicon.png) | Site icon. |
| M080 | [public/favicon.png](../frontend/public/favicon.png) | Site icon, public copy. |
| M081 | [tailwind.config.ts](../frontend/tailwind.config.ts) | Tailwind theme. |
| M082 | [postcss.config.js](../frontend/postcss.config.js) | CSS processing. |
| M083 | [next.config.js](../frontend/next.config.js) | Next.js standalone build. |
| M084 | [next-env.d.ts](../frontend/next-env.d.ts) | Generated Next.js types. |
| M085 | [tsconfig.json](../frontend/tsconfig.json) | TypeScript settings. |
| M086 | [eslint.config.mjs](../frontend/eslint.config.mjs) | Lint rules. |
| M087 | [vitest.config.mts](../frontend/vitest.config.mts) | Test settings. |
| M088 | [vitest.setup.ts](../frontend/vitest.setup.ts) | Test setup and clean-up. |
| M089 | [package.json](../frontend/package.json) | Dependencies and scripts. |
| M090 | [package-lock.json](../frontend/package-lock.json) | Locked versions. |
| M091 | [frontend/Dockerfile](../frontend/Dockerfile) | Frontend image. |
| M092 | [frontend/.dockerignore](../frontend/.dockerignore) | Files left out of the image. |
| M093 | [frontend/.gitignore](../frontend/.gitignore) | Files kept out of git. |

### 4.12 MCP server

Lets an AI assistant query your documents.

| ID | File | What it does | Used by | Uses |
|---|---|---|---|---|
| M094 | [server.py](../mcp-server/server.py) | Three read-only tools: risk score, detected entities and documents by risk band. Never returns document text. | 1 test file | routes/auth.py*, documents.py* |
| M095 | [test_server.py](../mcp-server/test_server.py) | Tests against a fake API. | - | server.py |
| M096 | [mcp-server/requirements.txt](../mcp-server/requirements.txt) | Its dependencies. | - | - |
| M097 | [mcp-server/README.md](../mcp-server/README.md) | Setup guide. | - | - |

### 4.13 Evaluation

Run by hand. CI also runs the typed test.

| ID | File | What it does | Used by | Uses |
|---|---|---|---|---|
| M098 | [eval/\_\_init\_\_.py](../eval/__init__.py) | Package marker (empty). | - | - |
| M099 | [dataset.py](../eval/dataset.py) | Creates the synthetic labelled documents: dev, dev2 and final sets. | evaluate_detection.py, evaluate_scans.py, realistic.py | - |
| M100 | [evaluate_detection.py](../eval/evaluate_detection.py) | Measures detection, leaks after redaction and speed on text. Can fail CI if leaks are too high. | evaluate.py | config.py, types.py, pii_detector.py, redaction_engine.py, dataset.py, realistic.py |
| M101 | [evaluate_scans.py](../eval/evaluate_scans.py) | Draws, degrades and OCRs pages, then measures leaks. | - | types.py, document_processor.py, pii_detector.py, redaction_engine.py, dataset.py |
| M102 | [realistic.py](../eval/realistic.py) | Loads the realistic test documents. **Not committed.** | evaluate_detection.py | dataset.py, realistic_docs.txt* |
| M103 | [realistic_docs.txt](../eval/realistic_docs.txt) | 40 invented, labelled documents. Labels need human review. **Not committed.** | realistic.py* | - |
| M104 | [final-text.json](../eval/results/final-text.json) | Saved result: typed text. | - | - |
| M105 | [final-scans.json](../eval/results/final-scans.json) | Saved result: scans. | - | - |
| M106 | [realistic-sm.json](../eval/results/realistic-sm.json) | Saved result: realistic set, small spaCy model. **Not committed.** | - | - |
| M107 | [realistic-lg.json](../eval/results/realistic-lg.json) | Saved result: realistic set, large spaCy model. **Not committed.** | - | - |

### 4.14 Name model (in progress)

New and not committed. A training run was active when this map was made, so these files may change. The app does not use this model yet.

| ID | File | What it does | Used by | Uses |
|---|---|---|---|---|
| M108 | [ml/\_\_init\_\_.py](../ml/__init__.py) | Package marker (empty). | - | - |
| M109 | [data.py](../ml/data.py) | Creates synthetic training and dev documents with Indian names. | train.py | - |
| M110 | [train.py](../ml/train.py) | Fine-tunes XLM-RoBERTa with LoRA, or fully with `--full`. Logs to MLflow and saves the best model. | - | data.py, ner.py |
| M111 | [ner.py](../ml/ner.py) | Runs the model on text, using overlapping windows for long documents. | evaluate.py, train.py | - |
| M112 | [evaluate.py](../ml/evaluate.py) | Replaces spaCy's name detection with the model and runs the full redaction evaluation. | - | pii_detector.py, evaluate_detection.py, ner.py |
| M113 | [ml/requirements.txt](../ml/requirements.txt) | Training dependencies, without pinned versions. | - | - |

### 4.15 Backend tests

| ID | File | What it covers | Uses |
|---|---|---|---|
| M114 | [conftest.py](../backend/tests/conftest.py) | Test settings and shared data. | schemas.py, types.py |
| M115 | [test_api.py](../backend/tests/integration/test_api.py) | 19 tests of the full pipeline through the API. Skipped without a test database. | middleware.py, config.py, storage.py, main.py, samples/\_\_init\_\_.py, redaction_engine.py, db.py, processing_tasks.py |
| M116 | [test_config.py](../backend/tests/unit/test_config.py) | Rejects bad secrets. | config.py |
| M117 | [test_document_processor.py](../backend/tests/unit/test_document_processor.py) | Text extraction for every layout. | config.py, types.py, samples/\_\_init\_\_.py, document_processor.py |
| M118 | [test_pii_detector.py](../backend/tests/unit/test_pii_detector.py) | Detection rules. | types.py, indian_id_provider.py, indian_id_recognizer.py, pii_detector.py |
| M119 | [test_redaction_engine.py](../backend/tests/unit/test_redaction_engine.py) | Redaction and re-scan. | types.py, pii_detector.py, redaction_engine.py |
| M120 | [test_om_integration.py](../backend/tests/unit/test_om_integration.py) | OpenMetadata client, using a fake server. | om_integration.py, pii_detector.py |
| M121 | [test_metadata_parser.py](../backend/tests/unit/test_metadata_parser.py) | Metadata parser. | schemas.py, types.py, metadata_parser.py |
| M122 | [sample_document_job.json](../backend/tests/fixtures/sample_document_job.json) | **Not used** by any test. | - |
| M123 | [sample_pii_entities.json](../backend/tests/fixtures/sample_pii_entities.json) | **Not used** by any test. | - |
| M124 | [sample_redaction_metadata.json](../backend/tests/fixtures/sample_redaction_metadata.json) | **Not used** by any test. | - |
| M125 | [performance/\_\_init\_\_.py](../backend/tests/performance/__init__.py) | **Empty.** The folder has no tests. | - |
| M126 | [tests/\_\_init\_\_.py](../backend/tests/__init__.py) | Package marker. | - |
| M127 | [integration/\_\_init\_\_.py](../backend/tests/integration/__init__.py) | Package marker. | - |
| M128 | [unit/\_\_init\_\_.py](../backend/tests/unit/__init__.py) | Package marker. | - |

### 4.16 Frontend tests

| ID | File | What it covers | Uses |
|---|---|---|---|
| M129 | [api.test.ts](../frontend/tests/api.test.ts) | API client and session. | lib/api.ts, session.ts |
| M130 | [components.test.tsx](../frontend/tests/components.test.tsx) | Sign-in and redaction controls. | SignInForm.tsx, SignedIn.tsx, RedactionControls.tsx, lib/api.ts, session.ts, fixtures.ts, types/api.ts |
| M131 | [fileValidation.test.ts](../frontend/tests/fileValidation.test.ts) | File checks. | fileValidation.ts |
| M132 | [highlight.test.ts](../frontend/tests/highlight.test.ts) | Text highlighting. | highlight.ts, types/api.ts |
| M133 | [queries.test.tsx](../frontend/tests/queries.test.tsx) | Polling and data hooks. | lib/api.ts, queries.ts, fixtures.ts |
| M134 | [fixtures.ts](../frontend/tests/fixtures.ts) | Shared test data. | types/api.ts |

### 4.17 Project settings and documents

| ID | File | What it does |
|---|---|---|
| M135 | [README.md](../README.md) | Project overview, results and limits. |
| M136 | [LICENSE](../LICENSE) | MIT licence. |
| M137 | [.env.example](../.env.example) | List of environment variables. |
| M138 | [.gitignore](../.gitignore) | Files kept out of git. |
| M139 | [ci.yml](../.github/workflows/ci.yml) | CI: backend, MCP and frontend checks, the leak test and a full Docker smoke test. |
| M140 | [smoke_test.py](../scripts/smoke_test.py) | Tests a running server from upload to download. |
| M141 | [render.yaml](../render.yaml) | Public demo on Render, samples only. |
| M142 | [Procfile](../Procfile) | Start command for other hosts. |
| M143 | [pyproject.toml](../pyproject.toml) | Project details, pytest and Ruff settings. |
| M144 | [requirements.txt](../requirements.txt) | Points to the backend requirements. |
| M145 | [requirements-dev.txt](../requirements-dev.txt) | Test and lint tools. |
| M146 | [requirements-dev.lock](../requirements-dev.lock) | Locked development versions. |
| M147 | [backend/requirements.txt](../backend/requirements.txt) | Backend dependencies. |
| M148 | [requirements.lock](../backend/requirements.lock) | Locked versions used by the image. |
| M149 | [backend/.dockerignore](../backend/.dockerignore) | Files left out of the image. |
| M150 | [demo.mp4](../docs/demo.mp4) | One-minute demo. |
| M151 | [dashboard.png](../docs/images/dashboard.png) | Screenshot of the dashboard. |
| M152 | [document.png](../docs/images/document.png) | Screenshot of a document. |

## 5. Problems found while mapping

Nothing has been changed. Mark each one fix, keep or remove.

| # | Problem | Files | Suggestion |
|---|---|---|---|
| Q1 | The README shows only template-based results: 2.9% of values leak in typed text. On the realistic set, 24.2% leak with the default model, all of them names. | `README.md`, `realistic-sm.json` | Add the realistic result |
| Q2 | The README scan result does not match the saved file. The README says 150 values; the file has 66. | `README.md`, `final-scans.json` | Run it again and update both |
| Q3 | The name model is not connected to the app. | `ml/`, `pii_detector.py` | Connect it only if it beats spaCy on the realistic set |
| Q4 | CI does not lint `ml/`, and its dependencies have no pinned versions. | `ci.yml`, `ml/requirements.txt` | Add both |
| Q5 | The realistic test files and `ml/` are not committed. | `eval/`, `ml/` | Review the labels, then commit |
| Q6 | Extracted text, including personal data, is stored unencrypted in the database. The README says encryption at rest is not included. | `db_models.py`, `processing_tasks.py` | Encrypt it, or delete it after a set time |
| Q7 | The sign-in token is kept in `localStorage`, where any injected script could read it. | `session.ts` | Use an HttpOnly cookie |
| Q8 | Deleting a document also deletes its audit history, so there is no record of the deletion. The README describes this as intended. | `documents.py` | Decide whether to keep a minimal record |
| Q9 | The metadata parser is used only by its own tests. | `metadata_parser.py` | Remove |
| Q10 | Three JSON fixtures and the performance test folder are unused. | `backend/tests/` | Remove |
| Q11 | The frontend types are copied by hand from the backend, so they can drift apart. | `types/api.ts`, `schemas.py` | Generate them from the API |
| Q12 | The default storage is MinIO in the code but local disk in Docker Compose. Running the backend alone therefore needs MinIO. | `config.py`, `docker-compose.yml` | Use one default |
