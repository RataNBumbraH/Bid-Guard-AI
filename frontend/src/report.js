import { downloadText, formatDateTime } from './utils';

const bullets = (items, empty = '- None') =>
  items && items.length ? items.map((i) => `- ${i}`).join('\n') : empty;

const ICON = { pass: '[PASS]', warn: '[WARN]', fail: '[FAIL]', info: '[INFO]' };

// Normalise an analysis bidder or a MongoDB audit row into one shape.
export function fromAnalysisBidder(b, analysis) {
  return {
    tenderId: analysis.tender_id,
    when: analysis.created_at,
    bidder: b.bidder_name,
    files: b.file_names,
    status: b.verification.status,
    statusReason: b.verification.status_reason,
    checks: b.verification.checks,
    score: b.compliance_score,
    withheld: b.score_withheld,
    passStatus: b.pass_status,
    risk: b.risk_level,
    completeness: b.completeness_percent,
    missing: b.missing_requirements,
    discrepancies: b.discrepancies,
    recommendation: b.recommendation,
    gateNote: b.gate_note,
  };
}

export function fromAuditRow(r) {
  return {
    tenderId: r.tender_id,
    when: r.timestamp,
    bidder: r.bidder_name || r.file_name,
    files: r.file_names || (r.file_name ? [r.file_name] : []),
    status: r.verification_status || 'UNVERIFIED',
    statusReason: r.verification_reason || 'Legacy record: no verification was performed.',
    checks: r.verification_checks || [],
    score: r.compliance_score ?? null,
    withheld: r.score_withheld ?? r.compliance_score == null,
    passStatus: r.pass_status || '—',
    risk: r.risk_level,
    completeness: r.completeness_percent,
    missing: r.missing_requirements,
    discrepancies: r.discrepancies,
    recommendation: r.recommendation,
    gateNote: '',
  };
}

const LINE = '---------------------------------------------';

export function bidderReportText(e) {
  return `
=== BIDGUARD AI - COMPLIANCE AUDIT REPORT ===
Generated: ${formatDateTime(e.when)}
Tender ID: ${e.tenderId}
Bidder: ${e.bidder}
Documents: ${(e.files || []).join(', ') || '—'}
${LINE}
VERIFICATION STATUS: ${e.status === 'PENDING_REVIEW' ? 'PENDING MANUAL AUDIT' : e.status}
${e.statusReason}
${e.manual_review_status === 'PENDING' ? '\n** ALERT: Awaiting officer signature verification. Score and rank withheld. **' : ''}

Compliance Score: ${e.withheld || e.score == null ? 'WITHHELD' : `${e.score} / 100`}
Pass Status: ${e.passStatus}
Risk Level: ${e.risk} RISK${e.completeness != null ? `\nCompleteness: ${e.completeness}%` : ''}${
    e.gateNote ? `\nNote: ${e.gateNote}` : ''
  }

Verification Checks:
${bullets((e.checks || []).map((c) => `${ICON[c.status] || ''} ${c.label}: ${c.detail}`), '- No detailed checks recorded')}

Missing / Unverified Requirements:
${bullets(e.missing, '- None detected')}

Discrepancies:
${bullets(e.discrepancies, '- None detected')}

AI Officer Recommendation:
${e.recommendation || '—'}
${LINE}
Note: Final qualification or disqualification decision remains with the authorized Procurement Officer.
`.trim();
}

export function downloadBidderReport(e) {
  downloadText(`Audit_Report_${e.tenderId}_${e.bidder}.txt`, bidderReportText(e));
}

export function downloadTenderReport(a) {
  const rows = a.bidders
    .map((b) => {
      const e = fromAnalysisBidder(b, a);
      return `#${b.rank ?? '—'} ${b.bidder_name}\n   Verification: ${e.status} | Score: ${
        e.withheld ? 'WITHHELD' : `${e.score}/100`
      } | Pass status: ${e.passStatus} | Risk: ${e.risk}`;
    })
    .join('\n');
  const text = `
=== BIDGUARD AI - TENDER COMPARATIVE REPORT ===
Tender ID: ${a.tender_id}
Generated: ${formatDateTime(a.created_at)}
Bidders: ${a.summary.total_bidders} | Documents: ${a.summary.total_documents}
Verified: ${a.summary.verified} | Unverified: ${a.summary.unverified} | Failed: ${a.summary.failed}
${LINE}
TOP VENDOR: ${a.top_vendor ? `${a.top_vendor.bidder_name} (${a.top_vendor.compliance_score}/100)` : 'None - no bidder is verified and compliant'}

RANKING
${rows}

COMPARATIVE JUSTIFICATION
${a.comparison.justification}

GAPS / RISKS IN OTHER BIDS
${(a.comparison.bidder_gaps || []).map((g) => `${g.bidder_name}:\n${bullets(g.gaps)}`).join('\n')}

${LINE}
${a.bidders.map((b) => bidderReportText(fromAnalysisBidder(b, a))).join('\n\n\n')}
`.trim();
  downloadText(`Tender_Report_${a.tender_id}.txt`, text);
}
