"""
AI-Based Resume Ranking and Candidate Filtering Platform - AWS Lambda Backend

Single-file Python backend deployed via AWS SAM behind Amazon API Gateway.
Exports three Lambda handlers for least-privilege IAM separation:
  - auth_handler   : Health check, recruiter registration (bcrypt), and login (JWT)
  - resume_handler : S3 pre-signed URLs, resume parsing/ranking, DynamoDB CRUD, CloudWatch metrics
  - chat_handler   : Recruiter chatbot assistant over analyzed DynamoDB candidates
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import os
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import bcrypt
import boto3
import jwt
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

# ---------------------------------------------------------------------------
# Logging & Configuration
# ---------------------------------------------------------------------------
logger = logging.getLogger("ResumeRanker")
logger.setLevel(logging.INFO)

MAX_RESUME_BYTES = 5 * 1024 * 1024  # 5 MB limit for student lab safety
MAX_PDF_PAGES = 25
MAX_PASSWORD_BYTES = 72
PRESIGNED_EXPIRY_SECONDS = 300
JWT_EXPIRY_HOURS = 24
ALLOWED_EXTENSIONS = {".pdf", ".txt"}

SKILL_CATALOG = [
    "Python",
    "Java",
    "JavaScript",
    "TypeScript",
    "C++",
    "C",
    "Go",
    "R",
    "SQL",
    "React",
    "Tailwind CSS",
    "Vite",
    "HTML",
    "CSS",
    "Node.js",
    "Flask",
    "Django",
    "FastAPI",
    "REST API",
    "GraphQL",
    "AWS",
    "S3",
    "AWS Lambda",
    "API Gateway",
    "DynamoDB",
    "IAM",
    "CloudWatch",
    "AWS SAM",
    "EC2",
    "RDS",
    "CloudFront",
    "Azure",
    "GCP",
    "Docker",
    "Kubernetes",
    "Terraform",
    "Git",
    "GitHub",
    "CI/CD",
    "Linux",
    "PostgreSQL",
    "MySQL",
    "MongoDB",
    "Redis",
    "Machine Learning",
    "Deep Learning",
    "NLP",
    "TensorFlow",
    "PyTorch",
    "Scikit-learn",
    "Pandas",
    "NumPy",
    "Data Analysis",
    "Cybersecurity",
    "Agile",
]

# Aliases normalize common variants to canonical skill labels
SKILL_ALIASES = {
    "reactjs": "React",
    "react.js": "React",
    "react js": "React",
    "tailwind": "Tailwind CSS",
    "tailwindcss": "Tailwind CSS",
    "nodejs": "Node.js",
    "node": "Node.js",
    "node js": "Node.js",
    "amazon web services": "AWS",
    "amazon s3": "S3",
    "lambda": "AWS Lambda",
    "aws lambda": "AWS Lambda",
    "amazon dynamodb": "DynamoDB",
    "amazon cloudwatch": "CloudWatch",
    "sam": "AWS SAM",
    "postgres": "PostgreSQL",
    "rest": "REST API",
    "restful api": "REST API",
    "rest apis": "REST API",
    "ml": "Machine Learning",
    "natural language processing": "NLP",
    "k8s": "Kubernetes",
    "js": "JavaScript",
    "ts": "TypeScript",
    "golang": "Go",
    "google cloud": "GCP",
    "google cloud platform": "GCP",
    "microsoft azure": "Azure",
}

SHORT_CASE_SENSITIVE_SKILLS = {"Go", "R", "C"}

_AWS_CLIENTS: dict[str, Any] = {}


def get_dynamodb_resource():
    if "dynamodb" not in _AWS_CLIENTS:
        _AWS_CLIENTS["dynamodb"] = boto3.resource("dynamodb")
    return _AWS_CLIENTS["dynamodb"]


def get_s3_client():
    if "s3" not in _AWS_CLIENTS:
        _AWS_CLIENTS["s3"] = boto3.client("s3")
    return _AWS_CLIENTS["s3"]


def get_cloudwatch_client():
    if "cloudwatch" not in _AWS_CLIENTS:
        _AWS_CLIENTS["cloudwatch"] = boto3.client("cloudwatch")
    return _AWS_CLIENTS["cloudwatch"]


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _get_jwt_secret() -> str:
    secret = _env("JWT_SECRET")
    if not secret:
        raise RuntimeError("JWT_SECRET environment variable is not configured.")
    return secret


# ---------------------------------------------------------------------------
# HTTP / API Gateway Helpers
# ---------------------------------------------------------------------------
class DecimalEncoder(json.JSONEncoder):
    def default(self, obj: Any) -> Any:
        if isinstance(obj, Decimal):
            return int(obj) if obj % 1 == 0 else float(obj)
        return super().default(obj)


def _json_response(status_code: int, body: dict[str, Any]) -> dict[str, Any]:
    origin = _env("ALLOWED_ORIGIN", "*") or "*"
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Headers": "Content-Type,Authorization",
            "Access-Control-Allow-Methods": "GET,POST,DELETE,OPTIONS",
        },
        "body": json.dumps(body, cls=DecimalEncoder),
    }


def _extract_request(event: dict[str, Any]) -> tuple[str, str, dict[str, str], dict[str, str], dict[str, str], dict[str, Any]]:
    """Support both API Gateway HTTP API (v2) and REST API (v1) event payloads."""
    http_ctx = event.get("requestContext", {}).get("http", {})
    method = (http_ctx.get("method") or event.get("httpMethod") or "GET").upper()
    path = event.get("rawPath") or event.get("path") or "/"

    # Strip stage prefix if present (e.g., /prod/resumes -> /resumes)
    stage = event.get("requestContext", {}).get("stage")
    if stage and stage != "$default" and path.startswith(f"/{stage}/"):
        path = path[len(stage) + 1 :]

    raw_headers = event.get("headers") or {}
    headers = {str(k).lower(): str(v) for k, v in raw_headers.items()}
    query_params = {str(k): str(v) for k, v in (event.get("queryStringParameters") or {}).items()}
    path_params = {str(k): str(v) for k, v in (event.get("pathParameters") or {}).items()}

    raw_body = event.get("body")
    body: dict[str, Any] = {}
    if raw_body is not None and raw_body != "":
        try:
            if event.get("isBase64Encoded"):
                raw_body = base64.b64decode(raw_body).decode("utf-8")
            parsed = json.loads(raw_body)
            if isinstance(parsed, dict):
                body = parsed
            else:
                body = {"_invalid_json": True, "_json_error": "Request body must be a JSON object."}
        except (json.JSONDecodeError, ValueError, TypeError):
            body = {"_invalid_json": True, "_json_error": "Invalid JSON request body."}

    return method, path, headers, query_params, path_params, body


def _log_event(event_type: str, **details: Any) -> None:
    payload = {"event_type": event_type, "timestamp": datetime.now(timezone.utc).isoformat(), **details}
    logger.info(json.dumps(payload, default=str))


def _emit_metrics(metrics: list[tuple[str, float, str]]) -> None:
    """Publish one batched CloudWatch PutMetricData call without failing the main request."""
    if not metrics:
        return
    namespace = _env("CLOUDWATCH_NAMESPACE", "ResumeRankerPlatform")
    metric_data = [
        {"MetricName": name, "Value": float(value), "Unit": unit}
        for name, value, unit in metrics
    ]
    try:
        get_cloudwatch_client().put_metric_data(
            Namespace=namespace,
            MetricData=metric_data,
        )
    except Exception as exc:  # pragma: no cover - safe fallback
        logger.warning("CloudWatch PutMetricData skipped: %s", exc)


def _emit_metric(metric_name: str, value: float, unit: str = "Count") -> None:
    _emit_metrics([(metric_name, value, unit)])


# ---------------------------------------------------------------------------
# JWT Authentication & Input Validation
# ---------------------------------------------------------------------------
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def _create_jwt(user_id: str, email: str, full_name: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "name": full_name,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=JWT_EXPIRY_HOURS)).timestamp()),
    }
    return jwt.encode(payload, _get_jwt_secret(), algorithm="HS256")


def _require_auth(headers: dict[str, str]) -> dict[str, Any]:
    auth_header = headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        raise PermissionError("Missing or invalid Authorization Bearer token.")
    token = auth_header.split(" ", 1)[1].strip()
    if not token:
        raise PermissionError("Authorization token is empty.")
    try:
        claims = jwt.decode(token, _get_jwt_secret(), algorithms=["HS256"])
        if not claims.get("sub"):
            raise PermissionError("Token missing subject claim.")
        return claims
    except jwt.ExpiredSignatureError as exc:
        raise PermissionError("Session expired. Please sign in again.") from exc
    except jwt.InvalidTokenError as exc:
        raise PermissionError("Invalid authentication token.") from exc


def _sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename.strip())
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:100]


# ---------------------------------------------------------------------------
# Resume Text Extraction, Skill Parsing & Ranking Engine
# ---------------------------------------------------------------------------
def _is_valid_text_content(raw_bytes: bytes) -> str:
    if b"\x00" in raw_bytes:
        raise ValueError("Invalid text file: binary null bytes detected.")
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    if not text.strip():
        raise ValueError("Text resume is empty.")

    # Reject binary/control-heavy files disguised with a .txt extension
    control_chars = sum(1 for ch in text if ord(ch) < 32 and ch not in "\n\r\t\f")
    if control_chars > 0:
        raise ValueError("Invalid text file: binary or unsupported control characters detected.")

    printable_chars = sum(1 for ch in text if ch.isprintable() or ch in "\n\r\t\f")
    if (printable_chars / len(text)) < 0.85:
        raise ValueError("Invalid text file: content does not appear to be readable text.")
    return text


def extract_text_from_bytes(raw_bytes: bytes, filename: str) -> str:
    if not raw_bytes:
        raise ValueError("Uploaded file is empty.")

    ext = os.path.splitext(filename.lower())[1]
    if ext == ".txt":
        return _is_valid_text_content(raw_bytes)

    if ext == ".pdf":
        if not raw_bytes[:16].lstrip().startswith(b"%PDF-"):
            raise ValueError("Invalid PDF file: missing %PDF- file signature.")
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            if reader.is_encrypted:
                raise ValueError("Encrypted or password-protected PDF files are not supported.")
            page_count = len(reader.pages)
            if page_count == 0:
                raise ValueError("PDF file contains no pages.")
            if page_count > MAX_PDF_PAGES:
                raise ValueError(f"PDF exceeds the {MAX_PDF_PAGES}-page limit.")
            pages_text = [(page.extract_text() or "") for page in reader.pages]
        except ValueError:
            raise
        except (PdfReadError, Exception) as exc:
            raise ValueError("Invalid or corrupted PDF file.") from exc

        extracted = "\n".join(pages_text).strip()
        if not extracted:
            raise ValueError("PDF contains no extractable text.")
        return extracted

    raise ValueError("Unsupported file format. Upload a .pdf or .txt resume.")


def normalize_skill(raw_skill: str) -> str:
    cleaned = raw_skill.strip()
    lower = cleaned.lower()
    if lower in SKILL_ALIASES:
        return SKILL_ALIASES[lower]
    for canonical in SKILL_CATALOG:
        if canonical.lower() == lower:
            return canonical
    return cleaned


def parse_required_skills(raw_skills: Any) -> list[str]:
    if isinstance(raw_skills, list):
        items = [str(s).strip() for s in raw_skills if str(s).strip()]
    elif isinstance(raw_skills, str):
        items = [s.strip() for s in raw_skills.split(",") if s.strip()]
    else:
        items = []

    seen: set[str] = set()
    normalized: list[str] = []
    for item in items:
        skill = normalize_skill(item)
        key = skill.lower()
        if key not in seen:
            seen.add(key)
            normalized.append(skill)
    return normalized


def _compile_skill_pattern(skill: str) -> tuple[re.Pattern[str], bool]:
    """Return (compiled regex, case_sensitive) with safeguards for short/multi-word skills."""
    if skill in SHORT_CASE_SENSITIVE_SKILLS:
        if skill == "Go":
            pat = (
                r"(?<![A-Za-z0-9.#+])Go(?![A-Za-z0-9.#+])"
                r"(?!\s+(?:to|through|ahead|back|beyond|live|on|into|out|up|down|over|around|against)\b)"
            )
            return re.compile(pat), True
        if skill == "R":
            pat = r"(?<![A-Za-z0-9.#+&])R(?![A-Za-z0-9.#+&])(?!\s*\.)"
            return re.compile(pat), True
        if skill == "C":
            pat = (
                r"(?<!Section\s)(?<!Grade\s)(?<!Part\s)(?<!Option\s)(?<!Track\s)"
                r"(?<![A-Za-z0-9.#+])C(?![A-Za-z0-9+#.:])"
            )
            return re.compile(pat), True

    if skill.lower() == "java":
        return re.compile(r"(?<![A-Za-z0-9])java(?![A-Za-z0-9])(?!\s*[-]?\s*script)", re.IGNORECASE), False

    escaped = re.escape(skill)
    # Allow flexible whitespace/hyphen/dot matching inside multi-word or dotted skill names
    escaped = escaped.replace(r"\ ", r"[\s-]+").replace(r"\.", r"[\s.]?")
    return re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.IGNORECASE), False


def _contains_skill(text: str, skill: str, allow_short_prose: bool = False) -> bool:
    pattern, case_sensitive = _compile_skill_pattern(skill)
    target = text if case_sensitive else text.lower()
    for match in pattern.finditer(target):
        if skill in SHORT_CASE_SENSITIVE_SKILLS and not allow_short_prose:
            # Extra context check in free prose to avoid English/initial collisions
            before = text[max(0, match.start() - 25) : match.start()].lower()
            after = text[match.end() : min(len(text), match.end() + 25)].lower()
            list_delims = {",", "/", "|", ":", "(", ")", "•", "-"}
            is_list_ctx = any(d in before[-4:] for d in list_delims) or any(d in after[:4] for d in list_delims)
            is_prog_ctx = bool(
                re.search(r"\b(?:in|using|with|via|and|or)\s*$", before)
                or re.search(r"^\s*(?:language|programming|developer|engineer|backend|studio|and|or)\b", after)
            )
            if not (is_list_ctx or is_prog_ctx):
                continue
        if not _is_negated_occurrence(text.lower(), match.start()):
            return True
    return False


_CONTRAST_RE = re.compile(r"\b(?:but|however|although|yet|except)\b", re.IGNORECASE)
_BENIGN_ZERO_RE = re.compile(
    r"\b(?:no|zero)\s+(?:problem|problems|issue|issues|bugs?|errors?|defects?|downtime|latency)\b",
    re.IGNORECASE,
)
_NEGATION_PREFIX_RE = re.compile(
    r"(?:^|\b)(?:no|not|never|without|lack(?:s|ing)?|zero|none|little|limited)\b"
    r"(?:\s+(?:prior|hands-on|real|practical|direct|any|relevant|work|production|solid|strong|in-depth|much))*"
    r"(?:\s+(?:experience|knowledge|exposure|familiarity|skills?|proficiency|background|training))?"
    r"(?:\s+(?:with|in|of|to|on|using))*"
    r"(?:[^.;\n]{0,65})$",
    re.IGNORECASE,
)


def _is_negated_occurrence(clause_lower: str, match_start: int) -> bool:
    prefix = clause_lower[:match_start]
    contrast_matches = list(_CONTRAST_RE.finditer(prefix))
    if contrast_matches:
        prefix = prefix[contrast_matches[-1].end() :]
    if _BENIGN_ZERO_RE.search(prefix):
        return False
    return bool(_NEGATION_PREFIX_RE.search(prefix))


_SECTION_PATTERNS = {
    "education": re.compile(
        r"^(?:education|academic\s+background|academic\s+history|qualifications|degrees?|certifications?)\s*:?$",
        re.IGNORECASE,
    ),
    "experience": re.compile(
        r"^(?:experience|work\s+experience|professional\s+experience|employment(?:\s+history)?|work\s+history|career\s+history|positions\s+held)\s*:?$",
        re.IGNORECASE,
    ),
    "projects": re.compile(r"^(?:projects?|key\s+projects?|personal\s+projects?|academic\s+projects?)\s*:?$", re.IGNORECASE),
    "skills": re.compile(
        r"^(?:skills?|technical\s+skills?|core\s+competencies|tech\s+stack|technologies|tools|expertise)\s*:?$",
        re.IGNORECASE,
    ),
    "summary": re.compile(
        r"^(?:summary|professional\s+summary|profile|objective|about(?:\s+me)?)\s*:?$",
        re.IGNORECASE,
    ),
}

_INLINE_SKILLS_PREFIX_RE = re.compile(
    r"^(?:skills?|technical\s+skills?|tech\s+stack|technologies|tools|core\s+competencies)\s*:",
    re.IGNORECASE,
)
_INLINE_EDU_RE = re.compile(
    r"\b(?:b\.?tech|b\.?e\.?|b\.?sc\.?|b\.?s\.?|b\.?a\.?|b\.?eng\.?|bca|"
    r"m\.?tech|m\.?sc\.?|m\.?s\.?|m\.?a\.?|m\.?eng\.?|mca|mba|ph\.?d|doctorate|"
    r"associate(?:'s)?|bachelor|master|university|college|institute|school|degree|diploma|cgpa|gpa|graduated)\b",
    re.IGNORECASE,
)

_NON_PRACTITIONER_RE = re.compile(
    r"\b(?:recruited|recruiting|sourced|sourcing|screened|screening\s+resumes|"
    r"interviewed\s+candidates|talent\s+acquisition|staffing|headhunt(?:ed|ing)?|"
    r"drafted\s+job\s+descriptions?|wrote\s+job\s+descriptions?|job\s+descriptions?|"
    r"job\s+postings?|marketing\s+campaigns?|cold\s+calling|sales\s+pipeline|"
    r"payroll|bookkeeping|invoic(?:e|ing)|scheduling\s+meetings|office\s+supplies)\b",
    re.IGNORECASE,
)
_NON_TECHNICAL_ROLE_RE = re.compile(
    r"\b(?:recruiter|talent\s+acquisition|human\s+resources|hr\b|staffing|"
    r"it\s+support|help\s*desk|desktop\s+support|marketing|sales\s+representative|"
    r"account\s+executive|administrative|receptionist|cashier|office\s+manager)\b",
    re.IGNORECASE,
)
_TECH_ACTION_RE = re.compile(
    r"\b(?:built|developed|architected|designed|implemented|deployed|engineered|"
    r"automated|configured|programmed|coded|migrated|integrated|provisioned|"
    r"scripted|optimized|maintained|debugged|tested|created)\b",
    re.IGNORECASE,
)

_MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_DATE_TOKEN = (
    r"(?:(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t|tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"[\s,.-]+(?:19|20)\d{2}|(?:0?[1-9]|1[0-2])/(?:19|20)\d{2}|(?:19|20)\d{2})"
)
_END_TOKEN = rf"(?:{_DATE_TOKEN}|present|current|now|till\s+date)"
_DATE_RANGE_RE = re.compile(
    rf"({_DATE_TOKEN})\s*(?:-|–|—|\bto\b)\s*({_END_TOKEN})",
    re.IGNORECASE,
)


def _split_sections(lines: list[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {
        "header": [],
        "summary": [],
        "skills": [],
        "experience": [],
        "projects": [],
        "education": [],
    }
    current = "header"
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        matched_section = None
        if len(stripped.split()) <= 5:
            for sec_name, pat in _SECTION_PATTERNS.items():
                if pat.match(stripped):
                    matched_section = sec_name
                    break
        if matched_section:
            current = matched_section
            continue
        if _INLINE_SKILLS_PREFIX_RE.match(stripped):
            sections["skills"].append(stripped)
            continue
        sections[current].append(stripped)
    return sections


def _parse_date_token(token: str, now: datetime, is_end: bool = False) -> int | None:
    cleaned = token.strip().lower()
    if cleaned in {"present", "current", "now", "till date"}:
        return now.year * 12 + (now.month - 1)
    m_slash = re.match(r"^(0?[1-9]|1[0-2])/((?:19|20)\d{2})$", cleaned)
    if m_slash:
        month, year = int(m_slash.group(1)), int(m_slash.group(2))
        return year * 12 + (month - 1)
    m_word = re.match(r"^([a-z]+)[\s,.-]+((?:19|20)\d{2})$", cleaned)
    if m_word and m_word.group(1) in _MONTH_MAP:
        month, year = _MONTH_MAP[m_word.group(1)], int(m_word.group(2))
        return year * 12 + (month - 1)
    m_year = re.match(r"^((?:19|20)\d{2})$", cleaned)
    if m_year:
        year = int(m_year.group(1))
        if is_end and year == now.year:
            return year * 12 + (now.month - 1)
        return year * 12
    return None


def _extract_experience_years(sections: dict[str, list[str]]) -> tuple[int, str]:
    """
    Extract verified professional work experience in years.
    Ignores education sections/lines and merges overlapping date intervals.
    Returns (years, source_description).
    """
    now = datetime.now(timezone.utc)
    has_explicit_exp_section = bool(sections["experience"])
    has_explicit_edu_section = bool(sections["education"])

    if has_explicit_exp_section:
        candidate_lines = [l for l in sections["experience"] if not _INLINE_EDU_RE.search(l)]
    elif not has_explicit_edu_section:
        # Unstructured resume with no headers: check non-education lines outside skills/projects
        candidate_lines = [
            l
            for l in (sections["header"] + sections["summary"])
            if not _INLINE_EDU_RE.search(l)
        ]
    else:
        # Education section exists but no Experience section -> do not invent work years
        candidate_lines = []

    intervals: list[tuple[int, int]] = []
    for line in candidate_lines:
        for start_tok, end_tok in _DATE_RANGE_RE.findall(line):
            start_m = _parse_date_token(start_tok, now, is_end=False)
            end_m = _parse_date_token(end_tok, now, is_end=True)
            if start_m is not None and end_m is not None and start_m < end_m <= start_m + (25 * 12):
                intervals.append((start_m, end_m))

    if intervals:
        intervals.sort()
        merged: list[tuple[int, int]] = []
        for s_m, e_m in intervals:
            if not merged or s_m > merged[-1][1]:
                merged.append((s_m, e_m))
            else:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e_m))
        total_months = sum(e_m - s_m for s_m, e_m in merged)
        years = min(25, max(1 if total_months >= 6 else 0, round(total_months / 12)))
        return years, f"{years} yr(s) merged from {len(merged)} employment interval(s)"

    # Fallback: explicit professional experience statement in Summary or Experience (never Education)
    stmt_lines = [
        l
        for l in (sections["summary"] + sections["experience"])
        if not _INLINE_EDU_RE.search(l)
    ]
    explicit_vals: list[int] = []
    for line in stmt_lines:
        for val in re.findall(
            r"(\d{1,2})\s*\+?\s*(?:years|yrs)\s*(?:of)?\s*(?:work|professional|industry|software|cloud|engineering|relevant)?\s*(?:experience|exp)\b",
            line.lower(),
        ):
            parsed_val = int(val)
            if 0 < parsed_val <= 30:
                explicit_vals.append(parsed_val)
    if explicit_vals:
        years = min(25, max(explicit_vals))
        return years, f"{years} yr(s) stated in professional summary/experience"

    return 0, "No verified employment history dates or work tenure found"


def _is_non_practitioner_clause(clause: str) -> bool:
    """Detect recruiting/JD-writing/marketing/admin bullets that mention tech keywords without building them."""
    if not _NON_PRACTITIONER_RE.search(clause):
        return False
    # Only treat as technical if it explicitly describes building/implementing software/systems
    # (and not just "drafted job descriptions" or "coordinated pipelines")
    if re.search(r"\b(?:drafted|wrote|writing)\s+job\s+descriptions?\b", clause, re.IGNORECASE):
        return True
    if re.search(r"\b(?:recruited|sourced|screened|interviewed)\b", clause, re.IGNORECASE):
        return True
    return not bool(_TECH_ACTION_RE.search(clause))


def _extract_skills_with_evidence(
    sections: dict[str, list[str]],
    required_skills: list[str],
) -> tuple[list[str], list[str], list[str], list[str], list[str], list[str], dict[str, str]]:
    """
    Extract normalized unique skills, separating contextually evidenced skills
    (Employment Experience vs Projects) from listed-only skills (Skills / Summary / Header),
    while filtering out negative statements and non-practitioner (recruiting/admin) clauses.
    """
    candidate_pool = list(SKILL_CATALOG)
    for req in required_skills:
        canonical = normalize_skill(req)
        if canonical not in candidate_pool:
            candidate_pool.append(canonical)

    def _clauses(lines_list: list[str]) -> list[str]:
        out: list[str] = []
        for ln in lines_list:
            parts = re.split(r"(?:\.\s+|;\s*)", ln)
            out.extend(p.strip() for p in parts if p.strip())
        return out

    employment_clauses = [
        c for c in _clauses(sections["experience"]) if not _is_non_practitioner_clause(c)
    ]
    project_clauses = [
        c for c in _clauses(sections["projects"]) if not _is_non_practitioner_clause(c)
    ]
    listed_clauses = _clauses(sections["skills"] + sections["summary"] + sections["header"])

    skill_evidence: dict[str, str] = {}
    employment_evidenced_set: set[str] = set()
    project_evidenced_set: set[str] = set()
    extracted_skills: list[str] = []
    seen_lower: set[str] = set()

    def _record_skill(canonical: str, level: str, source: str = "") -> None:
        key = canonical.lower()
        if source == "employment":
            employment_evidenced_set.add(key)
        elif source == "project":
            project_evidenced_set.add(key)

        if key not in seen_lower:
            seen_lower.add(key)
            extracted_skills.append(canonical)
            skill_evidence[canonical] = level
        elif level == "evidenced":
            for existing_name in list(skill_evidence.keys()):
                if existing_name.lower() == key:
                    skill_evidence[existing_name] = "evidenced"

    search_terms: list[tuple[str, str]] = [(s, normalize_skill(s)) for s in candidate_pool]
    for alias, canonical in SKILL_ALIASES.items():
        search_terms.append((alias, canonical))

    for term, canonical in search_terms:
        in_emp = any(_contains_skill(clause, term, allow_short_prose=False) for clause in employment_clauses)
        in_proj = any(_contains_skill(clause, term, allow_short_prose=False) for clause in project_clauses)
        if in_emp or in_proj:
            if in_emp:
                _record_skill(canonical, "evidenced", "employment")
            if in_proj:
                _record_skill(canonical, "evidenced", "project")
        elif any(
            _contains_skill(
                clause,
                term,
                allow_short_prose=bool(_INLINE_SKILLS_PREFIX_RE.match(clause) or clause in sections["skills"]),
            )
            for clause in listed_clauses
        ):
            _record_skill(canonical, "listed")

    evidenced_skills = [s for s in extracted_skills if skill_evidence.get(s) == "evidenced"]
    listed_only_skills = [s for s in extracted_skills if skill_evidence.get(s) == "listed"]
    employment_evidenced_skills = [s for s in evidenced_skills if s.lower() in employment_evidenced_set]
    project_evidenced_skills = [s for s in evidenced_skills if s.lower() in project_evidenced_set]
    return (
        extracted_skills,
        evidenced_skills,
        listed_only_skills,
        employment_evidenced_skills,
        project_evidenced_skills,
        list(seen_lower),
        skill_evidence,
    )


def _compute_experience_relevance(
    sections: dict[str, list[str]],
    req_skills: list[str],
    evidenced_matched_count: int,
    employment_evidenced_count: int,
    evidenced_total_count: int,
) -> tuple[float, float, str]:
    """
    Compute experience relevance factor in [0.0, 1.0] from demonstrated technical work
    and non-technical role context. Never assumes job titles alone prove technical work.
    """
    exp_lines = sections.get("experience", [])
    non_tech_lines = sum(
        1 for ln in exp_lines if _NON_TECHNICAL_ROLE_RE.search(ln) or _NON_PRACTITIONER_RE.search(ln)
    )
    has_non_tech_role = non_tech_lines > 0 and employment_evidenced_count == 0

    if employment_evidenced_count > 0 and not has_non_tech_role:
        context_factor = 1.0
        context_note = "verified technical employment"
    elif employment_evidenced_count > 0:
        context_factor = 0.75
        context_note = "mixed technical/non-technical context"
    else:
        context_factor = 0.25
        context_note = "no hands-on technical evidence in employment"

    if req_skills:
        evidenced_ratio = evidenced_matched_count / len(req_skills)
    else:
        evidenced_ratio = min(1.0, evidenced_total_count / 5.0)

    relevance_factor = round((0.10 + (0.90 * evidenced_ratio)) * context_factor, 4)
    return relevance_factor, context_factor, context_note


def _build_strengths_and_weaknesses(
    match_score: int,
    exp_years: int,
    exp_relevance_pct: int,
    evidenced_matched: list[str],
    listed_matched: list[str],
    missing_skills: list[str],
    project_evidenced_skills: list[str],
    employment_evidenced_skills: list[str],
    profile_completeness: dict[str, Any],
) -> tuple[list[str], list[str]]:
    strengths: list[str] = []
    weaknesses: list[str] = []

    if evidenced_matched:
        strengths.append(
            f"Practical evidence demonstrated for {len(evidenced_matched)} required skill(s): {', '.join(evidenced_matched[:5])}."
        )
    if project_evidenced_skills and not employment_evidenced_skills:
        strengths.append("Strong hands-on project implementation across core technical requirements.")
    if exp_years >= 3 and exp_relevance_pct >= 60:
        strengths.append(f"{exp_years} yr(s) of relevant verified work experience ({exp_relevance_pct}% relevance).")
    elif exp_years > 0 and exp_relevance_pct < 40:
        weaknesses.append(f"Work history ({exp_years} yr(s)) has low technical relevance ({exp_relevance_pct}%).")

    if missing_skills:
        weaknesses.append(f"Missing {len(missing_skills)} required skill(s): {', '.join(missing_skills[:5])}.")
    if listed_matched:
        weaknesses.append(
            f"{len(listed_matched)} required skill(s) listed without practical work/project evidence: {', '.join(listed_matched[:5])}."
        )
    if exp_years == 0:
        weaknesses.append("No verified professional employment duration found.")
    if not profile_completeness.get("education_present"):
        weaknesses.append("Education details not specified in resume.")

    if not strengths and match_score >= 50:
        strengths.append("Partial alignment with required technical criteria.")
    return strengths, weaknesses


def _candidate_sort_key(candidate: dict[str, Any]) -> tuple:
    breakdown = candidate.get("score_breakdown") or {}
    return (
        -int(candidate.get("match_score", 0)),
        -int(candidate.get("experience_years", 0)),
        -int(breakdown.get("evidenced_matched_count", len(candidate.get("evidenced_skills", [])))),
        -len(candidate.get("matched_skills", [])),
        str(candidate.get("candidate_name", "")).lower(),
        str(candidate.get("resume_id", "")),
    )


def analyze_resume_text(
    text: str,
    filename: str,
    job_role: str = "Cloud Software Engineer",
    required_skills: list[str] | None = None,
) -> dict[str, Any]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    sections = _split_sections(lines)

    # Candidate Name heuristic: first clean non-email/non-header line
    candidate_name = ""
    for line in lines[:5]:
        cleaned_line = re.sub(r"^(name|candidate)\s*:\s*", "", line, flags=re.IGNORECASE).strip()
        if "@" in cleaned_line or len(cleaned_line) > 60 or len(cleaned_line.split()) > 5:
            continue
        if cleaned_line.lower() in {"resume", "curriculum vitae", "cv"}:
            continue
        if any(char.isalpha() for char in cleaned_line):
            candidate_name = cleaned_line
            break
    if not candidate_name:
        stem = os.path.splitext(filename)[0].replace("_", " ").replace("-", " ").strip()
        candidate_name = stem.title() or "Unknown Candidate"

    # Email & Phone
    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    candidate_email = email_match.group(0) if email_match else "Not provided"

    phone_match = re.search(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}", text)
    candidate_phone = phone_match.group(0).strip() if phone_match else "Not provided"

    # Education (scan education section first, then fallback to lines with education keywords)
    education = "Not specified"
    edu_candidates = sections["education"] or lines
    for line in edu_candidates:
        if _INLINE_EDU_RE.search(line):
            cleaned_edu = re.sub(r"^education\s*:\s*", "", line, flags=re.IGNORECASE).strip()
            education = (cleaned_edu or line)[:120]
            break

    # Verified work experience (never counts education intervals)
    exp_years, exp_source = _extract_experience_years(sections)

    # Skills & evidence extraction
    req_skills = parse_required_skills(required_skills or [])
    (
        extracted_skills,
        evidenced_skills,
        listed_only_skills,
        employment_evidenced_skills,
        project_evidenced_skills,
        found_keys,
        skill_evidence,
    ) = _extract_skills_with_evidence(sections, req_skills)
    found_set = set(found_keys)

    # Phase 3 Transparent Weighted Scoring Formula (0 - 100):
    # 1. Required Skill Coverage (evidenced=1.0, listed-only=0.50): up to 55 pts
    # 2. Practical Evidence (evidenced required skills only): up to 15 pts
    # 3. Relevant Experience (verified work exp * demonstrated relevance factor): up to 25 pts
    # 4. Profile Completeness (email=2, education=2, phone=1): up to 5 pts
    if req_skills:
        matched_skills = [s for s in req_skills if s.lower() in found_set]
        missing_skills = [s for s in req_skills if s.lower() not in found_set]
        evidenced_matched = [s for s in matched_skills if skill_evidence.get(s) == "evidenced"]
        listed_matched = [s for s in matched_skills if skill_evidence.get(s) != "evidenced"]

        weighted_skill_credits = len(evidenced_matched) + (0.50 * len(listed_matched))
        required_skills_score = round(55 * (weighted_skill_credits / len(req_skills)), 2)
        evidence_score = round(15 * (len(evidenced_matched) / len(req_skills)), 2)
        skill_coverage_pct = round((len(matched_skills) / len(req_skills)) * 100)
    else:
        matched_skills = list(extracted_skills[:8])
        missing_skills = []
        evidenced_matched = [s for s in matched_skills if skill_evidence.get(s) == "evidenced"]
        listed_matched = [s for s in matched_skills if skill_evidence.get(s) != "evidenced"]
        required_skills_score = float(min(55, (len(evidenced_skills) * 9) + (len(listed_only_skills) * 4.5)))
        evidence_score = float(min(15, len(evidenced_skills) * 3))
        skill_coverage_pct = 100 if matched_skills else 0

    relevance_factor, _context_factor, context_note = _compute_experience_relevance(
        sections=sections,
        req_skills=req_skills,
        evidenced_matched_count=len(evidenced_matched),
        employment_evidenced_count=len(employment_evidenced_skills),
        evidenced_total_count=len(evidenced_skills),
    )
    exp_relevance_pct = round(relevance_factor * 100)
    raw_exp_score = min(25.0, exp_years * 5.0)
    experience_score = round(raw_exp_score * relevance_factor, 2)

    email_present = candidate_email != "Not provided"
    education_present = education != "Not specified"
    phone_present = candidate_phone != "Not provided"
    profile_score = (2 if email_present else 0) + (2 if education_present else 0) + (1 if phone_present else 0)
    profile_completeness = {
        "email_present": email_present,
        "education_present": education_present,
        "phone_present": phone_present,
        "points": profile_score,
        "max_points": 5,
    }

    match_score = max(
        0,
        min(100, round(required_skills_score + evidence_score + experience_score + profile_score)),
    )

    if match_score >= 75:
        recommendation = "Strong Fit"
    elif match_score >= 50:
        recommendation = "Moderate Fit"
    else:
        recommendation = "Needs Review"

    score_breakdown = {
        "required_skills_score": round(required_skills_score),
        "evidence_score": round(evidence_score),
        "experience_score": round(experience_score),
        "profile_score": profile_score,
        "matched_count": len(matched_skills),
        "required_count": len(req_skills),
        "evidenced_matched_count": len(evidenced_matched),
        "listed_only_matched_count": len(listed_matched),
        "experience_relevance_pct": exp_relevance_pct,
    }

    strengths, weaknesses = _build_strengths_and_weaknesses(
        match_score=match_score,
        exp_years=exp_years,
        exp_relevance_pct=exp_relevance_pct,
        evidenced_matched=evidenced_matched,
        listed_matched=listed_matched,
        missing_skills=missing_skills,
        project_evidenced_skills=project_evidenced_skills,
        employment_evidenced_skills=employment_evidenced_skills,
        profile_completeness=profile_completeness,
    )

    missing_note = f" Missing: {', '.join(missing_skills)}." if missing_skills else " Full required-skill coverage."
    score_explanation = (
        f"Score {match_score}/100 ({recommendation}): "
        f"Required Skills {score_breakdown['required_skills_score']}/55 "
        f"({len(evidenced_matched)} evidenced at 100%, {len(listed_matched)} listed-only at 50% of {len(req_skills) or len(matched_skills)}), "
        f"Practical Evidence {score_breakdown['evidence_score']}/15, "
        f"Relevant Experience {score_breakdown['experience_score']}/25 ({exp_source}; {exp_relevance_pct}% relevance — {context_note}), "
        f"Profile {profile_score}/5.{missing_note}"
    )

    return {
        "candidate_name": candidate_name,
        "candidate_email": candidate_email,
        "candidate_phone": candidate_phone,
        "experience_years": exp_years,
        "experience_relevance_pct": exp_relevance_pct,
        "education": education,
        "extracted_skills": extracted_skills,
        "evidenced_skills": evidenced_skills,
        "listed_only_skills": listed_only_skills,
        "employment_evidenced_skills": employment_evidenced_skills,
        "project_evidenced_skills": project_evidenced_skills,
        "skill_evidence": skill_evidence,
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "skill_coverage_pct": skill_coverage_pct,
        "profile_completeness": profile_completeness,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "match_score": match_score,
        "recommendation": recommendation,
        "score_breakdown": score_breakdown,
        "score_explanation": score_explanation,
        "summary": score_explanation,
    }


def compute_pool_analytics(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate real-data dashboard and skill-gap analytics for a user's candidate pool."""
    total = len(items)
    if total == 0:
        return {
            "total_candidates": 0,
            "fit_distribution": {"strong_fit": 0, "moderate_fit": 0, "weak_fit": 0},
            "score_buckets": [
                {"label": "90–100%", "sub": "Elite Fit", "count": 0},
                {"label": "75–89%", "sub": "Strong Fit", "count": 0},
                {"label": "50–74%", "sub": "Moderate Fit", "count": 0},
                {"label": "0–49%", "sub": "Weak Fit", "count": 0},
            ],
            "average_match_score": 0,
            "average_experience_years": 0,
            "average_skill_coverage_pct": 0,
            "most_matched_skills": [],
            "most_missing_skills": [],
            "skill_gap_distribution": [
                {"label": "0 missing", "count": 0},
                {"label": "1–2 missing", "count": 0},
                {"label": "3+ missing", "count": 0},
            ],
            "ranking_insights": [],
            "skill_coverage_insights": [],
        }

    ranked = sorted(items, key=_candidate_sort_key)
    strong_fit = 0
    moderate_fit = 0
    weak_fit = 0
    bucket_counts = [0, 0, 0, 0]
    matched_counts: dict[str, int] = {}
    missing_counts: dict[str, int] = {}
    gap_buckets = [0, 0, 0]  # 0 missing, 1-2 missing, 3+ missing

    total_score = 0
    total_exp = 0
    total_cov = 0
    total_evid_matched = 0
    total_listed_matched = 0

    for item in ranked:
        score = int(item.get("match_score", 0))
        total_score += score
        total_exp += int(item.get("experience_years", 0))

        matched = item.get("matched_skills") or []
        missing = item.get("missing_skills") or []
        req_count = len(item.get("required_skills") or []) or (len(matched) + len(missing))
        cov_pct = int(item.get("skill_coverage_pct")) if item.get("skill_coverage_pct") is not None else (
            round((len(matched) / req_count) * 100) if req_count else 0
        )
        total_cov += cov_pct

        sb = item.get("score_breakdown") or {}
        total_evid_matched += int(sb.get("evidenced_matched_count", len(item.get("evidenced_skills") or [])))
        total_listed_matched += int(sb.get("listed_only_matched_count", len(item.get("listed_only_skills") or [])))

        if score >= 75:
            strong_fit += 1
        elif score >= 50:
            moderate_fit += 1
        else:
            weak_fit += 1

        if score >= 90:
            bucket_counts[0] += 1
        elif score >= 75:
            bucket_counts[1] += 1
        elif score >= 50:
            bucket_counts[2] += 1
        else:
            bucket_counts[3] += 1

        for s in matched:
            matched_counts[s] = matched_counts.get(s, 0) + 1
        for s in missing:
            missing_counts[s] = missing_counts.get(s, 0) + 1

        if len(missing) == 0:
            gap_buckets[0] += 1
        elif len(missing) <= 2:
            gap_buckets[1] += 1
        else:
            gap_buckets[2] += 1

    most_matched = [
        {"skill": skill, "count": cnt, "pct": round((cnt / total) * 100)}
        for skill, cnt in sorted(matched_counts.items(), key=lambda x: (-x[1], x[0]))[:8]
    ]
    most_missing = [
        {"skill": skill, "count": cnt, "pct": round((cnt / total) * 100)}
        for skill, cnt in sorted(missing_counts.items(), key=lambda x: (-x[1], x[0]))[:8]
    ]

    avg_score = round(total_score / total, 1)
    avg_exp = round(total_exp / total, 1)
    avg_cov = round(total_cov / total)

    top = ranked[0]
    ranking_insights = [
        f"Top ranked: {top['candidate_name']} ({top['match_score']}%, {top.get('experience_years', 0)} yr(s) verified work exp).",
        f"Fit breakdown: {strong_fit} Strong, {moderate_fit} Moderate, and {weak_fit} Weak/Needs Review candidate(s).",
    ]
    if total_evid_matched + total_listed_matched > 0:
        evid_share = round((total_evid_matched / (total_evid_matched + total_listed_matched)) * 100)
        ranking_insights.append(
            f"{evid_share}% of matched required skills across the pool are backed by practical experience or projects."
        )

    skill_coverage_insights = [
        f"Average required-skill coverage is {avg_cov}% across {total} candidate(s).",
    ]
    if most_missing:
        top_miss = most_missing[0]
        skill_coverage_insights.append(
            f"Most frequent skill gap: {top_miss['skill']} (missing in {top_miss['count']}/{total} candidates, {top_miss['pct']}%)."
        )
    else:
        skill_coverage_insights.append("No missing required skills detected across analyzed candidates.")
    if most_matched:
        top_hit = most_matched[0]
        skill_coverage_insights.append(
            f"Strongest pool skill: {top_hit['skill']} (matched by {top_hit['count']}/{total} candidates, {top_hit['pct']}%)."
        )

    return {
        "total_candidates": total,
        "fit_distribution": {
            "strong_fit": strong_fit,
            "moderate_fit": moderate_fit,
            "weak_fit": weak_fit,
        },
        "score_buckets": [
            {"label": "90–100%", "sub": "Elite Fit", "count": bucket_counts[0]},
            {"label": "75–89%", "sub": "Strong Fit", "count": bucket_counts[1]},
            {"label": "50–74%", "sub": "Moderate Fit", "count": bucket_counts[2]},
            {"label": "0–49%", "sub": "Weak Fit", "count": bucket_counts[3]},
        ],
        "average_match_score": avg_score,
        "average_experience_years": avg_exp,
        "average_skill_coverage_pct": avg_cov,
        "most_matched_skills": most_matched,
        "most_missing_skills": most_missing,
        "skill_gap_distribution": [
            {"label": "0 missing", "count": gap_buckets[0]},
            {"label": "1–2 missing", "count": gap_buckets[1]},
            {"label": "3+ missing", "count": gap_buckets[2]},
        ],
        "ranking_insights": ranking_insights,
        "skill_coverage_insights": skill_coverage_insights,
    }


# ---------------------------------------------------------------------------
# Chatbot Assistant Logic
# ---------------------------------------------------------------------------
def _format_score_explanation_reply(candidate: dict[str, Any]) -> str:
    explanation = candidate.get("score_explanation") or candidate.get("summary")
    if explanation:
        return f"Score breakdown for {candidate['candidate_name']} ({candidate['job_role']}):\n{explanation}"
    return (
        f"{candidate['candidate_name']} scored {candidate.get('match_score', 0)}% "
        f"({candidate.get('recommendation', 'Reviewed')}) with {candidate.get('experience_years', 0)} yrs experience."
    )


def build_chatbot_reply(message: str, candidates: list[dict[str, Any]]) -> dict[str, Any]:
    q = message.strip()
    q_lower = q.lower()

    suggestions = [
        "Why is this candidate ranked first?",
        "Which candidates have the highest practical evidence?",
        "Which skills are most commonly missing?",
        "Who has the most relevant experience?",
        "Compare the top 2 candidates",
    ]

    if not candidates:
        return {
            "reply": "No analyzed resumes found yet. Upload a resume on the Dashboard first, then ask me to rank or compare candidates!",
            "matchedCandidates": [],
            "suggestions": suggestions,
        }

    ranked = sorted(candidates, key=_candidate_sort_key)

    # Identify any candidates explicitly named in the question
    named_candidates = [
        c for c in ranked if str(c.get("candidate_name", "")).strip().lower() in q_lower
    ]

    # 1. Why ranked first ("Why is this candidate ranked first?")
    if any(word in q_lower for word in ("why", "explain", "reason")) and any(
        phrase in q_lower for phrase in ("ranked first", "rank 1", "number 1", "#1", "on top", "ranked #1")
    ):
        top = ranked[0]
        reply = f"{top['candidate_name']} is ranked #1 with {top['match_score']}% ({top['recommendation']}).\n"
        reply += (top.get("score_explanation") or top.get("summary") or "")
        if len(ranked) >= 2:
            second = ranked[1]
            delta = int(top.get("match_score", 0)) - int(second.get("match_score", 0))
            if delta > 0:
                reply += f"\nAhead of #2 {second['candidate_name']} ({second['match_score']}%) by {delta} point(s)."
            else:
                reply += (
                    f"\nTied at {top['match_score']}% with #2 {second['candidate_name']}; "
                    f"ranked higher via deterministic tie-breaking (verified experience: {top.get('experience_years', 0)} vs {second.get('experience_years', 0)} yrs)."
                )
        return {
            "reply": reply,
            "matchedCandidates": [top["candidate_name"]],
            "suggestions": suggestions,
        }

    # 2. Score explanation queries ("Why did this candidate receive this score?")
    if any(word in q_lower for word in ("why", "explain", "breakdown", "reason")) and any(
        word in q_lower for word in ("score", "rank", "rating", "fit", "result", "receive", "get")
    ):
        target = named_candidates[0] if named_candidates else ranked[0]
        return {
            "reply": _format_score_explanation_reply(target),
            "matchedCandidates": [target["candidate_name"]],
            "suggestions": suggestions,
        }

    # 3. Practical evidence queries ("Which candidates have the highest practical evidence?")
    if any(phrase in q_lower for phrase in ("practical evidence", "most evidence", "highest evidence", "evidenced skills")):
        by_evid = sorted(
            ranked,
            key=lambda c: (
                -int((c.get("score_breakdown") or {}).get("evidenced_matched_count", len(c.get("evidenced_skills", [])))),
                -len(c.get("evidenced_skills", [])),
                _candidate_sort_key(c),
            ),
        )
        top_evid = by_evid[:3]
        lines = []
        for idx, c in enumerate(top_evid, start=1):
            evid = c.get("evidenced_skills") or []
            listed = c.get("listed_only_skills") or []
            lines.append(
                f"#{idx} {c['candidate_name']} — {len(evid)} evidenced skill(s) ({', '.join(evid[:6]) or 'None'}), "
                f"{len(listed)} listed-only, Score: {c['match_score']}%"
            )
        return {
            "reply": "Candidates ordered by practical skill evidence:\n" + "\n".join(lines),
            "matchedCandidates": [c["candidate_name"] for c in top_evid],
            "suggestions": suggestions,
        }

    # 4. Compare candidates (supports named candidates or top 2)
    if "compare" in q_lower:
        pair = named_candidates[:2] if len(named_candidates) >= 2 else ranked[:2]
        if len(pair) < 2:
            c = pair[0]
            return {
                "reply": f"Only 1 candidate is uploaded so far: {c['candidate_name']} ({c['match_score']}% for {c['job_role']}). Upload at least one more resume to compare.",
                "matchedCandidates": [c["candidate_name"]],
                "suggestions": suggestions,
            }
        a, b = pair[0], pair[1]
        a_evid = a.get("evidenced_skills") or []
        b_evid = b.get("evidenced_skills") or []
        missing_info_notes = []
        for c in (a, b):
            if int(c.get("experience_years", 0)) == 0 or c.get("education") == "Not specified":
                missing_info_notes.append(c["candidate_name"])
        winner_note = (
            f"Note: Important profile/employment details are missing for {', '.join(missing_info_notes)}, so an overall winner cannot be declared solely on incomplete data."
            if missing_info_notes
            else f"Ranking difference: {a['candidate_name']} ({a['match_score']}%) vs {b['candidate_name']} ({b['match_score']}%)."
        )
        reply = (
            f"Comparison of {a['candidate_name']} vs {b['candidate_name']}:\n"
            f"1) {a['candidate_name']} — Score: {a['match_score']}% ({a['recommendation']}), "
            f"Experience: {a['experience_years']} yrs, Evidenced: {len(a_evid)}, "
            f"Matched: {', '.join(a.get('matched_skills', [])) or 'None'}, "
            f"Missing: {', '.join(a.get('missing_skills', [])) or 'None'}.\n"
            f"2) {b['candidate_name']} — Score: {b['match_score']}% ({b['recommendation']}), "
            f"Experience: {b['experience_years']} yrs, Evidenced: {len(b_evid)}, "
            f"Matched: {', '.join(b.get('matched_skills', [])) or 'None'}, "
            f"Missing: {', '.join(b.get('missing_skills', [])) or 'None'}.\n"
            f"{winner_note}"
        )
        return {
            "reply": reply,
            "matchedCandidates": [a["candidate_name"], b["candidate_name"]],
            "suggestions": suggestions,
        }

    # 5. Missing skills: candidate-specific vs pool-wide
    if any(word in q_lower for word in ("missing", "gap", "weak", "lack")):
        if named_candidates or ("this candidate" in q_lower and ranked):
            target = named_candidates[0] if named_candidates else ranked[0]
            missing = target.get("missing_skills") or []
            listed = target.get("listed_only_skills") or []
            if not missing and not listed:
                reply = f"{target['candidate_name']} has full required-skill coverage with practical evidence."
            else:
                parts = []
                if missing:
                    parts.append(f"Missing required skills: {', '.join(missing)}")
                if listed:
                    parts.append(f"Listed without practical evidence: {', '.join(listed)}")
                reply = f"Skill gaps for {target['candidate_name']} ({target['match_score']}%):\n" + ".\n".join(parts) + "."
            return {
                "reply": reply,
                "matchedCandidates": [target["candidate_name"]],
                "suggestions": suggestions,
            }

        gap_counts: dict[str, int] = {}
        for c in ranked:
            for ms in c.get("missing_skills", []):
                gap_counts[ms] = gap_counts.get(ms, 0) + 1
        if not gap_counts:
            return {
                "reply": "Great news — none of your uploaded candidates have missing required skills!",
                "matchedCandidates": [],
                "suggestions": suggestions,
            }
        top_gaps = sorted(gap_counts.items(), key=lambda x: (-x[1], x[0]))
        gap_text = ", ".join(f"{skill} ({count}/{len(ranked)} candidates)" for skill, count in top_gaps[:5])
        return {
            "reply": f"Most commonly missing skills across your candidate pool: {gap_text}.",
            "matchedCandidates": [],
            "suggestions": suggestions,
        }

    # 6. Combined or standalone skill + threshold filtering
    threshold_match = re.search(r"(?:above|over|>=|greater than|at least)\s*(\d{1,3})", q_lower)
    threshold = int(threshold_match.group(1)) if threshold_match else None

    detected_query_skills: list[str] = []
    seen_query_skills: set[str] = set()
    for skill in SKILL_CATALOG:
        if _contains_skill(q, skill, allow_short_prose=False):
            canonical = normalize_skill(skill)
            if canonical.lower() not in seen_query_skills:
                seen_query_skills.add(canonical.lower())
                detected_query_skills.append(canonical)
    for alias, canonical in SKILL_ALIASES.items():
        if _contains_skill(q, alias, allow_short_prose=False):
            if canonical.lower() not in seen_query_skills:
                seen_query_skills.add(canonical.lower())
                detected_query_skills.append(canonical)

    if detected_query_skills or threshold is not None:
        use_or = bool(re.search(r"\bor\b", q_lower)) and not bool(re.search(r"\band\b", q_lower))
        filtered = []
        for c in ranked:
            if threshold is not None and int(c.get("match_score", 0)) < threshold:
                continue
            if detected_query_skills:
                cand_skills = {s.lower() for s in c.get("extracted_skills", [])}
                matcher = any if use_or else all
                if not matcher(s.lower() in cand_skills for s in detected_query_skills):
                    continue
            filtered.append(c)

        criteria_parts = []
        if detected_query_skills:
            joiner = " or " if use_or else " and "
            criteria_parts.append(f"skills ({joiner.join(detected_query_skills)})")
        if threshold is not None:
            criteria_parts.append(f"score >= {threshold}%")
        criteria_desc = " with ".join(criteria_parts)

        if not filtered:
            return {
                "reply": f"No candidates matched {criteria_desc}.",
                "matchedCandidates": [],
                "suggestions": suggestions,
            }
        lines = [
            f"- {c['candidate_name']}: {c['match_score']}% ({c['experience_years']} yrs exp, {c['job_role']})"
            for c in filtered
        ]
        return {
            "reply": f"Found {len(filtered)} candidate(s) matching {criteria_desc}:\n" + "\n".join(lines),
            "matchedCandidates": [c["candidate_name"] for c in filtered],
            "suggestions": suggestions,
        }

    # 7. Experience ranking queries ("Who has the most relevant experience?")
    if "experience" in q_lower or "experienced" in q_lower or "senior" in q_lower:
        by_exp = sorted(
            ranked,
            key=lambda c: (
                -int((c.get("score_breakdown") or {}).get("experience_score", 0)),
                -int(c.get("experience_years", 0)),
                _candidate_sort_key(c),
            ),
        )
        top_exp = by_exp[:3]
        lines = [
            f"#{idx + 1} {c['candidate_name']} — {c['experience_years']} yr(s) work experience "
            f"(Relevance: {c.get('experience_relevance_pct', 100)}%, Exp Score: {(c.get('score_breakdown') or {}).get('experience_score', 0)}/25, Total: {c['match_score']}%)"
            for idx, c in enumerate(top_exp)
        ]
        return {
            "reply": "Candidates ordered by relevant verified work experience:\n" + "\n".join(lines),
            "matchedCandidates": [c["candidate_name"] for c in top_exp],
            "suggestions": suggestions,
        }

    # 8. Top / best candidate
    if any(word in q_lower for word in ("top", "best", "highest", "rank", "winner", "strongest")):
        top_n = ranked[:3]
        lines = [
            f"#{idx + 1} {c['candidate_name']} — {c['match_score']}% ({c['recommendation']}, {c['experience_years']} yrs exp, skills: {', '.join(c.get('matched_skills', [])[:5]) or 'N/A'})"
            for idx, c in enumerate(top_n)
        ]
        return {
            "reply": "Top ranked candidate(s):\n" + "\n".join(lines),
            "matchedCandidates": [c["candidate_name"] for c in top_n],
            "suggestions": suggestions,
        }

    # 9. Named candidate profile lookup
    if named_candidates:
        target = named_candidates[0]
        return {
            "reply": _format_score_explanation_reply(target),
            "matchedCandidates": [target["candidate_name"]],
            "suggestions": suggestions,
        }

    # 10. Explicit pool summary / help
    if any(word in q_lower for word in ("summary", "overview", "how many", "total", "stats", "all candidates", "list all", "help")):
        analytics = compute_pool_analytics(ranked)
        top = ranked[0]
        return {
            "reply": (
                f"Candidate Pool Summary: {analytics['total_candidates']} resume(s) analyzed, "
                f"average match score {analytics['average_match_score']}%, "
                f"average experience {analytics['average_experience_years']} yrs, "
                f"{analytics['fit_distribution']['strong_fit']} Strong Fit(s). "
                f"Top candidate is {top['candidate_name']} at {top['match_score']}%."
            ),
            "matchedCandidates": [top["candidate_name"]],
            "suggestions": suggestions,
        }

    # 11. Honest fallback for unsupported/out-of-scope questions
    return {
        "reply": (
            "I can only answer questions about your uploaded candidates in ResumeRanker "
            "(rankings, required/extracted skills, practical evidence, missing skill gaps, work experience, score explanations, and comparisons). "
            "I cannot answer this request because I do not have external tools or data for it."
        ),
        "matchedCandidates": [],
        "suggestions": suggestions,
    }


# ---------------------------------------------------------------------------
# DynamoDB Shared Query Helper
# ---------------------------------------------------------------------------
def _query_user_resumes(resumes_table: Any, user_id: str) -> list[dict[str, Any]]:
    """Fetch all resume items for a single user across DynamoDB pages."""
    items: list[dict[str, Any]] = []
    query_kwargs: dict[str, Any] = {
        "KeyConditionExpression": Key("user_id").eq(user_id),
        "ConsistentRead": True,
    }
    while True:
        resp = resumes_table.query(**query_kwargs)
        items.extend(resp.get("Items", []))
        last_key = resp.get("LastEvaluatedKey")
        if not last_key:
            break
        query_kwargs["ExclusiveStartKey"] = last_key
    return items


# ---------------------------------------------------------------------------
# Lambda Handler 1: Auth & Health
# ---------------------------------------------------------------------------
def auth_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    try:
        return _auth_handler_impl(event)
    except Exception:
        logger.exception("Unhandled error in auth_handler")
        return _json_response(500, {"error": "Internal server error."})


def _auth_handler_impl(event: dict[str, Any]) -> dict[str, Any]:
    method, path, _headers, _query, _path_params, body = _extract_request(event)

    if method == "OPTIONS":
        return _json_response(200, {"ok": True})

    if method == "GET" and path == "/health":
        return _json_response(
            200,
            {
                "status": "ok",
                "service": "ResumeRanker",
                "region": _env("AWS_REGION", "us-east-1"),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )

    if body.get("_invalid_json"):
        return _json_response(400, {"error": body.get("_json_error", "Invalid JSON request body.")})

    users_table = get_dynamodb_resource().Table(_env("USERS_TABLE"))

    if method == "POST" and path == "/auth/register":
        full_name = str(body.get("fullName", "")).strip()
        email = str(body.get("email", "")).strip().lower()
        password = body.get("password")
        if not isinstance(password, str):
            password = "" if password is None else str(password)

        if not full_name or len(full_name) < 2:
            return _json_response(400, {"error": "Full name must be at least 2 characters."})
        if not EMAIL_RE.match(email):
            return _json_response(400, {"error": "Please provide a valid email address."})
        if len(password) < 6:
            return _json_response(400, {"error": "Password must be at least 6 characters."})
        if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
            return _json_response(400, {"error": f"Password must be {MAX_PASSWORD_BYTES} UTF-8 bytes or fewer."})

        user_id = f"usr_{uuid.uuid4().hex[:12]}"
        password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        created_at = datetime.now(timezone.utc).isoformat()

        try:
            users_table.put_item(
                Item={
                    "email": email,
                    "user_id": user_id,
                    "full_name": full_name,
                    "password_hash": password_hash,
                    "created_at": created_at,
                },
                ConditionExpression="attribute_not_exists(email)",
            )
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                return _json_response(409, {"error": "An account with this email already exists."})
            logger.exception("DynamoDB register error")
            return _json_response(500, {"error": "Failed to create account."})

        token = _create_jwt(user_id, email, full_name)
        _log_event("USER_REGISTERED", user_id=user_id, email=email)
        return _json_response(
            201,
            {
                "token": token,
                "user": {"userId": user_id, "email": email, "fullName": full_name},
            },
        )

    if method == "POST" and path == "/auth/login":
        email = str(body.get("email", "")).strip().lower()
        password = body.get("password")
        if not isinstance(password, str):
            password = "" if password is None else str(password)

        if not email or not password:
            return _json_response(400, {"error": "Email and password are required."})
        if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
            return _json_response(400, {"error": f"Password must be {MAX_PASSWORD_BYTES} UTF-8 bytes or fewer."})

        try:
            resp = users_table.get_item(Key={"email": email})
            user = resp.get("Item")
        except ClientError:
            logger.exception("DynamoDB login lookup error")
            return _json_response(500, {"error": "Login service unavailable."})

        if not user or not bcrypt.checkpw(password.encode("utf-8"), user["password_hash"].encode("utf-8")):
            _log_event("LOGIN_FAILED", email=email)
            return _json_response(401, {"error": "Invalid email or password."})

        token = _create_jwt(user["user_id"], user["email"], user["full_name"])
        _log_event("USER_LOGIN", user_id=user["user_id"])
        return _json_response(
            200,
            {
                "token": token,
                "user": {
                    "userId": user["user_id"],
                    "email": user["email"],
                    "fullName": user["full_name"],
                },
            },
        )

    return _json_response(404, {"error": f"Route not found: {method} {path}"})


# ---------------------------------------------------------------------------
# Lambda Handler 2: S3 Pre-signed URLs, Resume Analysis & DynamoDB CRUD
# ---------------------------------------------------------------------------
def resume_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    try:
        return _resume_handler_impl(event)
    except Exception:
        logger.exception("Unhandled error in resume_handler")
        return _json_response(500, {"error": "Internal server error."})


def _resume_handler_impl(event: dict[str, Any]) -> dict[str, Any]:
    method, path, headers, query_params, path_params, body = _extract_request(event)

    if method == "OPTIONS":
        return _json_response(200, {"ok": True})

    try:
        claims = _require_auth(headers)
    except PermissionError as exc:
        return _json_response(401, {"error": str(exc)})

    if body.get("_invalid_json"):
        return _json_response(400, {"error": body.get("_json_error", "Invalid JSON request body.")})

    user_id = claims["sub"]
    bucket = _env("RESUMES_BUCKET")
    resumes_table = get_dynamodb_resource().Table(_env("RESUMES_TABLE"))
    s3 = get_s3_client()

    # 1. Generate S3 Pre-signed PUT URL
    if method == "POST" and path == "/resumes/upload-url":
        raw_filename = str(body.get("filename", "")).strip()
        if not raw_filename:
            return _json_response(400, {"error": "filename is required."})

        safe_filename = _sanitize_filename(raw_filename)
        ext = os.path.splitext(safe_filename.lower())[1]
        if ext not in ALLOWED_EXTENSIONS:
            return _json_response(400, {"error": "Only .pdf and .txt resume files are supported."})

        raw_file_size = body.get("fileSize")
        presigned_params: dict[str, Any] = {
            "Bucket": bucket,
            "Key": "",
            "ContentType": "application/pdf" if ext == ".pdf" else "text/plain",
        }
        if raw_file_size is not None:
            if isinstance(raw_file_size, bool) or not isinstance(raw_file_size, int):
                return _json_response(400, {"error": "fileSize must be a positive integer."})
            if raw_file_size <= 0:
                return _json_response(400, {"error": "Uploaded file cannot be empty."})
            if raw_file_size > MAX_RESUME_BYTES:
                return _json_response(400, {"error": "Resume file exceeds the 5 MB limit."})
            presigned_params["ContentLength"] = raw_file_size

        content_type = presigned_params["ContentType"]
        resume_id = f"res_{uuid.uuid4().hex[:12]}"
        s3_key = f"resumes/{user_id}/{resume_id}_{safe_filename}"
        presigned_params["Key"] = s3_key

        try:
            upload_url = s3.generate_presigned_url(
                ClientMethod="put_object",
                Params=presigned_params,
                ExpiresIn=PRESIGNED_EXPIRY_SECONDS,
            )
        except Exception:
            logger.exception("Failed to generate S3 pre-signed URL")
            return _json_response(500, {"error": "Could not generate S3 pre-signed URL."})

        _log_event("PRESIGNED_URL_CREATED", user_id=user_id, resume_id=resume_id, s3_key=s3_key)
        return _json_response(
            200,
            {
                "uploadUrl": upload_url,
                "s3Key": s3_key,
                "resumeId": resume_id,
                "contentType": content_type,
                "expiresIn": PRESIGNED_EXPIRY_SECONDS,
            },
        )

    # 2. Parse, Analyze, Rank & Save to DynamoDB
    if method == "POST" and path == "/resumes/analyze":
        started = time.perf_counter()
        resume_id = str(body.get("resumeId", "")).strip()
        s3_key = str(body.get("s3Key", "")).strip()
        filename = _sanitize_filename(str(body.get("filename", "")))
        job_role = str(body.get("jobRole", "Cloud Software Engineer")).strip() or "Cloud Software Engineer"
        req_skills = parse_required_skills(body.get("requiredSkills", []))

        if not resume_id or not s3_key or not filename:
            return _json_response(400, {"error": "resumeId, s3Key, and filename are required."})

        expected_user_prefix = f"resumes/{user_id}/"
        if not s3_key.startswith(expected_user_prefix):
            return _json_response(403, {"error": "Access denied for the requested S3 object key."})

        expected_resume_prefix = f"resumes/{user_id}/{resume_id}_"
        if not s3_key.startswith(expected_resume_prefix):
            return _json_response(400, {"error": "resumeId does not match the requested S3 object key."})

        try:
            obj = s3.get_object(Bucket=bucket, Key=s3_key)
            content_length = int(obj.get("ContentLength", 0))
            if content_length > MAX_RESUME_BYTES:
                try:
                    s3.delete_object(Bucket=bucket, Key=s3_key)
                except ClientError:
                    logger.warning("Failed to clean up oversized S3 object %s", s3_key)
                return _json_response(400, {"error": "Resume file exceeds the 5 MB limit."})
            raw_bytes = obj["Body"].read(MAX_RESUME_BYTES + 1)
            if len(raw_bytes) > MAX_RESUME_BYTES:
                try:
                    s3.delete_object(Bucket=bucket, Key=s3_key)
                except ClientError:
                    logger.warning("Failed to clean up oversized S3 object %s", s3_key)
                return _json_response(400, {"error": "Resume file exceeds the 5 MB limit."})
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in {"NoSuchKey", "404"}:
                return _json_response(404, {"error": "Uploaded file not found in S3. Please upload again."})
            logger.exception("S3 get_object error")
            return _json_response(500, {"error": "Failed to read resume from S3."})

        try:
            extracted_text = extract_text_from_bytes(raw_bytes, filename)
        except Exception as exc:
            return _json_response(400, {"error": f"Could not parse resume text: {exc}"})

        if not extracted_text or len(extracted_text.strip()) < 20:
            return _json_response(400, {"error": "Resume contains too little readable text. Upload a text-based PDF or .txt file."})

        file_hash = hashlib.sha256(raw_bytes).hexdigest()

        # Prevent duplicate upload of identical resume content for the same target role & skills
        try:
            existing_items = _query_user_resumes(resumes_table, user_id)
        except ClientError:
            logger.exception("DynamoDB duplicate check error")
            return _json_response(500, {"error": "Failed to check existing resumes in DynamoDB."})

        normalized_req_set = sorted(s.lower() for s in req_skills)
        for existing in existing_items:
            if (
                existing.get("file_hash") == file_hash
                and str(existing.get("job_role", "")).strip().lower() == job_role.lower()
                and sorted(str(s).lower() for s in existing.get("required_skills", [])) == normalized_req_set
            ):
                try:
                    s3.delete_object(Bucket=bucket, Key=s3_key)
                except ClientError:
                    logger.warning("Failed to delete duplicate S3 object %s", s3_key)
                return _json_response(
                    409,
                    {"error": "This resume has already been analyzed for the same role and required skills."},
                )

        analysis = analyze_resume_text(
            text=extracted_text,
            filename=filename,
            job_role=job_role,
            required_skills=req_skills,
        )
        processing_ms = int((time.perf_counter() - started) * 1000)
        uploaded_at = datetime.now(timezone.utc).isoformat()

        item = {
            "user_id": user_id,
            "resume_id": resume_id,
            "filename": filename,
            "s3_key": s3_key,
            "file_hash": file_hash,
            "job_role": job_role,
            "required_skills": req_skills,
            "candidate_name": analysis["candidate_name"],
            "candidate_email": analysis["candidate_email"],
            "candidate_phone": analysis["candidate_phone"],
            "experience_years": analysis["experience_years"],
            "experience_relevance_pct": analysis["experience_relevance_pct"],
            "education": analysis["education"],
            "extracted_skills": analysis["extracted_skills"],
            "evidenced_skills": analysis["evidenced_skills"],
            "listed_only_skills": analysis["listed_only_skills"],
            "employment_evidenced_skills": analysis["employment_evidenced_skills"],
            "project_evidenced_skills": analysis["project_evidenced_skills"],
            "matched_skills": analysis["matched_skills"],
            "missing_skills": analysis["missing_skills"],
            "skill_coverage_pct": analysis["skill_coverage_pct"],
            "profile_completeness": analysis["profile_completeness"],
            "strengths": analysis["strengths"],
            "weaknesses": analysis["weaknesses"],
            "match_score": analysis["match_score"],
            "recommendation": analysis["recommendation"],
            "score_breakdown": analysis["score_breakdown"],
            "score_explanation": analysis["score_explanation"],
            "summary": analysis["summary"],
            "processing_ms": processing_ms,
            "status": "ANALYZED",
            "uploaded_at": uploaded_at,
        }

        try:
            resumes_table.put_item(
                Item=item,
                ConditionExpression="attribute_not_exists(resume_id)",
            )
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                return _json_response(409, {"error": "A resume record already exists for this resumeId."})
            logger.exception("DynamoDB put_item error")
            return _json_response(500, {"error": "Failed to store analysis results in DynamoDB."})

        _log_event(
            "RESUME_ANALYZED",
            user_id=user_id,
            resume_id=resume_id,
            match_score=analysis["match_score"],
            processing_ms=processing_ms,
        )
        _emit_metrics(
            [
                ("ResumesAnalyzed", 1, "Count"),
                ("ProcessingTimeMs", processing_ms, "Milliseconds"),
            ]
        )

        return _json_response(201, {"resume": item})

    # 3. List & Filter Ranked Candidates
    if method == "GET" and path == "/resumes":
        try:
            items = _query_user_resumes(resumes_table, user_id)
        except ClientError:
            logger.exception("DynamoDB query error")
            return _json_response(500, {"error": "Failed to load resumes from DynamoDB."})

        search_q = query_params.get("q", "").strip().lower()
        role_filter = query_params.get("jobRole", "").strip().lower()
        min_score_raw = query_params.get("minScore", "0").strip()
        try:
            min_score = int(min_score_raw)
        except ValueError:
            min_score = 0

        filtered = []
        for item in items:
            score = int(item.get("match_score", 0))
            if score < min_score:
                continue
            if role_filter and role_filter not in str(item.get("job_role", "")).lower():
                continue
            if search_q:
                haystack = " ".join(
                    [
                        str(item.get("candidate_name", "")),
                        str(item.get("filename", "")),
                        str(item.get("job_role", "")),
                        " ".join(item.get("extracted_skills", [])),
                    ]
                ).lower()
                if search_q not in haystack:
                    continue
            filtered.append(item)

        filtered.sort(key=_candidate_sort_key)
        for idx, item in enumerate(filtered, start=1):
            item["rank"] = idx

        analytics = compute_pool_analytics(items)
        return _json_response(200, {"resumes": filtered, "total": len(filtered), "analytics": analytics})

    # 4. Delete Resume (DynamoDB first, then S3 with partial-failure handling)
    if method == "DELETE" and path.startswith("/resumes/"):
        resume_id = path_params.get("resumeId") or path.split("/resumes/", 1)[1].strip("/")
        if not resume_id:
            return _json_response(400, {"error": "resumeId is required."})

        try:
            existing = resumes_table.get_item(Key={"user_id": user_id, "resume_id": resume_id}).get("Item")
            if not existing:
                return _json_response(404, {"error": "Resume not found."})
            resumes_table.delete_item(Key={"user_id": user_id, "resume_id": resume_id})
        except ClientError:
            logger.exception("DynamoDB delete resume error")
            return _json_response(500, {"error": "Failed to delete resume."})

        s3_key = existing.get("s3_key")
        s3_deleted = True
        if s3_key:
            try:
                s3.delete_object(Bucket=bucket, Key=s3_key)
            except ClientError:
                s3_deleted = False
                logger.warning("Partial delete failure: DynamoDB deleted %s but S3 cleanup failed for %s", resume_id, s3_key)

        _log_event("RESUME_DELETED", user_id=user_id, resume_id=resume_id, s3_deleted=s3_deleted)
        resp_body: dict[str, Any] = {"deleted": True, "resumeId": resume_id, "s3Deleted": s3_deleted}
        if not s3_deleted:
            resp_body["warning"] = "Resume record deleted, but S3 file cleanup failed."
        return _json_response(200, resp_body)

    return _json_response(404, {"error": f"Route not found: {method} {path}"})


# ---------------------------------------------------------------------------
# Lambda Handler 3: Chatbot Assistant
# ---------------------------------------------------------------------------
def chat_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    try:
        return _chat_handler_impl(event)
    except Exception:
        logger.exception("Unhandled error in chat_handler")
        return _json_response(500, {"error": "Internal server error."})


def _chat_handler_impl(event: dict[str, Any]) -> dict[str, Any]:
    method, path, headers, _query, _path_params, body = _extract_request(event)

    if method == "OPTIONS":
        return _json_response(200, {"ok": True})

    try:
        claims = _require_auth(headers)
    except PermissionError as exc:
        return _json_response(401, {"error": str(exc)})

    if body.get("_invalid_json"):
        return _json_response(400, {"error": body.get("_json_error", "Invalid JSON request body.")})

    if method == "POST" and path == "/chat":
        message = str(body.get("message", "")).strip()
        if not message:
            return _json_response(400, {"error": "Please enter a question for the chatbot."})
        if len(message) > 500:
            return _json_response(400, {"error": "Message must be 500 characters or fewer."})

        user_id = claims["sub"]
        resumes_table = get_dynamodb_resource().Table(_env("RESUMES_TABLE"))

        try:
            candidates = _query_user_resumes(resumes_table, user_id)
        except ClientError:
            logger.exception("Chatbot DynamoDB query error")
            return _json_response(500, {"error": "Failed to load candidates for chatbot."})

        result = build_chatbot_reply(message, candidates)
        _log_event("CHATBOT_QUERY", user_id=user_id, candidate_count=len(candidates))
        _emit_metrics([("ChatbotQueries", 1, "Count")])
        return _json_response(200, result)

    return _json_response(404, {"error": f"Route not found: {method} {path}"})
