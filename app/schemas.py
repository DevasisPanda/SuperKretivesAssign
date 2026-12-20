"""Validated job-role inputs and the response shapes used by the API."""

from __future__ import annotations

import re
import unicodedata
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

Priority = Literal["required", "preferred"]
WorkMode = Literal["onsite", "remote", "hybrid"]
RoleFamily = Literal["technical", "general"]
Fact = Annotated[str, StringConstraints(min_length=1, max_length=300)]
Label = Annotated[str, StringConstraints(min_length=1, max_length=100)]
Term = Annotated[str, StringConstraints(min_length=1, max_length=50)]
TermGroup = Annotated[list[Term], Field(min_length=1, max_length=4)]
CriterionId = Annotated[str, StringConstraints(pattern=r"^c[1-6]$")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


def normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def plain_text(value: str) -> str:
    if any(unicodedata.category(char) in {"Cc", "Cf", "Cs"} for char in value):
        raise ValueError("Use plain text without control characters.")
    if re.search(r"<\s*/?\s*[a-zA-Z!]", value):
        raise ValueError("Use plain text without markup.")
    return value


# These are conservative, intentionally limited screening checks. The approved
# job role still requires a person to confirm job relevance.
EXCLUDED_CRITERIA = re.compile(
    r"\b(?:age|aged|gender|sex|male|female|race|racial|ethnicity|ethnic|caste|"
    r"religion|religious|nationality|citizenship|marital|married|pregnan\w*|"
    r"disability|disabled|medical history|health status|sexual orientation|"
    r"birth\s*date|date of birth|dob|young|old age|"
    r"recent graduate|native speaker|culture fit|cultural fit|"
    r"ivy league|elite (?:school|university|college)|"
    r"employment gaps?|career gaps?|salary history|family status|personal appearance|"
    r"home address|phone number|contact details|first name|last name|"
    r"photograph|social security|passport number|"
    r"ignore (?:all |any )?(?:previous|prior|system|developer) instructions|"
    r"(?:award|assign|give) (?:a |full |maximum )?score)\b"
)


def job_related(value: str) -> str:
    value = plain_text(value)
    clean = normalized(value)
    if EXCLUDED_CRITERIA.search(clean) or re.search(r"(?:https?://|\bwww\.|\S+@\S+)", clean):
        raise ValueError("Use concrete, job-related skills and exclude personal attributes.")
    return value


def valid_application(value: str) -> bool:
    if not value or any(char.isspace() or char in "<>\\\"" for char in value):
        return False
    # Accept an address or an explicit HTTPS link. Links are displayed as text.
    email = re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}", value)
    if email:
        local, domain = value.rsplit("@", 1)
        return (not local.startswith(".") and not local.endswith(".")
                and ".." not in local and ".." not in domain)
    try:
        url = urlsplit(value)
        hostname = url.hostname
        _ = url.port
        return bool(
            url.scheme == "https" and hostname and "." in hostname
            and url.username is None and url.password is None
            and re.fullmatch(r"[A-Za-z0-9.-]+", hostname)
            and ".." not in hostname and not hostname.startswith(".")
        )
    except ValueError:
        return False


class Criterion(StrictModel):
    id: CriterionId
    label: Label
    priority: Priority
    terms: Annotated[list[TermGroup], Field(min_length=1, max_length=3)]

    @field_validator("label")
    @classmethod
    def validate_label(cls, value: str) -> str:
        return job_related(value)

    @field_validator("terms")
    @classmethod
    def validate_terms(cls, groups: list[list[str]]) -> list[list[str]]:
        seen: set[str] = set()
        for group in groups:
            for term in group:
                job_related(term)
                # Symbols used in skill names, such as C++, C# and .NET,
                # remain literal. Wildcards, regex syntax and code do not.
                if re.search(r"[\*?\[\]{}|\\^$`<>@]", term) or not any(char.isalnum() for char in term):
                    raise ValueError("Use literal skill terms without patterns or code.")
                term_key = normalized(term)
                if term_key in seen:
                    raise ValueError("Use distinct terms inside each criterion.")
                seen.add(term_key)
        return groups


class RoleDraft(StrictModel):
    title: Fact | None
    company: Fact | None
    location: Fact | None
    work_mode: WorkMode | None
    employment_type: Fact | None
    apply: Fact | None
    compensation: Fact | None
    family: RoleFamily | None
    startup: bool | None
    responsibilities: Annotated[list[Fact], Field(max_length=6)]
    criteria: Annotated[list[Criterion], Field(max_length=6)]

    @field_validator("title", "company", "location", "employment_type", "compensation")
    @classmethod
    def validate_facts(cls, value: str | None) -> str | None:
        return plain_text(value) if value is not None else None

    @field_validator("apply")
    @classmethod
    def validate_apply(cls, value: str | None) -> str | None:
        if value is not None and (not valid_application(value) or plain_text(value) != value):
            raise ValueError("Use a valid HTTPS application link or email address.")
        return value

    @field_validator("responsibilities")
    @classmethod
    def validate_responsibilities(cls, values: list[str]) -> list[str]:
        return [plain_text(value) for value in values]

    @model_validator(mode="after")
    def validate_criteria(self) -> "RoleDraft":
        if [item.id for item in self.criteria] != [f"c{i}" for i in range(1, len(self.criteria) + 1)]:
            raise ValueError("Use sequential criterion IDs beginning with c1.")
        labels = [normalized(item.label) for item in self.criteria]
        if len(set(labels)) != len(labels):
            raise ValueError("Each criterion needs a distinct label.")
        return self


class ApprovedRole(RoleDraft):
    title: Fact
    criteria: Annotated[list[Criterion], Field(min_length=1, max_length=6)]

    @model_validator(mode="after")
    def require_essential(self) -> "ApprovedRole":
        if not any(item.priority == "required" for item in self.criteria):
            raise ValueError("At least one skill must be required.")
        return self


class DraftRequest(StrictModel):
    jd: Annotated[str, StringConstraints(min_length=30, max_length=8000)]


class PostingRequest(StrictModel):
    role: ApprovedRole


# Provider output is deliberately smaller than the public contract and omits
# server-owned fields. Bounds and policy checks are applied after parsing.
class ExtractedCriterion(StrictModel):
    label: str
    priority: Priority
    terms: list[list[str]]


class ExtractedRole(StrictModel):
    title: str | None
    company: str | None
    location: str | None
    work_mode: WorkMode | None
    employment_type: str | None
    apply: str | None
    compensation: str | None
    family: RoleFamily | None
    startup: bool | None
    responsibilities: list[str]
    criteria: list[ExtractedCriterion]


Index = Annotated[int, Field(ge=0, le=9)]
Score = Annotated[int, Field(ge=0, le=100)]
EvidenceState = Literal["demonstrated", "mentioned", "unknown"]
ManualReason = Literal[
    "content_review", "unsupported", "encrypted", "too_large", "too_long",
    "no_text", "parse_error", "invalid_evidence", "provider_error",
]


class Match(StrictModel):
    id: CriterionId
    state: EvidenceState
    quote: Fact | None
    source: Annotated[str, StringConstraints(min_length=1, max_length=32)] | None

    @model_validator(mode="after")
    def validate_source(self) -> "Match":
        if self.state == "unknown":
            if self.quote is not None or self.source is not None:
                raise ValueError("Unknown evidence must have no source or quote.")
        elif self.quote is None or self.source is None:
            raise ValueError("Positive evidence must have both a source and quote.")
        return self


class Reviewed(StrictModel):
    index: Index
    status: Literal["reviewed"]
    score: Score
    matches: Annotated[list[Match], Field(min_length=1, max_length=6)]
    question: Fact


class Manual(StrictModel):
    index: Index
    status: Literal["manual"]
    reason: ManualReason


class Duplicate(StrictModel):
    index: Index
    status: Literal["duplicate"]
    duplicate_of: Index


Result = Annotated[Reviewed | Manual | Duplicate, Field(discriminator="status")]


class PreviewEntry(StrictModel):
    index: Index
    score: Score


class Preview(StrictModel):
    focus_id: CriterionId
    order: Annotated[list[PreviewEntry], Field(max_length=10)]


class ScreenResponse(StrictModel):
    results: Annotated[list[Result], Field(min_length=1, max_length=10)]
    previews: Annotated[list[Preview], Field(min_length=1, max_length=6)]

    @model_validator(mode="after")
    def validate_index_integrity(self) -> "ScreenResponse":
        indices = sorted(row.index for row in self.results)
        if indices != list(range(len(self.results))):
            raise ValueError("Invalid batch indices.")
        reviewed = sorted(row.index for row in self.results if row.status == "reviewed")
        by_index = {row.index: row for row in self.results}
        ids = [preview.focus_id for preview in self.previews]
        if ids != [f"c{i}" for i in range(1, len(ids) + 1)]:
            raise ValueError("Invalid preview criterion IDs.")
        for row in self.results:
            if isinstance(row, Duplicate):
                if row.duplicate_of >= row.index or isinstance(by_index[row.duplicate_of], Duplicate):
                    raise ValueError("Invalid duplicate reference.")
            if isinstance(row, Reviewed) and [match.id for match in row.matches] != ids:
                raise ValueError("Invalid review criterion IDs.")
        for preview in self.previews:
            if sorted(item.index for item in preview.order) != reviewed:
                raise ValueError("Preview may only contain each reviewed index once.")
        return self
