import { useState } from 'react';

// Donut with 2px gaps between segments; legend carries label + count + share.
export function DonutChart({ data, centerLabel = 'total' }) {
  const total = data.reduce((s, d) => s + d.value, 0);
  const r = 44;
  const C = 2 * Math.PI * r;
  let offset = 0;
  return (
    <div className="flex items-center gap-6 flex-wrap">
      <svg viewBox="0 0 120 120" className="w-36 h-36 shrink-0" role="img"
        aria-label={data.map((d) => `${d.label}: ${d.value}`).join(', ')}>
        <circle cx="60" cy="60" r={r} fill="none" stroke="#e2e8f0" strokeWidth="16" />
        {total > 0 &&
          data.map((d) => {
            if (!d.value) return null;
            const len = (d.value / total) * C;
            const seg = (
              <circle key={d.label} cx="60" cy="60" r={r} fill="none" stroke={d.color} strokeWidth="16"
                strokeDasharray={`${Math.max(len - (data.filter((x) => x.value).length > 1 ? 2 : 0), 0.5)} ${C}`}
                strokeDashoffset={-offset} transform="rotate(-90 60 60)">
                <title>{`${d.label}: ${d.value}`}</title>
              </circle>
            );
            offset += len;
            return seg;
          })}
        <text x="60" y="58" textAnchor="middle" className="fill-slate-800" fontSize="20" fontWeight="700">{total}</text>
        <text x="60" y="73" textAnchor="middle" className="fill-slate-500" fontSize="9">{centerLabel}</text>
      </svg>
      <ul className="space-y-2 text-sm">
        {data.map((d) => (
          <li key={d.label} className="flex items-center gap-2">
            <span className="w-3 h-3 rounded-sm shrink-0" style={{ background: d.color }} />
            <span className="text-slate-600">{d.icon} {d.label}</span>
            <span className="font-semibold text-slate-800 ml-1">{d.value}</span>
            <span className="text-xs text-slate-400">{total ? `${Math.round((d.value / total) * 100)}%` : '0%'}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function BarList({ data }) {
  const max = Math.max(1, ...data.map((d) => d.value));
  return (
    <ul className="space-y-3">
      {data.map((d) => (
        <li key={d.label}>
          <div className="flex justify-between text-xs mb-1">
            <span className="text-slate-600 truncate pr-2" title={d.label}>{d.label}</span>
            <span className="font-semibold text-slate-800">{d.value}</span>
          </div>
          <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
            <div className="h-full rounded-full" style={{ width: `${(d.value / max) * 100}%`, background: d.color || '#2a78d6' }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

// Average compliance score per day (0-100). Hover a column for details.
export function TrendChart({ data }) {
  const [hover, setHover] = useState(null);
  const W = 560, H = 190, L = 34, R = 10, T = 10, B = 26;
  const x = (i) => L + (i * (W - L - R)) / Math.max(1, data.length - 1);
  const y = (v) => T + (1 - v / 100) * (H - T - B);
  const pts = data.map((d, i) => (d.avg_score == null ? null : [x(i), y(d.avg_score)]));
  const segments = [];
  let cur = [];
  pts.forEach((p) => {
    if (p) cur.push(p);
    else if (cur.length) { segments.push(cur); cur = []; }
  });
  if (cur.length) segments.push(cur);
  const hv = hover != null ? data[hover] : null;

  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto" role="img" aria-label="Average compliance score per day">
        {[0, 25, 50, 75, 100].map((t) => (
          <g key={t}>
            <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke="#e2e8f0" strokeWidth="1" />
            <text x={L - 6} y={y(t) + 3} textAnchor="end" fontSize="9" className="fill-slate-400">{t}</text>
          </g>
        ))}
        {data.map((d, i) =>
          i % Math.ceil(data.length / 7) === 0 ? (
            <text key={d.date} x={x(i)} y={H - 8} textAnchor="middle" fontSize="9" className="fill-slate-400">
              {d.date.slice(5)}
            </text>
          ) : null
        )}
        {segments.map((s, i) => (
          <polyline key={i} points={s.map((p) => p.join(',')).join(' ')} fill="none" stroke="#2a78d6"
            strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
        ))}
        {pts.map((p, i) => p && (
          <circle key={i} cx={p[0]} cy={p[1]} r={hover === i ? 5 : 3.5} fill="#2a78d6" stroke="#fff" strokeWidth="2" />
        ))}
        {hover != null && <line x1={x(hover)} x2={x(hover)} y1={T} y2={H - B} stroke="#94a3b8" strokeDasharray="3 3" />}
        {data.map((d, i) => (
          <rect key={d.date} x={x(i) - (W - L - R) / data.length / 2} y={T} width={(W - L - R) / data.length}
            height={H - T - B} fill="transparent" onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} />
        ))}
      </svg>
      {hv && (
        <div className="absolute top-0 right-0 bg-slate-900 text-white text-xs rounded-lg px-3 py-2 shadow-lg pointer-events-none">
          <p className="font-semibold">{hv.date}</p>
          <p>Avg score: {hv.avg_score ?? '—'}</p>
          <p>Bidders audited: {hv.count}</p>
          <p>Flagged: {hv.failed}</p>
        </div>
      )}
    </div>
  );
}
