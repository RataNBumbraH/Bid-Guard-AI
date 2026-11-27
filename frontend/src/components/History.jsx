import { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import { downloadBidderReport, fromAuditRow } from '../report';
import { formatDateTime } from '../utils';
import { btnGhost, Card, EmptyState, ErrorBanner, RiskBadge, ScoreText, VerificationBadge } from './ui';

export default function History({ onOpen }) {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true); // Start as true so UI doesn't flash
  const [error, setError] = useState('');
  const [status, setStatus] = useState('ALL');
  const [q, setQ] = useState('');
  const [deleting, setDeleting] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await api.history(300);
      setRows(data || []);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, []);

  // FIX: Defer the synchronous state update to avoid cascading render warning
  useEffect(() => {
    let isMounted = true;
    const fetchData = async () => {
      try {
        const data = await api.history(300);
        if (isMounted) setRows(data || []);
      } catch (e) {
        if (isMounted) setError(e.message);
      } finally {
        if (isMounted) setLoading(false);
      }
    };
    fetchData();
    return () => { isMounted = false; };
  }, []);

  const filtered = useMemo(() => rows.filter((r) => {
    const s = r.verification_status || 'UNVERIFIED';
    if (status !== 'ALL' && s !== status) return false;
    const hay = `${r.tender_id} ${r.bidder_name || ''} ${r.file_name || ''}`.toLowerCase();
    return !q.trim() || hay.includes(q.trim().toLowerCase());
  }), [rows, status, q]);

  const deleteRow = async (r) => {
    if (!window.confirm(`Delete audit log for tender ${r.tender_id}?`)) return;
    try {
      if (r.analysis_id) {
        await api.deleteAnalysis(r.analysis_id);
      }
      setRows((prev) => prev.filter((row) => row._id !== r._id));
    } catch (e) {
      alert("Failed to delete: " + e.message);
    }
  };

  const deleteAll = async () => {
    if (!window.confirm('⚠️ Are you sure you want to delete ALL audit logs? This cannot be undone.')) return;
    setDeleting(true);
    try {
      const uniqueAnalyses = [...new Set(rows.map(r => r.analysis_id).filter(Boolean))];
      await Promise.all(uniqueAnalyses.map(id => api.deleteAnalysis(id)));
      setRows([]);
      setError('');
    } catch (e) {
      setError("Failed to clear logs: " + e.message);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <Card title="Audit history" subtitle="Persistent logs from MongoDB Atlas"
      action={
        <div className="flex gap-2">
          <button className={btnGhost} onClick={load} disabled={loading || deleting}>
            {loading ? '🔄 Refreshing…' : '🔄 Refresh logs'}
          </button>
          {rows.length > 0 && (
            <button 
              className="bg-red-50 hover:bg-red-100 text-red-700 font-medium text-xs px-3 py-1.5 rounded-lg border border-red-200 transition"
              onClick={deleteAll} 
              disabled={deleting || loading}
            >
              {deleting ? 'Deleting…' : '🗑️ Delete All Logs'}
            </button>
          )}
        </div>
      }>
      <div className="flex gap-3 flex-wrap mb-4">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search tender or bidder…" aria-label="Search"
          className="border rounded-lg px-3 py-1.5 text-sm w-64 focus:outline-none focus:ring-2 focus:ring-blue-500" />
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Verification status"
          className="border rounded-lg px-3 py-1.5 text-sm bg-white">
          <option value="ALL">All verification statuses</option>
          <option value="VERIFIED">Verified</option>
          <option value="UNVERIFIED">Unverified</option>
          <option value="FAILED">Failed / potential fraud</option>
        </select>
        <span className="text-xs text-slate-400 self-center">{filtered.length} of {rows.length} records</span>
      </div>
      <ErrorBanner>{error}</ErrorBanner>
      {filtered.length ? (
        <div className="overflow-x-auto max-h-[600px]">
          <table className="w-full text-left text-sm text-slate-600">
            <thead className="bg-slate-100 text-slate-700 uppercase text-xs sticky top-0">
              <tr>
                <th className="p-3">Timestamp</th>
                <th className="p-3">Tender ID</th>
                <th className="p-3">Bidder</th>
                <th className="p-3">Verification</th>
                <th className="p-3">Score</th>
                <th className="p-3">Risk</th>
                <th className="p-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {filtered.map((r) => (
                <tr key={r._id} className="hover:bg-slate-50">
                  <td className="p-3 text-xs text-slate-500">{formatDateTime(r.timestamp)}</td>
                  <td className="p-3 font-medium text-slate-800">{r.tender_id}</td>
                  <td className="p-3 max-w-[16rem] truncate" title={r.bidder_name || r.file_name}>{r.bidder_name || r.file_name}</td>
                  <td className="p-3"><VerificationBadge status={r.verification_status || 'UNVERIFIED'} /></td>
                  <td className="p-3"><ScoreText score={r.compliance_score} withheld={r.compliance_score == null} /></td>
                  <td className="p-3"><RiskBadge risk={r.risk_level} /></td>
                  <td className="p-3 text-right whitespace-nowrap">
                    {r.analysis_id && (
                      <button onClick={() => onOpen(r.analysis_id)} className="text-blue-600 hover:text-blue-800 text-xs font-medium underline mr-3">
                        Open
                      </button>
                    )}
                    <button onClick={() => downloadBidderReport(fromAuditRow(r))} className="text-blue-600 hover:text-blue-800 text-xs font-medium underline mr-3">
                      Download
                    </button>
                    <button onClick={() => deleteRow(r)} className="text-red-600 hover:text-red-800 text-xs font-medium underline">
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyState>No audit logs match. Run a tender analysis to populate records.</EmptyState>
      )}
    </Card>
  );
}