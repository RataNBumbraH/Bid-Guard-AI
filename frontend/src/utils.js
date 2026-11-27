export const ACCEPTED_TYPES = ['.pdf', '.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tif', '.tiff'];
export const ACCEPT_ATTRIBUTE = ACCEPTED_TYPES.join(',');
const IMAGE_EXT = ['png', 'jpg', 'jpeg', 'webp', 'bmp', 'tif', 'tiff'];

export const extOf = (name) => name.split('.').pop()?.toLowerCase() || '';
export const isImage = (name) => IMAGE_EXT.includes(extOf(name));
export const isAccepted = (name) => ACCEPTED_TYPES.includes(`.${extOf(name)}`);
export const getFileIcon = (name) => (extOf(name) === 'pdf' ? '📄' : isImage(name) ? '🖼️' : '📎');

export function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatDateTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? '—'
    : d.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
}

export function downloadText(filename, text) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = filename.replace(/[/\\?%*:|"<>]/g, '_');
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
