"""Kaggle: проверка пропорций кадра обучающих видео и выгрузка тестовых записей для страницы сайта.

1) По длинам костей руки (они не меняются, когда рука поворачивается) оценивает отношение
   высоты кадра к ширине: результат 1,28–1,31 ≈ 4:3 вертикально (PopSign, 1944×2592). Отсюда
   пересчёт координат веб-камеры в js/dl.js → toDatasetFrame.
2) Пишет /kaggle/working/test_samples.json: по 2 записи каждого жеста от тестовых участников
   (2044, 4718, 37779, 53618) → dl/results/A/test_samples.json, режим «тестовые записи» на сайте.

Запуск в ноутбуке Kaggle с подключённым соревнованием asl-signs: exec(open('export_web_samples.py').read())
"""
import glob, json, os, numpy as np, pandas as pd, pyarrow.parquet as pq
D = [d for d in glob.glob('/kaggle/input/**/train.csv', recursive=True) if 'asl' in d][0].rsplit('/', 1)[0]
meta = pd.read_csv(D + '/train.csv')
SIGNS = "hello bye thankyou please yes no mom dad milk water food drink hungry thirsty sleep bath potty happy sad cry dog cat book toy outside".split()
meta = meta[meta.sign.isin(SIGNS)].reset_index(drop=True)
def read(path):
    t = pq.read_table(os.path.join(D, path), columns=['frame', 'type', 'landmark_index', 'x', 'y', 'z']).to_pandas()
    fr = np.sort(t.frame.unique()); fi = {f: i for i, f in enumerate(fr)}; F = len(fr); out = {}
    for ht in ('left_hand', 'right_hand'):
        a = np.full((F, 21, 3), np.nan, np.float32); s = t[t.type == ht]
        if len(s): a[s.frame.map(fi).to_numpy(), s.landmark_index.to_numpy()] = s[['x', 'y', 'z']].to_numpy()
        out[ht] = a
    face = np.full((F, 3, 3), np.nan, np.float32); s = t[(t.type == 'face') & t.landmark_index.isin([1, 33, 263])]
    face[s.frame.map(fi).to_numpy(), s.landmark_index.map({1: 0, 33: 1, 263: 2}).to_numpy()] = s[['x', 'y', 'z']].to_numpy()
    out['face'] = face; return out
def dom(seq):
    c = {h: int((~np.isnan(seq[h][:, 0, 0])).sum()) for h in ('left_hand', 'right_hand')}
    return 'left_hand' if c['left_hand'] > c['right_hand'] else 'right_hand'
# 1) frame proportions from rigid hand bones: bone length must not change when the hand turns
BONES = [(0, 5), (5, 9), (9, 13), (13, 17), (0, 17), (5, 6), (6, 7), (9, 10), (10, 11), (13, 14), (17, 18), (1, 2), (2, 3)]
rs = np.random.RandomState(0); idx = rs.choice(len(meta), 400, replace=False)
V = []
for i in idx:
    sq = read(meta.path[i]); h = sq[dom(sq)]; h = h[~np.isnan(h[:, 0, 0])]
    if len(h) >= 8: V.append(np.stack([h[:, b] - h[:, a] for a, b in BONES], 1))  # (F, bones, 3)
grid = np.round(np.arange(0.5, 2.51, 0.01), 2)
for use_z in (True, False):
    cvs = []
    for s in grid:
        c = []
        for v in V:
            L = np.sqrt(v[..., 0] ** 2 + (v[..., 1] * s) ** 2 + (v[..., 2] ** 2 if use_z else 0))
            c.append((L.std(0) / L.mean(0)).mean())
        cvs.append(np.mean(c))
    b = grid[int(np.argmin(cvs))]
    print(f'PROPORTION with_z={use_z}: best H/W = {b}  (portrait 3:4 = 1.33, square = 1.00, landscape 4:3 = 0.75); cv at best {min(cvs):.4f}, at 1.33 {cvs[list(grid).index(1.33)]:.4f}, at 0.75 {cvs[list(grid).index(0.75)]:.4f}, at 1.78 {cvs[list(grid).index(1.78)]:.4f}')
# 2) test-participant recordings for the web page (participants the model never saw)
TEST = [2044, 4718, 37779, 53618]
m = meta[meta.participant_id.isin(TEST)]
pick = []
for s in SIGNS:
    g = m[m.sign == s].sample(frac=1, random_state=1)
    seen = []
    for _, r in g.iterrows():
        if r.participant_id in seen: continue
        seen.append(r.participant_id); pick.append(r)
        if len(seen) == 2: break
R = lambda a: None if np.isnan(a[0, 0]) else np.round(a.astype(float), 4).tolist()
out = []
for r in pick:
    sq = read(r.path); ht = dom(sq); h = sq[ht]; pres = ~np.isnan(h[:, 0, 0])
    if pres.sum() < 4: continue
    f0, f1 = np.flatnonzero(pres)[[0, -1]]
    out.append({'sign': r.sign, 'participant': int(r.participant_id), 'sequence_id': int(r.sequence_id), 'hand': ht,
                'frames': [{'h': R(h[t]), 'f': R(sq['face'][t])} for t in range(f0, f1 + 1)]})
json.dump({'note': 'Kaggle asl-signs (PopSign), test participants 2044 4718 37779 53618; dominant hand + face points 1, 33, 263', 'records': out},
          open('/kaggle/working/test_samples.json', 'w'), separators=(',', ':'))
print('SAMPLES', len(out), 'records,', os.path.getsize('/kaggle/working/test_samples.json') // 1024, 'KB, signs:', len({o['sign'] for o in out}), 'left-hand:', sum(o['hand'] == 'left_hand' for o in out))
