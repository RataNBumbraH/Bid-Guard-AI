"""Gemini-powered document reading, bidder assessment and comparison."""
import io
import json
import logging
import os
import time
from typing import Any, Dict, List, Optional

import fitz  # PyMuPDF
from dotenv import load_dotenv
from google import genai
from google.genai import types
from PIL import Image, UnidentifiedImageError

from id_validators import (normalize_cin, normalize_gstin, normalize_pan, normalize_udyam,
                           parse_date)
from prompts.prompt import (BIDDER_ASSESSMENT_PROMPT, COMPARISON_PROMPT, DEFAULT_TENDER_REQUIREMENTS,
                            EXTRACTION_PROMPT, render)

load_dotenv()
log = logging.getLogger("bidguard.ai")

GEMINI_API_KEY = os.getenv("BidGuard_AI") or os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise ValueError("BidGuard_AI key is not set in environment variables or .env file.")

ai_client = genai.Client(api_key=GEMINI_API_KEY)
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
GEMINI_RETRIES = 2
MAX_PDF_PAGES = 12
MAX_TEXT_CHARS = 30000
MIN_TEXT_CHARS = 80  # below this a PDF is treated as scanned

SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
IMAGE_EXTENSIONS = SUPPORTED_EXTENSIONS - {".pdf"}
DOC_TYPES = {
    "GST_CERTIFICATE", "PAN_CARD", "UDYAM_CERTIFICATE", "INCORPORATION_CERTIFICATE",
    "BALANCE_SHEET", "ITR", "EXPERIENCE_CERTIFICATE", "TECHNICAL_DOCUMENT", "QUALITY_CERTIFICATE",
    "MAKE_IN_INDIA_DECLARATION", "DECLARATION", "BID_FORM", "BANK_GUARANTEE", "OTHER",
}
RISKS = {"LOW", "MEDIUM", "HIGH"}


# ------------------------------------------------------------------ Gemini I/O
def clean_json_response(text: str) -> dict:
    clean = (text or "").strip()
    if clean.startswith("```json"):
        clean = clean[7:]
    elif clean.startswith("```"):
        clean = clean[3:]
    if clean.endswith("```"):
        clean = clean[:-3]
    clean = clean.strip()
    start, end = clean.find("{"), clean.rfind("}")
    if start != -1 and end > start:
        clean = clean[start:end + 1]
    try:
        data = json.loads(clean)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Gemini returned invalid JSON: {clean[:300]}") from exc
    if not isinstance(data, dict):
        raise ValueError("Gemini returned JSON that is not an object.")
    return data


def call_gemini_json(contents) -> dict:
    config = types.GenerateContentConfig(temperature=0.0, response_mime_type="application/json")
    last: Optional[Exception] = None
    for attempt in range(GEMINI_RETRIES + 1):
        try:
            resp = ai_client.models.generate_content(model=MODEL_NAME, contents=contents, config=config)
            text = getattr(resp, "text", None)
            if not text:
                raise ValueError("Gemini returned an empty response.")
            return clean_json_response(text)
        except Exception as exc:  # network, quota, bad JSON ...
            last = exc
            log.warning("Gemini attempt %d failed: %s", attempt + 1, exc)
            if attempt < GEMINI_RETRIES:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Gemini request failed: {last}")


# ------------------------------------------------------------ document reading
def normalize_image_to_jpeg(file_bytes: bytes) -> bytes:
    try:
        image = Image.open(io.BytesIO(file_bytes))
        image.load()
        if image.mode in ("RGBA", "LA"):
            bg = Image.new("RGB", image.size, "white")
            bg.paste(image, mask=image.getchannel("A"))
            image = bg
        elif image.mode != "RGB":
            image = image.convert("RGB")
        out = io.BytesIO()
        image.save(out, format="JPEG", quality=92, optimize=True)
        return out.getvalue()
    except UnidentifiedImageError as exc:
        raise ValueError("The uploaded file is not a valid/recognized image.") from exc


def _s(value) -> Optional[str]:
    if value is None:
        return None
    s = str(value).strip()
    return None if s.lower() in {"", "null", "none", "n/a", "na", "not available", "not visible", "unknown"} else s


def _str_list(value, limit: int) -> List[str]:
    if not isinstance(value, list):
        return []
    return [str(v).strip() for v in value if str(v).strip()][:limit]


def normalize_extraction(raw: Dict[str, Any], filename: str) -> Dict[str, Any]:
    ids = raw.get("identifiers") if isinstance(raw.get("identifiers"), dict) else {}
    dtype = str(raw.get("document_type") or "OTHER").strip().upper()
    issue, expiry = parse_date(raw.get("issue_date")), parse_date(raw.get("expiry_date"))
    return {
        "file_name": filename,
        "document_type": dtype if dtype in DOC_TYPES else "OTHER",
        "legible": raw.get("legible") is not False,
        "company_name": _s(raw.get("company_name")),
        "trade_name": _s(raw.get("trade_name")),
        "address": _s(raw.get("address")),
        "signatory_name": _s(raw.get("signatory_name")),
        "signatory_designation": _s(raw.get("signatory_designation")),
        "identifiers": {
            "pan": normalize_pan(ids.get("pan")),
            "gstin": normalize_gstin(ids.get("gstin")),
            "udyam": normalize_udyam(ids.get("udyam")),
            "cin": normalize_cin(ids.get("cin")),
        },
        "issue_date": issue.isoformat() if issue else None,
        "expiry_date": expiry.isoformat() if expiry else None,
        "financial_year": _s(raw.get("financial_year")),
        "key_facts": _str_list(raw.get("key_facts"), 8),
        "tampering_indicators": _str_list(raw.get("tampering_indicators"), 6),
        "reading_notes": _s(raw.get("reading_notes")),
    }


def read_document(file_bytes: bytes, filename: str, tender_id: str) -> Dict[str, Any]:
    """Blocking: extract structured facts from one PDF/image. Run in a worker thread."""
    ext = os.path.splitext(filename.lower())[1]
    prompt = render(EXTRACTION_PROMPT, TENDER_ID=tender_id)

    if ext == ".pdf":
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        try:
            text = "\n".join(page.get_text() for page in doc).strip()
            if len(text) >= MIN_TEXT_CHARS:
                contents = [prompt, "<document_text>\n" + text[:MAX_TEXT_CHARS] + "\n</document_text>"]
            else:  # scanned / image-only PDF
                contents = [prompt]
                for i, page in enumerate(doc):
                    if i >= MAX_PDF_PAGES:
                        break
                    jpg = page.get_pixmap(dpi=160, alpha=False).tobytes("jpeg")
                    contents.append(types.Part.from_bytes(data=jpg, mime_type="image/jpeg"))
        finally:
            doc.close()
    elif ext in IMAGE_EXTENSIONS:
        jpg = normalize_image_to_jpeg(file_bytes)
        contents = [prompt, types.Part.from_bytes(data=jpg, mime_type="image/jpeg")]
    else:
        raise ValueError("Unsupported file type.")

    return normalize_extraction(call_gemini_json(contents), filename)


# ------------------------------------------------------------ bidder assessment
def assess_bidder(tender_id: str, requirements: str, documents: List[Dict[str, Any]],
                  verification: Dict[str, Any]) -> Dict[str, Any]:
    keys = ("file_name", "document_type", "company_name", "issue_date", "expiry_date",
            "financial_year", "key_facts", "identifiers")
    vsum = {
        "status": verification["status"],
        "reason": verification["status_reason"],
        "failed": [c["detail"] for c in verification["checks"] if c["status"] == "fail"],
        "warnings": [c["detail"] for c in verification["checks"] if c["status"] == "warn"],
        "confirmed_by_registry": verification["verified_identifiers"],
    }
    prompt = render(
        BIDDER_ASSESSMENT_PROMPT, TENDER_ID=tender_id,
        REQUIREMENTS=requirements.strip() or DEFAULT_TENDER_REQUIREMENTS,
        DOCUMENTS_JSON=json.dumps([{k: d.get(k) for k in keys} for d in documents], ensure_ascii=False, indent=1),
        VERIFICATION_JSON=json.dumps(vsum, ensure_ascii=False, indent=1),
    )
    raw = call_gemini_json(prompt)
    try:
        score = max(0, min(100, int(round(float(raw.get("compliance_score"))))))
    except (TypeError, ValueError):
        raise ValueError("Assessment did not contain a numeric compliance_score.")
    try:
        completeness = max(0, min(100, int(round(float(raw.get("completeness_percent"))))))
    except (TypeError, ValueError):
        completeness = 0
    risk = str(raw.get("risk_level") or "").upper()
    return {
        "compliance_score": score,
        "risk_level": risk if risk in RISKS else "MEDIUM",
        "completeness_percent": completeness,
        "requirements_met": _str_list(raw.get("requirements_met"), 15),
        "missing_requirements": _str_list(raw.get("missing_requirements"), 15),
        "discrepancies": _str_list(raw.get("discrepancies"), 15),
        "strengths": _str_list(raw.get("strengths"), 8),
        "recommendation": _s(raw.get("recommendation")) or "No recommendation generated.",
    }


# ------------------------------------------------------------------- comparison
def _gaps_for(b: Dict[str, Any]) -> List[str]:
    gaps = [c["detail"] for c in b["verification"]["checks"] if c["status"] == "fail"][:3]
    gaps += b["missing_requirements"][:max(0, 4 - len(gaps))]
    if not gaps:
        gaps = [f"Verification status {b['verification']['status']}; pass status {b['pass_status']}"]
    return gaps


def fallback_comparison(bidders: List[Dict[str, Any]], top: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if top:
        text = (f"{top['bidder_name']} is ranked first: verification {top['verification']['status']}, "
                f"compliance score {top['compliance_score']}/100 and {top['completeness_percent']}% completeness. ")
        text += ("Other bidders were verified less strongly, scored lower, or have unresolved gaps."
                 if len(bidders) > 1 else "It is the only bid received.")
    else:
        text = ("No bidder is both verified and compliant enough to be recommended. "
                "Each bidder's blocking issues are listed below and need manual review. ")
    text += " The final decision rests with the Procurement Officer."
    return {"justification": text,
            "bidder_gaps": [{"bidder_name": b["bidder_name"], "gaps": _gaps_for(b)}
                            for b in bidders if b is not top]}


def compare_bidders(tender_id: str, requirements: str, bidders: List[Dict[str, Any]],
                    top: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    fb = fallback_comparison(bidders, top)
    summary = [{
        "rank": b["rank"], "bidder_name": b["bidder_name"],
        "verification_status": b["verification"]["status"], "pass_status": b["pass_status"],
        "compliance_score": b["compliance_score"], "completeness_percent": b["completeness_percent"],
        "failed_checks": [c["detail"] for c in b["verification"]["checks"] if c["status"] == "fail"][:4],
        "missing_requirements": b["missing_requirements"][:6],
        "discrepancies": b["discrepancies"][:4], "strengths": b["strengths"][:4],
    } for b in bidders]
    prompt = render(COMPARISON_PROMPT, TENDER_ID=tender_id,
                    REQUIREMENTS=requirements.strip() or DEFAULT_TENDER_REQUIREMENTS,
                    BIDDERS_JSON=json.dumps(summary, ensure_ascii=False, indent=1),
                    TOP_VENDOR=top["bidder_name"] if top else "NONE")
    try:
        raw = call_gemini_json(prompt)
        text = _s(raw.get("justification"))
        names = {b["bidder_name"] for b in bidders}
        gaps = [{"bidder_name": g.get("bidder_name"), "gaps": _str_list(g.get("gaps"), 4)}
                for g in (raw.get("bidder_gaps") or []) if isinstance(g, dict) and g.get("bidder_name") in names]
        if not text:
            return fb
        have = {g["bidder_name"] for g in gaps}
        gaps += [g for g in fb["bidder_gaps"] if g["bidder_name"] not in have]
        return {"justification": text, "bidder_gaps": gaps}
    except Exception as exc:
        log.warning("Comparison fell back to deterministic text: %s", exc)
        return fb

# Add this at the bottom of ai_engine.py

def extract_requirements_text(file_bytes: bytes, filename: str) -> str:
    """
    Reads a PDF or Image containing tender requirements and extracts the text.
    Used to merge uploaded requirement docs with manual text.
    """
    ext = os.path.splitext(filename.lower())[1]
    prompt = """You are an AI assistant. Extract the eligibility criteria, required documents, 
    and technical specifications from this tender requirement document. 
    Output ONLY the plain text of the requirements. Do not summarize or add commentary."""

    contents = [prompt]
    if ext == ".pdf":
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        try:
            text = "\n".join(page.get_text() for page in doc).strip()
            if len(text) >= MIN_TEXT_CHARS:
                contents.append("<document_text>\n" + text[:MAX_TEXT_CHARS] + "\n</document_text>")
            else:
                # Scanned PDF
                for i, page in enumerate(doc):
                    if i >= MAX_PDF_PAGES: break
                    jpg = page.get_pixmap(dpi=160, alpha=False).tobytes("jpeg")
                    contents.append(types.Part.from_bytes(data=jpg, mime_type="image/jpeg"))
        finally:
            doc.close()
    elif ext in IMAGE_EXTENSIONS:
        jpg = normalize_image_to_jpeg(file_bytes)
        contents.append(types.Part.from_bytes(data=jpg, mime_type="image/jpeg"))
    else:
        raise ValueError("Unsupported requirements file type.")

    # We don't use call_gemini_json here because we want plain text, not JSON
    config = types.GenerateContentConfig(temperature=0.0)
    resp = ai_client.models.generate_content(model=MODEL_NAME, contents=contents, config=config)
    return (resp.text or "").strip()

# Add this at the bottom of ai_engine.py

TENDER_EXTRACTION_PROMPT = """\
You are an expert procurement officer. Read the attached Tender Document and extract the strict eligibility criteria, required documents, and participation terms.
Output ONLY a bulleted list of requirements. Do not add conversational text.
For example:
- Valid GST registration certificate
- Minimum 3 years of past experience in similar projects
- Annual turnover of at least INR 50 Lakhs
- Valid PAN card
- ISO 9001 certification
"""

def extract_tender_requirements(file_bytes: bytes, filename: str) -> str:
    """Reads the Tender PDF/Image and extracts the requirements list."""
    ext = os.path.splitext(filename.lower())[1]
    
    contents = [TENDER_EXTRACTION_PROMPT]
    if ext == ".pdf":
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        try:
            text = "\n".join(page.get_text() for page in doc).strip()
            if len(text) >= MIN_TEXT_CHARS:
                contents.append("<document_text>\n" + text[:MAX_TEXT_CHARS] + "\n</document_text>")
            else:
                for i, page in enumerate(doc):
                    if i >= MAX_PDF_PAGES: break
                    jpg = page.get_pixmap(dpi=160, alpha=False).tobytes("jpeg")
                    contents.append(types.Part.from_bytes(data=jpg, mime_type="image/jpeg"))
        finally:
            doc.close()
    elif ext in IMAGE_EXTENSIONS:
        jpg = normalize_image_to_jpeg(file_bytes)
        contents.append(types.Part.from_bytes(data=jpg, mime_type="image/jpeg"))
    else:
        raise ValueError("Unsupported tender file type.")

    config = types.GenerateContentConfig(temperature=0.0)
    resp = ai_client.models.generate_content(model=MODEL_NAME, contents=contents, config=config)
    return (resp.text or "").strip()
