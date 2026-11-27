import { useState } from 'react';
import { downloadBidderReport, downloadTenderReport, fromAnalysisBidder } from '../report';
import { formatDateTime } from '../utils';
import { btnGhost, btnPrimary, Card, EmptyState, PassBadge, RiskBadge, ScoreText, VerificationBadge, VERIFY_META } from './ui';

const CHECK_ICON = {
  pass: { icon: '✔', cls: 'text-emerald-700' },
  warn: { icon: '⚠', cls: 'text-amber-600' },
  fail: { icon: '✖', cls: 'text-red-600' },
  info: { icon: 'ℹ', cls: 'text-slate-400' },
};
const CATEGORIES = [
  ['registry', 'Registry cross-verification'],
  ['format', 'Identifier validity'],
  ['consistency', 'Cross-document consistency'],
  ['validity', 'Validity & date audit'],
  ['integrity', 'Document integrity'],
];

function Checks({ checks }) {
  return (
    <div className="space-y-4">
      {CATEGORIES.map(([key, title]) => {
        const items = checks.filter((c) => c.category === key);
        if (!items.length) return null;
        return (
          <div key={key}>
            <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-1">{title}</h4>
            <ul className="space-y-1">
              {items.map((c, i) => (
                <li key={i} className="flex gap-2 text-xs">
                  <span className={`${CHECK_ICON[c.status].cls} w-4 shrink-0 text-center`} aria-label={c.status}>{CHECK_ICON[c.status].icon}</span>
                  <span><strong className="text-slate-700">{c.label}:</strong> <span className="text-slate-600">{c.detail}</span></span>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </div>
  );
}

function List({ title, items, tone }) {
  if (!items?.length) return null;
  return (
    <div className="text-xs">
      <strong className={tone}>{title}</strong>
      <ul className="list-disc ml-5 mt-1 text-slate-600 space-y-0.5">{items.map((m, i) => <li key={i}>{m}</li>)}</ul>
    </div>
  );
}

function BidderDetail({ b, analysis }) {
  const v = b.verification;
  return (
    <div className="space-y-4 pt-4">
      <div className={`rounded-lg border p-3 text-sm ${VERIFY_META[v.status].cls}`}>
        <strong>{VERIFY_META[v.status].icon} {VERIFY_META[v.status].label}.</strong> {v.status_reason}
        {b.gate_note && <p className="text-xs mt-1 opacity-80">{b.gate_note}</p>}
        {v.registry?.matched && (
          <p className="text-xs mt-1 opacity-80">Registered as “{v.registry.registered_name}” · registry status {v.registry.registry_status}</p>
        )}
      </div>
      <p className="text-xs text-slate-600 bg-slate-50 p-3 rounded border border-slate-100">
        <strong>Recommendation:</strong> {b.recommendation}
      </p>
      <div className="grid md:grid-cols-2 gap-6">
        <div><Checks checks={v.checks} /></div>
        <div className="space-y-4">
          <List title="Missing / Unverified requirements" items={b.missing_requirements} tone="text-red-700" />
          <List title="Discrepancies" items={b.discrepancies} tone="text-orange-700" />
          <List title="Strengths" items={b.strengths} tone="text-emerald-700" />
          <div className="text-xs">
            <strong className="text-slate-700">Documents read</strong>
            <ul className="mt-1 space-y-1">
              {b.documents.map((d) => (
                <li key={d.file_name} className="text-slate-600">
                  📄 <span className="font-medium">{d.file_name}</span> — {d.document_type.replace(/_/g, ' ').toLowerCase()}
                  {d.financial_year ? ` · FY ${d.financial_year}` : ''}{d.expiry_date ? ` · expires ${d.expiry_date}` : ''}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
      <button className={btnGhost} onClick={() => downloadBidderReport(fromAnalysisBidder(b, analysis))}>⬇ Download bidder report</button>
    </div>
  );
}

export default function AnalysisResults({ analysis, onNew }) {
  const [open, setOpen] = useState(() => analysis?.bidders?.[0]?.bidder_id);
  if (!analysis) return <EmptyState icon="📊">No analysis open. Run a new tender analysis or open one from the dashboard.</EmptyState>;
  const { summary, top_vendor: top, comparison } = analysis;
  const gaps = Object.fromEntries((comparison.bidder_gaps || []).map((g) => [g.bidder_name, g.gaps]));

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-xl font-bold">Tender {analysis.tender_id}</h1>
          <p className="text-sm text-slate-500">
            {formatDateTime(analysis.created_at)} · {summary.total_bidders} bidder(s) · {summary.total_documents} document(s) · model {analysis.model}
          </p>
        </div>
        <div className="flex gap-2">
          <button className={btnGhost} onClick={() => downloadTenderReport(analysis)}>⬇ Download tender report</button>
          <button className={btnPrimary} onClick={onNew}>＋ New analysis</button>
        </div>
      </div>

      {analysis.persisted === false && (
        <div className="bg-amber-50 border border-amber-200 text-amber-800 text-sm rounded-lg p-3">
          Results could not be saved to MongoDB and will not appear in the audit history. Download the report now.
        </div>
      )}
      {analysis.errors?.length > 0 && (
        <div className="bg-amber-50 border border-amber-200 text-amber-800 text-xs rounded-lg p-3">
          <strong>Some files were skipped or failed:</strong>
          <ul className="list-disc ml-5 mt-1">{analysis.errors.map((e, i) => <li key={i}>{e}</li>)}</ul>
        </div>
      )}

      {/* NEW: Extracted Tender Requirements */}
      {analysis.requirements_used && (
        <Card title="Extracted Tender Requirements" subtitle="Automatically extracted by AI from the uploaded Tender Document">
          <div className="bg-slate-50 border border-slate-200 rounded-lg p-4 text-sm text-slate-700 whitespace-pre-wrap font-mono text-xs max-h-60 overflow-y-auto">
            {analysis.requirements_used}
          </div>
        </Card>
      )}

      {top ? (
        <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-5 flex items-center justify-between flex-wrap gap-3">
          <div>
            <p className="text-xs font-semibold uppercase text-emerald-700">🏆 Recommended top vendor</p>
            <p className="text-2xl font-bold text-emerald-900">{top.bidder_name}</p>
            <p className="text-sm text-emerald-800">Verified · compliance score {top.compliance_score}/100</p>
          </div>
          <p className="text-xs text-emerald-800 max-w-xs">Recommendation only. The final decision remains with the Procurement Officer.</p>
        </div>
      ) : (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-5">
          <p className="text-sm font-semibold text-amber-900">No bidder is both verified and compliant enough to recommend.</p>
          <p className="text-xs text-amber-800 mt-1">Review the blocking issues below before proceeding.</p>
        </div>
      )}

      <div className="grid grid-cols-3 gap-4">
        {['verified', 'unverified', 'failed'].map((k) => (
          <div key={k} className="bg-white border border-slate-200 rounded-xl p-4 text-center">
            <p className="text-2xl font-bold" style={{ color: VERIFY_META[k.toUpperCase()].color }}>{summary[k]}</p>
            <p className="text-xs text-slate-500">{VERIFY_META[k.toUpperCase()].icon} {k[0].toUpperCase() + k.slice(1)}</p>
          </div>
        ))}
      </div>

      <Card title="Side-by-side bid comparison" subtitle="Ranked by verification status, then compliance score and completeness">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500 bg-slate-50">
              <tr><th className="p-3">Rank</th><th className="p-3">Bidder</th><th className="p-3">Verification</th><th className="p-3">Score</th>
                <th className="p-3">Pass status</th><th className="p-3">Risk</th><th className="p-3">Completeness</th><th className="p-3">Docs</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {analysis.bidders.map((b) => (
                <tr key={b.bidder_id} className="hover:bg-slate-50 cursor-pointer" onClick={() => setOpen(b.bidder_id)}>
                  <td className="p-3 font-bold">{b.rank ?? '—'}{top?.bidder_id === b.bidder_id && ' 🏆'}</td>
                  <td className="p-3 font-medium">{b.bidder_name}</td>
                  <td className="p-3"><VerificationBadge status={b.verification.status} /></td>
                  <td className="p-3"><ScoreText score={b.compliance_score} withheld={b.score_withheld} /></td>
                  <td className="p-3"><PassBadge status={b.pass_status} /></td>
                  <td className="p-3"><RiskBadge risk={b.risk_level} /></td>
                  <td className="p-3">
                    <div className="flex items-center gap-2">
                      <div className="w-16 h-2 bg-slate-100 rounded-full overflow-hidden"><div className="h-full bg-blue-500" style={{ width: `${b.completeness_percent}%` }} /></div>
                      <span className="text-xs text-slate-500">{b.completeness_percent}%</span>
                    </div>
                  </td>
                  <td className="p-3 text-xs text-slate-500">{b.file_names.length}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title="Comparative justification">
        <p className="text-sm text-slate-700 leading-relaxed">{comparison.justification}</p>
        {analysis.bidders.some((b) => b.bidder_id !== top?.bidder_id && gaps[b.bidder_name]?.length) && (
          <div className="grid md:grid-cols-2 gap-4 mt-4">
            {analysis.bidders.filter((b) => b.bidder_id !== top?.bidder_id && gaps[b.bidder_name]?.length).map((b) => (
              <div key={b.bidder_id} className="border border-slate-200 rounded-lg p-3">
                <p className="text-sm font-semibold mb-1">{b.bidder_name}</p>
                <ul className="list-disc ml-5 text-xs text-slate-600 space-y-0.5">{gaps[b.bidder_name].map((g, i) => <li key={i}>{g}</li>)}</ul>
              </div>
            ))}
          </div>
        )}
      </Card>

      <div className="space-y-3">
        <h2 className="text-base font-semibold">Bidder details</h2>
        {analysis.bidders.map((b) => (
          <section key={b.bidder_id} className="bg-white rounded-xl border border-slate-200 shadow-sm px-5 py-4">
            <button className="w-full flex items-center justify-between gap-3 text-left" onClick={() => setOpen(open === b.bidder_id ? null : b.bidder_id)} aria-expanded={open === b.bidder_id}>
              <span className="font-semibold">#{b.rank ?? '—'} {b.bidder_name}</span>
              <span className="flex items-center gap-2 flex-wrap justify-end">
                <VerificationBadge status={b.verification.status} />
                <ScoreText score={b.compliance_score} withheld={b.score_withheld} className="text-sm" />
                <span className="text-slate-400">{open === b.bidder_id ? '▲' : '▼'}</span>
              </span>
            </button>
            {open === b.bidder_id && <BidderDetail b={b} analysis={analysis} />}
          </section>
        ))}
      </div>

      <p className="text-xs text-slate-400 text-center">Final qualification/disqualification decision remains with the Procurement Officer.</p>
    </div>
  );
}