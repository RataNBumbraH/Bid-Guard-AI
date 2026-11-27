"""Company-authenticity checks, the verification gate, and bidder ranking."""
from collections import Counter
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

from id_validators import (
    PAN_ENTITY, best_name_similarity, check_cin, check_gstin, check_pan, check_udyam,
    embedded_pan, extract_pin, name_similarity, normalize_name, parse_date, parse_fy_end,
)

NAME_PASS = 0.90
NAME_WARN = 0.75
EXPIRY_WARN_DAYS = 30
STALE_FY_YEARS = 3
PASS_THRESHOLD = 70
CONDITIONAL_THRESHOLD = 50
UNVERIFIED_SCORE_CAP = 60

STATUS_ORDER = {"VERIFIED": 0, "UNVERIFIED": 1, "FAILED": 2}
RISK_ORDER = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}
BACKDATE_CHECK_TYPES = {"GST_CERTIFICATE", "UDYAM_CERTIFICATE"}
SIGNATORY_DOC_TYPES = {"DECLARATION", "BID_FORM", "MAKE_IN_INDIA_DECLARATION"}


def collect_identifiers(documents: List[Dict[str, Any]]) -> Dict[str, Dict[str, List[str]]]:
    out: Dict[str, Dict[str, List[str]]] = {"pan": {}, "gstin": {}, "udyam": {}, "cin": {}}
    for d in documents:
        for kind in out:
            v = (d.get("identifiers") or {}).get(kind)
            if v:
                out[kind].setdefault(v, []).append(d["file_name"])
    return out


def _files(files: List[str]) -> str:
    return ", ".join(sorted(set(files))[:3])


def _fmt(d: date) -> str:
    return d.strftime("%d %b %Y")


def verify_bidder(
    documents: List[Dict[str, Any]],
    registry_records: List[Dict[str, Any]],
    *,
    registry_available: bool = True,
    unprocessed: Optional[List[str]] = None,
    today: Optional[date] = None,
) -> Dict[str, Any]:
    today = today or date.today()
    checks: List[Dict[str, str]] = []

    def add(category: str, label: str, status: str, detail: str):
        checks.append({"category": category, "label": label, "status": status, "detail": detail})

    ids = collect_identifiers(documents)
    no_ids = not any(ids.values())

    # ---- 1. identifier format / checksum ------------------------------------
    for kind, label, fn in (("pan", "PAN", check_pan), ("gstin", "GSTIN", check_gstin),
                            ("udyam", "Udyam", check_udyam), ("cin", "CIN", check_cin)):
        for value, files in ids[kind].items():
            ok, why = fn(value)
            add("format", f"{label} validity", "pass" if ok else "fail",
                f"{value}: {why} ({_files(files)})")
    if no_ids:
        add("format", "Statutory identifiers", "warn",
            "No PAN, GSTIN, Udyam or CIN could be read from the submitted documents.")

    # ---- 2. PAN consistency (card vs GSTIN-embedded PAN) ---------------------
    pan_sources: Dict[str, List[str]] = {}
    for pan, files in ids["pan"].items():
        pan_sources.setdefault(pan, []).extend(f"PAN card/doc {f}" for f in files)
    for g, files in ids["gstin"].items():
        if len(g) == 15 and check_gstin(g)[0]:
            pan_sources.setdefault(embedded_pan(g), []).extend(f"GSTIN {g}" for _ in files[:1])
    if len(pan_sources) > 1:
        add("consistency", "PAN consistency", "fail",
            "Conflicting PANs: " + "; ".join(f"{p} ({', '.join(sorted(set(s))[:2])})"
                                             for p, s in pan_sources.items()))
    elif len(pan_sources) == 1:
        pan, src = next(iter(pan_sources.items()))
        add("consistency", "PAN consistency", "pass" if len(src) > 1 else "info",
            f"{pan} is consistent across {len(src)} source(s)")
    for kind, label in (("udyam", "Udyam"), ("cin", "CIN")):
        if len(ids[kind]) > 1:
            add("consistency", f"{label} consistency", "fail",
                f"Different {label} numbers submitted: {', '.join(ids[kind])}")
    if ids["cin"] and pan_sources:
        pan = next(iter(pan_sources))
        if pan[3] != "C":
            add("consistency", "CIN vs PAN entity type", "warn",
                f"A CIN indicates a company but PAN {pan} is registered as "
                f"{PAN_ENTITY.get(pan[3], 'unknown')}.")

    # ---- 3. master registry --------------------------------------------------
    rec: Optional[Dict[str, Any]] = None
    verified_ids: List[str] = []
    registry_info: Dict[str, Any] = {"checked": registry_available, "matched": False}
    if not registry_available:
        add("registry", "Registry lookup", "warn",
            "The verification registry could not be reached; identity could not be confirmed.")
    elif no_ids:
        add("registry", "Registry lookup", "warn", "No identifiers available to look up.")
    elif not registry_records:
        add("registry", "Registry lookup", "warn",
            "No record found in the master registry for the submitted identifiers.")
    else:
        distinct = {r["registry_id"]: r for r in registry_records}
        if len(distinct) > 1:
            add("registry", "Registry lookup", "fail",
                "Identifiers resolve to different registered entities: "
                + "; ".join(r["company_name"] for r in distinct.values()))
        else:
            rec = next(iter(distinct.values()))
            registry_info.update(matched=True, registered_name=rec["company_name"],
                                 registry_status=rec.get("status"), source=rec.get("source"),
                                 registered_address=rec.get("registered_address"))
            if (rec.get("status") or "").upper() == "ACTIVE":
                add("registry", "Registration status", "pass",
                    f"{rec['company_name']} is ACTIVE in the registry")
            else:
                add("registry", "Registration status", "fail",
                    f"{rec['company_name']} is {rec.get('status')} in the registry")

            mismatches, not_on_record = [], []
            rec_g = set(rec.get("gstins") or [])
            for pan in pan_sources:
                if rec.get("pan") == pan:
                    verified_ids.append(f"PAN {pan}")
                elif rec.get("pan"):
                    mismatches.append(f"PAN {pan} (registry: {rec['pan']})")
            for g in ids["gstin"]:
                if g in rec_g:
                    verified_ids.append(f"GSTIN {g}")
                elif rec_g:
                    mismatches.append(f"GSTIN {g} is not registered to this entity")
                else:
                    not_on_record.append(f"GSTIN {g}")
            for kind, label in (("udyam", "Udyam"), ("cin", "CIN")):
                for v in ids[kind]:
                    if rec.get(kind) == v:
                        verified_ids.append(f"{label} {v}")
                    elif rec.get(kind):
                        mismatches.append(f"{label} {v} (registry: {rec[kind]})")
                    else:
                        not_on_record.append(f"{label} {v}")
            if mismatches:
                add("registry", "Identifier match", "fail",
                    "Does not match registry: " + "; ".join(mismatches))
            if verified_ids:
                add("registry", "Identifier match", "pass",
                    "Confirmed by registry: " + ", ".join(verified_ids))
            if not_on_record:
                add("registry", "Identifier match", "info",
                    "Not held on registry record: " + ", ".join(not_on_record))

    # ---- 4. company names ----------------------------------------------------
    name_docs: List[Tuple[str, List[str]]] = []
    for d in documents:
        names = [n for n in (d.get("company_name"), d.get("trade_name")) if n]
        pan = (d.get("identifiers") or {}).get("pan") or ""
        if not names or (d["document_type"] == "PAN_CARD" and pan[3:4] == "P"):
            continue  # an individual's PAN card legitimately carries a person's name
        name_docs.append((d["file_name"], names))

    if len(name_docs) >= 2:
        ref_norm = Counter(normalize_name(n[0]) for _, n in name_docs).most_common(1)[0][0]
        ref_names = next(n for _, n in name_docs if normalize_name(n[0]) == ref_norm)
        worst, worst_file = 1.0, ""
        for fname, names in name_docs:
            sim = best_name_similarity(names, ref_names)
            if sim < worst:
                worst, worst_file = sim, fname
        status = "fail" if worst < NAME_WARN else "warn" if worst < NAME_PASS else "pass"
        detail = (f"Company name consistent across {len(name_docs)} documents" if status == "pass"
                  else f"'{worst_file}' carries a different company name "
                       f"(similarity {worst:.0%} vs '{ref_names[0]}')")
        add("consistency", "Company name across documents", status, detail)
    elif name_docs:
        add("consistency", "Company name across documents", "info",
            "Only one document carries a company name; cross-document comparison not possible.")

    if rec and name_docs:
        rec_names = [n for n in (rec["company_name"], rec.get("trade_name")) if n]
        worst, worst_file = 1.0, ""
        for fname, names in name_docs:
            sim = best_name_similarity(names, rec_names)
            if sim < worst:
                worst, worst_file = sim, fname
        status = "fail" if worst < NAME_WARN else "warn" if worst < NAME_PASS else "pass"
        detail = (f"Document names match registered name '{rec['company_name']}'" if status == "pass"
                  else f"'{worst_file}' name differs from registered name "
                       f"'{rec['company_name']}' (similarity {worst:.0%})")
        add("registry", "Name vs registry", status, detail)

    # ---- 5. address / signatory ---------------------------------------------
    pins: Dict[str, List[str]] = {}
    for d in documents:
        pin = extract_pin(d.get("address"))
        if pin:
            pins.setdefault(pin, []).append(d["file_name"])
    rec_pin = extract_pin((rec or {}).get("registered_address"))
    if len(pins) > 1:
        add("consistency", "Address PIN code", "warn",
            "Different PIN codes across documents: "
            + "; ".join(f"{p} ({_files(f)})" for p, f in pins.items()))
    elif pins and rec_pin and rec_pin not in pins:
        add("consistency", "Address PIN code", "warn",
            f"Document PIN {next(iter(pins))} differs from registered PIN {rec_pin}")
    elif pins and len(documents) > 1:
        add("consistency", "Address PIN code", "pass", f"PIN {next(iter(pins))} is consistent")

    signers: List[str] = []
    for d in documents:
        n = d.get("signatory_name")
        if n and d["document_type"] in SIGNATORY_DOC_TYPES and \
                all(name_similarity(n, s) < 0.8 for s in signers):
            signers.append(n)
    if len(signers) > 1:
        add("consistency", "Authorised signatory", "warn",
            "Declarations are signed by different people: " + ", ".join(signers))

    # ---- 6. validity & date audit -------------------------------------------
    inc = parse_date((rec or {}).get("incorporation_date"))
    date_problems, dates_seen = 0, 0
    for d in documents:
        issue, expiry = parse_date(d.get("issue_date")), parse_date(d.get("expiry_date"))
        fname = d["file_name"]
        dates_seen += bool(issue or expiry or d.get("financial_year"))
        if issue and issue > today:
            add("validity", "Issue date", "fail", f"{fname}: issued {_fmt(issue)}, which is in the future")
            date_problems += 1
        if issue and expiry and expiry < issue:
            add("validity", "Validity period", "fail", f"{fname}: expiry {_fmt(expiry)} is before issue {_fmt(issue)}")
            date_problems += 1
        if expiry and expiry < today:
            add("validity", "Expiry", "fail", f"{fname}: expired on {_fmt(expiry)}")
            date_problems += 1
        elif expiry and expiry - today <= timedelta(days=EXPIRY_WARN_DAYS):
            add("validity", "Expiry", "warn", f"{fname}: expires on {_fmt(expiry)} (within {EXPIRY_WARN_DAYS} days)")
            date_problems += 1
        if inc and issue and issue < inc and d["document_type"] in BACKDATE_CHECK_TYPES:
            add("validity", "Possible backdating", "fail",
                f"{fname}: issued {_fmt(issue)}, before incorporation on {_fmt(inc)}")
            date_problems += 1
        fy_end = parse_fy_end(d.get("financial_year"))
        if fy_end:
            if fy_end > today:
                add("validity", "Financial year", "fail",
                    f"{fname}: financial year {d['financial_year']} has not ended yet")
                date_problems += 1
            elif (today - fy_end).days > 365 * STALE_FY_YEARS:
                add("validity", "Financial year", "warn",
                    f"{fname}: financial year {d['financial_year']} is more than {STALE_FY_YEARS} years old")
                date_problems += 1
    if dates_seen and not date_problems:
        add("validity", "Dates & validity", "pass", "No expired, future-dated or backdated documents found")
    elif not dates_seen:
        add("validity", "Dates & validity", "info", "No issue/expiry dates or financial years found to audit")

    # ---- 7. document integrity ------------------------------------------------
    flags = 0
    for d in documents:
        if d.get("legible") is False:
            add("integrity", "Legibility", "warn", f"{d['file_name']}: document is hard to read; extracted values may be unreliable")
        for ind in d.get("tampering_indicators") or []:
            if flags < 6:
                add("integrity", "Tampering indicator", "warn", f"{d['file_name']}: {ind}")
            flags += 1
    for name in unprocessed or []:
        add("integrity", "Unprocessed file", "warn", f"{name} could not be read and was excluded")

    # ---- status gate ------------------------------------------------------------
    fails = [c for c in checks if c["status"] == "fail"]
    if fails:
        status = "FAILED"
        reason = (f"{len(fails)} verification check(s) failed - potential fraud or invalid "
                  f"documents: " + "; ".join(sorted({c['label'] for c in fails})[:3]))
    elif rec and verified_ids:
        status = "VERIFIED"
        reason = f"Matched active registry record for {rec['company_name']}"
    else:
        status = "UNVERIFIED"
        reason = next((c["detail"] for c in checks if c["category"] == "registry" and c["status"] == "warn"),
                      "Company could not be confirmed against the registry")

    return {
        "status": status,
        "status_reason": reason,
        "checks": checks,
        "counts": {s: sum(c["status"] == s for c in checks) for s in ("pass", "warn", "fail", "info")},
        "identifiers": {k: list(v.keys()) for k, v in ids.items()},
        "verified_identifiers": verified_ids,
        "registry": registry_info,
    }


def apply_gate(ai_score: Optional[int], ai_risk: Optional[str], status: str) -> Dict[str, Any]:
    ai_risk = ai_risk if ai_risk in RISK_ORDER else "MEDIUM"
    if status == "FAILED":
        return {"compliance_score": None, "score_withheld": True, "pass_status": "BLOCKED",
                "risk_level": "HIGH",
                "gate_note": "Score withheld: verification failed. Manual investigation required."}
    floor = "MEDIUM" if status == "UNVERIFIED" else "LOW"
    if ai_score is None:
        return {"compliance_score": None, "score_withheld": True, "pass_status": "HOLD",
                "risk_level": max(ai_risk, floor, key=RISK_ORDER.get),
                "gate_note": "AI assessment unavailable; score not generated."}
    if status == "UNVERIFIED":
        score, pass_status = min(ai_score, UNVERIFIED_SCORE_CAP), "HOLD"
        note = (f"Provisional score capped at {UNVERIFIED_SCORE_CAP} and no pass status granted "
                "until the company is verified.")
    else:
        score = ai_score
        pass_status = ("PASS" if score >= PASS_THRESHOLD
                       else "CONDITIONAL" if score >= CONDITIONAL_THRESHOLD else "FAIL")
        note = ""
    score_risk = "LOW" if score >= 80 else "MEDIUM" if score >= 60 else "HIGH"
    risk = max(ai_risk, score_risk, floor, key=RISK_ORDER.get)
    return {"compliance_score": score, "score_withheld": False, "pass_status": pass_status,
            "risk_level": risk, "gate_note": note}


def rank_bidders(bidders: List[Dict[str, Any]]):
    def key(b):
        score = b["compliance_score"] if b["compliance_score"] is not None else -1
        return (STATUS_ORDER[b["verification"]["status"]], -score,
                -(b.get("completeness_percent") or 0), len(b["discrepancies"]),
                b["bidder_name"].lower())

    ordered = sorted(bidders, key=key)
    rank = 0
    for b in ordered:
        if b["verification"]["status"] == "FAILED":
            b["rank"] = None
        else:
            rank += 1
            b["rank"] = rank
    top = next((b for b in ordered if b["verification"]["status"] == "VERIFIED"
                and b["pass_status"] in ("PASS", "CONDITIONAL")), None)
    return ordered, top
