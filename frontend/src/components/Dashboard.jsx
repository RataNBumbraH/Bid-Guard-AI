import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { formatDateTime } from '../utils';
import { BarList, DonutChart, TrendChart } from './charts';
import { btnGhost, btnPrimary, Card, EmptyState, ErrorBanner, StatCard, VERIFY_META, RISK_META } from './ui';

export default function Dashboard({ onNew, onOpen }) {
  const [stats, setStats] = useState(null);
  const [recent, setRecent] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [s, r] = await Promise.all([api.stats(14), api.analyses(6)]);
      setStats(s);
      setRecent(r);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const t = stats?.totals;
  const v = stats?.verification || {};
  const risk = stats?.risk || {};

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-xl font-bold">Compliance Dashboard</h1>
          <p className="text-sm text-slate-500">Verification and compliance overview across all audited tenders.</p>
        </div>
        <div className="flex gap-2">
          <button className={btnGhost} onClick={load} disabled={loading}>{loading ? '🔄 Refreshing…' : '🔄 Refresh'}</button>
          <button className={btnPrimary} onClick={onNew}>＋ New Tender Analysis</button>
        </div>
      </div>

      <ErrorBanner>{error}</ErrorBanner>

      {stats?.registry && stats.registry.records === 0 && (
        <div className="bg-amber-50 border border-amber-200 text-amber-800 text-sm rounded-lg p-3">
          The master verification registry is empty, so every bidder will show as <strong>Unverified</strong>.
          Add records (or load demo records) in the <strong>Registry</strong> tab.
        </div>
      )}
      {stats?.registry?.demo_records > 0 && (
        <div className="bg-slate-100 border border-slate-200 text-slate-600 text-xs rounded-lg p-3">
          The registry contains {stats.registry.demo_records} demo record(s). Replace them with data from an
          official source before using results for real procurement decisions.
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <StatCard label="Tenders analysed" value={t?.tenders ?? '—'} />
        <StatCard label="Bidders audited" value={t?.bidders_audited ?? '—'} />
        <StatCard label="Avg compliance" value={t?.avg_score != null ? `${t.avg_score}` : '—'} hint="out of 100, scored bids only" tone="text-blue-700" />
        <StatCard label="Verified" value={v.VERIFIED ?? '—'} tone="text-emerald-700" />
        <StatCard label="Flagged · potential fraud" value={t?.flagged ?? '—'} tone="text-red-700" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card title="Company verification status" subtitle="All audited bidders" className="lg:col-span-1">
          <DonutChart centerLabel="bidders" data={[
            { label: 'Verified', icon: '✔', value: v.VERIFIED || 0, color: VERIFY_META.VERIFIED.color },
            { label: 'Unverified', icon: '?', value: v.UNVERIFIED || 0, color: VERIFY_META.UNVERIFIED.color },
            { label: 'Failed', icon: '✖', value: v.FAILED || 0, color: VERIFY_META.FAILED.color },
          ]} />
        </Card>
        <Card title="Average compliance score" subtitle="Last 14 days (withheld scores excluded)" className="lg:col-span-2">
          {stats ? <TrendChart data={stats.trend} /> : <EmptyState icon="📈">No data yet.</EmptyState>}
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card title="Risk levels">
          <BarList data={['LOW', 'MEDIUM', 'HIGH'].map((k) => ({ label: `${k} risk`, value: risk[k] || 0, color: RISK_META[k].color }))} />
        </Card>
        <Card title="Most common gaps" subtitle="Missing / unverified requirements">
          {stats?.top_missing?.length ? (
            <BarList data={stats.top_missing.map((m) => ({ label: m.item, value: m.count }))} />
          ) : (
            <EmptyState icon="✅">No gaps recorded.</EmptyState>
          )}
        </Card>
        <Card title="Recent fraud flags">
          {stats?.recent_flags?.length ? (
            <ul className="space-y-3 text-sm">
              {stats.recent_flags.map((f, i) => (
                <li key={i} className="border-l-4 border-red-400 pl-3">
                  <p className="font-medium text-slate-800">✖ {f.bidder_name}</p>
                  <p className="text-xs text-slate-500">{f.tender_id} · {formatDateTime(f.timestamp)}</p>
                  <p className="text-xs text-slate-600 mt-0.5">{f.reason}</p>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState icon="🛡️">No failed verifications.</EmptyState>
          )}
        </Card>
      </div>

      <Card title="Recent tender analyses">
        {recent.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase text-slate-500 bg-slate-50">
                <tr><th className="p-3">When</th><th className="p-3">Tender ID</th><th className="p-3">Bidders</th>
                  <th className="p-3">Verified / Failed</th><th className="p-3">Top vendor</th><th className="p-3" /></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {recent.map((a) => (
                  <tr key={a.analysis_id} className="hover:bg-slate-50">
                    <td className="p-3 text-xs text-slate-500">{formatDateTime(a.created_at)}</td>
                    <td className="p-3 font-medium">{a.tender_id}</td>
                    <td className="p-3">{a.summary?.total_bidders}</td>
                    <td className="p-3 text-xs">✔ {a.summary?.verified} · ✖ {a.summary?.failed}</td>
                    <td className="p-3">{a.top_vendor?.bidder_name || <span className="text-slate-400">None eligible</span>}</td>
                    <td className="p-3 text-right"><button className="text-blue-600 hover:underline text-xs font-medium" onClick={() => onOpen(a.analysis_id)}>Open</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState>No tenders analysed yet. Start with “New Tender Analysis”.</EmptyState>
        )}
      </Card>
    </div>
  );
}
