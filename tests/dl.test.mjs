// Run: node tests/dl.test.mjs — the browser preprocessing for the coursework networks (js/dl.js)
// gives the same numbers as the Python code in dl/src (reference: tests/dl_fixture.json,
// made by `python -m tests.make_web_fixture` in dl/). If onnxruntime-web is installed
// (npm i onnxruntime-web), the ONNX outputs are compared too.
import { readFileSync } from 'node:fs';
import { signFeatures, restoreInputs, maskedMae, gapMask, rint, softmax, toDatasetFrame } from '../js/dl.js';

const fx = JSON.parse(readFileSync(new URL('./dl_fixture.json', import.meta.url)));
let fail = 0;
const check = (name, ok, extra = '') => { console.log(`${ok ? '✓' : '✗'} ${name}${extra ? ' · ' + extra : ''}`); if (!ok) fail++; };
const maxDiff = (a, b) => a.reduce((m, v, i) => Math.max(m, Math.abs(v - b[i])), 0);
const flat = (x) => x.flat(Infinity);

check('rint rounds half to even like numpy', [0.5, 1.5, 2.5, 2.4, 2.6].map(rint).join() === '0,2,2,2,3');
check('gap mask: 6 erased frames in the middle of 16', gapMask(6).map(Number).join('') === '0000011111100000');
{ // a 640×480 webcam frame is rescaled to the 3:4 portrait proportions of the training videos
  const [q] = toDatasetFrame([{ x: 0.3, y: 0.5, z: -0.1 }], 640, 480), k = (640 / 480) / (1944 / 2592);
  check('webcam 4:3 → training 3:4: x and z ×1.78, y unchanged', Math.abs(q[0] - 0.3 * k) < 1e-12 && q[1] === 0.5 && Math.abs(q[2] + 0.1 * k) < 1e-12 && Math.abs(k - 16 / 9) < 1e-12);
  const [r] = toDatasetFrame([{ x: 0.3, y: 0.5, z: 0 }], 1944, 2592);
  check('a portrait 3:4 frame is left as it is', Math.abs(r[0] - 0.3) < 1e-12);
}
check('softmax sums to 1', Math.abs(softmax([1, 2, 3]).reduce((a, b) => a + b) - 1) < 1e-12);

const toFrames = (c) => c.frames.map((f) => ({ hand: f.hand, face: f.face }));
for (const c of fx.cases) {
  const f = signFeatures(toFrames(c), { mirror: c.mirror });
  const d = maxDiff(Array.from(f), flat(c.features));
  check(`N.1 features = Python, record ${c.sequence_id}${c.mirror ? ' (left hand)' : ''}`, d < 1e-4, `max diff ${d.toExponential(1)}`);
}
check('N.1 too few hand frames → no answer', signFeatures([{ hand: null, face: null }, { hand: fx.cases[0].frames.find((x) => x.hand).hand, face: null }]) === null);

const withWin = fx.cases.filter((c) => c.window);
for (const c of withWin) {
  const { X, Xi } = restoreInputs(c.window.hand, c.window.mask);
  const dx = maxDiff(flat(X), flat(c.window.X)), di = maxDiff(flat(Xi), flat(c.window.Xi));
  check(`N.2 normalization = Python, record ${c.sequence_id}`, dx < 1e-4, `max diff ${dx.toExponential(1)}`);
  check(`N.2 straight-line fill = Python, record ${c.sequence_id}`, di < 1e-4, `max diff ${di.toExponential(1)}`);
  check('N.2 known frames are not changed by the line', c.window.mask.every((m, t) => m || maxDiff(Xi[t], X[t]) === 0));
  check('N.2 error is 0 when the prediction is the truth', maskedMae(X, X, c.window.mask) === 0);
}

// Optional: the ONNX models themselves, with the same runtime the page uses
let ort = null;
try { ort = await import('onnxruntime-web'); } catch { /* not installed: skip */ }
if (ort) {
  ort.env.wasm.numThreads = 1;
  const read = (p) => readFileSync(new URL('../' + p, import.meta.url));
  const sa = await ort.InferenceSession.create(read('dl/results/A/signify_model.onnx'));
  const sb = await ort.InferenceSession.create(read('dl/results/B/signify_restore.onnx'));
  for (const c of fx.cases) {
    const x = signFeatures(toFrames(c), { mirror: c.mirror });
    const out = (await sa.run({ features: new ort.Tensor('float32', x, [1, 32, 64]) })).logits.data;
    const d = maxDiff(Array.from(out), c.logits);
    check(`N.1 ONNX in JS = Python, record ${c.sequence_id}`, d < 1e-3, `max diff ${d.toExponential(1)}`);
  }
  for (const c of withWin) {
    const { input } = restoreInputs(c.window.hand, c.window.mask);
    const out = (await sb.run({ window: new ort.Tensor('float32', input, [1, 16, 64]) })).restored.data;
    const d = maxDiff(Array.from(out), flat(c.window.restored));
    check(`N.2 ONNX in JS = Python, record ${c.sequence_id}`, d < 1e-3, `max diff ${d.toExponential(1)}`);
  }
} else console.log('· onnxruntime-web not installed: ONNX comparison skipped');

console.log(fail ? `${fail} failing` : 'All deep-learning checks pass');
process.exit(fail ? 1 : 0);
