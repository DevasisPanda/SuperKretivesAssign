# Builder's guide | AI HR Recruiter Agent

**Start here.** Open [the clickable comparison](docs/comparison.html) locally, select **Docker**, then preview it as the only requirement. That is the interaction to build. This is an offline illustration with no AI calls. Read [the 60–120 minute coding sequence](implementation.md#8-coding-clock-and-stop-conditions) and use this file for commands. Deployment and recording come afterward.

| When you need to decide | Open |
|---|---|
| What counts as a complete recruiting workflow | [Product plan and scoring examples](implementation.md) |
| What the frontend sends and receives | [OpenAPI 3.1 contract](docs/openapi.yaml) |
| How to isolate files, handle races and recover | [System design](docs/system-design.md) |
| How to draft a role and match evidence | [Model instructions](docs/model.md) |
| Which inputs stay unscored and what blocks release | [Security and integrity checks](docs/security.md) |
| What can run now and what needs an app | [Verifier](verification.py) and the commands below |

## 1. Run now

From the project folder in Windows PowerShell, use Python 3.11 or newer. No API key, network connection or third-party package is needed for these two commands.

```powershell
python verification.py
python verification.py --export demo-data
```

The first command checks the documented examples, generated documents, scoring arithmetic, tie rules and platform rules. A skip message for the application is expected here. The second command runs the same checks and creates a **new** directory. Choose another name on a repeat run to avoid overwriting any work.

| Export | How to use it |
|---|---|
| `demo-data/jd.txt` | Paste this fictional JD or prefill it with “Try sample” |
| `demo-data/approved.json` | Use as the human-confirmed role in fixture mode and as a reference when comparing an AI draft |
| `demo-data/resumes/` | Select all seven in filename order. File 06 simulates an instruction. File 07 is an unrelated clean resume |

The offline run checks the specification and reference calculations. An application can still be missing or broken after it passes. The verifier exits 0 when all requested checks pass, 1 on a failed check and 2 on invalid command-line usage.

## 2. Prepare before starting the coding clock

**Assume account access is unverified.** Check GitHub repo creation and public visibility, Render project access and secrets, model access, billing limits, and permission to make a synthetic call to each model. A local environment check cannot verify these accounts. If access is pending, use the fixture path explicitly. Do not publish fixture mode as the live product.

Create a clean environment. These are future application dependencies. Install the test tools separately so production does not need Chromium.

```powershell
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install --upgrade pip
& $python -m pip install -r requirements.txt
& $python -m pip install pytest httpx
$env:APP_MODE = "fixture"
& $python verification.py --preflight
```

`--preflight` checks installed distribution metadata and mode variables, never sends a request or prints a credential. The normal offline command does not require these packages. In live mode preflight also needs the three variables in section 3. Verify real JD and embedding access with the running app before judging.

Use a clean Linux install of the pinned requirements to validate the deployment build. If the Windows freeze contains OS-specific packages, regenerate the deployment pins on Linux. Add `.venv/`, `.env*` except a blank `.env.example`, `__pycache__/`, test caches, local uploads and recordings to `.gitignore` before staging. A public repo may include the generated fictional examples. Never include real resumes, API keys, provider logs or copied project code.

### Planned project layout

```text
app/
  __init__.py
  main.py            FastAPI routes, static files, admission controls
  schemas.py         request, model and response validation
  documents.py       upload policy, text extraction and passage IDs
  ai.py              JD generation and numeric embedding adapters
  review.py          evidence, coverage, questions and previews
  posting.py         post template and board catalog
  static/
    index.html
    app.js
    styles.css
docs/                comparison, OpenAPI, model, security and system design
demo-data/           generated synthetic examples
tests/               module tests for parser, provider and UI failure cases
.env.example         names only
.gitignore
requirements.txt
README.md
implementation.md
instruction.md
verification.py
```

Expose only the synthetic sample files from `demo-data` for “Try sample”. Do not mount the repository root. The app must work independently of the verifier. Implement the business logic in the application and keep the verifier as a separate consumer of its public contract.

### While coding

1. Keep [the timer](implementation.md#8-coding-clock-and-stop-conditions) visible. Establish health and an editable role first. Make a real JD call early if access is available. Use the fixture adapter only in explicitly selected fixture mode.
2. Wire TXT, a visible unscored queue and provider isolation before any custom binary parsing. A document must never enter a generation prompt. The embedding adapter receives only approved skill labels and masked synthetic passages. See [the matching rules](docs/model.md).
3. Drive the table from the response. Render it like the [offline design](docs/comparison.html) with live data. Never ship the example's hardcoded names, weights or outcomes as application logic. The first-hour command checks TXT, the posting path and preview data.
4. Finish the release candidate with file handling, acknowledgement before shortlisting, copy and reset. Test [S01–S12](docs/security.md#test-before-exposing-the-demo) and record pending checks honestly. A passing HTTP test alone does not establish integrity.
5. Use a simple test log with columns for date, commit, mode, test ID, expected outcome, observed outcome and status. Record **pass**, **fail** or **untested**. Keep raw applicant data and secrets out of this log.

## 3. Start the future app

After `app/main.py` exposes `app`, use this local fixture command from the project root.

```powershell
$env:APP_MODE = "fixture"
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

For a live run, stop the fixture process. Set `GEMINI_API_KEY` in the ignored local `.env` or hosting secret manager. The following masked local prompt is an alternative.

```powershell
$env:APP_MODE = "live"
$env:AI_PROVIDER = "gemini"
$env:GEMINI_MODEL = "gemini-3.5-flash-lite"
$env:GEMINI_EMBEDDING_MODEL = "gemini-embedding-001"
$secret = Read-Host "Gemini API key" -AsSecureString
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new("", $secret).Password
Remove-Variable secret
& .\.venv\Scripts\python.exe verification.py --preflight
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Stop with Ctrl+C and run `Remove-Item Env:GEMINI_API_KEY` if you used the temporary environment value. The judge never enters a provider key. A missing key in live mode must fail readiness visibly. Keep the selected mode visible.

## 4. Verify the running app

Run in a second terminal from the same folder. The verifier always checks the offline examples first. For HTTP it sends only built-in synthetic data to the specified origin. Use a server you control. Plain HTTP is accepted only on loopback.

At minute 60 run the first command. Run the second once both binary formats and full review behavior are in place.

```powershell
python verification.py --url http://127.0.0.1:8000 --core
python verification.py --url http://127.0.0.1:8000
```

The `--core` path sends the JD and four TXT uploads. Expect one Docker example at 20%, one unrelated resume at 0%, one content hold and a duplicate. It checks posting and all three alternate orders. It skips binary and browser coverage.

Both commands require a fixture server unless you add `--allow-live`. The full HTTP suite checks the page and health, invalid inputs including client-supplied scores, JD extraction, seven files, exact source locations and quotes, approved and alternate orders from a single response, and three posting cases. It simulates human approval by submitting the known example role after checking the draft. Expected coverage is 100, 60, 20 and 0. When Docker becomes the only required criterion, applicant 03 rises to 50% and applicant 02 falls to 38%. File 06 must stay unscored in all views.

In fixture mode the full run also sends a separate five-file TXT batch for repeated skill claims, negation, a legitimate security project and a reformatted instruction. One mention and five repeats must earn the same 20%. Both the negated claim and unrelated security research are reviewed at 0%. The instruction receives an unscored hold. This supplementary test is skipped on a live server. Check provider isolation with local test doubles because HTTP responses alone cannot prove what was sent upstream.

### Optional browser run

```powershell
& .\.venv\Scripts\python.exe -m pip install playwright
& .\.venv\Scripts\python.exe -m playwright install chromium
& .\.venv\Scripts\python.exe verification.py --url http://127.0.0.1:8000 --browser
```

The browser uses the actual draft from the server and the normal approval action. Provide the following `data-testid` hooks in addition to accessible labels. Use a fresh page with no preselected applicants.

| Hooks | Expected behavior |
|---|---|
| `jd`, `consent`, `extract`, `approve` | Editable JD, synthetic-data checkbox, extract button, then approval button once a valid draft exists |
| `files`, `screen`, `result` | Multiple file input, submit action, one result element per input including issues. Show the percentage on reviewed rows |
| `compare-<skill>`, `preview` | Generate the comparison hook from the first word of the approved label. Use the visible Docker label to locate the Docker comparison. The preview button toggles the projection and restores it without requests. Rows include “Applicant 02” and “Applicant 03” |
| `inspect-0`, `evidence-0`, `ack-0`, `select-0` | Expand, show the source, acknowledge the review, then enable the selection checkbox for index 0. Repeat for other reviewed indices |
| `selected-count` | A numeric count, initially 0 |
| `posting`, `post-text`, `platform` | Generate button, editable textarea and one element per recommendation |
| `reset` | Clear immediately, restoring an empty JD and removing result elements |

For the **live** HTTP and browser checks use the final origin, without a path. Replace the example hostname.

```powershell
& .\.venv\Scripts\python.exe verification.py --url https://your-service.onrender.com --allow-live --browser
```

`--allow-live` requires a live health response and authorizes provider costs. The core run normally makes three provider calls, the full HTTP suite makes five and the browser adds five, before retries. Invalid input must fail before consuming provider quota. Without that flag the verifier stops at live health. A deliberately strict live test can fail when the model's interpretation differs. Inspect the specific source and rubric before changing expectations. Never hardcode test scores in the app.

## 5. Deploy for judging

1. Create an original GitHub repository when development starts. Commit the app, example data, tests, dependency pins, README and these planning files. Document third-party packages and their licenses. Inspect the staged diff and commit history for secrets before publishing.
2. Connect the repo to Render via the Blueprint at its root. For manual Web Service configuration, use the exact build command, start command, Python version and health path in the [deployment guide](README.md#deploy-to-render). Render supplies the port. The build runs the offline verifier and checks dependency compatibility before startup.
3. Import the included `render.yaml` Blueprint or configure `APP_MODE=live`, `AI_PROVIDER=gemini`, `GEMINI_MODEL=gemini-3.5-flash-lite`, `GEMINI_EMBEDDING_MODEL=gemini-embedding-001` and secret `GEMINI_API_KEY` in the hosting dashboard. Use `/api/health` for health checks. See [FastAPI deployment](https://render.com/docs/deploy-fastapi), [server-side settings](https://render.com/docs/configure-environment-variables) and [health checks](https://render.com/docs/health-checks).
4. Complete the [security checks](docs/security.md) and disclose any restricted formats. Open the final HTTPS URL in a private window. Verify that the “Try sample” path works without login or API setup, and that a different synthetic JD and batch work too. Run the live checks once. Save the tested commit ID, elapsed time and any limitations in the README. If the deployment breaks, restore the last verified commit and recheck health and the sample.
5. Check an unauthenticated GitHub view, a clean clone, and the recorded video link. Confirm the app works after reload and on a narrow screen. Check again before judging for cold starts, quota and expired credentials.

### Manual checks the verifier does not replace

- Inspect and acknowledge the source for applicant 02. Confirm the PostgreSQL mention is weaker than demonstrated work. Compare applicant 03's Docker evidence with the role. Try selecting the lower-scoring row and copying the brief.
- Remove an approval, edit a criterion and ensure the old result cannot be copied. Try resetting during a slow request. A late response must leave the new session untouched.
- Try a scanned PDF, a malformed document and a slow provider in local tests. Check that manual review offers a useful remedy, such as “Upload a text PDF or TXT version.” Test that a quoted line actually supports the assigned criterion.
- Inspect the post for invented pay, work arrangements and application details. Copy the edited version and open each platform link manually. Confirm switching to onsite changes the recommendations.
- Navigate with the keyboard, check focus and error messages, and review logs for sensitive data. The browser check does not verify copy contents, accessibility, provider identity, data deletion, real-world hiring quality or compliance.

| Symptom | First action |
|---|---|
| Health 503 | Check live mode variables and redeploy. Never paste a key into the UI |
| HTTP 422 on a valid batch | Confirm one JSON-string `role` form field and repeated `files` fields. Check IDs after edits |
| Repeated manual results | Inspect safe error codes. Distinguish extraction failure, bad passage IDs and provider failure before retrying |
| HTTP 429 | Wait for the indicated retry window. Check provider quota and app limits before another paid run |
| Browser cannot launch | Install Playwright and Chromium with the same virtual environment used for verification |
| Wrong coverage or order | Compare criterion IDs, approved priorities, source mapping and integer rounding. Do not sort by filename |

## 6. Submission and 90-second demo

Put the **live demo URL**, **video URL** and a one-sentence explanation at the top of the GitHub README. Follow with sample steps, architecture, setup, environment variable names, verification commands, original contributions, limitations and synthetic-data policy. Use actual URLs and results only after testing. Call the outcome evidence coverage. Do not promise to detect all false claims or prevent all manipulation.

| Time | Show | Suggested narration |
|---|---|---|
| 0–10 s | Introduce yourself on camera, then show the app | “I'm [your name]. I built this to help a recruiter decide which resumes to read first and what to ask each applicant.” |
| 10–23 s | Load the JD and confirm requirements | “For this backend role, Python APIs and database optimization are essential. Docker is a preference. I can fix the rubric before any resume is reviewed.” |
| 23–40 s | Select seven files, show the issues | “We have a duplicate, an unreadable file and an instruction aimed at the reviewer. That last file goes to a human without a score.” |
| 40–63 s | Click PostgreSQL, preview Docker, return and inspect | “Here is a project and here is just a skill mention. If Docker becomes the main requirement, applicant 03 moves ahead of 02. Same evidence, no new AI call. I check the original before shortlisting.” |
| 63–80 s | Generate and edit the post, show board reasons | “The same approved role gives me a post and suggestions for reaching startup and remote applicants.” |
| 80–90 s | Show the demo and GitHub links | “Try it with the sample data. The repository includes the implementation and a repeatable verification run.” |

Keep the final recording between 60 and 120 seconds. Hide credentials and unrelated tabs. Verify the final GitHub repo, live demo with APIs configured and video are all accessible to judges. Label any simulated or prerecorded step accurately.
