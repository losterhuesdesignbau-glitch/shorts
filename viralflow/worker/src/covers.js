import { HttpError, json } from './util.js';

const KEY = 'dashboard-assets/miitown/series-cover-v1.jpg';
const MAX_BYTES = 2_000_000;
const WIDTH = 1080;
const HEIGHT = 1920;
const UNSTORED = 'Noch keine MiiTown-Vorlage gespeichert';

// Enforce the profile before storing any user-supplied bytes. Browser renders and
// re-encodes the source to a standard 1080 × 1920 baseline/extended/progressive JPEG.
function portraitJpeg(data) {
  if (data.length < 24 || data[0] !== 0xff || data[1] !== 0xd8 ||
      data.at(-2) !== 0xff || data.at(-1) !== 0xd9) return false;
  const u16 = i => data[i] * 256 + data[i + 1];
  let shape = false;
  for (let i = 2; i + 4 < data.length;) {
    if (data[i++] !== 0xff) return false;
    while (data[i] === 0xff) i++;
    const marker = data[i++];
    if (!(marker >= 0xc0 && marker <= 0xfe) || marker === 0xd8 || marker === 0xd9 ||
        (marker >= 0xd0 && marker <= 0xd7)) return false;
    const length = u16(i);
    if (!Number.isInteger(length) || length < 2 || i + length > data.length - 2) return false;
    if ([0xc0, 0xc1, 0xc2].includes(marker)) {
      if (shape || length < 11 || data[i + 2] !== 8 || u16(i + 3) !== HEIGHT ||
          u16(i + 5) !== WIDTH || data[i + 7] !== 3 || length !== 17) return false;
      shape = true;
    }
    if (marker === 0xda) return shape && length >= 8 && i + length < data.length - 2;
    i += length;
  }
  return false;
}

async function coverBytes(req) {
  if (req.headers.get('content-type') !== 'image/jpeg' || req.headers.has('content-encoding')) {
    throw new HttpError(415, 'Bitte ein JPEG im Hochformat verwenden');
  }
  const header = req.headers.get('content-length');
  const expected = header === null ? null : Number(header);
  if (expected !== null && (!Number.isInteger(expected) || expected < 1 || expected > MAX_BYTES)) {
    throw new HttpError(413, 'Die Vorlage darf maximal 2 MB groß sein');
  }
  const reader = req.body?.getReader();
  if (!reader) throw new HttpError(400, 'Vorlage fehlt');
  const chunks = [];
  let length = 0;
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      length += value.byteLength;
      if (length > MAX_BYTES || (expected !== null && length > expected)) {
        await reader.cancel();
        throw new HttpError(413, 'Die Vorlage darf maximal 2 MB groß sein');
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  if (expected !== null && length !== expected) throw new HttpError(400, 'Unvollständige Vorlage');
  const bytes = new Uint8Array(length);
  let offset = 0;
  for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.length; }
  if (!portraitJpeg(bytes)) throw new HttpError(400, 'Die Vorlage muss ein gültiges JPEG mit 1080 × 1920 Pixeln sein');
  return bytes;
}

// Invoked only inside the dashboard's session-authenticated, CSRF-checked /api block.
export async function coverDashboard(env, req, url) {
  if (req.method === 'GET') {
    const object = await env.VIDEOS.get(KEY);
    if (!object) throw new HttpError(404, UNSTORED);
    return new Response(object.body, { headers: {
      'content-type': 'image/jpeg', 'cache-control': 'private, no-store', 'cross-origin-resource-policy': 'same-origin',
    } });
  }
  if (req.method !== 'PUT') throw new HttpError(405, 'Methode nicht erlaubt');
  if (req.headers.get('origin') !== url.origin) throw new HttpError(403, 'Ursprung nicht erlaubt');
  const bytes = await coverBytes(req);
  await env.VIDEOS.put(KEY, bytes, { httpMetadata: { contentType: 'image/jpeg', cacheControl: 'private, no-store' } });
  return json({ ok: true }, 200, { 'cache-control': 'private, no-store' });
}
