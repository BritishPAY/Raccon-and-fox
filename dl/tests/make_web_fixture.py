"""Эталон для проверки браузерной части (js/dl.js) против Python-кода курсовых.

Берёт несколько записей в формате ISLR (по умолчанию синтетических, см. src/make_synthetic.py),
считает признаки работы № 1 (src/data.py) и входы автоэнкодера работы № 2 (src/restore.py),
а также выходы обеих ONNX-моделей, и пишет всё в tests/dl_fixture.json.
Тест tests/dl.test.mjs повторяет те же шаги на JavaScript и сравнивает.

  python -m tests.make_web_fixture --data /path/to/islr --out ../tests/dl_fixture.json
"""
from __future__ import annotations

import argparse
import json
import os

import numpy as np
import pandas as pd

from src.data import HAND_TYPES, read_sequence, sequence_features
from src.restore import interpolate, normalize

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def r(a):
    return np.round(np.asarray(a, dtype=np.float64), 6).tolist()


def main(data_dir: str, out: str, n: int = 6):
    meta = pd.read_csv(os.path.join(data_dir, "train.csv"))
    # и правши, и левши: в синтетике каждый пятый участник показывает левой рукой
    picks = pd.concat([meta[meta.participant_id == p].head(n // 2) for p in sorted(meta.participant_id.unique())[:2]])
    import onnxruntime as ort
    sa = ort.InferenceSession(os.path.join(HERE, "results/A/signify_model.onnx"), providers=["CPUExecutionProvider"])
    sb = ort.InferenceSession(os.path.join(HERE, "results/B/signify_restore.onnx"), providers=["CPUExecutionProvider"])
    cases = []
    for _, row in picks.iterrows():
        seq = read_sequence(os.path.join(data_dir, row.path))
        feats, reason, hand_type = sequence_features(seq, 32, 4)
        if feats is None:
            continue
        hand, face = seq[hand_type], seq["face"]
        frames = [{"hand": None if np.isnan(h[0, 0]) else r(h), "face": None if np.isnan(f[0, 0]) else r(f)}
                  for h, f in zip(hand, face)]
        case = {"sequence_id": int(row.sequence_id), "mirror": hand_type == "left_hand", "frames": frames,
                "features": r(feats),
                "logits": r(sa.run(None, {"features": feats[None].astype(np.float32)})[0][0])}
        # окно работы № 2: первые 16 подряд кадров с рукой, пропуск 6 кадров в середине
        present = ~np.isnan(hand[:, 0, 0])
        for s in range(len(hand) - 15):
            if present[s:s + 16].all():
                W = hand[s:s + 16].copy()
                if hand_type == "left_hand":
                    W[..., 0] = 1.0 - W[..., 0]
                M = np.zeros(16, bool); M[5:11] = True
                X, _, _ = normalize(W[None], M[None])
                Xi = interpolate(X, M[None])
                inp = np.concatenate([Xi, M[None, :, None].astype(np.float32)], axis=2)
                case["window"] = {"hand": r(W), "mask": M.tolist(), "X": r(X[0]), "Xi": r(Xi[0]),
                                  "restored": r(sb.run(None, {"window": inp.astype(np.float32)})[0][0])}
                break
        cases.append(case)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"note": "эталон Python для tests/dl.test.mjs; данные синтетические", "cases": cases}, fh)
    print(f"{len(cases)} записей ({sum(c['mirror'] for c in cases)} левой рукой), "
          f"{sum('window' in c for c in cases)} окон → {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(HERE), "tests", "dl_fixture.json"))
    a = ap.parse_args()
    main(a.data, a.out)
