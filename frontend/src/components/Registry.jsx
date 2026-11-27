import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { btnPrimary, Card, EmptyState, ErrorBanner } from './ui';

const blank = { company_name: '', pan: '', gstins: '', udyam: '', cin: '', status: 'ACTIVE', registered_address: '', incorporation_date: '' };

export default function Registry({ allowDemo }) {
  const [rows, setRows] = useState([]);
  const [q, setQ] = useState('');
  const [form, setForm] = useState(blank);
  const [error, setError] = useState('');
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setRows(await api.registry(q));
      setError('');
    } catch (e) {
      setError(e.message);
    }
  }, [q]);
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]);

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setMsg('');
    try {
      await api.addRegistry({
        ...form,
        gstins: form.gstins.split(/[,\s]+/).filter(Boolean),
        pan: form.pan || null, udyam: form.udyam || null, cin: form.cin || null,
        registered_address: form.registered_address || null, incorporation_date: form.incorporation_date || null,
      });
      setForm(blank);
      setMsg('Record saved.');
      load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const remove = async (r) => {
    if (!window.confirm(`Delete registry record for ${r.company_name}?`)) return;
    try { await api.deleteRegistry(r.registry_id); load(); } catch (err) { setError(err.message); }
  };

  const clearAll = async () => {
    if (!window.confirm('Are you sure you want to delete ALL registry records? This cannot be undone.')) return;
    try {
      await Promise.all(rows.map((r) => api.deleteRegistry(r.registry_id)));
      setMsg('All registry records deleted.');
      load();
    } catch (err) {
      setError(err.message);
    }
  };

  const seed = async () => {
    try { const r = await api.seedDemo(); setMsg(`Loaded ${r.seeded} demo records.`); load(); } catch (err) { setError(err.message); }
  };

  const input = 'w-full border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500';
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold">Verification Registry</h1>
        <p className="text-sm text-slate-500">
          Master list of legally registered companies. Submitted GSTIN / PAN / Udyam / CIN values are matched against these records.
          Populate from an official source (GSTN, MCA21, Udyam).
        </p>
      </div>
      <ErrorBanner>{error}</ErrorBanner>
      {msg && <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm rounded-lg p-3">{msg}</div>}

      <Card title="Add / update a company" subtitle="Records with the same PAN (or CIN / Udyam) are updated">
        <form onSubmit={save} className="grid md:grid-cols-3 gap-4">
          <div className="md:col-span-2"><label className="text-sm font-medium">Registered company name *</label><input required className={input} value={form.company_name} onChange={set('company_name')} /></div>
          <div><label className="text-sm font-medium">Status</label>
            <select className={`${input} bg-white`} value={form.status} onChange={set('status')}>
              {['ACTIVE', 'SUSPENDED', 'CANCELLED', 'STRUCK_OFF'].map((s) => <option key={s}>{s}</option>)}
            </select></div>
          <div><label className="text-sm font-medium">PAN</label><input className={input} value={form.pan} onChange={set('pan')} placeholder="AABCS1234F" /></div>
          <div><label className="text-sm font-medium">GSTIN(s), comma separated</label><input className={input} value={form.gstins} onChange={set('gstins')} /></div>
          <div><label className="text-sm font-medium">Udyam</label><input className={input} value={form.udyam} onChange={set('udyam')} placeholder="UDYAM-MH-12-0012345" /></div>
          <div><label className="text-sm font-medium">CIN</label><input className={input} value={form.cin} onChange={set('cin')} /></div>
          <div><label className="text-sm font-medium">Incorporation date</label><input type="date" className={input} value={form.incorporation_date} onChange={set('incorporation_date')} /></div>
          <div><label className="text-sm font-medium">Registered address</label><input className={input} value={form.registered_address} onChange={set('registered_address')} /></div>
          <div className="md:col-span-3"><button className={btnPrimary} disabled={busy}>{busy ? 'Saving…' : 'Save record'}</button></div>
        </form>
      </Card>

      <Card 
        title={`Registry records (${rows.length})`}
        action={
          <div className="flex gap-2">
            {allowDemo && (
              <button type="button" className="bg-blue-50 text-blue-700 hover:bg-blue-100 font-medium text-xs px-3 py-1.5 rounded-lg border border-blue-200 transition" onClick={seed}>
                Load demo records
              </button>
            )}
            {rows.length > 0 && (
              <button type="button" className="bg-red-50 text-red-700 hover:bg-red-100 font-medium text-xs px-3 py-1.5 rounded-lg border border-red-200 transition" onClick={clearAll}>
                🗑️ Clear All
              </button>
            )}
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name, PAN, GSTIN…" aria-label="Search registry" className="border rounded-lg px-3 py-1.5 text-sm w-48" />
          </div>
        }
      >
        {rows.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase text-slate-500 bg-slate-50">
                <tr><th className="p-3">Company</th><th className="p-3">PAN</th><th className="p-3">GSTIN</th><th className="p-3">Udyam / CIN</th><th className="p-3">Status</th><th className="p-3">Source</th><th className="p-3" /></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => (
                  <tr key={r.registry_id} className="hover:bg-slate-50">
                    <td className="p-3 font-medium">{r.company_name}</td>
                    <td className="p-3 font-mono text-xs">{r.pan || '—'}</td>
                    <td className="p-3 font-mono text-xs">{(r.gstins || []).join(', ') || '—'}</td>
                    <td className="p-3 font-mono text-xs">{[r.udyam, r.cin].filter(Boolean).join(' · ') || '—'}</td>
                    <td className="p-3"><span className={`text-xs font-semibold ${r.status === 'ACTIVE' ? 'text-emerald-700' : 'text-red-700'}`}>{r.status === 'ACTIVE' ? '✔' : '✖'} {r.status}</span></td>
                    <td className="p-3 text-xs text-slate-500">{r.source}</td>
                    <td className="p-3 text-right"><button onClick={() => remove(r)} className="text-xs text-red-600 hover:underline">Delete</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState icon="🗂️">No registry records found. Click "Load demo records" or add one manually.</EmptyState>
        )}
      </Card>
    </div>
  );
}