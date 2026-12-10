# cv-scanning-service

## What is included

- `app/cv/api.py`: **separate** FastAPI application (no certificate imports)
- `app/cv/worker.py`: durable SQLite queue worker (runs as a separate process)
- `app/cv/storage.py` and `jobs.py`: local persistent PDFs, result JSON, job status
- `app/cv/pdf_processor.py`: convert multipage PDF to one JPEG per page **in memory**
- `app/cv/textract.py`: synchronous AWS Textract `AnalyzeDocument` using `TABLES`, `FORMS`, `LAYOUT`
- `app/cv/parser.py` and `normalizer.py`: table/form mapping; `ranks.py` maps ranks to exact backend labels and preserves original OCR for other fields
- `tests/cv/test_parser.py`: isolated test cases

The CV service uses local storage and AWS Textract.

## Installation (Windows PowerShell, from existing project root)

1. Open a terminal in the repository root.
2. Create a virtual environment and install CV-only dependencies:

   ```powershell
   python -m venv .venv-cv
   .\.venv-cv\Scripts\Activate.ps1
   pip install -r requirements-cv-dev.txt
   ```

3. Authenticate to AWS using your existing terminal login (no access keys or AWS credentials in `.env`):

   ```powershell
   aws login
   aws sts get-caller-identity
   ```

   The development requirements support interactive AWS login. If you use a
   named profile, set `AWS_PROFILE` in the worker terminal. The worker makes
   the Textract calls. EC2 uses its instance role instead.

   The CV API and worker load application settings from `.env` in the
   repository root. Shell environment variables take precedence. For local
   development, use:

   ```dotenv
   CV_DATA_DIR=./cv_data/dev
   CV_ALLOWED_ORIGINS=http://localhost:5173
   ```

   Seoul (`ap-northeast-2`) is the built-in default region; optionally override with `CV_AWS_REGION`.

   **One or many uploads:** the same `POST /api/v1/cv/batches` endpoint accepts 1–20 PDFs under repeated multipart field name `files`. A single file creates a batch of one; no separate single-upload endpoint is needed.

4. Open **two terminals** in the same project and with the same environment:

   **CV API (port 8001)**
   ```powershell
   uvicorn app.cv.api:app --host 127.0.0.1 --port 8001 --reload
   ```

   **CV worker**
   ```powershell
   python -m app.cv.worker run
   ```

5. Visit `http://127.0.0.1:8001/docs`; or test from PowerShell:

   ```powershell
   curl.exe -X POST "http://127.0.0.1:8001/api/v1/cv/batches" `
     -F "files=@C:\\cv\\crew1.pdf" `
     -F "files=@C:\\cv\\crew2.pdf"
   ```

   Response: `202 Accepted`, `batch_id`, and `document_id` for each file.

   In Postman, set Authorization to **No Auth**, then select **form-data** in the **Body** tab. Add the key `files`, set its type to **File**, and choose one PDF. Postman sets the multipart Content-Type automatically.

6. Poll `GET /api/v1/cv/batches/{batch_id}` without custom headers. When a document says `COMPLETED`, fetch its `result_id` via `GET /api/v1/cv/results/{result_id}`. Currently, `result_id` is the same opaque UUID as `document_id`.

7. To retry an individual failed document, call `POST /api/v1/cv/batches/{batch_id}/documents/{document_id}/retry`.

## API endpoints

| Method | URL | Purpose |
|---|---|---|
| GET | `/health` | CV API availability; certificate app can be down |
| POST | `/api/v1/cv/batches` | Multipart `files` repeated (up to 20), returns 202 |
| GET | `/api/v1/cv/batches` | Up to three recent batch summaries, newest first |
| GET | `/api/v1/cv/batches/{batch_id}` | All document statuses and result IDs |
| GET | `/api/v1/cv/results/{result_id}` | One CV's normalized JSON for UI review |
| POST | `/api/v1/cv/batches/{batch_id}/documents/{document_id}/retry` | Retry failed CV only |

Batch history returns up to three summaries in `batches`, and `next_cursor`
is always null. Each summary includes the batch ID, creation time in UTC,
status, and document counts. Use the batch detail endpoint to retrieve any
retained batch by ID, including its document statuses and result IDs.

Batch statuses are `QUEUED`, `PROCESSING`, `COMPLETED`, and
`FINISHED_WITH_ERRORS`. Document statuses are `QUEUED`, `PROCESSING`,
`COMPLETED`, and `FAILED`. Batch details expose a document's `error_code`
and `retryable` alongside its existing `error` message. A retryable error
indicates a temporary OCR failure. Credential and permission errors may need
operator action before retrying. CV request errors include an `error_code`
alongside `detail`.

Results contain `extractedData` with the supplied UI schema, including `companyCode`, `crewName`, `qualifications`, `experience`. Missing fields are `null`; `imageUrl`, `vesselId`, and unknown certificate IDs are `null`. `traningDate` represents **Date of Issue**, preserving the existing backend typo. Passport, CDC, SID, and other documents are all mapped into `qualifications`.

The first release is **heuristic**. Real-world handwritten table recognition depends on Textract cell segmentation, and some personal fields may need review or manual entry. No accuracy guarantee is implied. It does **not** include a spelling-correction LLM.

## File retention

Batch status responses include `elapsed_seconds`: wall time from queue creation
until the last document finishes (or time elapsed so far while running). Each
document includes `timing.queue_wait_seconds`, `timing.processing_seconds`, and
`timing.total_seconds`. Processing includes PDF rendering, Textract throttling,
requests/retries, normalization, and result storage. Upload transfer and validation
are excluded. Document timings describe the latest attempt after retry or recovery;
batch elapsed time remains measured from the original queue creation. Historical
jobs without recorded timestamps return `null` for unavailable timings. Restart
both API and worker after updating to apply the automatic SQLite migration.

By default, original PDFs and normalized extraction results are retained in `CV_DATA_DIR` until cleanup. No automatic deletion happens during normal operation. To delete finished batches **older than 72 hours**, after UI confirms an appropriate retention policy, schedule:

```powershell
python -m app.cv.worker cleanup
```

Do not run cleanup before users finish review. Adjust `CV_RETENTION_HOURS` as appropriate. The queue metadata and results both reside on the local persistent volume; back up or encrypt it according to your security requirements.

## Deploy on EC2

The Compose deployment runs one API container and one worker container on the
same instance. Both use the `cv_data` volume for SQLite, uploaded PDFs, and
result JSON. Keep the Docker volume on encrypted persistent storage and
back it up. Run one worker service per volume.

1. Attach the instance profile with `textract:AnalyzeDocument` permission in
   the configured Textract region. The SDK discovers the instance role
   automatically. The deployment does not require the AWS CLI, `aws login`, or
   AWS access keys. The worker needs outbound HTTPS to Textract. In Docker
   bridge networking with IMDSv2 required, set the instance metadata response
   hop limit to 2. [Boto3 credential chain](https://docs.aws.amazon.com/boto3/latest/guide/credentials.html)
   [EC2 container metadata settings](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-IMDS-new-instances.html)
2. Copy `.env.cv.example` to `.env` if you need overrides. Set
   `CV_ALLOWED_ORIGINS` to the exact HTTPS frontend origin or a comma-separated
   list when the frontend uses a separate origin. Leave it empty for
   same-origin routing. Textract defaults to Seoul (`ap-northeast-2`).
3. Start both services and verify the API from the EC2 host.

   ```bash
   docker compose up -d --build
   docker compose ps
   curl --fail http://127.0.0.1:8001/health
   docker compose logs --tail 100 cv-worker
   ```

### Frontend on the same EC2 instance

Serve the frontend and CV endpoints under the same HTTPS origin. The frontend
can use relative URLs such as `/api/v1/cv/batches` and
`/api/v1/cv/batches/{batch_id}/results` with `CV_ALLOWED_ORIGINS` left empty.

Compose publishes the API on `127.0.0.1:8001`. If the frontend's existing HTTPS
reverse proxy runs on the EC2 host, add this location to its authenticated
server configuration. The upstream URL preserves the full API path.

```nginx
location /api/v1/cv/ {
    proxy_pass http://127.0.0.1:8001;
}
```

If the proxy runs in a container, attach it to the CV Compose network and use
`http://cv-api:8001` as the upstream. Apply the frontend's existing access
controls to the CV route. The CV API uses one shared workspace, so users with
access share its batch history. Verify API availability with `/health` from the
EC2 host, then verify the worker's instance role with a synthetic PDF.

## Production caveats

- **Local access:** The CV API uses a single local workspace. Bind it to `127.0.0.1` for Postman testing. A shared deployment needs authentication and a server-verified tenant identity.
- **Fault isolation:** CV API and worker are separate processes from `app.api:app` (certificate app), so certificate startup/import failure does not block CV. Do not import `app.api` or certificate OCR modules from `app.cv`.
- **Queue topology:** Run one dedicated CV worker process per SQLite data directory (a lock prevents duplicate worker instances). The worker uses threads inside the process. For multiple servers, migrate to shared storage and a distributed queue.
- **AWS TPS:** The module uses a process-local Textract throttle, starting at `CV_TEXTRACT_TPS=1`. Verify Seoul-region account quotas; change only if your granted quota permits. AWS SDK retry may cause a repeated billable request after ambiguous errors.
- **AWS security:** The worker submits rendered pages directly to Textract, so it requires no S3 permissions.
- **Input:** Enforce ingress/proxy total upload size as well as per-file limit; block malware where applicable. PDFs are rendered in memory into JPEGs sent to Textract; source PDFs remain on disk until deletion.
- **Operational readiness:** Configure an encrypted persistent volume, monitoring, network egress to Textract, worker supervision/restart, backup policies and HTTPS. Avoid leaking personally identifying values in logs. Workers requeue interrupted documents on restart, which can lead to duplicate Textract billing.
- **UI review:** This API supplies preliminary OCR results only. User corrections and approved crew data belong to the existing business flow; CV service doesn't save crew records.

## Linux service commands

```bash
pip install -r requirements-cv.txt
export CV_DATA_DIR=/var/lib/crew-cv
uvicorn app.cv.api:app --host 127.0.0.1 --port 8001
python -m app.cv.worker run
```

## Tests (no AWS calls)

```bash
pip install -r requirements-cv-dev.txt
python -m pytest tests/cv -q
```

Tests stay in Git for pre-deployment validation. The production image excludes
test files and test dependencies.

## Follow-up before go-live

1. Keep the rank enum in `app/cv/ranks.py` synchronized with the backend and obtain optional certificate master data. Both `rank` and `experience[].rankPosition` return enum values such as `ABLE_SEAMAN` for `A/B` and `SECOND_ENGINEER` for `2/E`. Known roles outside the enum, such as Pumpman and Radio Officer, return `OTHER`. Blank or unrecognized rank text returns `null`.
2. Test actual `test-1.jpg` and `test-2.jpg` **as a combined PDF**. A scanned CV may use multi-row table headers or handwriting not reconstructed perfectly by the simple parser. Refine mapping using real Textract JSON and manually reviewed ground truth.
3. Add integration tests mocking Textract and fault isolation tests stopping certificate app while CV API and worker remain available.
4. Confirm format and required business enums with UI team.
