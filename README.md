# Rolewise

An AI recruiter assistant that turns a job description into an editable, human-approved rubric, compares resume evidence requirement by requirement, and drafts a job posting with platform suggestions.

## Try the demo

1. Load the fictional Orbit Works role and approve its requirements.
2. Load the seven sample applications and review them.
3. Compare PostgreSQL to distinguish demonstrated work from a skills-list mention.
4. Select Docker and preview it as the only required criterion. Applicant 03 moves above Applicant 02 using the same evidence.
5. Return to the approved order, inspect and acknowledge supporting passages, then choose a shortlist or generate the job posting.

## Run locally

Python 3.11+, Windows PowerShell:

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Enter your Gemini key in the ignored `.env` file. Configure the text-generation and embedding models there. Start the server:

```powershell
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

For the reproducible keyless example, set `$env:APP_MODE = "fixture"` before launching. This mode uses the bundled JD and deterministic word vectors. Clear that value with `Remove-Item Env:APP_MODE` to return to the .env configuration.

## Verify

```powershell
python verification.py
python verification.py --url http://127.0.0.1:8000 --core
python verification.py --url http://127.0.0.1:8000
```

The HTTP commands above expect fixture mode. Add `--allow-live` for a live provider run. For browser testing, install Playwright and Chromium in a test environment and add `--browser`.

## Deploy to Render

### Blueprint (recommended)

1. Open the [Render dashboard](https://dashboard.render.com/), choose **New > Blueprint**, and connect the [SuperKretivesAssign repository](https://github.com/DevasisPanda/SuperKretivesAssign).
2. Select the `main` branch and the root `render.yaml` file. It configures one free Python web service with automatic deployments.
3. Enter your Gemini API key when Render prompts for `GEMINI_API_KEY`, then deploy. If you are syncing an existing Blueprint, add the key in the web service's Environment settings.
4. Wait for deployment to complete and open the assigned HTTPS URL. Visit `/api/health` and confirm it returns `{"status":"ok","mode":"live","contract":1}`. Then complete the sample workflow to verify both Gemini endpoints.

### Manual web service settings

Use these values if you prefer **New > Web Service**.

| Setting | Value |
|---|---|
| Branch | `main` |
| Root Directory | Repository root (leave blank) |
| Runtime | Python 3 |
| Instance | Free |
| Build Command | `python -m pip install -r requirements.txt && python -m pip check && python verification.py` |
| Start Command | `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --no-access-log` |
| Health Check Path | `/api/health` |

Add the following environment variables in Render. The value of `PORT` is provided by Render.

| Variable | Value |
|---|---|
| `PYTHON_VERSION` | `3.11.11` |
| `APP_MODE` | `live` |
| `AI_PROVIDER` | `gemini` |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` |
| `GEMINI_EMBEDDING_MODEL` | `gemini-embedding-001` |
| `GEMINI_API_KEY` | Your Gemini key (enter in Render) |

If the health check returns 503, check the environment variables and redeploy. Health confirms configuration. A successful sample review confirms the live provider calls.

Render's free service can take about a minute to wake after 15 minutes of inactivity. Open it before the judging session and verify a sample review again. See the [Render free service limitations](https://render.com/docs/free).

## Architecture and security

The generation endpoint sees only the JD. Masked resume passages reach a separate embedding endpoint. Python applies bounded literal and action-context rules, ties evidence to its source, computes coverage and precomputes alternate orders. Instruction-bearing or otherwise unresolved files enter a visible unscored queue. A recruiter must acknowledge evidence before choosing a candidate.

The demo is intended for synthetic data. TXT files may be uploaded directly. PDF and DOCX review is restricted to exact bundled sample bytes until arbitrary binary parser isolation is validated. A resume claim needs independent human verification before real hiring decisions.

- [Architecture and product workflow](implementation.md)
- [System design and state](docs/system-design.md)
- [Security and integrity tests](docs/security.md)
- [AI model and retrieval rules](docs/model.md)
- [HTTP contract](docs/openapi.yaml)
