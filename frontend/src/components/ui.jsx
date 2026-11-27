export const VERIFY_META = {
  VERIFIED: { label: 'Verified', icon: '✔', cls: 'bg-emerald-50 text-emerald-800 border-emerald-200', color: '#008300' },
  PENDING_REVIEW: { label: 'Pending Manual Review', icon: '⏳', cls: 'bg-amber-50 text-amber-800 border-amber-200', color: '#c98500' }, // NEW
  UNVERIFIED: { label: 'Unverified', icon: '?', cls: 'bg-amber-50 text-amber-800 border-amber-200', color: '#c98500' },
  FAILED: { label: 'Failed · Potential Fraud', icon: '✖', cls: 'bg-red-50 text-red-800 border-red-200', color: '#e34948' },
};

export const PASS_META = {
  PASS: { label: 'Pass', cls: 'bg-emerald-50 text-emerald-800 border-emerald-200' },
  CONDITIONAL: { label: 'Conditional', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  FAIL: { label: 'Below threshold', cls: 'bg-red-50 text-red-800 border-red-200' },
  HOLD: { label: 'On hold · verify first', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  BLOCKED: { label: 'Blocked', cls: 'bg-red-50 text-red-800 border-red-200' },
};

export const RISK_META = {
  LOW: { cls: 'bg-emerald-50 text-emerald-800 border-emerald-200', color: '#008300' },
  MEDIUM: { cls: 'bg-amber-50 text-amber-800 border-amber-200', color: '#c98500' },
  HIGH: { cls: 'bg-red-50 text-red-800 border-red-200', color: '#e34948' },
};

const pill = 'inline-flex items-center gap-1 px-2 py-0.5 text-xs font-semibold rounded-full border whitespace-nowrap';

export function VerificationBadge({ status }) {
  const m = VERIFY_META[status] || VERIFY_META.UNVERIFIED;
  return (
    <span className={`${pill} ${m.cls}`}>
      <span aria-hidden>{m.icon}</span>
      {m.label}
    </span>
  );
}

export function PassBadge({ status }) {
  const m = PASS_META[status];
  if (!m) return <span className="text-xs text-slate-400">—</span>;
  return <span className={`${pill} ${m.cls}`}>{m.label}</span>;
}

export function RiskBadge({ risk }) {
  const m = RISK_META[risk] || RISK_META.HIGH;
  return <span className={`${pill} ${m.cls}`}>{risk || '—'} RISK</span>;
}

export function ScoreText({ score, withheld, className = '' }) {
  if (withheld || score == null)
    return <span className={`text-xs font-semibold text-slate-500 ${className}`}>Withheld</span>;
  return <span className={`font-bold text-blue-700 ${className}`}>{score}/100</span>;
}

export function Card({ title, subtitle, action, children, className = '' }) {
  return (
    <section className={`bg-white rounded-xl border border-slate-200 shadow-sm p-5 ${className}`}>
      {(title || action) && (
        <div className="flex items-start justify-between gap-3 mb-4">
          <div>
            {title && <h2 className="text-base font-semibold text-slate-800">{title}</h2>}
            {subtitle && <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function StatCard({ label, value, hint, tone = 'text-slate-800' }) {
  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-4">
      <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">{label}</p>
      <p className={`text-3xl font-bold mt-1 ${tone}`}>{value}</p>
      {hint && <p className="text-xs text-slate-400 mt-1">{hint}</p>}
    </div>
  );
}

export function EmptyState({ icon = '📭', children }) {
  return (
    <div className="py-10 text-center text-slate-400 text-sm">
      <div className="text-3xl mb-2">{icon}</div>
      {children}
    </div>
  );
}

export function ErrorBanner({ children }) {
  if (!children) return null;
  return (
    <div role="alert" className="bg-red-50 border border-red-200 text-red-700 text-sm rounded-lg p-3">
      {children}
    </div>
  );
}

export const btnPrimary =
  'bg-blue-600 hover:bg-blue-700 text-white font-medium text-sm px-4 py-2 rounded-lg transition disabled:opacity-50';
export const btnGhost =
  'bg-white hover:bg-slate-100 text-slate-700 font-medium text-xs px-3 py-1.5 rounded-lg border border-slate-300 transition disabled:opacity-50';