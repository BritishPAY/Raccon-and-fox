// Deep-learning models from the coursework (folder dl/), running in the browser.
//  N.1 sign recognition: 1D-CNN over 32 frames × 64 features → one of 25 ASL signs.
//  N.2 frame restoration: 1D conv autoencoder over a 16-frame window → erased frames.
// The preprocessing below repeats dl/src/data.py and dl/src/restore.py step by step,
// so the browser feeds the networks exactly what they were trained on
// (tests/dl.test.mjs compares it with the Python code).

const ORT_VERSION = '1.31.1';
const ORT_DIR = `https://cdn.jsdelivr.net/npm/onnxruntime-web@${ORT_VERSION}/dist/`;
export const MODEL_A = 'dl/results/A/signify_model.onnx';
export const SPEC_A = 'dl/results/A/signify_model.json';
export const MODEL_B = 'dl/results/B/signify_restore.onnx';
export const SAMPLES = 'dl/results/A/test_samples.json'; // recordings of the 4 test participants (Kaggle)

export const FRAMES = 32;      // config.json → frames
export const MIN_HAND = 4;     // config.json → min_hand_frames
export const WINDOW = 16;      // config_restore.json → window
export const NOSE = 1, EYE_R = 33, EYE_L = 263; // face mesh points used for place and size

// MediaPipe gives x as a share of the frame WIDTH and y as a share of its HEIGHT (z is on the
// x scale). The training videos (PopSign, Pixel 4A selfie camera, 1944×2592) are portrait 3:4,
// a webcam is usually landscape 4:3, so the same hand would look 1.8× wider in webcam numbers.
// Rescale x and z as if the frame had the training videos' proportions; y stays as it is.
export const DATASET_ASPECT = 1944 / 2592;
export function toDatasetFrame(points, width, height) {
  const k = width && height ? width / height / DATASET_ASPECT : 1;
  return points.map((p) => [p.x * k, p.y, p.z * k]);
}

// ---------- small numeric helpers (float math, like numpy) ----------
const norm3 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const norm2 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const clip = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
// numpy.rint: round half to even
export const rint = (x) => { const f = Math.floor(x), d = x - f; return d > 0.5 ? f + 1 : d < 0.5 ? f : (f % 2 === 0 ? f : f + 1); };

// numpy.interp over frame indices: fill frames where ok[i] is false from the nearest known frames.
function interpFrames(rows, ok) {
  const idx = ok.map((v, i) => (v ? i : -1)).filter((i) => i >= 0);
  if (!idx.length) return null;
  return rows.map((r, i) => {
    if (ok[i]) return r;
    if (i <= idx[0]) return rows[idx[0]];
    if (i >= idx[idx.length - 1]) return rows[idx[idx.length - 1]];
    let k = 0; while (idx[k + 1] < i) k++;
    const a = idx[k], b = idx[k + 1], w = (i - a) / (b - a);
    return rows[a].map((p, j) => p.map((v, c) => v * (1 - w) + rows[b][j][c] * w));
  });
}

// ---------- N.1: features of one recorded sign ----------
// frames: [{ hand: 21×[x,y,z] | null, face: [nose, eyeR, eyeL] each [x,y,z] | null }]
// coordinates as MediaPipe gives them (0..1 of the video frame, not mirrored).
// mirror: true for the signer's LEFT hand (the model expects a right hand).
// Returns a Float32Array(FRAMES*64) or null if the hand was seen in fewer than MIN_HAND frames.
export function signFeatures(frames, { mirror = false } = {}) {
  let hand = frames.map((f) => f.hand);
  let face = frames.map((f) => f.face);
  let present = hand.map(Boolean);
  if (present.filter(Boolean).length < MIN_HAND) return null;
  if (mirror) {
    hand = hand.map((h) => h && h.map(([x, y, z]) => [1 - x, y, z]));
    face = face.map((f) => f && [f[0], f[2], f[1]].map(([x, y, z]) => [1 - x, y, z])); // eyes swap sides
  }
  const first = present.indexOf(true), last = present.lastIndexOf(true);
  hand = hand.slice(first, last + 1); face = face.slice(first, last + 1); present = present.slice(first, last + 1);
  hand = interpFrames(hand, present);
  const faceOk = face.map(Boolean);
  const hasFace = faceOk.some(Boolean);
  face = hasFace ? interpFrames(face, faceOk) : null;

  const D = 64, L = hand.length;
  const feats = hand.map((h, t) => {
    const wrist = h[0];
    const scale = norm3(h[9], wrist) + 1e-6;
    const row = new Array(D).fill(0);
    for (let p = 1; p <= 20; p++) for (let c = 0; c < 3; c++) row[(p - 1) * 3 + c] = (h[p][c] - wrist[c]) / scale;
    if (hasFace) {
      const [nose, er, el] = face[t];
      const eye = norm2(er, el) + 1e-6;
      row[60] = clip((wrist[0] - nose[0]) / eye, -10, 10);
      row[61] = clip((wrist[1] - nose[1]) / eye, -10, 10);
      row[62] = clip(scale / eye, 0, 10);
    }
    row[63] = present[t] ? 1 : 0;
    return row;
  });
  // resample to FRAMES (dl/src/data.py → resample)
  const out = new Float32Array(FRAMES * D);
  for (let i = 0; i < FRAMES; i++) {
    const pos = L === 1 ? 0 : (i * (L - 1)) / (FRAMES - 1);
    const lo = Math.floor(pos), hi = Math.min(lo + 1, L - 1), w = pos - lo;
    for (let j = 0; j < D - 1; j++) out[i * D + j] = feats[lo][j] * (1 - w) + feats[hi][j] * w;
    out[i * D + D - 1] = feats[rint(pos)][D - 1];
  }
  return out;
}

// ---------- N.2: one 16-frame window with a gap ----------
// win: WINDOW×21×[x,y,z] (hand seen in every frame), mask: WINDOW booleans, true = erased.
// Returns normalized truth X, straight-line fill Xi and the network input (all WINDOW×64 flat).
export function restoreInputs(win, mask) {
  const T = win.length, D = 63;
  const known = mask.map((m) => !m);
  const nk = known.filter(Boolean).length;
  const center = [0, 1, 2].map((c) => win.reduce((s, h, t) => s + (known[t] ? h[0][c] : 0), 0) / nk);
  const palms = win.filter((_, t) => known[t]).map((h) => norm3(h[9], h[0])).sort((a, b) => a - b);
  const m = palms.length >> 1;
  const scale = (palms.length % 2 ? palms[m] : (palms[m - 1] + palms[m]) / 2) + 1e-6;
  const X = win.map((h) => h.flatMap((p) => p.map((v, c) => (v - center[c]) / scale)));
  // one interior gap: straight line between the frames on both sides
  const s = mask.indexOf(true), L = mask.filter(Boolean).length;
  const Xi = X.map((row, t) => {
    if (!mask[t]) return row;
    const w = (t - (s - 1)) / (L + 1);
    return row.map((_, j) => X[s - 1][j] * (1 - w) + X[s + L][j] * w);
  });
  const input = new Float32Array(T * (D + 1));
  Xi.forEach((row, t) => { row.forEach((v, j) => (input[t * (D + 1) + j] = v)); input[t * (D + 1) + D] = mask[t] ? 1 : 0; });
  return { X, Xi, input, scale, center };
}

// Mean absolute error over the erased frames, in palm lengths (dl/src/restore.py → mae_masked)
export function maskedMae(pred, truth, mask) {
  let s = 0, n = 0;
  pred.forEach((row, t) => { if (!mask[t]) return; s += row.reduce((a, v, j) => a + Math.abs(v - truth[t][j]), 0) / row.length; n++; });
  return n ? s / n : 0;
}

export const gapMask = (L, T = WINDOW) => { const s = Math.floor((T - L) / 2); return Array.from({ length: T }, (_, t) => t >= s && t < s + L); };

export const softmax = (logits) => { const mx = Math.max(...logits), e = logits.map((v) => Math.exp(v - mx)), z = e.reduce((a, b) => a + b, 0); return e.map((v) => v / z); };

// ---------- ONNX Runtime (loaded on demand from the CDN) ----------
let ortP = null;
export function loadOrt(url = `${ORT_DIR}ort.wasm.min.mjs`) {
  return (ortP ??= import(url).then((ort) => {
    ort.env.wasm.wasmPaths = ORT_DIR;
    ort.env.wasm.numThreads = 1; // GitHub Pages is not cross-origin isolated
    return ort;
  }).catch((e) => { ortP = null; throw e; }));
}

const sessions = {};
async function session(path) {
  const ort = await loadOrt();
  return (sessions[path] ??= ort.InferenceSession.create(path, { executionProviders: ['wasm'] }).catch((e) => { delete sessions[path]; throw e; }));
}

let specP = null;
export const loadSpec = () => (specP ??= fetch(SPEC_A).then((r) => r.json()).catch((e) => { specP = null; throw e; }));

// → [{ sign, p }] sorted, all 25 classes
export async function recognize(features) {
  const [ort, s, spec] = await Promise.all([loadOrt(), session(MODEL_A), loadSpec()]);
  const out = await s.run({ features: new ort.Tensor('float32', features, [1, FRAMES, 64]) });
  const p = softmax(Array.from(out.logits.data));
  return spec.classes.map((sign, i) => ({ sign, p: p[i] })).sort((a, b) => b.p - a.p);
}

// → restored WINDOW×63 (normalized, like X)
export async function restore(input) {
  const [ort, s] = await Promise.all([loadOrt(), session(MODEL_B)]);
  const out = await s.run({ window: new ort.Tensor('float32', input, [1, WINDOW, 64]) });
  const d = out.restored.data, D = 63;
  return Array.from({ length: WINDOW }, (_, t) => Array.from(d.slice(t * D, (t + 1) * D)));
}

// Test recordings: { records: [{ sign, participant, hand, frames: [{ h: 21×3 | null, f: 3×3 | null }] }] }
// Already in the training videos' coordinates (no webcam rescaling).
let samplesP = null;
export const loadSamples = () => (samplesP ??= fetch(SAMPLES).then((r) => (r.ok ? r.json() : null)).catch(() => null));
export const sampleFeatures = (rec) => signFeatures(rec.frames.map((x) => ({ hand: x.h, face: x.f })), { mirror: rec.hand === 'left_hand' });

// Preload both models (e.g. when the page opens), so the first answer is quick.
export const warmUp = () => Promise.all([session(MODEL_A), session(MODEL_B), loadSpec()]);
