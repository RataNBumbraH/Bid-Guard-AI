export const API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

async function request(path, options) {
  let res;
  try {
    res = await fetch(`${API_URL}${path}`, options);
  } catch {
    throw new Error(
      'Unable to connect to the BidGuard AI backend. Make sure FastAPI is running on port 8000.'
    );
  }
  let data = null;
  try {
    data = await res.json();
  } catch {
    /* non-JSON body */
  }
  if (!res.ok) {
    const detail = data?.detail;
    throw new Error(
      typeof detail === 'string' ? detail : detail ? JSON.stringify(detail) : `Request failed (${res.status})`
    );
  }
  return data;
}

const json = (method, body) => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
});

export const api = {
  health: () => request('/health'),
  stats: (days = 14) => request(`/dashboard/stats?days=${days}`),
  analyses: (limit = 10) => request(`/analyses?limit=${limit}`),
  analysis: (id) => request(`/analyses/${id}`),
  history: (limit = 200) => request(`/audit-history?limit=${limit}`),
  analyze: (formData) => request('/analyze-tender', { method: 'POST', body: formData }),
  registry: (q = '') => request(`/registry?q=${encodeURIComponent(q)}`),
  addRegistry: (record) => request('/registry', json('POST', record)),
  deleteRegistry: (id) => request(`/registry/${id}`, { method: 'DELETE' }),
  seedDemo: () => request('/registry/seed-demo', { method: 'POST' }),
  deleteAnalysis: (id) => request(`/analyses/${id}`, { method: 'DELETE' }),
};
