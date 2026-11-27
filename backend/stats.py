"""Dashboard aggregation over audit-log rows (pure function, easy to test)."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional


def _as_dt(v) -> Optional[datetime]:
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    return None


def compute_dashboard_stats(rows: List[Dict[str, Any]], *, analyses: int, tenders: int,
                            registry_total: int, registry_demo: int, days: int = 14,
                            now: Optional[datetime] = None) -> Dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    verification = Counter({"VERIFIED": 0, "UNVERIFIED": 0, "FAILED": 0})
    risk = Counter({"LOW": 0, "MEDIUM": 0, "HIGH": 0})
    pass_status = Counter()
    missing = Counter()
    scores: List[int] = []
    per_day: Dict[str, Dict[str, Any]] = {}
    for i in range(days - 1, -1, -1):
        d = (now - timedelta(days=i)).date().isoformat()
        per_day[d] = {"date": d, "count": 0, "scores": [], "failed": 0}

    for r in rows:
        status = r.get("verification_status") or "UNVERIFIED"  # legacy rows were never verified
        verification[status] += 1
        risk[r.get("risk_level") if r.get("risk_level") in risk else "HIGH"] += 1
        if r.get("pass_status"):
            pass_status[r["pass_status"]] += 1
        score = r.get("compliance_score")
        if isinstance(score, (int, float)):
            scores.append(score)
        for m in r.get("missing_requirements") or []:
            missing[str(m).strip().lower()[:80]] += 1
        dt = _as_dt(r.get("timestamp"))
        if dt and dt.date().isoformat() in per_day:
            slot = per_day[dt.date().isoformat()]
            slot["count"] += 1
            slot["failed"] += status == "FAILED"
            if isinstance(score, (int, float)):
                slot["scores"].append(score)

    trend = [{"date": s["date"], "count": s["count"], "failed": s["failed"],
              "avg_score": round(sum(s["scores"]) / len(s["scores"]), 1) if s["scores"] else None}
             for s in per_day.values()]
    flags = [{"timestamp": r.get("timestamp"), "tender_id": r.get("tender_id"),
              "bidder_name": r.get("bidder_name") or r.get("file_name"),
              "reason": r.get("verification_reason")}
             for r in rows if r.get("verification_status") == "FAILED"][:6]
    return {
        "totals": {"analyses": analyses, "tenders": tenders, "bidders_audited": len(rows),
                   "avg_score": round(sum(scores) / len(scores), 1) if scores else None,
                   "flagged": verification["FAILED"]},
        "verification": dict(verification), "risk": dict(risk), "pass_status": dict(pass_status),
        "trend": trend,
        "top_missing": [{"item": k, "count": v} for k, v in missing.most_common(6)],
        "recent_flags": flags,
        "registry": {"records": registry_total, "demo_records": registry_demo},
    }
