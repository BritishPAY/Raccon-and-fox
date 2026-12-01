// Page #/ai: the two deep-learning coursework models, live in the browser.
// N.1 (Мусанап Айдемир): which of 25 ASL signs was shown — 1D-CNN.
// N.2 (Рогова Ксения): fill frames where the hand was lost — conv autoencoder vs a straight line.
// Text is in Russian (for the defense) with an English switch; the rest of the site keeps EN/ES.
import { camera } from './camera.js';
import { signFeatures, recognize, restoreInputs, restore, maskedMae, gapMask, warmUp, toDatasetFrame, loadSamples, sampleFeatures, WINDOW, NOSE, EYE_R, EYE_L } from './dl.js';
import { $, esc } from './ui.js';
import { DL_SIGNS, DL_BY_ID, videoUrl } from './dlsigns.js';
import { WORDS } from './words.js';

const REPO = 'https://github.com/BritishPAY/raccon-and-fox';
const PALM_MM = 90; // palm length (wrist → middle-finger knuckle) of an adult, about 9 cm


const TXT = {
  ru: {
    eyebrow: 'Глубокое обучение', title: 'Нейросети внутри Signify',
    lead: 'Две нейросети из наших курсовых работают прямо на этой странице, в браузере. Видео никуда не отправляется.',
    chain: ['Камера', 'MediaPipe находит 21 точку руки', 'N.2 · дорисовать потерянные кадры', 'N.1 · узнать жест', 'Подсказка родителю'],
    chainNote: 'MediaPipe — готовая модель Google, мы её не обучали. Две средние ступени — наши нейросети.',
    camOff: 'Камера выключена', camOn: 'Включить камеру', camLoading: 'Включаем камеру и MediaPipe…', camErr: 'Камера недоступна: разрешите доступ в адресной строке и обновите страницу.',
    models: { loading: 'Нейросети загружаются…', ready: 'Обе нейросети загружены: 0,7 МБ и 0,9 МБ', err: 'Не удалось загрузить нейросети. Проверьте интернет и обновите страницу.' },
    tabA: 'N.1 · Какой это жест?', tabB: 'N.2 · Где была рука?',
    aWho: 'Работа Мусанапа Айдемира', aSub: 'Покажите один из 25 жестов. Нейросеть 1D-CNN смотрит на 32 кадра: форму кисти, место руки относительно лица и движение.',
    pick: '1. Выберите жест', howTitle: 'Как показать', two: 'Это жест двумя руками. Модель смотрит только на ведущую руку, поэтому достаточно правильно показать её движение.', video: 'Видео с живым человеком ↗', place: 'Жёлтый кружок на анимации — место, куда идёт рука.',
    orTest: 'Или проверьте модель на записи этого жеста от человека, которого она не видела при обучении (тестовые участники, носители языка):', rec: 'Запись участника {p}', fromTest: 'Запись тестового участника {p}: носитель языка, модель его не видела.',
    allTitle: 'Проверка на всех тестовых записях', allGo: 'Распознать все {n} записей', allRes: 'Верно {k} из {n}', allErr: 'Ошибки', allNote: 'Это те же 4 человека, на которых посчитан итоговый результат курсовой.',
    show: '2. Покажите его в камеру', showTip: 'Сядьте так, чтобы в кадре были голова и грудь, показывайте правой рукой. После отсчёта сделайте жест один раз в обычном темпе и опустите руку.',
    aGo: 'Показать «{s}»', hit: '✓ Модель узнала жест', miss: 'Модель увидела другой жест', want: 'Для «{s}» модель дала {p}%.', aReady: 'Приготовьтесь: {n}', aRec: 'Показывайте жест…', aThink: 'Нейросеть думает…',
    aNoHand: 'Рука почти не была видна. Держите руку и лицо в кадре и попробуйте ещё раз.',
    aNoFace: 'Лицо не было видно — место жеста не учтено, ответ может быть хуже.',
    hand: 'Рука', auto: 'авто', right: 'правая', left: 'левая', sawLeft: 'левая — отразили зеркально, как при обучении', sawRight: 'правая',
    top: 'Нейросеть считает, что это', others: 'Другие варианты',
    aModel: 'Модель: 1D-CNN, 180 тыс. параметров. На тесте (4 человека, которых модель не видела) узнаёт верно 88–89 % жестов.',
    aWarn: 'Обучена на видео со смартфонов; с веб-камерой и в другом освещении может ошибаться чаще.',
    bWho: 'Работа Роговой Ксении', bSub: 'Записываем 16 кадров руки, сами стираем середину и сравниваем, как её дорисовывают прямая линия и нейросеть, с тем, что было на самом деле.',
    gap: 'Стереть', frames: 'кадров', bGo: 'Записать 16 кадров', bRec: 'Двигайте рукой в кадре…', bLost: 'Рука пропала — начинаем заново', bTimeout: 'Руку не удалось увидеть 16 кадров подряд. Держите руку в кадре и попробуйте ещё раз.',
    bTruth: 'как было', bLine: 'прямая линия', bNet: 'нейросеть', bErased: 'стёрто',
    bErr: 'Ошибка на стёртых кадрах', mm: 'мм', palm: 'длины ладони',
    bPlot: 'Высота кончика указательного пальца по кадрам',
    bNote: 'Как и в курсовой, на большинстве записей прямая и нейросеть почти совпадают: по краям пропуска не видно, когда именно двигалась рука.',
    bAgain: 'Можно переключить длину пропуска — пересчитаем на той же записи.',
    resTitle: 'Результаты на тесте', resSub: 'Итоговая проверка на 4 людях, которых модели ни разу не видели. Цифры загружены из файлов результатов в репозитории.',
    resA: 'N.1 · распознавание 25 жестов', resB: 'N.2 · восстановление кадров',
    net: 'Нейросеть 1D-CNN', base: 'Простая модель (логистическая регрессия)', mf1: 'macro-F1, 1 — идеально',
    pval: 'разница не случайна: критерий Мак-Немара, p ≈ 0,003',
    gapN: 'Пропуск {n} {w}', lineL: 'прямая', netL: 'нейросеть',
    resBNote: 'Ответ отрицательный: нейросеть не точнее прямой линии. Средняя ошибка в длинах ладони.',
    figs: 'Графики из курсовых', codeTitle: 'Где посмотреть код',
    code: [
      ['dl/README.md', 'Описание обеих работ и как их запустить'],
      ['dl/src/models.py', 'Модели работы № 1: регрессия, GRU, 1D-CNN'],
      ['dl/src/restore.py', 'Автоэнкодер работы № 2'],
      ['dl/src/train.py', 'Обучение, ранняя остановка, выбор по валидации'],
      ['dl/results', 'Результаты: таблицы, графики, обученные модели ONNX'],
      ['js/dl.js', 'Как эта страница готовит данные и запускает нейросети'],
      ['tests/dl.test.mjs', 'Проверка: браузер считает то же, что Python'],
    ],
    data: 'Данные: открытый набор Kaggle «Google — Isolated Sign Language Recognition»',
  },
  en: {
    eyebrow: 'Deep learning', title: 'The neural networks inside Signify',
    lead: 'Two neural networks from our coursework run right on this page, in your browser. No video leaves your device.',
    chain: ['Camera', 'MediaPipe finds 21 hand points', 'N.2 · fill in lost frames', 'N.1 · recognize the sign', 'Coaching for the parent'],
    chainNote: 'MediaPipe is a ready-made Google model; we did not train it. The two middle steps are our networks.',
    camOff: 'Camera is off', camOn: 'Turn on camera', camLoading: 'Starting the camera and MediaPipe…', camErr: 'Camera unavailable: allow access in the address bar and reload.',
    models: { loading: 'Loading the networks…', ready: 'Both networks loaded: 0.7 MB and 0.9 MB', err: 'Could not load the networks. Check your connection and reload.' },
    tabA: 'N.1 · Which sign?', tabB: 'N.2 · Where was the hand?',
    aWho: 'Coursework by Musanap Aidemir', aSub: 'Show one of 25 signs. The 1D-CNN looks at 32 frames: handshape, where the hand is relative to the face, and movement.',
    pick: '1. Pick a sign', howTitle: 'How to show', two: 'This sign uses two hands. The model only looks at the dominant hand, so showing its movement right is enough.', video: 'Video with a real signer ↗', place: 'The yellow circle in the animation is where the hand goes.',
    orTest: 'Or test the model on a recording of this sign by someone it never saw in training (test participants, native signers):', rec: 'Participant {p}', fromTest: 'Recording of test participant {p}: a native signer the model never saw.',
    allTitle: 'Check on all test recordings', allGo: 'Recognize all {n} recordings', allRes: '{k} of {n} correct', allErr: 'Mistakes', allNote: 'The same 4 people the coursework result was measured on.',
    show: '2. Show it to the camera', showTip: 'Sit so your head and chest are in view and sign with your right hand. After the countdown, sign once at a normal pace, then lower your hand.',
    aGo: 'Show “{s}”', hit: '✓ The model recognized the sign', miss: 'The model saw a different sign', want: 'For “{s}” it gave {p}%.', aReady: 'Get ready: {n}', aRec: 'Sign now…', aThink: 'Thinking…',
    aNoHand: 'The hand was barely visible. Keep your hand and face in view and try again.',
    aNoFace: 'Your face was not visible, so the place of the sign was not used; the answer may be worse.',
    hand: 'Hand', auto: 'auto', right: 'right', left: 'left', sawLeft: 'left — mirrored, as in training', sawRight: 'right',
    top: 'The network thinks this is', others: 'Other options',
    aModel: 'Model: 1D-CNN, 180k parameters. On the test set (4 people it never saw) it recognizes 88–89% of signs.',
    aWarn: 'Trained on smartphone videos; with a webcam and different lighting it may make more mistakes.',
    bWho: 'Coursework by Ksenia Rogova', bSub: 'We record 16 frames of your hand, erase the middle ourselves and compare how a straight line and the network fill it in with what really happened.',
    gap: 'Erase', frames: 'frames', bGo: 'Record 16 frames', bRec: 'Move your hand in view…', bLost: 'Hand lost — starting over', bTimeout: 'Could not see the hand for 16 frames in a row. Keep it in view and try again.',
    bTruth: 'truth', bLine: 'straight line', bNet: 'network', bErased: 'erased',
    bErr: 'Error on the erased frames', mm: 'mm', palm: 'palm lengths',
    bPlot: 'Height of the index fingertip, frame by frame',
    bNote: 'As in the coursework, on most recordings the line and the network almost coincide: the edges of the gap do not show when the hand moved.',
    bAgain: 'Switch the gap length to recompute on the same recording.',
    resTitle: 'Test results', resSub: 'Final check on 4 people the models never saw. Numbers are loaded from the result files in the repository.',
    resA: 'N.1 · recognizing 25 signs', resB: 'N.2 · restoring frames',
    net: '1D-CNN network', base: 'Simple model (logistic regression)', mf1: 'macro-F1, 1 is perfect',
    pval: 'not by chance: McNemar test, p ≈ 0.003',
    gapN: 'Gap of {n} frames', lineL: 'line', netL: 'network',
    resBNote: 'Negative result: the network is not more accurate than a straight line. Mean error in palm lengths.',
    figs: 'Figures from the coursework', codeTitle: 'Where to see the code',
    code: [
      ['dl/README.md', 'Both projects and how to run them'],
      ['dl/src/models.py', 'Project 1 models: regression, GRU, 1D-CNN'],
      ['dl/src/restore.py', 'Project 2 autoencoder'],
      ['dl/src/train.py', 'Training, early stopping, selection on validation'],
      ['dl/results', 'Results: tables, figures, trained ONNX models'],
      ['js/dl.js', 'How this page prepares data and runs the networks'],
      ['tests/dl.test.mjs', 'Check: the browser computes the same as Python'],
    ],
    data: 'Data: Kaggle open dataset “Google — Isolated Sign Language Recognition”',
  },
};
const fmt = (s, v = {}) => s.replace(/\{(\w+)\}/g, (_, k) => v[k] ?? '');
const num = (x, d, lang) => (lang === 'ru' ? x.toFixed(d).replace('.', ',') : x.toFixed(d));

let lastPick = 'mom';
let lang = (() => { try { return localStorage.getItem('signify.ai.lang') || 'ru'; } catch { return 'ru'; } })();

export function viewAI(app) {
  const T = TXT[lang];
  app.innerHTML = `
  <div class="ai-head">
    <div><p class="eyebrow">${T.eyebrow}</p><h1 class="page-title">${T.title}</h1><p class="lead">${T.lead}</p></div>
    <div class="ai-lang" role="group">${['ru', 'en'].map((k) => `<button data-lang="${k}" class="${k === lang ? 'on' : ''}">${k.toUpperCase()}</button>`).join('')}</div>
  </div>
  <ol class="ai-chain">${T.chain.map((c, i) => `<li class="${i === 2 ? 'b' : i === 3 ? 'a' : i === 1 ? 'ready' : ''}">${esc(c)}</li>`).join('')}</ol>
  <p class="fine">${T.chainNote}</p>
  <div class="ai-main">
    <div class="stage">
      <div class="cam-box ai-cam"><div class="cam-msg"><div><p>${T.camOff}</p><button class="btn primary" id="ai-cam">${T.camOn}</button></div></div><div class="ai-count" hidden></div></div>
      <p class="fine ai-models">${T.models.loading}</p>
    </div>
    <div class="ai-panel">
      <div class="ai-tabs" role="tablist"><button data-tab="a" class="on">${T.tabA}</button><button data-tab="b">${T.tabB}</button></div>
      <section class="ai-card a" data-pane="a">
        <p class="eyebrow">${T.aWho}</p>
        <p>${T.aSub}</p>
        <h3 class="ai-sub">${T.pick}</h3>
        <div class="ai-pick">${DL_SIGNS.map((s) => `<button data-pick="${s.id}" title="${esc(s.en)}"><span>${s.emoji}</span><b>${esc(s.en)}</b>${lang === 'ru' ? `<small>${esc(s.ru)}</small>` : ''}</button>`).join('')}</div>
        <div class="ai-how" id="a-how"></div>
        <h3 class="ai-sub">${T.show}</h3>
        <p class="fine">${T.showTip}</p>
        <div class="ai-row"><button class="btn primary" id="a-go"></button>
          <label class="fine">${T.hand} <select id="a-hand"><option value="auto">${T.auto}</option><option value="right">${T.right}</option><option value="left">${T.left}</option></select></label></div>
        <div class="feedback" id="a-status" hidden></div>
        <div class="ai-tests" id="a-tests" hidden><p class="fine">${T.orTest}</p><div class="ai-row" id="a-test-btns"></div></div>
        <div id="a-result"></div>
        <div class="ai-all" id="a-all" hidden><h3 class="ai-sub">${T.allTitle}</h3><p class="fine">${T.allNote}</p><button class="btn ghost small" id="a-all-go"></button><div id="a-all-res"></div></div>
        <p class="fine">${T.aModel} ${T.aWarn}</p>
      </section>
      <section class="ai-card b" data-pane="b" hidden>
        <p class="eyebrow">${T.bWho}</p>
        <p>${T.bSub}</p>
        <div class="ai-row"><button class="btn primary" id="b-go">${T.bGo}</button>
          <span class="fine">${T.gap}</span><div class="ai-seg" id="b-gap">${[2, 6].map((n) => `<button data-gap="${n}" class="${n === 6 ? 'on' : ''}">${n}</button>`).join('')}</div><span class="fine">${T.frames}</span></div>
        <div class="feedback" id="b-status" hidden></div>
        <div id="b-result"></div>
      </section>
    </div>
  </div>
  <h2 class="section-title">${T.resTitle}</h2>
  <p class="muted">${T.resSub}</p>
  <div class="ai-res" id="ai-res"></div>
  <h2 class="section-title">${T.figs}</h2>
  <div class="ai-figs">
    <figure><img src="dl/results/A/figures/confusion_matrix.png" alt="" loading="lazy"><figcaption>N.1 · ${lang === 'ru' ? 'матрица ошибок на тесте: почти всё на диагонали' : 'test confusion matrix: almost everything on the diagonal'}</figcaption></figure>
    <figure><img src="dl/results/B/figures/gap_length_curve.png" alt="" loading="lazy"><figcaption>N.2 · ${lang === 'ru' ? 'ошибка растёт с длиной пропуска, две линии совпадают' : 'error grows with the gap; the two lines coincide'}</figcaption></figure>
    <figure class="wide"><img src="dl/results/A/figures/learning_curves.png" alt="" loading="lazy"><figcaption>N.1 · ${lang === 'ru' ? 'обучение 1D-CNN по эпохам, 3 запуска' : '1D-CNN training by epoch, 3 runs'}</figcaption></figure>
    <figure class="wide"><img src="dl/results/B/figures/example_best.png" alt="" loading="lazy"><figcaption>N.2 · ${lang === 'ru' ? 'пример восстановления стёртых кадров' : 'example of restored frames'}</figcaption></figure>
  </div>
  <h2 class="section-title">${T.codeTitle}</h2>
  <div class="ai-code">${T.code.map(([p, d]) => `<a href="${REPO}/${p.includes('.') ? 'blob' : 'tree'}/main/${p}" target="_blank" rel="noopener"><code>${p}</code><span>${d}</span></a>`).join('')}</div>
  <p class="fine">${T.data}: <a href="https://www.kaggle.com/competitions/asl-signs" target="_blank" rel="noopener">kaggle.com/competitions/asl-signs</a></p>`;

  const box = $('.ai-cam'), msg = $('.cam-msg', box), count = $('.ai-count', box), modelsEl = $('.ai-models');
  let rec = null, win = null, last = null, gapLen = 6, busy = false, started = false;

  // models: load in the background as soon as the page opens
  warmUp().then(() => (modelsEl.textContent = '✓ ' + T.models.ready), (e) => { console.error('[dl]', e); modelsEl.textContent = T.models.err; });
  renderResults(T);

  // came back to the page (or switched language) with the camera on: reuse it
  if (camera.running) { started = true; camera.mount(box); camera.enableFace(true); }
  const startCam = () => {
    if (started) return camera.start();
    started = true;
    camera.mount(box);
    return camera.start().then(() => camera.enableFace(true));
  };
  const unsub = camera.subscribe((ev) => {
    if (ev.type === 'status') {
      if (ev.status === 'ready') msg.hidden = true;
      else if (ev.status === 'loading' && started) { msg.hidden = false; msg.innerHTML = `<p>${T.camLoading}</p>`; }
      else if (ev.status === 'error') { msg.hidden = false; msg.innerHTML = `<p>${T.camErr}</p>`; }
      return;
    }
    if (ev.type === 'frame') {
      const vw = camera.video.videoWidth, vh = camera.video.videoHeight;
      const hand = ev.raw ? toDatasetFrame(ev.raw, vw, vh) : null;
      if (rec) rec.push({ hand, face: null, handed: ev.handed });
      if (win) {
        if (!hand) { if (win.frames.length) { win.frames = []; status('b', T.bLost); } return; }
        win.frames.push({ hand, handed: ev.handed });
        if (win.frames.length >= WINDOW) { const w = win; win = null; w.done(w.frames.slice(-WINDOW)); }
      }
    } else if (ev.type === 'face' && rec?.length && ev.landmarks) {
      const lm = ev.landmarks;
      rec[rec.length - 1].face = toDatasetFrame([lm[NOSE], lm[EYE_R], lm[EYE_L]], camera.video.videoWidth, camera.video.videoHeight);
    }
  });

  const status = (k, text, good = false) => { const el = $(`#${k}-status`); el.hidden = !text; el.textContent = text || ''; el.className = 'feedback' + (good ? ' good' : ''); };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  // the signer's left hand? MediaPipe assumes a mirrored image: on this video 'Right' = signer's left
  const isLeft = (frames, choice) => {
    if (choice !== 'auto') return choice === 'left';
    const lab = frames.filter((f) => f.hand && f.handed).map((f) => f.handed);
    return lab.length > 0 && lab.filter((x) => x === 'Right').length > lab.length / 2;
  };

  // ---------- N.1 ----------
  $('#a-go').onclick = async () => {
    if (busy) return;
    busy = true;
    try {
      await startCam();
      if (camera.status !== 'ready') return;
      count.hidden = false;
      for (const n of [3, 2, 1]) { count.textContent = n; status('a', fmt(T.aReady, { n })); await sleep(700); }
      count.textContent = '●'; count.classList.add('rec');
      status('a', T.aRec);
      rec = [];
      await sleep(2600);
      const frames = rec; rec = null;
      count.hidden = true; count.classList.remove('rec');
      const left = isLeft(frames, $('#a-hand').value);
      const feats = signFeatures(frames, { mirror: left });
      if (!feats) { status('a', T.aNoHand); $('#a-result').innerHTML = ''; return; }
      status('a', T.aThink);
      const res = await recognize(feats);
      window.__signifyLast = { target, frames: frames.length, handFrames: frames.filter((f) => f.hand).length, faceFrames: frames.filter((f) => f.face).length, left, size: feats[62], loc: [feats[60], feats[61]], top: res.slice(0, 3) };
      const sawFace = frames.some((f) => f.face && f.hand);
      status('a', '');
      showA(res, left, sawFace);
    } catch (e) { console.error('[dl]', e); status('a', T.models.err); } finally { busy = false; count.hidden = true; }
  };
  const showA = (res, left, sawFace, from = '') => {
    const [best, ...rest] = res;
    const ok = best.sign === target, want = res.find((r) => r.sign === target);
    $('#a-result').innerHTML = `
      <p class="ai-verdict ${ok ? 'ok' : 'no'}">${ok ? T.hit : T.miss}${ok ? '' : ` · ${fmt(T.want, { s: esc(target), p: Math.round(want.p * 100) })}`}</p>
      <div class="ai-answer ${ok ? 'ok' : ''}"><span class="fine">${T.top}</span><b>${DL_BY_ID[best.sign].emoji} ${esc(best.sign)}</b>${lang === 'ru' ? `<span class="ai-ru">${DL_BY_ID[best.sign].ru}</span>` : ''}<span class="ai-p">${Math.round(best.p * 100)}%</span></div>
      <p class="fine">${T.others}:</p>
      ${rest.slice(0, 4).map((r) => `<div class="score-row"><span>${esc(r.sign)}</span><div class="sbar"><i style="width:${(r.p * 100).toFixed(0)}%"></i></div><span>${Math.round(r.p * 100)}%</span></div>`).join('')}
      <p class="fine">${from ? from + ' · ' : ''}${T.hand}: ${left ? T.sawLeft : T.sawRight}${sawFace ? '' : ' · ' + T.aNoFace}</p>`;
  };

  // pick a sign → show how it is made
  let target = lastPick;
  const pick = (id) => {
    target = lastPick = id;
    const s = DL_BY_ID[id];
    document.querySelectorAll('[data-pick]').forEach((b) => b.classList.toggle('on', b.dataset.pick === id));
    $('#a-how').innerHTML = `
      <div class="ai-how-art"><sign-hand sign="${id}" lang="dl" size="190"></sign-hand></div>
      <div class="ai-how-text"><p class="fine">${T.howTitle}</p><h3>${s.emoji} ${esc(s.en)}${lang === 'ru' ? ` · ${esc(s.ru)}` : ''}</h3>
        <p>${esc(lang === 'ru' ? s.howRu : s.howEn)}</p>
        ${s.two ? `<p class="fine ai-two">✋✋ ${T.two}</p>` : ''}
        <p class="fine">${WORDS.dl[id].at ? T.place + ' ' : ''}<a href="${videoUrl(s)}" target="_blank" rel="noopener">${T.video}</a></p></div>`;
    $('#a-go').textContent = fmt(T.aGo, { s: s.en });
    $('#a-result').innerHTML = ''; status('a', '');
    showTests();
  };
  // test recordings of this sign (if the file is in the repository)
  let samples = null;
  const showTests = () => {
    const recs = (samples?.records || []).map((r, i) => ({ r, i })).filter(({ r }) => r.sign === target);
    $('#a-tests').hidden = !recs.length;
    $('#a-test-btns').innerHTML = recs.map(({ r, i }) => `<button class="btn ghost small" data-rec="${i}">▶ ${fmt(T.rec, { p: r.participant })}</button>`).join('');
  };
  const runRec = async (i) => {
    const r = samples.records[i];
    const res = await recognize(sampleFeatures(r));
    showA(res, r.hand === 'left_hand', r.frames.some((x) => x.f && x.h), fmt(T.fromTest, { p: r.participant }));
  };
  loadSamples().then((d) => {
    if (!d?.records?.length || !document.body.contains(app.querySelector('#a-tests'))) return;
    samples = d; showTests();
    $('#a-all').hidden = false; $('#a-all-go').textContent = fmt(T.allGo, { n: d.records.length });
  });
  $('#a-all-go').onclick = async () => {
    if (busy || !samples) return;
    busy = true;
    const out = $('#a-all-res'), wrong = [];
    let k = 0;
    try {
      for (const [n, r] of samples.records.entries()) {
        const [best] = await recognize(sampleFeatures(r));
        if (best.sign === r.sign) k++; else wrong.push(`${r.sign} → ${best.sign} (${r.participant})`);
        out.innerHTML = `<p class="ai-verdict">${fmt(T.allRes, { k, n: n + 1 })}</p>`;
      }
      out.innerHTML = `<p class="ai-verdict ok">${fmt(T.allRes, { k, n: samples.records.length })}</p>${wrong.length ? `<p class="fine">${T.allErr}: ${wrong.map(esc).join(' · ')}</p>` : ''}`;
    } catch (e) { console.error('[dl]', e); out.textContent = T.models.err; } finally { busy = false; }
  };
  pick(target);

  // ---------- N.2 ----------
  $('#b-go').onclick = async () => {
    if (busy) return;
    busy = true;
    try {
      await startCam();
      if (camera.status !== 'ready') return;
      status('b', T.bRec);
      const frames = await Promise.race([new Promise((done) => (win = { frames: [], done })), sleep(10000).then(() => null)]);
      if (!frames) { status('b', T.bTimeout); return; }
      const left = isLeft(frames, 'auto');
      last = frames.map((f) => f.hand.map(([x, y, z]) => [left ? 1 - x : x, y, z]));
      await runB();
    } catch (e) { console.error('[dl]', e); status('b', T.models.err); } finally { busy = false; win = null; }
  };
  const runB = async () => {
    if (!last) return;
    const mask = gapMask(gapLen);
    const { X, Xi, input } = restoreInputs(last, mask);
    const R = await restore(input);
    const eLine = maskedMae(Xi, X, mask), eNet = maskedMae(R, X, mask);
    status('b', '');
    $('#b-result').innerHTML = `
      <p class="fine">${T.bPlot}</p>
      ${plot(X, Xi, R, mask, T)}
      <div class="ai-errs">
        <div class="line"><span>${T.bLine}</span><b>≈ ${Math.round(eLine * PALM_MM)} ${T.mm}</b><small>${num(eLine, 3, lang)} ${T.palm}</small></div>
        <div class="net"><span>${T.bNet}</span><b>≈ ${Math.round(eNet * PALM_MM)} ${T.mm}</b><small>${num(eNet, 3, lang)} ${T.palm}</small></div>
      </div>
      <p class="fine">${T.bErr}. ${T.bNote} ${T.bAgain}</p>`;
  };
  $('#b-gap').onclick = (e) => {
    const b = e.target.closest('[data-gap]');
    if (!b) return;
    gapLen = +b.dataset.gap;
    document.querySelectorAll('#b-gap button').forEach((x) => x.classList.toggle('on', x === b));
    if (last && !busy) runB().catch((er) => console.error('[dl]', er));
  };

  // tabs, language
  const onClick = (e) => {
    const rb = e.target.closest('[data-rec]');
    if (rb && !busy) runRec(+rb.dataset.rec).catch((er) => { console.error('[dl]', er); status('a', T.models.err); });
    const pk = e.target.closest('[data-pick]');
    if (pk) pick(pk.dataset.pick);
    const tab = e.target.closest('[data-tab]');
    if (tab) {
      document.querySelectorAll('.ai-tabs button').forEach((x) => x.classList.toggle('on', x === tab));
      document.querySelectorAll('[data-pane]').forEach((p) => (p.hidden = p.dataset.pane !== tab.dataset.tab));
    }
    const lb = e.target.closest('[data-lang]');
    if (lb && lb.dataset.lang !== lang) {
      lang = lb.dataset.lang;
      try { localStorage.setItem('signify.ai.lang', lang); } catch { /* private mode */ }
      cleanupAll(); cleanupRef.fn = viewAI(app);
    }
    if (e.target.id === 'ai-cam') startCam();
  };
  app.addEventListener('click', onClick);
  const cleanupAll = () => { unsub(); app.removeEventListener('click', onClick); rec = null; win = null; };
  const cleanupRef = { fn: cleanupAll };
  return () => cleanupRef.fn();
}

// Straight line vs network vs truth for one coordinate: y of the index fingertip (point 8)
function plot(X, Xi, R, mask, T) {
  const col = 8 * 3 + 1, W = 520, H = 220, P = 26;
  const series = [X, Xi, R].map((m) => m.map((row) => -row[col])); // up on screen = up in the image
  const all = series.flat(), lo = Math.min(...all), hi = Math.max(...all), span = hi - lo || 1;
  const x = (t) => P + (t * (W - 2 * P)) / (WINDOW - 1);
  const y = (v) => H - P - ((v - lo) / span) * (H - 2 * P);
  const s = mask.indexOf(true), L = mask.filter(Boolean).length;
  const path = (vals, from = 0, to = WINDOW - 1) => vals.slice(from, to + 1).map((v, i) => `${i ? 'L' : 'M'}${x(from + i).toFixed(1)},${y(v).toFixed(1)}`).join('');
  return `<svg class="ai-plot" viewBox="0 0 ${W} ${H}" role="img" aria-label="${T.bPlot}">
    <rect x="${x(s - 0.5)}" y="${P / 2}" width="${x(s + L - 0.5) - x(s - 0.5)}" height="${H - P}" class="gap"/>
    <text x="${x(s - 0.5) + 6}" y="${P / 2 + 16}" class="gl">${T.bErased}</text>
    <path d="${path(series[0])}" class="truth"/>
    <path d="${path(series[1], s - 1, s + L)}" class="line"/>
    <path d="${path(series[2], s - 1, s + L)}" class="net"/>
    ${series[0].map((v, t) => `<circle cx="${x(t)}" cy="${y(v)}" r="${mask[t] ? 4 : 3}" class="${mask[t] ? 'hid' : 'pt'}"/>`).join('')}
  </svg>
  <div class="ai-legend"><span class="truth">${T.bTruth}</span><span class="line">${T.bLine}</span><span class="net">${T.bNet}</span></div>`;
}

// Test results, read from the coursework result files (dl/results/*/results.json)
async function renderResults(T) {
  const el = document.getElementById('ai-res');
  if (!el) return;
  try {
    const [a, b] = await Promise.all(['A', 'B'].map((k) => fetch(`dl/results/${k}/results.json`).then((r) => r.json())));
    const seeds = Object.values(a.net_test_macro_f1_per_seed);
    el.innerHTML = `
      <div class="ai-rcard a"><p class="eyebrow">${T.resA}</p>
        <div class="ai-vs"><div class="win"><b>${num(a.net_test_macro_f1_mean, 3, lang)}</b><span>${T.net}</span></div><div><b>${num(a.baseline_test_macro_f1, 3, lang)}</b><span>${T.base}</span></div></div>
        <p class="fine">${T.mf1} · ${lang === 'ru' ? '3 запуска' : '3 runs'}: ${seeds.map((v) => num(v, 3, lang)).join(' / ')}</p>
        <p class="fine">${T.pval}</p></div>
      <div class="ai-rcard b"><p class="eyebrow">${T.resB}</p>
        ${b.results.map((r) => `<div class="ai-gaprow"><span>${fmt(T.gapN, { n: r.gap_frames, w: r.gap_frames % 10 >= 2 && r.gap_frames % 10 <= 4 ? 'кадра' : 'кадров' })}</span><span>${T.lineL} <b>${num(r.interp_mae, 4, lang)}</b></span><span>${T.netL} <b>${num(r.ae_mae_mean, 4, lang)}</b></span></div>`).join('')}
        <p class="fine">${T.resBNote} ${lang === 'ru' ? 'Окон' : 'Windows'}: ${b.test_windows}.</p></div>`;
  } catch (e) { console.error('[dl results]', e); el.innerHTML = ''; }
}
