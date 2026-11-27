import asyncio
import json
import logging
import os
import uuid
from collections import Counter
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

load_dotenv()

import ai_engine  # noqa: E402
import registry  # noqa: E402
from ai_engine import SUPPORTED_EXTENSIONS  # noqa: E402
from database.database import (analyses_collection, audits_collection, client, registry_collection,  # noqa: E402
                      serialize, utcnow)
from stats import compute_dashboard_stats  # noqa: E402
from verification import apply_gate, collect_identifiers, rank_bidders, verify_bidder  # noqa: E402

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("bidguard")

MAX_FILE_BYTES = int(float(os.getenv("MAX_FILE_MB", "15")) * 1024 * 1024)
MAX_FILES = 40
AI_CONCURRENCY = int(os.getenv("AI_CONCURRENCY", "4"))
ALLOW_DEMO_SEED = os.getenv("ALLOW_DEMO_SEED", "true").lower() == "true"


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        for field in ("pan", "gstins", "udyam", "cin", "registry_id"):
            await registry_collection.create_index(field)
        await audits_collection.create_index([("timestamp", -1)])
        await analyses_collection.create_index("analysis_id", unique=True)
        await analyses_collection.create_index([("created_at", -1)])
    except Exception as exc:
        log.warning("Could not create MongoDB indexes: %s", exc)
    yield


app = FastAPI(title="BidGuard AI Backend", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TenderAnalysis(BaseModel):
    analysis_id: str
    tender_id: str
    created_at: str
    model: str
    requirements_used: str
    summary: Dict[str, Any]
    bidders: List[Dict[str, Any]]
    top_vendor: Optional[Dict[str, Any]] = None
    comparison: Dict[str, Any]
    errors: List[str] = Field(default_factory=list)
    persisted: bool = True


class RegistryIn(BaseModel):
    company_name: str
    trade_name: Optional[str] = None
    pan: Optional[str] = None
    gstins: List[str] = Field(default_factory=list)
    udyam: Optional[str] = None
    cin: Optional[str] = None
    status: str = "ACTIVE"
    registered_address: Optional[str] = None
    incorporation_date: Optional[str] = None


# ---------------------------------------------------------------- core pipeline
async def process_bidder(idx: int, label: str, files: List[tuple], tender_id: str,
                         requirements: str, sem: asyncio.Semaphore) -> Dict[str, Any]:
    async def read_one(name: str, data: bytes):
        async with sem:
            try:
                return await asyncio.to_thread(ai_engine.read_document, data, name, tender_id), None
            except Exception as exc:
                log.warning("Failed reading %s: %s", name, exc)
                return None, f"{name}: {exc}"

    results = await asyncio.gather(*[read_one(n, d) for n, d in files])
    docs = [d for d, _ in results if d]
    read_errors = [e for _, e in results if e]
    unprocessed = [n for (n, _), (d, _) in zip(files, results) if not d]

    registry_ok, records = True, []
    ids = collect_identifiers(docs)
    try:
        records = await registry.find_matches({k: list(v) for k, v in ids.items()})
    except Exception as exc:
        registry_ok = False
        log.warning("Registry lookup failed: %s", exc)

    verification = verify_bidder(docs, records, registry_available=registry_ok, unprocessed=unprocessed)

    ai: Optional[Dict[str, Any]] = None
    ai_error = None
    if docs:
        async with sem:
            try:
                ai = await asyncio.to_thread(ai_engine.assess_bidder, tender_id, requirements, docs, verification)
            except Exception as exc:
                ai_error = str(exc)
                log.warning("Assessment failed for bidder %d: %s", idx + 1, exc)
    else:
        verification["status_reason"] = "No document could be read; company could not be verified."

    # Check for manual review flags
    manual_review_needed = any(c["label"] == "Manual Review: Signature & Stamp" for c in verification["checks"] if c["status"] == "warn")
    
    if manual_review_needed:
        verification["status"] = "PENDING_REVIEW"
        verification["status_reason"] = "Signatures/stamps require manual officer verification."
        gate = {"compliance_score": None, "score_withheld": True, "pass_status": "HOLD", "risk_level": "MEDIUM", "gate_note": "Score withheld until manual review is complete."}
    else:
        gate = apply_gate(ai["compliance_score"] if ai else None, ai["risk_level"] if ai else None, verification["status"])

    names = Counter(d["company_name"] for d in docs if d.get("company_name") and
                    not (d["document_type"] == "PAN_CARD" and (d["identifiers"].get("pan") or "")[3:4] == "P"))
    registered = verification["registry"].get("registered_name")
    name = label.strip() or registered or (names.most_common(1)[0][0] if names else f"Bidder {idx + 1}")

    fails = [f"Verification: {c['detail']}" for c in verification["checks"] if c["status"] == "fail"]
    ai_disc = (ai or {}).get("discrepancies", [])
    discrepancies = fails + [d for d in ai_disc if d.lower() not in {f.lower() for f in fails}]

    if not docs:
        recommendation = "None of this bidder's documents could be read. Request legible copies."
    elif ai is None:
        recommendation = f"Automated assessment unavailable ({ai_error}). Review manually."
    else:
        recommendation = ai["recommendation"]
    if verification["status"] == "FAILED":
        recommendation = ("Do not proceed on the basis of these documents until the failed verification "
                          "checks are resolved. " + recommendation)

    return {
        "bidder_id": uuid.uuid4().hex[:12],
        "bidder_name": name,
        "rank": None,
        "file_names": [n for n, _ in files],
        "documents": [{k: d.get(k) for k in (
            "file_name", "document_type", "company_name", "issue_date", "expiry_date", "financial_year",
            "legible", "identifiers", "tampering_indicators", "reading_notes")} for d in docs],
        "read_errors": read_errors,
        "verification": verification,
        "compliance_score": gate["compliance_score"],
        "ai_assessed_score": ai["compliance_score"] if ai else None,
        "score_withheld": gate["score_withheld"],
        "pass_status": gate["pass_status"],
        "risk_level": gate["risk_level"],
        "gate_note": gate["gate_note"],
        "completeness_percent": (ai or {}).get("completeness_percent", 0),
        "requirements_met": (ai or {}).get("requirements_met", []),
        "missing_requirements": (ai or {}).get("missing_requirements", []),
        "discrepancies": discrepancies,
        "strengths": (ai or {}).get("strengths", []),
        "recommendation": recommendation,
        "manual_review_status": "PENDING" if manual_review_needed else "NOT_REQUIRED"
    }


async def persist(analysis: Dict[str, Any]) -> bool:
    try:
        now = utcnow()
        await analyses_collection.insert_one({**analysis, "created_at": now})
        rows = [{
            "analysis_id": analysis["analysis_id"], "tender_id": analysis["tender_id"],
            "bidder_id": b["bidder_id"], "bidder_name": b["bidder_name"], "file_names": b["file_names"],
            "file_name": ", ".join(b["file_names"])[:200],
            "verification_status": b["verification"]["status"],
            "verification_reason": b["verification"]["status_reason"],
            "verification_checks": b["verification"]["checks"],
            "compliance_score": b["compliance_score"], "ai_assessed_score": b["ai_assessed_score"],
            "score_withheld": b["score_withheld"], "pass_status": b["pass_status"],
            "risk_level": b["risk_level"], "rank": b["rank"],
            "completeness_percent": b["completeness_percent"],
            "missing_requirements": b["missing_requirements"], "discrepancies": b["discrepancies"],
            "recommendation": b["recommendation"], "timestamp": now,
        } for b in analysis["bidders"]]
        if rows:
            await audits_collection.insert_many(rows)
        return True
    except Exception as exc:
        log.error("Could not save analysis to MongoDB: %s", exc)
        return False


def _json_list(raw: str, field: str) -> list:
    if not raw.strip():
        return []
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(400, f"{field} must be a JSON array.")
    if not isinstance(value, list):
        raise HTTPException(400, f"{field} must be a JSON array.")
    return value


# -------------------------------------------------------------------- endpoints
@app.post("/analyze-tender", response_model=TenderAnalysis)
async def analyze_tender(
    files: List[UploadFile] = File(...),
    tender_file: UploadFile = File(...),
    tender_id: str = Form(...),
    bidder_labels: str = Form("[]"),
    file_bidders: str = Form(""),
):
    tender_id = tender_id.strip()
    if not tender_id:
        raise HTTPException(400, "Tender ID is required.")
    if not files:
        raise HTTPException(400, "No bidder files were uploaded.")
    if len(files) > MAX_FILES:
        raise HTTPException(400, f"Too many files (max {MAX_FILES}).")

    # 1. Extract Requirements from Tender Document
    extracted_requirements = "Default GeM compliance checklist"
    try:
        tender_data = await tender_file.read()
        if tender_data:
            extracted_requirements = await asyncio.to_thread(
                ai_engine.extract_tender_requirements, tender_data, tender_file.filename
            )
    except Exception as exc:
        log.warning("Failed to read tender document: %s", exc)

    # 2. Process Bidder Files
    labels = [str(x) for x in _json_list(bidder_labels, "bidder_labels")]
    assign = _json_list(file_bidders, "file_bidders") or [0] * len(files)
    if len(assign) != len(files) or not all(isinstance(a, int) and a >= 0 for a in assign):
        raise HTTPException(400, "file_bidders must contain one non-negative integer per file.")
    labels += [""] * (max(assign) + 1 - len(labels))

    groups: Dict[int, List[tuple]] = {}
    errors: List[str] = []
    for f, b_idx in zip(files, assign):
        name = f.filename or "document"
        if os.path.splitext(name.lower())[1] not in SUPPORTED_EXTENSIONS:
            errors.append(f"{name}: unsupported file type")
            continue
        data = await f.read()
        if not data:
            errors.append(f"{name}: file is empty")
        elif len(data) > MAX_FILE_BYTES:
            errors.append(f"{name}: larger than {MAX_FILE_BYTES // (1024 * 1024)} MB")
        else:
            groups.setdefault(b_idx, []).append((name, data))
    if not groups:
        raise HTTPException(400, "No valid bidder files to process. " + " | ".join(errors))

    sem = asyncio.Semaphore(AI_CONCURRENCY)
    bidders = list(await asyncio.gather(*[
        process_bidder(i, labels[i], fl, tender_id, extracted_requirements, sem) for i, fl in sorted(groups.items())
    ]))
    for b in bidders:
        errors += b.pop("read_errors")

    ordered, top = rank_bidders(bidders)
    async with sem:
        comparison = await asyncio.to_thread(ai_engine.compare_bidders, tender_id, extracted_requirements, ordered, top)

    counts = Counter(b["verification"]["status"] for b in ordered)
    analysis = {
        "analysis_id": uuid.uuid4().hex,
        "tender_id": tender_id,
        "created_at": utcnow().isoformat(),
        "model": ai_engine.MODEL_NAME,
        "requirements_used": extracted_requirements,
        "summary": {
            "total_bidders": len(ordered),
            "total_documents": sum(len(b["file_names"]) for b in ordered),
            "verified": counts["VERIFIED"], "unverified": counts["UNVERIFIED"], "failed": counts["FAILED"],
            "pending": counts["PENDING_REVIEW"]
        },
        "bidders": ordered,
        "top_vendor": ({"bidder_id": top["bidder_id"], "bidder_name": top["bidder_name"],
                        "compliance_score": top["compliance_score"]} if top else None),
        "comparison": comparison,
        "errors": errors,
    }
    analysis["persisted"] = await persist(analysis)
    return analysis


@app.get("/analyses")
async def list_analyses(limit: int = Query(20, ge=1, le=100)):
    out = []
    cursor = analyses_collection.find({}, {"_id": 0, "analysis_id": 1, "tender_id": 1, "created_at": 1,
                                           "summary": 1, "top_vendor": 1}).sort("created_at", -1).limit(limit)
    async for doc in cursor:
        out.append(serialize(doc))
    return out


@app.get("/analyses/{analysis_id}")
async def get_analysis(analysis_id: str):
    doc = await analyses_collection.find_one({"analysis_id": analysis_id}, {"_id": 0})
    if not doc:
        raise HTTPException(404, "Analysis not found.")
    return serialize(doc)


@app.get("/audit-history")
async def get_audit_history(limit: int = Query(100, ge=1, le=500), tender_id: Optional[str] = None,
                            verification_status: Optional[str] = None):
    query: Dict[str, Any] = {}
    if tender_id:
        query["tender_id"] = tender_id
    if verification_status:
        query["verification_status"] = verification_status.upper()
    out = []
    async for doc in audits_collection.find(query).sort("timestamp", -1).limit(limit):
        out.append(serialize(doc))
    return out


@app.get("/dashboard/stats")
async def dashboard_stats(days: int = Query(14, ge=7, le=90)):
    rows = [d async for d in audits_collection.find({}, {"_id": 0, "verification_checks": 0})
            .sort("timestamp", -1).limit(2000)]
    analyses = await analyses_collection.count_documents({})
    tenders = len(await audits_collection.distinct("tender_id"))
    reg_total = await registry_collection.count_documents({})
    reg_demo = await registry_collection.count_documents({"source": "DEMO_SEED"})
    return serialize(compute_dashboard_stats(rows, analyses=analyses, tenders=tenders,
                                             registry_total=reg_total, registry_demo=reg_demo, days=days))


# -------------------------------------------------------------------- registry
@app.get("/registry")
async def registry_list(q: str = "", limit: int = Query(100, ge=1, le=500)):
    return await registry.list_records(q, limit)


@app.post("/registry")
async def registry_upsert(payload: RegistryIn):
    try:
        rec = registry.normalize_record(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return await registry.save_record(rec, source="MANUAL")


@app.delete("/registry/{registry_id}")
async def delete_registry_record(registry_id: str):
    result = await registry_collection.delete_one({"registry_id": registry_id})
    if result.deleted_count == 0:
        raise HTTPException(404, "Registry record not found.")
    return {"status": "deleted", "registry_id": registry_id}


@app.post("/registry/seed-demo")
async def registry_seed_demo():
    if not ALLOW_DEMO_SEED:
        raise HTTPException(403, "Demo seeding is disabled (ALLOW_DEMO_SEED=false).")
    return {"seeded": await registry.seed_demo()}


# ---------------------------------------------------------
# DELETE ENDPOINTS (For demo cleanup)
# ---------------------------------------------------------
@app.delete("/analyses/{analysis_id}")
async def delete_analysis(analysis_id: str):
    res1 = await analyses_collection.delete_one({"analysis_id": analysis_id})
    await audits_collection.delete_many({"analysis_id": analysis_id})
    if res1.deleted_count == 0:
        raise HTTPException(404, "Analysis not found.")
    return {"status": "deleted", "analysis_id": analysis_id}


@app.post("/analyses/{analysis_id}/approve-manual/{bidder_id}")
async def approve_manual_review(analysis_id: str, bidder_id: str):
    """Officer approves the manually flagged signatures/stamps."""
    doc = await analyses_collection.find_one({"analysis_id": analysis_id})
    if not doc:
        raise HTTPException(404, "Analysis not found.")
        
    bidders = doc.get("bidders", [])
    updated = False
    
    for b in bidders:
        if b["bidder_id"] == bidder_id and b["verification"]["status"] == "PENDING_REVIEW":
            b["verification"]["status"] = "VERIFIED"
            b["verification"]["status_reason"] = "Manually approved by Procurement Officer."
            b["manual_review_status"] = "APPROVED"
            # Restore the AI score since it's now approved
            if b["ai_assessed_score"] is not None:
                b["compliance_score"] = b["ai_assessed_score"]
                b["score_withheld"] = False
                b["pass_status"] = "PASS" if b["compliance_score"] >= 70 else "CONDITIONAL"
            updated = True
            break
            
    if not updated:
        raise HTTPException(400, "Bidder not found or not pending review.")
        
    # Re-rank everyone now that one is approved
    ordered, top = rank_bidders(bidders)
    
    await analyses_collection.update_one(
        {"analysis_id": analysis_id},
        {"$set": {"bidders": ordered, "top_vendor": ({"bidder_id": top["bidder_id"], "bidder_name": top["bidder_name"], "compliance_score": top["compliance_score"]} if top else None)}}
    )
    
    return {"status": "approved", "bidder_id": bidder_id}


@app.get("/health")
async def health_check():
    try:
        await client.admin.command("ping")
        mongo = True
    except Exception:
        mongo = False
    return {"status": "ok", "service": "BidGuard AI", "model": ai_engine.MODEL_NAME, "mongo_connected": mongo,
            "allow_demo_seed": ALLOW_DEMO_SEED, "supported_formats": sorted(SUPPORTED_EXTENSIONS)}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)