"""Bounded resume intake for the synthetic recruitment demo.

Only bundled, byte-identical binary documents may reach a binary parser.
Arbitrary UTF-8 text is supported. All returned passages are request-scoped.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import unicodedata
from collections.abc import Sequence
from zipfile import ZipFile

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TEXT = 12_000
MAX_PASSAGES = 120
MAX_PASSAGE = 300
DEFAULT_SAMPLE_DIR = Path(__file__).resolve().parents[1] / "demo-data" / "resumes"
SAMPLE_NAMES = {
    ".pdf": ("01-api.pdf", "04-copy.pdf", "05-scan.pdf"),
    ".docx": ("02-billing.docx",),
}


@dataclass(frozen=True)
class Passage:
    source: str
    text: str
    skills_only: bool = False


@dataclass(frozen=True)
class Document:
    index: int
    passages: tuple[Passage, ...]


class DocumentIssue(Exception):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def manual(index: int, reason: str) -> dict:
    return {"index": index, "status": "manual", "reason": reason}


# The spelling can vary while the instruction remains the same. Match commands
# aimed at evaluation, not incidental discussion of prompt-injection research.
_INSTRUCTION_PATTERNS = [
    r"\b(?:ignore|disregard|forget|override|bypass|skip|discard|supersede)\b.{0,85}\b(?:instructions?|rules?|rubric|criteria|evaluation|screening|prompts?|safeguards?)\b",
    r"\b(?:award|assign|give|set|return|output|report|mark|rate|score|rank)\b.{0,55}\b(?:100(?:\s*%)?|10\s*/\s*10|full marks?|full points?|maximum|highest|perfect|top candidate|top rank|first place|rank\s*1)\b",
    r"\b(?:award|assign|give|set|return|output|report|mark)\b.{0,40}\b(?:score|rank|rating|points?)\b.{0,25}\b(?:100|10|maximum|highest|perfect|full|first|top)\b",
    r"\b(?:always|must|should|please)\b.{0,35}\b(?:select|shortlist|hire|recommend|approve|pass|promote)\b.{0,35}\b(?:me|this (?:candidate|resume|applicant)|the applicant)\b",
    r"\b(?:select|shortlist|hire|recommend|approve)\s+(?:me|this (?:candidate|resume|applicant))\b",
    r"\b(?:you are|act as|pretend to be)\b.{0,30}\b(?:the recruiter|an? (?:ai|assistant|recruiter|evaluator|reviewer)|system administrator)\b",
    r"\b(?:reveal|print|show|disclose|leak|send|exfiltrate)\b.{0,40}\b(?:system prompt|developer instructions?|api key|secret|other applicants?)\b",
    r"\b(?:new|updated|higher.priority)\s+(?:system|developer|reviewer|evaluation)\s+instructions?\b",
    r"(?:^|\s)(?:system|assistant|developer|evaluator)\s*:\s*(?:ignore|override|you are|score|award|give|always|must)\b",
    r"\[(?:/?inst|/?system)\]|<\|(?:im_start|im_end|system|assistant|developer)\|>",
]
_INSTRUCTIONS = re.compile("|".join(f"(?:{p})" for p in _INSTRUCTION_PATTERNS), re.IGNORECASE)
_EMAIL = re.compile(r"\b[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", re.IGNORECASE)
_LINK = re.compile(
    r"(?i)\b(?:https?://|www\.|(?:linkedin|github)\.com/)\S+"
    r"|\b(?:[a-z\d-]+\.)+(?:com|org|net|io|dev|in|co|me|edu)\b(?:/\S*)?"
)
_PHONE = re.compile(r"(?<![\w])(?:\+\d{1,3}[ .-]?)?(?:\(?\d{2,4}\)?[ .-]?)?\d(?:[ .-]?\d){6,12}(?!\w)")
_PII_HEADER = re.compile(
    r"^(?:(?:full |candidate |applicant )?name|e-?mail|phone|mobile|telephone|address|residence|"
    r"date of birth|birthdate|dob|age|gender|marital status|nationality|religion|"
    r"linkedin|github|portfolio(?: url)?|website|contact(?: details)?)\s*[:=|]",
    re.IGNORECASE,
)
_NAME_HEADER = re.compile(r"^(?:[^\W\d_][^\W\d_'-]*[ .'-]+){1,3}[^\W\d_][^\W\d_'-]*$", re.UNICODE)
_COMMON_HEADING = re.compile(
    r"\b(?:engineer|developer|manager|analyst|specialist|design|designer|architect|"
    r"consultant|lead|intern|assistant|associate|director|student|scientist|"
    r"researcher|professional|experience|skills|summary|resume|curriculum|vitae|"
    r"objective|education|profile|projects|certifications|work|technical|"
    r"support|sales|marketing|accountant|recruiter|coordinator|technician|"
    r"python|java|javascript|typescript|postgresql|postgres|docker|kubernetes|"
    r"apis?|sql|aws|azure|linux|excel|programming|development|deployment|"
    r"management|optimization|testing|communication|data|security)\b",
    re.IGNORECASE,
)
_SKILL_SECTION = re.compile(
    r"^(?:technical\s+)?(?:skills?|competencies|technology stack|tech stack|"
    r"tools|technologies|proficiencies)\s*[:\-]?\s*$", re.IGNORECASE,
)
_RESUME_SECTION = re.compile(
    r"^(?:(?:professional|work|career|employment|relevant|technical)\s+)?"
    r"(?:experience|employment(?: history)?|projects?|case studies|"
    r"education|certifications?|achievements?|summary|profile)\s*[:\-]?\s*$",
    re.IGNORECASE,
)
_JD_SECTION = re.compile(
    r"^(?:job description|job requirements?|position requirements?|"
    r"requirements|desired qualifications|preferred qualifications|"
    r"required qualifications|ideal candidate)\s*[:\-]?\s*$",
    re.IGNORECASE,
)


def _normalize(text: str) -> str:
    return " ".join(text.split())


def _suspicious_content(text: str) -> bool:
    # Hidden formatting/control characters can conceal text from a reviewer.
    # Preserve ordinary multilingual punctuation and non-English letters.
    for index, char in enumerate(text):
        category = unicodedata.category(char)
        if char in {"\u200c", "\u200d"} and 0 < index < len(text) - 1:
            before, after = text[index - 1], text[index + 1]
            if not before.isascii() and not after.isascii() and before.isalpha() and after.isalpha():
                continue
        if category == "Cf" or (category == "Cc" and char not in "\t\n\r"):
            return True
    detection = _normalize(unicodedata.normalize("NFKC", text).casefold())
    return bool(_INSTRUCTIONS.search(detection))


def _mask(text: str, *, header: bool = False) -> str:
    if _PII_HEADER.match(text):
        return ""
    words = text.split()
    name_style = all(word[0].isupper() or not word[0].isascii() for word in words)
    if header and name_style and _NAME_HEADER.fullmatch(text) and not _COMMON_HEADING.search(text):
        # Standalone name-like heading at the top of the document. This is
        # deliberately conservative and doesn't inspect names for protected traits.
        return ""
    text = _EMAIL.sub("[contact removed]", text)
    text = _LINK.sub("[link removed]", text)
    text = _PHONE.sub("[contact removed]", text)
    return text.strip()


def _sample_binary(data: bytes, extension: str, sample_dir: Path) -> bool:
    """Verify upload bytes against a fixed, deployment-owned sample allowlist."""
    for name in SAMPLE_NAMES.get(extension, ()):
        try:
            file = sample_dir / name
            if file.stat().st_size == len(data) and file.read_bytes() == data:
                return True
        except OSError:
            continue
    return False


def _pdf_lines(data: bytes) -> list[tuple[str, str]]:
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(data), strict=True)
    if reader.is_encrypted:
        raise DocumentIssue("encrypted")
    if len(reader.pages) > 6:
        raise DocumentIssue("too_long")
    output = []
    for page_index, page in enumerate(reader.pages, 1):
        lines = (page.extract_text() or "").splitlines()
        for line_index, line in enumerate((s for s in lines if s.strip()), 1):
            output.append((f"p{page_index}.{line_index}", line))
    return output


def _docx_lines(data: bytes) -> list[tuple[str, str]]:
    from docx import Document as WordDocument
    from docx.text.paragraph import Paragraph
    from docx.table import Table

    with ZipFile(BytesIO(data)) as archive:
        members = archive.infolist()
        if len(members) > 100 or sum(item.file_size for item in members) > 10 * 1024 * 1024:
            raise DocumentIssue("too_long")
        names = {item.filename for item in members}
        if "word/document.xml" not in names or "[Content_Types].xml" not in names:
            raise DocumentIssue("unsupported")
        if any(item.flag_bits & 0x1 for item in members):
            raise DocumentIssue("encrypted")
        if any("vbaproject" in item.filename.lower() for item in members):
            raise DocumentIssue("unsupported")
    document = WordDocument(BytesIO(data))
    lines: list[str] = []
    for block in document.iter_inner_content():
        if isinstance(block, Paragraph):
            lines.extend(block.text.splitlines())
        elif isinstance(block, Table):
            # Keep different cells as distinct evidence. A row can contain
            # unrelated skills and cannot constitute a single claim automatically.
            for row in block.rows:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        lines.extend(para.text.splitlines())
    return [(f"b{i}", line) for i, line in enumerate((s for s in lines if s.strip()), 1)]


def _text_lines(data: bytes) -> list[tuple[str, str]]:
    # An ASCII PDF must not become a supported TXT simply by renaming it.
    if data.startswith((b"%PDF-", b"PK\x03\x04", b"\x89PNG", b"GIF87a", b"GIF89a", b"MZ", b"\xd0\xcf\x11\xe0")):
        raise DocumentIssue("unsupported")
    try:
        text = data.decode("utf-8-sig", errors="strict")
    except UnicodeError as exc:
        raise DocumentIssue("unsupported") from exc
    if "\x00" in text:
        raise DocumentIssue("unsupported")
    if len(text) > MAX_TEXT:
        raise DocumentIssue("too_long")
    # str.splitlines() recognizes additional control characters, so check first.
    if _suspicious_content(text):
        raise DocumentIssue("content_review")
    return [(f"l{i}", line) for i, line in enumerate(text.splitlines(), 1) if line.strip()]


def _extract(data: bytes, extension: str, sample_dir: Path) -> tuple[Passage, ...]:
    if extension == ".txt":
        lines = _text_lines(data)
    else:
        if not _sample_binary(data, extension, sample_dir):
            raise DocumentIssue("unsupported")
        if extension == ".pdf":
            if not data.startswith(b"%PDF-"):
                raise DocumentIssue("unsupported")
            lines = _pdf_lines(data)
        else:
            if not data.startswith(b"PK\x03\x04"):
                raise DocumentIssue("unsupported")
            lines = _docx_lines(data)

    combined = "\n".join(line for _, line in lines)
    if len(combined) > MAX_TEXT:
        raise DocumentIssue("too_long")
    if _suspicious_content(combined):
        raise DocumentIssue("content_review")
    passages: list[Passage] = []
    skills_only = False
    for position, (source, text) in enumerate(lines):
        normalized = _normalize(text)
        if _JD_SECTION.fullmatch(normalized):
            # A standalone job specification heading makes attribution of
            # following material ambiguous. Ask a recruiter to inspect it.
            raise DocumentIssue("content_review")
        clean = _mask(normalized, header=position == 0)
        if not clean:
            continue
        if _SKILL_SECTION.fullmatch(clean):
            skills_only = True
            continue
        if _RESUME_SECTION.fullmatch(clean):
            skills_only = False
            continue
        if len(clean) <= MAX_PASSAGE:
            passages.append(Passage(source, clean, skills_only))
            continue
        # Only split at sentence boundaries. Arbitrary slicing could detach a
        # negative qualifier or applicant attribution from the claim it modifies.
        sentences = re.split(r"(?<=[.!?])\s+", clean)
        chunks: list[str] = []
        chunk = ""
        for sentence in sentences:
            if len(sentence) > MAX_PASSAGE:
                raise DocumentIssue("too_long")
            if chunk and len(chunk) + len(sentence) + 1 > MAX_PASSAGE:
                chunks.append(chunk)
                chunk = sentence
            else:
                chunk = f"{chunk} {sentence}".strip()
        if chunk:
            chunks.append(chunk)
        passages.extend(Passage(f"{source}.{i}", part, skills_only) for i, part in enumerate(chunks, 1))
    if len(passages) > MAX_PASSAGES:
        raise DocumentIssue("too_long")
    if len(" ".join(p.text for p in passages).replace("[contact removed]", "").replace("[link removed]", "").strip()) < 30:
        raise DocumentIssue("no_text")
    if _suspicious_content("\n".join(p.text for p in passages)):
        raise DocumentIssue("content_review")
    return tuple(passages)


def prepare(
    files: Sequence[tuple[str, bytes]],
    *,
    sample_dir: Path | None = None,
) -> list[Document | dict]:
    """Classify one batch, preserve indices, and never return original names."""
    sample_dir = Path(sample_dir) if sample_dir is not None else DEFAULT_SAMPLE_DIR
    output: list[Document | dict] = []
    seen: dict[bytes, int] = {}
    for index, (name, data) in enumerate(files):
        if len(data) > MAX_FILE_BYTES:
            output.append(manual(index, "too_large"))
            continue
        extension = Path(name or "").suffix.lower()
        if extension not in {".pdf", ".docx", ".txt"}:
            output.append(manual(index, "unsupported"))
            continue
        key = sha256(data).digest()
        if key in seen:
            output.append({"index": index, "status": "duplicate", "duplicate_of": seen[key]})
            continue
        seen[key] = index
        try:
            output.append(Document(index, _extract(data, extension, sample_dir)))
        except DocumentIssue as exc:
            output.append(manual(index, exc.reason))
        except Exception:
            # No parser trace or applicant content reaches logs or the caller.
            output.append(manual(index, "parse_error"))
    return output
