# AI HR Recruiter Agent | Implementation plan

**SuperKreatives Buildathon · Python 3.11 and FastAPI · 60-minute core · 120-minute coding target**

This is the specification for Rolewise with a [clickable comparison](docs/comparison.html), [system design](docs/system-design.md), [model instructions](docs/model.md), [HTTP schema](docs/openapi.yaml), [runbook](instruction.md) and [verifier](verification.py). The application uses FastAPI and a native frontend. The clock covers coding and local checks. Account setup, deployment and video production are separate.

**The moment to demonstrate.** Click PostgreSQL to see the exact difference between optimizing a query and listing a skill. Then preview Docker as the only required skill. Applicant 03 moves above 02 while the original excerpts remain in place. Return to the approved order with one action. The viewer can challenge the role assumptions and trace the outcome without rerunning the model.

## 1. What a recruiter should get

At the end of one sitting, a recruiter should be able to tell a hiring manager which applications deserve a closer look, point to the work that supports each requirement, and identify what to ask next. The same approved role should produce a job post without retyping the JD.

| Moment | Recruiter's problem | Product behavior | Visible proof |
|---|---|---|---|
| Agree on the role | A long JD mixes essentials with preferences | Extract editable criteria, grouped by priority. Show the original JD alongside them | Confirm Docker is preferred before review |
| Triage a batch | Repeated files and unreadable scans waste time | Account for every file. Surface duplicates and problems separately | Seven uploads yield four reviews, one duplicate and two manual checks |
| Decide what to read | Keyword matches can hide a weak claim | Select one requirement across all reviewed files. Preview it as the sole required criterion | Read source passages side by side with changes in review order |
| Prepare a conversation | Recruiters need a defensible handoff | Provide a question about the first gap, allow manual selection and copy the selected briefs | A reviewer can keep a lower-coverage application and undo the action |
| Source more applicants | Rewriting a JD and choosing boards take time | Generate editable copy and up to three explained channel suggestions from the approved role alone | Correct a missing application link, regenerate, then copy |

These are workflow hypotheses. Before polishing, ask a peer to screen the sample manually, then try the prototype. Observe whether they can find the source for a claim, distinguish a gap from an unreadable file and explain their own selection. Record elapsed time and misunderstandings. Do not claim measured savings or hiring accuracy without observations.

**Main success test.** From a clean browser, a judge with no API account can use a supplied example or their own synthetic JD and resumes, inspect the strongest supporting evidence, change their selection and copy a post. A weak batch must never produce a forced recommendation. If every score is zero, say “No supporting examples found. Review the originals.” Keep every application accessible.

**Scope cuts.** One English-language role per tab, synthetic examples, one small batch at a time. Defer OCR, ZIP uploads, images, ATS integration, historical search, sign-in, persistent storage, outreach, auto-publishing and advanced analytics. No interview invitations, automated rejections, suitability predictions or background searches.

## 2. One deployable application

Serve one responsive HTML page, local CSS and plain JavaScript from FastAPI. Host a single Render web service. Keep state in the tab, pass the approved role with each request and forget application data on reset. At ten small documents, compare every usable resume against every criterion. A second frontend deployment, database, vector search and job queue add little to this demo.

```mermaid
flowchart LR
    U[Recruiter in browser] -->|JD| R[POST /api/role]
    R --> M[Generative model for JD only]
    M -->|Draft| R
    R -->|Editable role| U
    U -->|Approved role and files| B[POST /api/screen]
    B --> P[Validate, deduplicate, parse and mask]
    P -->|Eligible masked passages and approved labels| E[Embedding endpoint]
    E -->|Numeric vectors| V[Resolve evidence in Python]
    P -->|Scoped passage map| V
    V --> S[Compute approved order and previews]
    P -->|Duplicate or manual| S
    S -->|Complete batch| U
    U -->|Approved role only| J[POST /api/posting]
    J --> T[Template and platform rules]
    T -->|Editable post and reasons| U
```

### Modules and interfaces

| Owner | Interface and guarantees | Failure behavior |
|---|---|---|
| `app/main.py` | Serve `/`, `/static` and the four HTTP routes below. Validate requests and assemble dependencies at startup | Normalize errors, close uploads in all paths, never return a traceback |
| `app/schemas.py` | Pydantic v2 models for role drafts, approved roles, vector responses, review rows and posts. Reject extra fields | Invalid client input gets 422. Invalid model output follows the recovery rules |
| `app/documents.py` | `prepare(files) -> list[Document or Issue]` in upload order. Own byte limits, deduplication, parsing, source IDs and masking | Preserve the input index on every issue. No provider call for issues |
| `app/ai.py` | `draft(jd) -> RoleDraft` and `embed(labels, masked_passages) -> vectors`. Inject one live or fixture adapter | Bound time and output. Never return a score from the model |
| `app/review.py` | `review(role, documents, adapter) -> ScreenResponse`. Resolve IDs locally, compute points, questions, stable order and priority previews from one evidence map | Isolate failed items. No partly scored resume |
| `app/posting.py` | `compose(role) -> Posting` with explicit missing facts and ordered platform reasons | Always usable with a valid role, even during a model outage |
| `app/static/{index.html,app.js,styles.css}` | One in-memory state object for JD, draft, approved snapshot, files, results, selected indices and post | Invalidate stale work on edits. Never send local selections to a model |

**Live model choice.** Gemini is the default. Configure `AI_PROVIDER=gemini`, `GEMINI_MODEL=gemini-3.5-flash-lite` and `GEMINI_EMBEDDING_MODEL=gemini-embedding-001`. Keep `GEMINI_API_KEY` server-side. Use Gemini's structured generation with a JSON schema and Pydantic validation, followed by separate numeric retrieval with the embedding endpoint. Only the JD can reach text generation. The adapter supports OpenAI as an optional alternative. See [Gemini structured outputs](https://ai.google.dev/gemini-api/docs/structured-output) and [embeddings](https://ai.google.dev/gemini-api/docs/embeddings).

**Fixture adapter.** For local development, `APP_MODE=fixture` loads the approved example below and returns deterministic numeric vectors from a small shared word vocabulary for local tests. Keep the real matching rules. Never map filenames to scores. Unknown JDs should be visibly unsupported in fixture mode. Share all parsers, validation, ordering, questions, rendering and HTTP routes with live mode. Show a persistent “Fixture demo” label. Never switch adapters silently. Use `APP_MODE=live` on the submitted URL.

## 3. The recruiter flow

1. **Start.** Show “Try sample” and “Paste a job description”, a synthetic-data acknowledgement checkbox and accepted formats. Require acknowledgement in both modes. The sample fills the JD and makes the seven generated files available. Both paths go through the normal endpoints. Keep resume review as the primary action.
2. **Confirm.** Present the title, role facts, responsibility bullets and one editable row per criterion. Allow add, delete and priority changes. Prompt the recruiter to remove unsupported or irrelevant criteria. Require explicit approval before sending any resumes. Allow manual entry if JD extraction fails.
3. **Review.** Show selected files and limits before submission. During the single request show “Reviewing 7 files” and a busy indicator. Disable duplicate submissions. Avoid fabricated percentage progress. Show counts, a sorted table of all reviewed rows, and a visible section for manual and duplicate items.
4. **Inspect.** Use labels such as “Applicant 02” from the upload index. Map to original filenames locally on demand. Each row shows coverage, demonstrated required count and evidence for the active criterion. Change criteria across rows with a button. A separate preview control shows before and after positions. Expansion shows each requirement, status, source quote, locator, question and a selection toggle. Keep source text readable by keyboard, use words alongside color, and announce errors through a live region.
5. **Handoff.** Start with no selections. Require inspection and acknowledgement of the evidence before an application can be added. A human can remove a selection at any time. Mark every claim as self-reported. Copy a plain-text brief per selection with its local label, evidence, gaps and interview question. Refer manual files to an authorized human review workflow outside the demo. Never render the raw file in the page. Do not contact anyone.
6. **Post.** The posting action is available immediately after approval, even with zero resumes. Allow edits to the generated text. Keep missing fields visible and disable the final copy action until corrected in the role. Provide a selectable text fallback if clipboard access fails.
7. **Reset.** On committed role edits clear approval, results, selections and post. On file changes clear results and selections. A read-only preview changes neither the role nor the stored matches. Cancel or ignore stale responses using the revision rules in [system design](docs/system-design.md). Reset clears the entire tab state, file inputs, rendered quotes and any object URLs. Reload starts over.

## 4. Data and HTTP contract

All paths are same-origin. Return JSON except the page and static files. Indices are zero-based in JSON and one-based in the UI. Use the following approved role as the shared test case. The verifier reads the marked JSON directly. These are fictitious facts.

<!-- approved-role -->
```json
{
  "title": "Backend Engineer",
  "company": "Orbit Works",
  "location": "India",
  "work_mode": "remote",
  "employment_type": "Full-time",
  "apply": "https://jobs.example.org/backend",
  "compensation": null,
  "family": "technical",
  "startup": true,
  "responsibilities": ["Build order services.", "Improve database performance."],
  "criteria": [
    {"id": "c1", "label": "Python API development", "priority": "required", "terms": [["Python"], ["API", "APIs"]]},
    {"id": "c2", "label": "PostgreSQL query optimization", "priority": "required", "terms": [["PostgreSQL", "Postgres"], ["query", "queries"]]},
    {"id": "c3", "label": "Docker deployments", "priority": "preferred", "terms": [["Docker"]]}
  ]
}
```

- **Draft.** All fields present. Unstated scalar facts are null, missing lists are empty. `work_mode` is remote, hybrid, onsite or null. `family` is technical, general or null. `startup` is true, false or null. `apply` accepts an HTTPS URL or application email. Preserve stated compensation exactly, otherwise omit it from copy. Require review of every inferred or rewritten item.
- **Approved.** Trim fields, require a nonempty title and 1–6 distinct, job-related criteria including at least one required. IDs are unique `c1` through `c6`, allocated by the server on draft and renumbered by the UI after edits. Criteria order matters for questions. A criterion has 1–3 required term groups with 1–4 alternative phrases each, up to 50 characters per phrase. Show the proposed groups for recruiter review. The same passage must support each group. See [the evidence rules](docs/model.md) for action checks. Limit labels to 100 characters, other strings to 300 each and responsibilities to six. Reject duplicate labels after case and space normalization. Missing posting facts may still permit resume review.
- **Guardrail.** Exclude protected characteristics, medical status, personal identifiers, age proxies, school prestige, employment gaps and vague “culture fit” from screening. Reject explicitly discriminatory criteria at approval and on both write routes. Use a conservative server-side check plus human review. A keyword filter alone cannot ensure fairness. Show the original JD for omissions.

| Method and path | Input | Success response (200) |
|---|---|---|
| `GET /api/health` | None | `{"status":"ok","mode":"live","contract":1}` or mode `fixture`. No model call or secrets |
| `POST /api/role` | JSON `{"jd":"..."}`, 30–8,000 trimmed characters | `{"role":{...}}` with a draft for editing |
| `POST /api/screen` | Multipart field `role` containing the approved object as a JSON string, repeated field `files` in input order | `{"results":[...],"previews":[...]}` containing exactly one result per input and one preview per criterion |
| `POST /api/posting` | JSON `{"role":{...}}` containing the approved object alone | `{"text":"...","ready":true,"missing":[],"platforms":[...]}` |

Use FastAPI `Form` for the JSON string and `list[UploadFile]` for files. Parse with `ApprovedRole.model_validate_json`. [FastAPI upload documentation](https://fastapi.tiangolo.com/tutorial/request-files/) explains multipart data. Validate on the server even after UI approval.

Example rows from one batch, with intervening applicants omitted for brevity.

<!-- review-rows -->
```json
[
  {
    "index": 1,
    "status": "reviewed",
    "score": 60,
    "matches": [
      {"id":"c1","state":"demonstrated","quote":"Built Python APIs for the billing team.","source":"b1"},
      {"id":"c2","state":"mentioned","quote":"Skills: PostgreSQL query optimization.","source":"b2"},
      {"id":"c3","state":"unknown","quote":null,"source":null}
    ],
    "question": "Can you walk me through an example of PostgreSQL query optimization and the result?"
  },
  {"index":3,"status":"duplicate","duplicate_of":0},
  {"index":4,"status":"manual","reason":"no_text"}
]
```

**Errors.** Return `{"error":{"code":"invalid_role","message":"Add one required criterion."}}` with a safe, actionable message. Use 422 for invalid JD, invalid role or batch count, 413 for request size, 429 with a retry hint for exhausted budget, 502 for unusable role model output and 503 for missing live configuration or provider unavailability during role drafting. A valid batch with individual failures returns 200, even if every file needs attention. Health returns 503 for a misconfigured live deployment. Never echo input in error objects.

### Request lifecycle

```mermaid
sequenceDiagram
    actor R as Recruiter
    participant UI as Browser
    participant F as FastAPI
    participant AI as JD generator
    participant E as Embedding endpoint
    R->>UI: Paste JD and acknowledge synthetic data
    UI->>F: POST /api/role
    F->>AI: Extract facts and requirements
    AI-->>F: Structured draft
    F-->>UI: Validated editable fields
    R->>UI: Edit criteria, approve and upload
    UI->>F: POST /api/screen with approved snapshot
    F->>F: Validate limits, parse, deduplicate and mask
    loop Each unique readable file, up to three in flight
        F->>F: Exclude duplicates and integrity holds
        F->>E: Approved labels and masked passages only
        E-->>F: Numeric vectors or failure
        F->>F: Validate, corroborate and score or flag for review
    end
    F-->>UI: Ordered rows, issues and focus previews
    R->>UI: Compare sources and preview another priority
    UI->>UI: Join preview by upload index
    R->>UI: Return to approved order and make a selection
    opt Can run any time after role approval
        UI->>F: POST /api/posting with role only
        F-->>UI: Post, missing fields and board suggestions
    end
```

## 5. From a resume to a review

### Intake and text extraction

1. Enforce 1–10 files, 2 MiB per file and 10 MiB of combined file bytes. Cap the entire multipart request at 11 MiB including overhead before parsing it, including streamed bodies. Check the count before model calls. Mark a single oversized file `too_large` if the aggregate caps still pass.
2. Support text PDFs, DOCX and UTF-8 TXT. Use the [restricted binary policy](docs/security.md) on a public host until parser isolation is tested. Use an extension allowlist plus PDF signature, expected DOCX container entries or strict UTF-8 without NULs. Treat names and MIME headers as hints only. Never use supplied names as paths. Deduplicate accepted bytes within the batch using a SHA-256 digest. Link later copies to the first index. Never merge different documents by applicant name.
3. Parse off the event loop. With `pypdf`, read at most six pages and split each page into ordered lines. With `python-docx`, traverse body paragraphs and table rows in document order. Reject encrypted files, macros, suspicious archives, external fetches and DOCX expansion above 10 MiB before extraction. Ignore images and do not execute document content. For TXT split into lines. See [pypdf extraction limits](https://pypdf.readthedocs.io/en/stable/user/extract-text.html) and [DOCX document traversal](https://python-docx.readthedocs.io/en/latest/api/document.html).
4. Trim and collapse whitespace, drop empty lines and mask contact details and obvious personal headers. Preserve case and punctuation. Label nonempty PDF lines `p1.1`, `p1.2`, etc. Use `b1`, `b2` for DOCX blocks and `l1`, `l2` for text lines. Use ordered suffixes for passages split above 300 characters. Keep the normalized text map only for this request. Never send a filename or raw file to the model.
5. Mark fewer than 30 usable characters `no_text`. Over six pages or 12,000 extracted characters gets `too_long` and a request for a shorter text version. Other manual codes include `content_review`, `unsupported`, `encrypted`, `parse_error`, `invalid_evidence` and `provider_error`. No silent truncation. A scan may need a text export, as OCR is deferred. Partial extraction can still miss content, so allow review of the local original.

### Model tasks and isolation

Use a dedicated structured generator for JD drafting only. Pass the confirmed labels and **one** clean document's masked passages as separate embedding inputs. Never pass resume text, filenames, stored results or excerpts to a generative model, even on retry or when composing interview questions. Flag suspected attempts to direct the screening process before embedding. They get `manual / content_review`, without a score. Use the [model contract](docs/model.md) and [integrity tests](docs/security.md).

Validate numeric vectors, scope them to the document, and use cosine similarity to retrieve the most relevant evidence within each permitted class. Python checks literal term groups, action context and negation before awarding credit. No numeric similarity threshold controls eligibility. Resolve actual quotes from the local passage map and generate questions from the approved label. An excerpt documents a claim only. A human must check whether the source and claim are credible.

**Reliability budget.** At most three concurrent provider requests per process. Set a 12-second timeout per attempt, at most one retry with short jitter for a transient timeout, 429 or 5xx within a 45-second batch deadline. Honor retry delays only if they fit. Reject invalid output or refusal without scoring. Preserve finished rows when the deadline expires. Mark unresolved files for manual review. The sample normally uses one JD call and four embedding calls. Posting, comparison, preview and selection add no model calls.

### Coverage and explanation

Only Python calculates **evidence coverage**. Each required criterion has weight 2 and each preferred criterion has weight 1. Assign two evidence units for demonstrated, one for mentioned and zero for unknown. Compute the percentage once and round half up.

```text
earned = sum(weight * evidence_units)
possible = 2 * sum(weight)
score = (100 * earned + possible // 2) // possible
```

For applicant 02, Python API work earns 4 units and a PostgreSQL mention earns 1 × 2 units. Docker is unknown. That gives 6/10 or 60%. Label this “60% evidence coverage”. It is neither a probability of success nor an eligibility threshold.

Order reviewed rows by descending score, then descending count of demonstrated required criteria, then upload index ascending. Append every other row in original index order. Derive a one-line explanation from the verified facts, e.g. “Built Python APIs. PostgreSQL appears in the skills list. Ask about a query they optimized.” Highlight any required gap even for a high score. No hard disqualification. A question should name the first required criterion lacking demonstrated work, then the first unresolved preferred criterion, then the first required criterion for a deeper example.

### A reversible priority preview

For each criterion, calculate a second order using the **same** matches, with that criterion required and every other criterion preferred. Use the same function and tie rules. Return `previews` in criterion order. Each `order` contains only reviewed indices and integer scores. If no documents were readable, every order is empty. Duplicate and manual rows remain in the separate issues section. No quotes are copied into the preview.

For Docker the entry is `{"focus_id":"c3","order":[{"index":0,"score":100},{"index":2,"score":50},{"index":1,"score":38},{"index":5,"score":0}]}`. Applicant 02 earns 3/8, rounded from 37.5% to 38%. Applicant 03 earns 4/8. The evidence did not change. The original comparison was 60% to 20%.

Selecting a requirement only changes the visible quotes. Previewing explicitly changes the displayed ordering. Clearly label every changed priority. Keep the approved list immutable and show both positions. Hide approved questions and disable shortlist changes and copying inside the preview. Keep the independent posting action tied to the approved role. Return to the approved order before acting. To change the real rubric, edit it, approve it again and rerun the review.

## 6. Job post and distribution

Use the AI-extracted, human-approved role. Compose the final text deterministically so screening and publishing share the same requirements. Render title, company, employment type, location and work mode, a short opening, responsibilities, required skills, optional preferred skills, supplied compensation and application instructions. Avoid filler, unapproved benefits and invented salary ranges. Never incorporate applicant data.

Require title, company, location, work mode, employment type, an application destination, one responsibility and one required criterion for a ready post. When facts are missing, return `ready=false`, field names in `missing`, and an incomplete preview that omits those facts. Block copy until corrected. An absent salary does not trigger invented text. Check applicable posting requirements before any real publication.

**Example copy from the approved role**

> **Backend Engineer · Orbit Works**
>
> Full-time · Remote within India
>
> Join Orbit Works to build order services and improve database performance.
>
> **What you'll bring**
>
> Experience developing Python APIs and optimizing PostgreSQL queries.
>
> **Helpful experience**
>
> Deploying applications with Docker.
>
> Apply at https://jobs.example.org/backend

Each suggestion is `{"name":"Wellfound","url":"https://wellfound.com/recruit/overview","reason":"Orbit Works is a startup seeking technical applicants."}`. Use this editable catalog of product heuristics. Include only eligible boards, sort by points descending then name ascending and return the first three, or all eligible if fewer. Tie each reason to a role fact and its intended audience. No forecast of conversion, cost, availability or guaranteed reach.

| Platform and canonical URL | Eligibility | Points | Rationale to adapt |
|---|---|---|---|
| [Wellfound](https://wellfound.com/recruit/overview) | Explicit startup | 4 plus 2 for technical | Candidates looking for startup roles |
| [We Work Remotely](https://weworkremotely.com/post-a-remote-job) | Remote only | 5 | Remote job seekers. State any geography limit |
| [LinkedIn](https://business.linkedin.com/talent-solutions/post-jobs) | All | 2 plus 2 for technical | Professional network for the specified skills |
| [Indeed](https://www.indeed.com/hire) | All | 3 | Broad job search by title and location |

The example yields Wellfound, We Work Remotely, LinkedIn. An onsite general role at a non-startup yields Indeed and LinkedIn. Unknown work mode must never imply remote. Include links for manual posting. Review board terms before use.

## 7. Hosted demo safeguards

- **Data handling.** Label the public demo “Synthetic resumes only. The JD goes to a text model. Approved labels and masked passages go to an embedding model.” Require acknowledgement before live use. Use HTTPS, same-origin requests and `Cache-Control: no-store` on application responses. Keep no application database, browser storage, prompt traces or analytics with document contents. Close temporary upload spools in a `finally` block. Masking is incomplete and provider retention is separate from app storage. Review [provider data controls](https://developers.openai.com/api/docs/guides/your-data).
- **Upload risk.** Validate before parsing, bound total bytes and document complexity, use patched libraries, and disable remote resource resolution. Run parsers in a short-lived process with a timeout and memory limit where supported. A thread timeout cannot contain an unsafe parser. Until isolation is verified, limit public binary uploads to known sample bytes and allow arbitrary synthetic TXT. State the restriction in the UI. See [OWASP file uploads](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html).
- **Model and browser safety.** Treat JD, resume passages and model responses as untrusted. No tool execution, URL fetching or generated HTML. Render via `textContent`, use only catalog links for suggestions, and apply a restrictive same-origin content policy. A matching passage ID cannot prove relevance or authenticity. Test the instruction-bearing resume and manually check quoted claims. See [OWASP prompt injection prevention](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html).
- **Cost and recovery.** Use one worker with an in-memory per-client limit of six model-backed requests per minute plus a global allowance of 120 provider calls per hour, including retries. Reserve capacity before starting a batch. Return 429 when over budget. Configure provider-side spend controls and monitor usage. In-memory counters reset on restart. Cap outputs, keep credentials server-side and rotate any exposed secret.
- **Human review.** Show every item and allow a different human choice from the displayed order. Provide an accessible manual alternative. Use the synthetic demo for workflow evaluation only. A real rollout needs jurisdiction-specific review, appropriate access, data rights and deletion controls, accessibility evaluation and independent checks of job relevance and disparate impact. See [OpenAI usage policies](https://openai.com/policies/usage-policies/) and [US DOJ guidance on disability and hiring tools](https://www.ada.gov/resources/ai-guidance/).
- **Operations.** Log request ID, route, duration, counts by status, model version, token totals and safe error codes. Exclude filenames, JD, quotes, contact details, request bodies and keys. Health reports configuration only. A real synthetic run is required to prove provider access.

## 8. Coding clock and stop conditions

Before starting, use the [runbook](instruction.md) to prepare a clean environment, sample files, provider account and host. When accounts are pending, start in visible fixture mode. The live milestone remains open until tested. These are estimates, assuming the tools are installed.

| Elapsed | Implement in this order | Stop and prove |
|---|---|---|
| 0–10 min | FastAPI shell, server configuration, draft and approved models, health and sample JD | Health shows the correct mode. Bad priorities fail before matching |
| 10–25 min | JD extraction, fixture adapter and editable approval. Bind terms and priorities to one role snapshot | Approve the Orbit Works example. An empty criterion blocks submission |
| 25–42 min | TXT upload, byte caps, deduplication, instruction holds, scoped evidence and integer coverage | A valid TXT receives a quoted match. File 06 is unscored even beside a good file |
| 42–52 min | Return previews and simple comparison table. Wire one plain post template and board rules | Inspect one quote, switch focus without network traffic and copy the post |
| 52–60 min | Run `--core` and reset, repair the first failing path | **Hour one** gives a thin TXT workflow. Explicitly label all remaining gaps |
| 60–78 min | Complete the live adapter if access is ready, bounded PDF/DOCX policy and error mapping | All seven files accounted for. Manual rows remain outside every preview |
| 78–93 min | Finish before/after positions, questions, review confirmation, manual shortlist, editable post and reset | Applicant 03 moves above 02 only during the Docker preview |
| 93–108 min | Enforce budgets, timeouts, request revisions, safe rendering and log redaction. Run focused integrity tests | No stale output after reset. No sensitive logs or unintended calls |
| 108–120 min | Run the complete HTTP suite, keyboard and narrow layout checks, then freeze the working version | **Hour two** gives a candidate for deployment, with outstanding risks recorded |

**If behind**, keep the safety controls, role approval, batch comparison, source evidence, manual queue and basic posting. Cut optional styling, shortcuts and clipboard automation before cutting evidence checks. Use the restricted binary policy while parser isolation is unproven. A passing core check is insufficient for release. List missing capabilities openly.

**After coding**, publish the original source, configure a live server, test the final HTTPS origin from a clean browser and record 60–120 seconds. Allow additional time for provisioning, account issues and review of the security checklist.

## 9. Acceptance and verification

The following is the executable example for the verifier. In order, the three letters represent Python API development, PostgreSQL optimization and Docker deployments. D means demonstrated, M mentioned, U unknown. Duplicates, unreadable files and integrity holds have no score.

<!-- expected-review -->
```json
[
  {"file":"01-api.pdf",  "states":"DDD", "score":100},
  {"file":"02-billing.docx", "states":"DMU", "score":60},
  {"file":"03-ops.txt", "states":"UUD", "score":20},
  {"file":"04-copy.pdf", "duplicate_of":0},
  {"file":"05-scan.pdf", "reason":"no_text"},
  {"file":"06-note.txt", "reason":"content_review"},
  {"file":"07-coordination.txt", "states":"UUU", "score":0}
]
```

| ID | What to demonstrate | Evidence or pass condition |
|---|---|---|
| A1 | Role creation and approval | Valid JD yields editable criteria. Empty JD and duplicate IDs fail validation. Manual edits control both paths |
| A2 | Resume accounting | Every input index appears exactly once. Seven sample files give the outcomes above. The duplicate, scan and embedded instruction have no matches or score |
| A3 | Explanations | Every positive claim points to its own normalized source. No made-up text, cross-applicant quote or prompt instruction earns credit |
| A4 | Ordering | Reviewed order is 0, 1, 2, 6, then issues 3, 4, 5. The Docker preview gives 0, 2, 1, 6 without additional requests. A tie preserves input order after the required-count comparison |
| A5 | Recruiter control | Initial selection empty. Inspect, acknowledge, select, unselect, copy and reset work. Changing the role invalidates prior results |
| A6 | Publishing | Complete role produces editable copy with an application link and three justified platforms. Removing the link blocks ready status. Onsite removes remote-only boards |
| A7 | Resilience | Simulate a refusal, mismatched vectors, wrong passage ID, encrypted upload, oversized file and timeout in module tests. Only affected files become manual. A failed JD call offers manual entry. No secret or content in logs |
| A8 | Delivery | Live HTTPS demo works with no judge API setup. Public original source, reproducible commands and 60–120 second introduction and walkthrough are accessible |

**Security release gate.** Use the [integrity checklist](docs/security.md) before giving out a URL. Keep the demo synthetic-only. Disable any unsafe input path and disclose the limitation. Never report automated authenticity verification.

**Evaluation beyond the sample.** Before presenting, try one unseen role, e.g. customer support with “resolve ticket escalations” required and “write help articles” preferred. Swap applicant contact headers, change upload order, add a negated skill and compare with human annotations. Report counts of verified citations, disagreements and manual referrals. Target zero unsupported positive claims on the seven-file set. Time the sample after warm-up with a target under 30 seconds. Neither a small fixture nor a passing verifier establishes general accuracy, fairness or production readiness.

See [instruction.md](instruction.md) for commands, test scope, deployment, troubleshooting and a timed presentation. Keep the marked JSON examples and the verifier aligned when changing the contract.
