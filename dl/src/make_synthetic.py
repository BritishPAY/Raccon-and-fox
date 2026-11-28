"""Синтетический набор в формате ISLR — ТОЛЬКО для проверки, что конвейер запускается.

Структура как у Kaggle asl-signs: train.csv (path, participant_id, sequence_id, sign),
train_landmark_files/<participant>/<sequence>.parquet со столбцами
frame, row_id, type, landmark_index, x, y, z (face 468, left_hand 21, pose 33, right_hand 21 точка на кадр).
Цифры, полученные на этих данных, в курсовую работу не переносятся.
"""
from __future__ import annotations

import argparse
import json
import os

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

N_PTS = {"face": 468, "left_hand": 21, "pose": 33, "right_hand": 21}


def make(out: str, signs: list[str], participants: int = 12, reps: int = 5, seed: int = 0, spread: float = 0.35,
         missing_rate: float = 0.15):
    """spread — насколько шаблоны жестов отличаются друг от друга (меньше = труднее)."""
    rng = np.random.RandomState(seed)
    base_hand = rng.normal(0, 0.4, (21, 2)); base_hand[0] = 0
    templates = {s: {"shape": base_hand + rng.normal(0, spread, (21, 2)),
                     "start": rng.uniform(-2, 2, 2) * spread / 0.35, "end": (rng.uniform(-2, 2, 2) + [0, 1.5]) * spread / 0.35,
                     "wiggle": rng.uniform(0, 0.4)} for s in signs}
    rows, sid = [], 1000
    for p in range(participants):
        pid = 10000 + p
        left = p % 5 == 0  # каждый пятый — левша
        p_scale, p_off = rng.uniform(0.8, 1.2), rng.normal(0, 0.3, 2)
        p_shape = rng.normal(0, 0.12, (21, 2))  # индивидуальная манера показа
        os.makedirs(os.path.join(out, "train_landmark_files", str(pid)), exist_ok=True)
        for s in signs:
            tp = templates[s]
            for _ in range(reps):
                sid += 1
                F = rng.randint(12, 50)
                nose = np.array([0.5, 0.35]) + rng.normal(0, 0.02, 2)
                eye = 0.08 * rng.uniform(0.9, 1.1)
                tt = np.linspace(0, 1, F)[:, None]
                loc = (tp["start"] * (1 - tt) + tp["end"] * tt + p_off) * eye
                shape = (tp["shape"] + p_shape)[None] * p_scale * eye * 0.9 + rng.normal(0, 0.004, (F, 21, 2))
                shape[:, 8:] += tp["wiggle"] * eye * np.sin(tt * 6 * np.pi)[:, :, None] * 0.3
                hand = np.concatenate([nose + loc[:, None] + shape, rng.normal(0, 0.01, (F, 21, 1))], axis=2)
                face = np.zeros((F, 468, 3)); face[:, :, :2] = nose + rng.normal(0, 0.01, (F, 468, 2))
                face[:, 1, :2] = nose; face[:, 33, :2] = nose + [-eye / 2, -0.03]; face[:, 263, :2] = nose + [eye / 2, -0.03]
                if left:  # левша: рука и лицо отражены
                    hand[..., 0] = 1 - hand[..., 0]; face[..., 0] = 1 - face[..., 0]
                    face[:, [33, 263]] = face[:, [263, 33]]
                missing = rng.rand(F) < missing_rate
                if rng.rand() < 0.02:
                    missing[:] = True  # иногда рука не найдена совсем — запись должна быть исключена
                frames, types, idxs, xyz = [], [], [], []
                for f in range(F):
                    for t, n in N_PTS.items():
                        if t == "face":
                            v = face[f]
                        elif t == ("left_hand" if left else "right_hand"):
                            v = np.full((21, 3), np.nan) if missing[f] else hand[f]
                        else:
                            v = np.full((n, 3), np.nan)
                        frames += [f + 20] * n; types += [t] * n; idxs += list(range(n)); xyz.append(v)
                xyz = np.vstack(xyz)
                tab = pa.table({"frame": np.array(frames, np.int16),
                                "row_id": [f"{a}-{b}-{c}" for a, b, c in zip(frames, types, idxs)],
                                "type": types, "landmark_index": np.array(idxs, np.int16),
                                "x": xyz[:, 0], "y": xyz[:, 1], "z": xyz[:, 2]})
                rel = f"train_landmark_files/{pid}/{sid}.parquet"
                pq.write_table(tab, os.path.join(out, rel))
                rows.append({"path": rel, "participant_id": pid, "sequence_id": sid, "sign": s})
    pd.DataFrame(rows).to_csv(os.path.join(out, "train.csv"), index=False)
    with open(os.path.join(out, "sign_to_prediction_index_map.json"), "w") as fh:
        json.dump({s: i for i, s in enumerate(signs)}, fh)
    return len(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="synthetic_islr")
    ap.add_argument("--config", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.json"))
    ap.add_argument("--participants", type=int, default=12)
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--spread", type=float, default=0.35)
    ap.add_argument("--missing", type=float, default=0.15, help="доля кадров без руки")
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding="utf-8"))
    print("записей:", make(a.out, cfg["signs"], a.participants, a.reps, spread=a.spread, missing_rate=a.missing))
