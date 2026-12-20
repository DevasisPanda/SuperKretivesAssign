"""Request-scoped evidence retrieval and deterministic coverage calculation."""

from __future__ import annotations

import asyncio
import math
import re
import unicodedata
from collections.abc import Sequence

from .documents import Document, Passage, manual
from .ai import InvalidEvidence, ProviderError

BATCH_DEADLINE = 45.0
EVIDENCE_UNITS = {"demonstrated": 2, "mentioned": 1, "unknown": 0}
WEIGHTS = {"required": 2, "preferred": 1}
_ISSUES = {"content_review", "unsupported", "encrypted", "too_large", "too_long",
           "no_text", "parse_error", "invalid_evidence", "provider_error"}


def _fold(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _literal(term: str) -> re.Pattern:
    # Escape every recruiter-approved phrase, including C++ / C# punctuation.
    # Prevent the word boundary from matching embedded words such as MyPython.
    return re.compile(r"(?<![\w+#])" + re.escape(_fold(term)) + r"(?![\w+#])")


def _supports(text: str, groups: list[list[str]]) -> bool:
    return all(any(_literal(term).search(text) for term in group) for group in groups)


_NEGATION = re.compile(
    r"\b(?:never|no|not|without|lack(?:s|ed|ing)?|unfamiliar|inexperienced|"
    r"unable|cannot|failed to|didn't|didn’t|don't|don’t|haven't|haven’t|"
    r"hasn't|hasn’t|wasn't|wasn’t|can't|can’t)\b",
    re.IGNORECASE,
)
_EXPERIENCE_DENIAL = re.compile(
    r"\b(?:no|zero|without)\s+"
    r"(?:(?:prior|previous|professional|commercial|relevant|direct|practical|"
    r"hands-on|work|real-world|production|formal|working)\s+){0,4}"
    r"(?:experience|knowledge|familiarity|proficiency|training|exposure|skills?|practice)\b",
    re.IGNORECASE,
)
_NOT_APPLICABLE = re.compile(
    r"(?:[:\-\u2013\u2014(])\s*(?:none|n/a|not applicable)\s*[).]?\s*$",
    re.IGNORECASE,
)
_ASPIRATION = re.compile(
    r"\b(?:want(?:s)? to|plan(?:s|ned)? to|planning to|interested in|"
    r"would like to|willing to|hope to|aspiring|learning to|will learn|"
    r"aim to|looking to|intending to|future goal|currently learning)\b",
    re.IGNORECASE,
)
_OTHER_ACTOR = re.compile(
    r"^\s*(?:(?:my|our|the|a)\s+)?(?:team|colleagues?|coworkers?|manager|"
    r"senior engineers?|other developers?|another person|mentor|supervisor|"
    r"department|coworker)s?\b|\b(?:observed|watched|heard about)\b|"
    r"\b(?:by|from)\s+(?:our|my|the|a|an)\s+(?:teammates?|colleagues?|coworkers?|manager|mentor|supervisor)\b",
    re.IGNORECASE,
)
_DENIED_ATTRIBUTION = re.compile(
    r"\b(?:not (?:my (?:work|project|contribution)|me|personally)|"
    r"(?:did not|didn't|didn’t|never)\s+(?:personally\s+)?contribute|"
    r"no personal contribution)\b", re.IGNORECASE,
)
_REQUIREMENT = re.compile(
    r"\b(?:job description|job posting|job advert(?:isement)?|job requirements?|"
    r"must have|must know|should know|required skills?|preferred skills?|"
    r"ideal candidate|you will|you should|responsibilities include)\b|"
    r"^\s*(?:requirements?|required|preferred|desired|must-have|qualifications?)\s*[:\-]",
    re.IGNORECASE,
)
_SKILL_LIST = re.compile(
    r"(?:^|\b)(?:technical\s+)?(?:skills?|competencies|technology stack|"
    r"tech stack|tools|technologies|proficiencies|familiarity|keywords)\s*[:\-]",
    re.IGNORECASE,
)

# Action families bind verbs to their job-related objects. The dictionary is
# intentionally conservative. Unknown paraphrases cannot upgrade a mention.
_ACTION_FAMILIES = (
    ("build implement create develop design architect program write code",
     "built implemented created developed designed architected programmed wrote coded",
     ("development", "develop", "building", "build", "implementation", "implement", "design", "creation", "create", "programming", "coding", "engineering")),
    ("optimize improve tune refactor accelerate reduce",
     "optimized optimised improved tuned refactored accelerated reduced",
     ("optimization", "optimisation", "optimize", "optimise", "tuning", "performance", "improvement", "efficiency", "reduce", "refactor")),
    ("deploy containerize release configure migrate deliver",
     "deployed containerized containerised released configured migrated delivered",
     ("deployment", "deploy", "container", "containerization", "containerisation", "release", "delivery", "migration", "migrate")),
    ("resolve diagnose investigate troubleshoot remediate fix handle",
     "resolved diagnosed investigated troubleshot remediated fixed handled",
     ("resolve", "resolution", "troubleshoot", "diagnostic", "escalation", "incident", "support", "remediation")),
    ("write document author prepare publish produce explain",
     "wrote documented authored prepared published produced explained",
     ("write", "writing", "documentation", "document", "content", "article", "report", "publication")),
    ("test validate audit verify review evaluate inspect",
     "tested validated audited verified reviewed evaluated inspected",
     ("test", "testing", "quality", "audit", "verification", "validate", "validation", "review", "inspection")),
    ("manage lead coordinate organize organise oversee supervise mentor",
     "managed led coordinated organized organised oversaw supervised mentored",
     ("manage", "management", "lead", "leadership", "coordination", "coordinate", "organize", "organise", "mentor")),
    ("analyze analyse measure model forecast reconcile monitor interpret",
     "analyzed analysed measured modeled modelled forecast reconciled monitored interpreted",
     ("analysis", "analyze", "analyse", "measurement", "forecast", "monitor", "reconciliation", "modeling", "modelling", "analytics")),
    ("sell negotiate onboard recruit train present advise",
     "sold negotiated onboarded recruited trained presented advised",
     ("sales", "sell", "negotiation", "negotiate", "onboard", "recruit", "recruitment", "training", "train", "presentation", "present", "advisory")),
    ("automate integrate operate administer maintain secure protect",
     "automated integrated operated administered maintained secured protected",
     ("automation", "automate", "integration", "integrate", "operation", "administration", "maintenance", "security", "secure")),
)
_DETAIL_STOP = {
    "a", "an", "the", "and", "or", "is", "was", "were", "to", "for", "in", "on",
    "of", "with", "using", "at", "by", "from", "as", "we", "i", "our", "my", "its",
    "it", "this", "that", "successfully", "effectively", "efficiently", "advanced",
    "basic", "excellent", "good", "skill", "skills", "experience", "proficiency",
    "proficient", "knowledge", "development", "optimization", "deployment",
}
_CLAUSE_SPLIT = re.compile(
    r"\s*[;!?]\s*|(?<=[.])\s+|\s*[\u2013\u2014]\s*|"
    r"\s+(?:but|however|although|while|and then)\s+",
    re.IGNORECASE,
)


def _action_words(label: str) -> set[str]:
    label = _fold(label)
    specific: set[str] = set()
    general: set[str] = set()
    for base, past, concepts in _ACTION_FAMILIES:
        words = set(past.split())
        general.update(words)
        if any(re.search(r"(?<!\w)" + re.escape(concept) + r"(?:s|es)?(?!\w)", label) for concept in concepts):
            specific.update(words)
    # For a plain tool label, evidence can still be a direct action involving
    # that tool if the candidate supplies concrete context.
    return specific or general


def _is_demonstration(clause: str, criterion: dict) -> bool:
    if _SKILL_LIST.search(clause) or not _supports(clause, criterion["terms"]):
        return False
    actions = _action_words(criterion["label"])
    # Require a resume-style past action or direct imperative-like verb at the
    # start, after an optional first-person actor. Incidental verbs at the end
    # of an unrelated description cannot manufacture a demonstration.
    action_start = re.match(r"^\s*[•*\-]?\s*(?:i\s+)?(?:\w+ly\s+)?(\w+)\b", clause)
    if not action_start or action_start.group(1) not in actions:
        return False
    # Establish detail beyond the approved words and the action itself.
    stripped = clause[action_start.end():]
    for group in criterion["terms"]:
        for term in group:
            stripped = _literal(term).sub(" ", stripped)
    details = {word for word in re.findall(r"\b\w+\b", stripped)
               if word not in _DETAIL_STOP and word not in actions}
    return bool(details)


def _state(passage: Passage, criterion: dict) -> tuple[str, bool]:
    """Return admissible state and whether this is an explicit negative claim."""
    text = _fold(passage.text)
    if not _supports(text, criterion["terms"]):
        return "unknown", False
    if _REQUIREMENT.search(text) or _DENIED_ATTRIBUTION.search(text):
        return "unknown", False
    if _NOT_APPLICABLE.search(text):
        return "unknown", True
    # Keep an attached qualifier such as "Docker — no hands-on experience"
    # with its skill. The other clause boundaries still separate unrelated work.
    text = re.sub(r"\s*[\u2013\u2014]\s*(?=" + _EXPERIENCE_DENIAL.pattern + r")", ": ", text)
    # Do not join words from separate clauses to construct a project.
    clauses = [clause.strip() for clause in _CLAUSE_SPLIT.split(text)]
    choices: set[str] = set()
    negative = False
    for clause in clauses:
        if not _supports(clause, criterion["terms"]):
            continue
        if _OTHER_ACTOR.search(clause) or _ASPIRATION.search(clause):
            continue
        if _EXPERIENCE_DENIAL.search(clause):
            negative = True
            continue
        term_positions = [
            m.start()
            for group in criterion["terms"] for term in group
            for m in _literal(term).finditer(clause)
        ]
        negations = list(_NEGATION.finditer(clause))
        if any(
            not clause[match.start():].startswith("not only ")
            and (match.group().casefold() not in {"without", "no"} or match.start() < max(term_positions))
            for match in negations
        ):
            negative = True
            continue
        if not passage.skills_only and _is_demonstration(clause, criterion):
            choices.add("demonstrated")
        else:
            choices.add("mentioned")
    state = "demonstrated" if "demonstrated" in choices else "mentioned" if choices else "unknown"
    return state, negative


def _validate_vectors(vectors: Sequence, expected: int) -> list[list[float]]:
    if not isinstance(vectors, (list, tuple)) or len(vectors) != expected:
        raise InvalidEvidence("invalid vector cardinality")
    dimension = None
    normalized: list[list[float]] = []
    for vector in vectors:
        if not isinstance(vector, (list, tuple)) or not 1 <= len(vector) <= 4096:
            raise InvalidEvidence("invalid vector dimension")
        if dimension is None:
            dimension = len(vector)
        if len(vector) != dimension:
            raise InvalidEvidence("inconsistent vector dimension")
        if any(type(value) not in {int, float} or not math.isfinite(value) for value in vector):
            raise InvalidEvidence("non-finite vector")
        norm = math.hypot(*vector)
        if not norm or not math.isfinite(norm):
            raise InvalidEvidence("invalid vector norm")
        normalized.append([value / norm for value in vector])
    return normalized


def _matches(document: Document, criteria: list[dict], vectors: Sequence) -> list[dict]:
    vectors = _validate_vectors(vectors, len(criteria) + len(document.passages))
    passage_vectors = vectors[len(criteria):]
    result = []
    for criterion, label_vector in zip(criteria, vectors[:len(criteria)]):
        similarities = [
            math.fsum(a * b for a, b in zip(label_vector, vector))
            for vector in passage_vectors
        ]
        ordered = sorted(range(len(similarities)), key=lambda index: (-similarities[index], index))
        choices: dict[str, Passage] = {}
        negative = False
        for index in ordered:
            passage = document.passages[index]
            state, explicitly_negative = _state(passage, criterion)
            negative |= explicitly_negative
            if state != "unknown" and state not in choices:
                choices[state] = passage
        if negative and choices:
            # Conflicting claims are a review issue, never a partially scored row.
            raise ContentConflict()
        state = "demonstrated" if "demonstrated" in choices else "mentioned" if "mentioned" in choices else "unknown"
        passage = choices.get(state)
        result.append({
            "id": criterion["id"],
            "state": state,
            "quote": passage.text if passage else None,
            "source": passage.source if passage else None,
        })
    return result


class ContentConflict(Exception):
    """An affirmative claim conflicts with an explicit negative claim."""


def coverage(criteria: list[dict], matches: list[dict], focus_id: str | None = None) -> int:
    weights = _weights(criteria, focus_id)
    possible = 2 * sum(weights)
    earned = sum(weight * EVIDENCE_UNITS[match["state"]] for weight, match in zip(weights, matches))
    if len(criteria) != len(matches) or not possible:
        raise ValueError("invalid coverage state")
    return (100 * earned + possible // 2) // possible


def _weights(criteria: list[dict], focus_id: str | None) -> list[int]:
    if focus_id is None:
        return [WEIGHTS[criterion["priority"]] for criterion in criteria]
    return [2 if criterion["id"] == focus_id else 1 for criterion in criteria]


def _order_key(row: dict, criteria: list[dict], focus_id: str | None = None) -> tuple[int, int, int]:
    weights = _weights(criteria, focus_id)
    demonstrated = sum(
        weight == 2 and match["state"] == "demonstrated"
        for weight, match in zip(weights, row["matches"])
    )
    return -coverage(criteria, row["matches"], focus_id), -demonstrated, row["index"]


def _question(criteria: list[dict], matches: list[dict]) -> str:
    for priority in ("required", "preferred"):
        for criterion, match in zip(criteria, matches):
            if criterion["priority"] == priority and match["state"] != "demonstrated":
                return f"Can you describe your own contribution to {criterion['label']} and how you measured the result?"
    target = next(criterion for criterion in criteria if criterion["priority"] == "required")
    return f"Can you walk through a concrete example of {target['label']}, your role and the outcome?"


async def _review_one(document: Document, criteria: list[dict], adapter) -> dict:
    try:
        labels = [criterion["label"] for criterion in criteria]
        vectors = await adapter.embed(labels, [passage.text for passage in document.passages])
        matches = _matches(document, criteria, vectors)
        return {
            "index": document.index,
            "status": "reviewed",
            "score": coverage(criteria, matches),
            "matches": matches,
            "question": _question(criteria, matches),
        }
    except ContentConflict:
        return manual(document.index, "content_review")
    except InvalidEvidence:
        return manual(document.index, "invalid_evidence")
    except ProviderError:
        return manual(document.index, "provider_error")
    except Exception:
        # Unexpected provider or document-local failures must never earn credit.
        return manual(document.index, "invalid_evidence")


def _validate_rows(rows: list[dict], documents: Sequence[Document | dict], criteria: list[dict]) -> None:
    if sorted(row["index"] for row in rows) != list(range(len(documents))):
        raise RuntimeError("invalid result indices")
    by_index = {item.index: item for item in documents if isinstance(item, Document)}
    for row in rows:
        index = row["index"]
        if row["status"] == "reviewed":
            expected_fields = {"index", "status", "score", "matches", "question"}
            if set(row) != expected_fields or index not in by_index:
                raise RuntimeError("invalid reviewed row")
            if [match["id"] for match in row["matches"]] != [criterion["id"] for criterion in criteria]:
                raise RuntimeError("invalid criterion indices")
            source_map = {passage.source: passage.text for passage in by_index[index].passages}
            for match in row["matches"]:
                if set(match) != {"id", "state", "quote", "source"} or match["state"] not in EVIDENCE_UNITS:
                    raise RuntimeError("invalid evidence state")
                if match["state"] == "unknown":
                    if match["quote"] is not None or match["source"] is not None:
                        raise RuntimeError("unexpected unknown evidence")
                elif match["source"] not in source_map or source_map[match["source"]] != match["quote"]:
                    raise RuntimeError("ungrounded evidence")
            if row["score"] != coverage(criteria, row["matches"]):
                raise RuntimeError("invalid evidence score")
        elif row["status"] == "manual":
            if set(row) != {"index", "status", "reason"} or row["reason"] not in _ISSUES:
                raise RuntimeError("invalid manual issue")
        elif row["status"] == "duplicate":
            if set(row) != {"index", "status", "duplicate_of"} or not 0 <= row["duplicate_of"] < index:
                raise RuntimeError("invalid duplicate issue")
        else:
            raise RuntimeError("invalid review status")


async def review(role, documents: Sequence[Document | dict], adapter) -> dict:
    """Return the approved order, issues and server-computed alternate orders."""
    if hasattr(role, "model_dump"):
        role = role.model_dump()
    criteria = role["criteria"]
    rows = [item for item in documents if isinstance(item, dict)]
    tasks = {
        asyncio.create_task(_review_one(item, criteria, adapter)): item.index
        for item in documents if isinstance(item, Document)
    }
    if tasks:
        try:
            done, pending = await asyncio.wait(tasks, timeout=BATCH_DEADLINE)
            for task in done:
                rows.append(task.result())
            for task in pending:
                rows.append(manual(tasks[task], "provider_error"))
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    _validate_rows(rows, documents, criteria)
    reviewed = [row for row in rows if row["status"] == "reviewed"]
    issues = [row for row in rows if row["status"] != "reviewed"]
    approved = sorted(reviewed, key=lambda row: _order_key(row, criteria))
    previews = []
    for criterion in criteria:
        focus_id = criterion["id"]
        ordered = sorted(reviewed, key=lambda row: _order_key(row, criteria, focus_id))
        previews.append({
            "focus_id": focus_id,
            "order": [
                {"index": row["index"], "score": coverage(criteria, row["matches"], focus_id)}
                for row in ordered
            ],
        })
    return {"results": approved + sorted(issues, key=lambda row: row["index"]), "previews": previews}
