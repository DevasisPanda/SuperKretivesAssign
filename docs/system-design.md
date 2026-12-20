# System design and failure handling

The [build plan](../implementation.md) owns product rules and examples. [OpenAPI](openapi.yaml) owns the HTTP shapes. This document specifies how they work together. Use the [offline comparison](comparison.html) for visual behavior, the [model guide](model.md) for evidence and the [security checklist](security.md) for release decisions.

## Decisions to make once

| Decision | Why it fits this build | Revisit when |
|---|---|---|
| FastAPI, plain HTML/JS, one HTTPS origin and one worker | One deployment and one in-memory provider budget. No cross-origin sharing or frontend build | Multiple workers require a shared budget and independent request isolation |
| One role and one active batch per tab | No account or database needed for a synthetic trial. Reload forgets the review | Real candidates require authorization, tenancy, retention controls and a server-owned record |
| JD generation and resume embeddings use separate interfaces | A resume cannot issue instructions to a generative model. Retrieval still helps find a supporting passage | Changing either model requires replaying the evaluation set |
| Scoring and alternate orders share one Python function | No second interpretation after changing priorities. The browser displays approved data and projections | More than ten files or six criteria may justify background work |
| Manual queue for uncertain inputs | Keeps the document visible without inventing a low score or a fraud conclusion | A real review process needs named reviewers, a reason trail and correction workflow |

## Request and data ownership

```mermaid
flowchart TD
    A[Recruiter confirms one rubric] --> B[Validate role and request limits]
    B --> C[Classify and deduplicate files]
    C -->|First approved copy| D[Extract, check integrity and mask]
    C -->|Later copy| I[Unscored issue]
    D -->|Problem| I
    D -->|Clean passages| E[Embed each document separately]
    E -->|Unavailable or invalid| I
    E -->|Validated numeric vectors| F[Resolve evidence within one document]
    F --> G[Calculate approved order and previews]
    G --> H[Validate complete response]
    I --> H
    H --> J[Compare and inspect in browser]
    J --> K[Human confirms source and chooses follow-up]
```

| Data | Location and lifetime | Invalidation |
|---|---|---|
| JD and draft | Tab memory, one generation request. Show original next to draft | JD edit or reset |
| Approved role | Deep copy of editable form per revision. Revalidated by the server | Any actual role edit, including terms and priorities |
| File bytes and names | Browser file references, request-scoped spools. Paths never taken from input | File replacement, reset or request cleanup |
| Masked passages and vectors | Request-local document map. Never pair a source ID with another file's map | End of request, including errors and cancellation |
| Comparison, preview and issues | Only the active response in memory. Preview uses reviewed indices | New run, changed files, role edit or reset |
| Acknowledgements and selection | Set keyed by the current batch ID and upload index | Clear on any new run, changed file or role. Preserve across read-only preview |
| Post and manual edits | Separate role-scoped textarea | Role edit or reset. Confirm before regenerating over unsaved edits |

## Browser state transitions

Use `roleRevision`, `batchRevision` and independent request counters for draft, screen and post. Increment counters on reset instead of reusing zero. Capture the relevant revisions **before** each request. On success, error and final cleanup update the UI only if that request is still current. Abort earlier requests when practical. Aborting in the browser cannot guarantee a provider stopped billing.

| Event | State change | Expected UI |
|---|---|---|
| Edit JD or rubric | Invalidate approval, all running work, selection and post | Approve again. No stale rows or copy actions |
| Approve valid draft | Save immutable snapshot | Review and posting actions enabled independently |
| Change upload set | Increment batch revision, clear prior rows and acknowledgements | Role and existing post survive |
| Submit | Disable duplicate submit. Start new batch, initialize every index | Display real file count and busy status |
| Partial response | Render reviewed and issue groups separately | Every index is reachable and unreadable files get remedies |
| No reviewed rows | No ranking or preview, issues visible | Request readable replacements. Posting still works |
| Every reviewed score is zero | No “top pick” state | Show uncertainty and preserve all rows |
| Compare requirement | Exit preview, change active evidence only | Current order remains the approved one |
| Preview | Pick the matching server projection, map by input index, preserve actual selection | Show before → after rank and coverage. No request, selection changes or preview export |
| Return | Read original results unchanged | Restore approved order, selection and questions |
| Inspect and acknowledge | Enable selection for that specific reviewed row | Confirmation means the recruiter saw the claim. It does not prove authenticity |
| Reset | Increment all revisions, abort requests and revoke URLs | Empty screen, no late completion can restore previous data |

### Rendering contract

Within the review screen use a compact table with native requirement buttons, one visible quote column and a separate preview control. Use system type, tabular numbers, blue controls and text plus distinct symbols for evidence states. The original and proposed values should fit together. At narrow widths stack the quote under applicant and coverage while preserving reading order. Leave the unscored group directly below the table. Use `aria-pressed`, a polite announcement for order changes and a clear focus ring. Show “Preview only” and explicitly name which skill is now the only required one. The [example](comparison.html) is deliberately limited to these interactions.

## Server invariants

1. Parse exactly one approved role and 1–10 file parts. Reject extra top-level fields or duplicate role fields. Validate before spending provider budget. Assign a request ID and integer indices in multipart order.
2. Check byte limits and classify all files before creating tasks. Reserve one potential embedding call per unique eligible file. Acquire retry budget separately. No quota available for the initial batch means 429 before starting any paid work.
3. Keep the global semaphore at three. Limit queue wait inside the same 45-second deadline. At most ten unique documents produce four waves before retries. Four full 12-second waves exceed the deadline, so preserve finished rows and mark outstanding files `provider_error`. Do not advertise guaranteed latency.
4. Gather by original index. A duplicate points to the first copy even if that first copy needs review. Never fall back to a second evaluation of the duplicate. A task error is local to that file. Close all spools and cancel unfinished tasks on exit.
5. Verify the exact index set, exact criterion set per reviewed row, valid locator ownership, scores and sort order. Issues carry no extra fields. Each preview contains every reviewed index exactly once. Malformed aggregate output gets a generic 500 and no partial table.
6. At the cap of six criteria and ten reviewed files there are up to 60 match cells and 60 preview entries. Store only indices and scores in preview lists. Group issues after reviewed rows in input order. Do not use model output or filenames as sort tiebreakers.

## Recovery drills

| Failure | Expected behavior | Builder check |
|---|---|---|
| Draft refused or timed out | Editable manual role form. Keep original JD | Confirm a manual role can still be reviewed |
| Embedding unavailable | Only affected files become manual. Show provider availability warning | A pending error must never turn into 0% or a fixture score |
| Invalid, stale or oversized batch | Show a short remedy with no input echo | 422 for invalid form, 413 for aggregate excess. No provider calls |
| User double-clicks or resets in flight | Disable duplicate submission and suppress stale callbacks | Artificially resolve the first response last |
| Budget exceeded | Wait for indicated retry window. Do not auto-resubmit the whole batch | Keep the approved role editable and posting usable |
| Published build breaks | Withdraw the affected path and restore the last tested commit | Recheck health, live example and the integrity cases before sharing |

**Change rule.** Update the schema, product example, offline comparison data and verifier in the same change if a field or formula changes. Update browser hooks with their tests. Keep all review data synthetic until the stronger controls in the [security document](security.md) exist.
