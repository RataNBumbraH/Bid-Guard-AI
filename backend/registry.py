"""Master verification registry (MongoDB-backed).

This is the integration point for a real government source (GSTN / MCA21 / Udyam
via a licensed API provider). Replace `find_matches` with an API adapter that
returns records in the same shape and the rest of the pipeline is unchanged.
"""
import re
import uuid
from typing import Any, Dict, List

from database.database import registry_collection
import database
from id_validators import (
    check_cin, check_gstin, check_pan, check_udyam, embedded_pan, make_gstin,
    normalize_cin, normalize_gstin, normalize_pan, normalize_udyam, parse_date,
)


def _col():
    return registry_collection


def normalize_record(data: Dict[str, Any]) -> Dict[str, Any]:
    name = (data.get("company_name") or "").strip()
    if not name:
        raise ValueError("company_name is required")

    pan = normalize_pan(data.get("pan"))
    gstins = []
    for g in data.get("gstins") or []:
        g = normalize_gstin(g)
        if g and g not in gstins:
            gstins.append(g)
    udyam = normalize_udyam(data.get("udyam"))
    cin = normalize_cin(data.get("cin"))

    for value, fn, label in ((pan, check_pan, "PAN"), (udyam, check_udyam, "Udyam"), (cin, check_cin, "CIN")):
        if value:
            ok, why = fn(value)
            if not ok:
                raise ValueError(f"{label} {value}: {why}")
    for g in gstins:
        ok, why = check_gstin(g)
        if not ok:
            raise ValueError(f"GSTIN {g}: {why}")
        if pan and embedded_pan(g) != pan:
            raise ValueError(f"GSTIN {g} does not belong to PAN {pan}")
    if not pan and gstins:
        pan = embedded_pan(gstins[0])
    if not any([pan, gstins, udyam, cin]):
        raise ValueError("At least one of PAN, GSTIN, Udyam or CIN is required")

    inc = data.get("incorporation_date")
    inc_date = parse_date(inc) if inc else None
    if inc and not inc_date:
        raise ValueError("incorporation_date must be a valid date (YYYY-MM-DD)")

    return {
        "company_name": name,
        "trade_name": (data.get("trade_name") or "").strip() or None,
        "pan": pan,
        "gstins": gstins,
        "udyam": udyam,
        "cin": cin,
        "status": (data.get("status") or "ACTIVE").strip().upper().replace(" ", "_"),
        "registered_address": (data.get("registered_address") or "").strip() or None,
        "incorporation_date": inc_date.isoformat() if inc_date else None,
    }


async def save_record(record: Dict[str, Any], source: str = "MANUAL") -> Dict[str, Any]:
    key = next(({k: record[k]} for k in ("pan", "cin", "udyam") if record.get(k)), None)
    existing = await _col().find_one(key) if key else None
    now = database.utcnow()
    doc = dict(record)
    doc["registry_id"] = existing["registry_id"] if existing else uuid.uuid4().hex
    doc["source"] = source
    doc["updated_at"] = now
    if key:
        await _col().update_one(key, {"$set": doc, "$setOnInsert": {"created_at": now}}, upsert=True)
    else:
        doc["created_at"] = now
        await _col().insert_one(dict(doc))
    return database.serialize(doc)


async def find_matches(ids: Dict[str, List[str]]) -> List[Dict[str, Any]]:
    """ids: {'pan': [...], 'gstin': [...], 'udyam': [...], 'cin': [...]}"""
    pans = set(ids.get("pan") or [])
    for g in ids.get("gstin") or []:
        if len(g) == 15:
            pans.add(embedded_pan(g))
    conds = []
    if pans:
        conds.append({"pan": {"$in": sorted(pans)}})
    if ids.get("gstin"):
        conds.append({"gstins": {"$in": list(ids["gstin"])}})
    if ids.get("udyam"):
        conds.append({"udyam": {"$in": list(ids["udyam"])}})
    if ids.get("cin"):
        conds.append({"cin": {"$in": list(ids["cin"])}})
    if not conds:
        return []
    out = []
    async for rec in _col().find({"$or": conds}, {"_id": 0}).limit(20):
        out.append(database.serialize(rec))
    return out


async def list_records(q: str = "", limit: int = 100) -> List[Dict[str, Any]]:
    query: Dict[str, Any] = {}
    if q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        query = {"$or": [{"company_name": rx}, {"trade_name": rx}, {"pan": rx},
                         {"gstins": rx}, {"udyam": rx}, {"cin": rx}]}
    out = []
    async for rec in _col().find(query, {"_id": 0}).sort("company_name", 1).limit(limit):
        out.append(database.serialize(rec))
    return out


async def delete_record(registry_id: str) -> bool:
    res = await _col().delete_one({"registry_id": registry_id})
    return res.deleted_count > 0


def _demo_records() -> List[Dict[str, Any]]:
    def gst(state, pan):
        return make_gstin(state, pan)
    return [
        {"company_name": "Sunrise Industrial Supplies Private Limited", "pan": "AABCS1234F",
         "gstins": [gst("27", "AABCS1234F")], "udyam": "UDYAM-MH-12-0012345",
         "cin": "U74999MH2016PTC123456", "status": "ACTIVE", "incorporation_date": "2016-04-12",
         "registered_address": "Plot 14, MIDC Andheri East, Mumbai, Maharashtra 400093"},
        {"company_name": "Bharat Techno Solutions Private Limited", "pan": "AAFCB5678K",
         "gstins": [gst("29", "AAFCB5678K")], "udyam": "UDYAM-KA-03-0045678",
         "cin": "U72900KA2018PTC654321", "status": "ACTIVE", "incorporation_date": "2018-09-03",
         "registered_address": "12 Industrial Layout, Peenya, Bengaluru, Karnataka 560058"},
        {"company_name": "Himalayan Traders", "trade_name": "Himalayan Traders Co.", "pan": "AKLPM4321Q",
         "gstins": [gst("07", "AKLPM4321Q")], "udyam": "UDYAM-DL-09-0078901",
         "status": "CANCELLED", "incorporation_date": "2012-01-20",
         "registered_address": "45 Okhla Phase II, New Delhi, Delhi 110020"},
        {"company_name": "Northern Power Components LLP", "pan": "AAEFN9087D",
         "gstins": [gst("03", "AAEFN9087D")], "udyam": "UDYAM-PB-18-0023456",
         "status": "ACTIVE", "incorporation_date": "2015-06-15",
         "registered_address": "Focal Point Phase 5, Ludhiana, Punjab 141010"},
    ]


async def seed_demo() -> int:
    n = 0
    for rec in _demo_records():
        await save_record(normalize_record(rec), source="DEMO_SEED")
        n += 1
    return n
