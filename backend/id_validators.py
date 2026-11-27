"""Deterministic validators for Indian statutory identifiers, names and dates."""
import re
from datetime import date, datetime
from difflib import SequenceMatcher
from typing import List, Optional, Tuple

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
UDYAM_RE = re.compile(r"^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$")
CIN_RE = re.compile(r"^[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}$")

_GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
VALID_STATE_CODES = {f"{i:02d}" for i in range(1, 39)} | {"97", "99"}
PAN_ENTITY = {
    "P": "Individual", "C": "Company", "H": "HUF", "F": "Firm / LLP", "A": "AOP",
    "T": "Trust", "B": "BOI", "L": "Local authority", "J": "Artificial juridical person",
    "G": "Government",
}
_PLACEHOLDERS = {"", "NULL", "NONE", "NA", "NIL", "NOTAVAILABLE", "NOTPROVIDED",
                 "NOTVISIBLE", "UNKNOWN"}


# ---------------------------------------------------------------- identifiers
def _compact(value) -> Optional[str]:
    if value is None:
        return None
    s = re.sub(r"[\s\-_/.]", "", str(value)).upper()
    return None if s in _PLACEHOLDERS else s


def normalize_pan(value) -> Optional[str]:
    return _compact(value)


def normalize_gstin(value) -> Optional[str]:
    return _compact(value)


def normalize_cin(value) -> Optional[str]:
    return _compact(value)


def normalize_udyam(value) -> Optional[str]:
    s = _compact(value)
    if not s:
        return None
    m = re.match(r"^UDYAM([A-Z]{2})(\d{2})(\d{7})$", s)
    return f"UDYAM-{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else s


def gstin_check_char(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        val = _GSTIN_CHARS.index(ch)
        if i % 2 == 1:
            val *= 2
        total += val // 36 + val % 36
    return _GSTIN_CHARS[(36 - total % 36) % 36]


def make_gstin(state_code: str, pan: str, entity_no: str = "1") -> str:
    base = f"{state_code}{pan}{entity_no}Z"
    return base + gstin_check_char(base)


def embedded_pan(gstin: str) -> str:
    return gstin[2:12]


def check_pan(pan: str) -> Tuple[bool, str]:
    if not PAN_RE.match(pan):
        return False, "does not match the PAN format (AAAAA9999A)"
    kind = PAN_ENTITY.get(pan[3])
    if not kind:
        return False, f"4th character '{pan[3]}' is not a valid entity type"
    return True, f"valid format; entity type: {kind}"


def check_gstin(gstin: str) -> Tuple[bool, str]:
    if not GSTIN_RE.match(gstin):
        return False, "does not match the 15-character GSTIN format"
    if gstin[:2] not in VALID_STATE_CODES:
        return False, f"state code {gstin[:2]} is not valid"
    if gstin_check_char(gstin[:14]) != gstin[14]:
        return False, "check digit is invalid (value is mistyped or fabricated)"
    return True, "valid format and check digit"


def check_udyam(udyam: str) -> Tuple[bool, str]:
    if not UDYAM_RE.match(udyam):
        return False, "does not match the Udyam format (UDYAM-XX-00-0000000)"
    return True, "valid format"


def check_cin(cin: str) -> Tuple[bool, str]:
    if not CIN_RE.match(cin):
        return False, "does not match the 21-character CIN format"
    return True, "valid format"


# ---------------------------------------------------------------------- names
def normalize_name(name: str) -> str:
    s = str(name or "").upper()
    s = re.sub(r"^\s*(M\s*/\s*S\.?|MESSRS\.?|M\.S\.)\s+", "", s)
    s = s.replace("&", " AND ")
    s = re.sub(r"\(\s*P\s*\)", " PVT ", s)
    s = re.sub(r"[^A-Z0-9\s]", " ", s)
    mapping = {"PRIVATE": "PVT", "LIMITED": "LTD", "CORPORATION": "CORP", "COMPANY": "CO"}
    tokens = [mapping.get(t, t) for t in s.split() if t not in {"AND", "THE"}]
    return " ".join(tokens)


def name_similarity(a: Optional[str], b: Optional[str]) -> float:
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    seq = SequenceMatcher(None, na, nb).ratio()
    srt = SequenceMatcher(None, " ".join(sorted(na.split())), " ".join(sorted(nb.split()))).ratio()
    return max(seq, srt)


def best_name_similarity(names_a: List[str], names_b: List[str]) -> float:
    return max((name_similarity(a, b) for a in names_a for b in names_b), default=0.0)


def extract_pin(address: Optional[str]) -> Optional[str]:
    found = re.findall(r"(?<!\d)\d{6}(?!\d)", address or "")
    return found[-1] if found else None


# ---------------------------------------------------------------------- dates
def parse_date(value) -> Optional[date]:
    if not value:
        return None
    s = str(value).strip()
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        pass
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            continue
    return None


def parse_fy_end(fy: Optional[str]) -> Optional[date]:
    """'2023-24' / 'FY 2023-2024' -> 31 March 2024."""
    m = re.search(r"(20\d{2})\s*[-–/]\s*(\d{2,4})", fy or "")
    if not m:
        return None
    return date(int(m.group(1)) + 1, 3, 31)
