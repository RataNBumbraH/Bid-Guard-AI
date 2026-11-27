import { useRef, useState } from 'react';
import { api } from '../api';
import { ACCEPT_ATTRIBUTE, formatBytes, getFileIcon, isAccepted } from '../utils';
import { btnGhost, btnPrimary, Card, ErrorBanner } from './ui';

let nextId = 1;
const newBidder = () => ({ id: nextId++, label: '', files: [] });

export default function NewAnalysis({ onComplete }) {
  const [tenderId, setTenderId] = useState('');
  const [tenderFile, setTenderFile] = useState(null);
  const [bidders, setBidders] = useState([newBidder()]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const inputs = useRef({});
  const tenderInputRef = useRef(null);

  const update = (id, patch) => setBidders((bs) => bs.map((b) => (b.id === id ? { ...b, ...patch } : b)));

  const addFiles = (id, list) => {
    const picked = Array.from(list || []);
    const valid = picked.filter((f) => isAccepted(f.name));
    setNotice(valid.length !== picked.length ? 'Some files were ignored. Supported: PDF, PNG, JPG, JPEG, WEBP, BMP, TIF and TIFF.' : '');
    setBidders((bs) => bs.map((b) => {
      if (b.id !== id) return b;
      const key = (f) => `${f.name}|${f.size}|${f.lastModified}`;
      const have = new Set(b.files.map(key));
      return { ...b, files: [...b.files, ...valid.filter((f) => !have.has(key(f)))] };
    }));
    if (inputs.current[id]) inputs.current[id].value = '';
  };

  const removeFile = (id, idx) => setBidders((bs) => bs.map((b) => b.id === id ? { ...b, files: b.files.filter((_, i) => i !== idx) } : b));
  const removeBidder = (id) => setBidders((bs) => (bs.length > 1 ? bs.filter((b) => b.id !== id) : bs));

  const handleTenderFile = (e) => {
    const file = e.target.files?.[0];
    if (file && isAccepted(file.name)) {
      setTenderFile(file);
    } else if (file) {
      setNotice('Invalid tender document type.');
    }
  };

  // SAFETY FIX: Prevent crashes on initial load or empty state
  const active = (bidders || []).filter((b) => b.files && b.files.length > 0);
  const allFiles = active.flatMap((b) => b.files || []);
  
  // SAFETY FIX: Check each file exists before reading its name
  const imageCount = allFiles.filter((f) => {
    if (!f || !f.name) return false;
    const ext = f.name.split('.').pop()?.toLowerCase();
    return ['png', 'jpg', 'jpeg', 'webp', 'bmp', 'tif', 'tiff'].includes(ext);
  }).length;

  const submit = async (e) => {
    e.preventDefault();
    if (!tenderId.trim()) return setError('Please enter a Tender ID.');
    if (!tenderFile) return setError('Please upload the Tender Document (PDF/Image).');
    if (!active.length) return setError('Upload at least one PDF or image document for a bidder.');
    
    setError('');
    setLoading(true);
    const fd = new FormData();
    const assignments = [];
    active.forEach((b, bi) => b.files.forEach((f) => { fd.append('files', f); assignments.push(bi); }));
    
    fd.append('tender_id', tenderId.trim());
    fd.append('tender_file', tenderFile);
    fd.append('bidder_labels', JSON.stringify(active.map((b) => b.label.trim())));
    fd.append('file_bidders', JSON.stringify(assignments));

    try {
      onComplete(await api.analyze(fd));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-6 max-w-5xl">
      <div>
        <h1 className="text-xl font-bold">New Tender Analysis</h1>
        <p className="text-sm text-slate-500">
          Upload the Tender Document. The AI will read it to learn the rules, then verify the uploaded bidder documents against them.
        </p>
      </div>

      <Card title="Tender details">
        <div className="grid md:grid-cols-2 gap-6">
          <div>
            <label className="block text-sm font-medium mb-1" htmlFor="tid">Tender ID</label>
            <input id="tid" value={tenderId} onChange={(e) => setTenderId(e.target.value)} required
              placeholder="e.g. GEM/2026/B/1234567"
              className="w-full border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500" />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Tender Document (PDF/Image) <span className="text-red-500">*</span></label>
            <input ref={tenderInputRef} type="file" accept={ACCEPT_ATTRIBUTE} onChange={handleTenderFile} className="hidden" id="tender-upload" />
            
            {!tenderFile ? (
              <label htmlFor="tender-upload" className="cursor-pointer flex items-center justify-center w-full border-2 border-dashed border-slate-300 rounded-lg px-3 py-4 text-sm text-slate-500 hover:bg-slate-50 transition">
                📄 Click to upload the Tender PDF
              </label>
            ) : (
              <div className="flex items-center justify-between bg-blue-50 border border-blue-200 rounded-lg px-3 py-2">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="text-lg">📄</span>
                  <span className="text-sm font-medium text-blue-900 truncate" title={tenderFile.name}>{tenderFile.name}</span>
                  <span className="text-xs text-blue-600">({formatBytes(tenderFile.size)})</span>
                </div>
                <button type="button" onClick={() => { setTenderFile(null); if(tenderInputRef.current) tenderInputRef.current.value = ''; }} className="text-red-500 hover:text-red-700 text-sm font-medium">Remove</button>
              </div>
            )}
          </div>
        </div>
      </Card>

      {bidders.map((b, i) => (
        <Card key={b.id} title={`Bidder ${i + 1}`}
          action={bidders.length > 1 && (
            <button type="button" onClick={() => removeBidder(b.id)} className="text-xs text-red-600 hover:text-red-800 font-medium">Remove bidder</button>
          )}>
          <div className="grid md:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium mb-1">Bidder name <span className="text-slate-400 font-normal">(optional)</span></label>
              <input value={b.label} onChange={(e) => update(b.id, { label: e.target.value })} placeholder="e.g. Sunrise Industrial Supplies"
                className="w-full border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500" />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Bidder Documents</label>
              <input ref={(el) => (inputs.current[b.id] = el)} type="file" multiple accept={ACCEPT_ATTRIBUTE}
                onChange={(e) => addFiles(b.id, e.target.files)}
                className="w-full border rounded-lg px-3 py-2 text-sm file:mr-4 file:py-1 file:px-3 file:rounded-md file:border-0 file:bg-blue-50 file:text-blue-700 font-medium" />
            </div>
          </div>
          {b.files.length > 0 && (
            <div className="mt-3 border rounded-lg bg-slate-50 p-3">
              <div className="flex justify-between items-center mb-2">
                <p className="text-sm font-semibold">{b.files.length} document{b.files.length > 1 ? 's' : ''}</p>
                <button type="button" onClick={() => update(b.id, { files: [] })} className="text-xs text-red-600 hover:text-red-800 font-medium">Clear</button>
              </div>
              <div className="grid sm:grid-cols-2 gap-2 max-h-48 overflow-y-auto">
                {b.files.map((f, idx) => (
                  <div key={`${f.name}-${f.lastModified}-${idx}`} className="flex items-center gap-2 bg-white border rounded-md p-2">
                    <span className="text-lg">{getFileIcon(f.name)}</span>
                    <div className="min-w-0 flex-1">
                      <p className="text-xs font-medium truncate" title={f.name}>{f.name}</p>
                      <p className="text-[10px] text-slate-400">{formatBytes(f.size)}</p>
                    </div>
                    <button type="button" onClick={() => removeFile(b.id, idx)} className="text-slate-400 hover:text-red-600 text-sm" title="Remove file">✕</button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
      ))}

      <button type="button" className={btnGhost} onClick={() => setBidders((bs) => [...bs, newBidder()])}>＋ Add another bidder</button>

      {notice && <div className="bg-amber-50 border border-amber-200 text-amber-800 text-xs rounded-lg p-3">{notice}</div>}
      <ErrorBanner>{error}</ErrorBanner>

      <div className="flex items-center gap-4 flex-wrap">
        <button type="submit" disabled={loading || !allFiles.length || !tenderFile} className={`${btnPrimary} px-6 py-2.5`}>
          {loading ? '🔍 Reading Tender & Verifying Bids…' : '🚀 Run Verification & Comparison'}
        </button>
        <p className="text-xs text-slate-500">
          {active.length} bidder{active.length !== 1 ? 's' : ''} · {allFiles.length} document{allFiles.length !== 1 ? 's' : ''} ({allFiles.length - imageCount} PDF, {imageCount} image)
        </p>
      </div>
      {loading && (
        <p className="text-xs text-slate-500">
          Step 1: Extracting tender requirements → Step 2: Reading bidder documents → Step 3: Registry check → Step 4: Scoring & Comparing. Please keep this page open.
        </p>
      )}
    </form>
  );
}