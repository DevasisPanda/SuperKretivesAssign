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
Copy-Item .env.example .env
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

Push the source to an original GitHub repository and create a Render Blueprint from `render.yaml` or a Python web service using the same settings. Set `GEMINI_API_KEY` in Render's environment dashboard. Wait for `/api/health` to return status ok and mode live, then run the sample and verify the deployment before sharing the URL.

## Architecture and security

The generation endpoint sees only the JD. Masked resume passages reach a separate embedding endpoint. Python applies bounded literal and action-context rules, ties evidence to its source, computes coverage and precomputes alternate orders. Instruction-bearing or otherwise unresolved files enter a visible unscored queue. A recruiter must acknowledge evidence before choosing a candidate.

The demo is intended for synthetic data. TXT files may be uploaded directly. PDF and DOCX review is restricted to exact bundled sample bytes until arbitrary binary parser isolation is validated. A resume claim needs independent human verification before real hiring decisions.

- [Architecture and product workflow](implementation.md)
- [System design and state](docs/system-design.md)
- [Security and integrity tests](docs/security.md)
- [AI model and retrieval rules](docs/model.md)
- [HTTP contract](docs/openapi.yaml)
