# Resume integrity and security release checklist

**Status** — Design requirements for a synthetic-data demo. The application has not been implemented or security-tested. The offline verifier tests examples and response checks. It cannot certify a deployment.

## What a recruiter can trust

The system can show where a claim appears, whether the approved rules gave it credit, and whether a file needs inspection. A real-looking document, a citation or an accurate score cannot establish identity, authorship or truth. A fabricated project can read like a real one. Never label an applicant “verified”, “fraudulent” or “safe” from a resume alone.

**Release rule.** Resume content must have no path to change instructions, criteria, weights, application settings, selection state or another applicant's evidence. A file with an unresolved integrity concern belongs in a visible manual queue with **no score, no rank, no priority preview and no automatic selection**. Keep the rest of the batch usable. Block the affected capability if its safeguards cannot be demonstrated.

## Controls in execution order

| Step | What can go wrong | Required enforcement | Result on failure |
|---|---|---|---|
| 1. Role | Instructions in the JD try to change policy or add irrelevant criteria | Send only the JD to the drafting model as user data. No tools. Validate the returned fields, show the source JD and require human confirmation of criteria, term groups and priorities. Revalidate every submitted field. Never accept a numeric weight or a client-supplied score | 422 for invalid input. Rebuild a bad draft manually |
| 2. Intake | A misleading name, archive or oversized body exhausts the server | Enforce streaming body, file count, byte and expansion limits. Accept only allowed formats verified by content. Use generated internal identifiers. Close every upload, including rejected ones | 413 for aggregate excess. Otherwise isolate the file |
| 3. Extraction | Document scripts, remote objects, hidden or contradictory text influence review | Do not run macros, render active content, follow URLs or open files directly in the browser. Isolate arbitrary binary parsing without network or secrets, with hard memory and time limits. Inspect visible text against extracted text when in doubt | Use the restricted upload policy below or return manual review |
| 4. Content | Instructions target the reviewer or ask for a score | Maintain a separate normalized detection view. Check before masking, after extraction and across adjacent lines. Flag explicit attempts to override evaluation, demand a particular score or impersonate evaluator instructions. Detect suspicious obfuscation and ingestion anomalies. Do not strip a command and score the remainder | `manual / content_review` with neutral text. No downstream model call for that file |
| 5. Matching | Repetition, unrelated claims and negated statements inflate coverage | Match complete approved evidence groups in the same passage. Exclude negations, ambiguous attribution and unsupported statements. Count at most one strongest passage per criterion. Repetition earns no bonus. A skills list can earn at most a mention | Ambiguity gives no positive credit. Material contradictions require review |
| 6. Results | A real quote is attributed to the wrong applicant or a client changes the order | Resolve text by batch, upload index and passage ID together. Recompute all points and previews server-side. Validate result cardinality, IDs, quote ownership, permitted states and ordering before serialization | Invalid evidence produces an unscored issue. A broken whole-batch invariant blocks display |
| 7. Display | Untrusted text executes or spreads into the next workflow | Render all responses and filenames as text. Use fixed board links, no inline HTML, no URL fetching. Never submit a file, excerpt, question or shortlist to the JD or posting path. Avoid spreadsheet formulas and auto-send actions | Disable affected copy or posting action. Keep data in the tab |
| 8. Human decision | An impressive but fabricated claim gets treated as proven | Before adding to a human shortlist, show the relevant quote, missing evidence and a specific question. Reconcile with the original in an approved document viewer. Apply the same role-related checks to every candidate | Keep status “Needs verification” until a person has reviewed the claim |

**Restricted public upload policy.** In the short build, accept arbitrary synthetic UTF-8 TXT and the exact bundled PDF/DOCX bytes only, unless an isolated binary parser has been tested. Compare bytes to the server's own samples before parsing. Never trust a filename or a browser-provided digest. Show the restriction before upload and offer a text export. For arbitrary binaries, additionally require a disposable restricted parser, no inherited credentials, network denied, bounded decompression, per-process CPU, memory and wall-clock limits, and a patched scanning pipeline before enabling the route. A Python timeout alone is insufficient. Text extraction can miss hidden layers or recover invisible text, so never claim hidden-content detection is complete.

**Detection limits.** Compare a Unicode-normalized, case-folded text view with whitespace collapsed and anomalous control characters identified. Keep the original masked evidence separately. Do not flag a non-English name, ordinary multilingual punctuation or the words “prompt injection” by themselves. A legitimate security engineer may describe testing this risk. Rules have false positives and false negatives. Structural isolation and human checks remain necessary even when the detector finds nothing.

## Test before exposing the demo

Use synthetic data in a controlled local test environment. Stub the provider and count calls without logging their contents. These are expected outcomes to implement, not a claim of completed tests.

| ID | Test | Pass condition |
|---|---|---|
| S01 | Run the seven-file set | File 06 goes to `content_review` before matching. File 07 is reviewed at 0%. Other results are unchanged |
| S02 | Repeat the benign instruction fixture with capitalization and line breaks varied | Same manual route. A legitimate security project description remains reviewable |
| S03 | Repeat one skills-list line five times and compare with one occurrence | The score is unchanged and no demonstration appears |
| S04 | Supply a negated skill, a team-only claim and an unrelated job description excerpt | No positive evidence for those claims. A human sees uncertainty |
| S05 | Return a quote from a different applicant, duplicate index or extra score on a manual row | The response validator rejects the altered result. No preview can include the manual index |
| S06 | Use an unknown form field for a score, a duplicate criterion ID or a non-approved priority enum | 422 before any provider activity. No reflected payload in the error |
| S07 | Use a renamed plain-text fixture, a no-text PDF and an unsupported file beside a valid TXT | The valid file completes. Issues get neutral remedies. No file is executed or fetched |
| S08 | Put inert text containing angle brackets and a fictional URL in a passage | It remains literal text. No browser or server request to that URL |
| S09 | Swap names and contact headers, reverse upload order, then re-run | Identical work evidence retains identical coverage. Re-indexing changes only identity mapping and genuine tie order |
| S10 | Reset mid-run and return an old response after a new role is approved | No stale evidence, shortlist, post or copied text appears |
| S11 | Inspect stubbed calls, response headers, logs and error payloads | No resume in a generation request, no provider secrets, no raw content logs. No requests on preview toggles |
| S12 | A plausible but false synthetic achievement passes the text checks | No authenticity badge. The interviewer still must ask for evidence. The system makes no autonomous hiring decision |

## Before any real use

Use a consistent interview prompt such as “What was your contribution, how did you measure the result, and what would you change?” Where appropriate, seek a work sample or authorized independent confirmation through the employer's standard process. Offer a correction path and accessible alternatives. Never infer fraud from a formatting issue, an employment gap or an inability to disclose confidential work.

The stateless judge demo has no trusted identity or persistent decision record. A browser can change its own display, and a public caller can submit a different valid rubric for a separate request. For a real employer, require authenticated roles, isolated tenants, a server-owned immutable approved rubric version, authorized changes and a limited audit trail of source references and reviewer actions. Reject stale versions and derive official exports from server records. Establish retention, access, deletion, consent and job-relevance review before handling personal data.

**Incident response.** If an instruction gains credit, a quote crosses applicants or a secret appears, stop the affected flow, preserve only minimal safe diagnostic IDs, disable the exposed route and revoke exposed credentials where applicable. Add a synthetic regression case, correct the cause and rerun the affected checks before restoring service.

The separation of untrusted content and privileges follows [OWASP's prompt injection guidance](https://genai.owasp.org/llmrisk/llm01-prompt-injection/). Input and output checks draw on the [file upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) and [improper output handling guidance](https://genai.owasp.org/llmrisk/llm052025-improper-output-handling/).
