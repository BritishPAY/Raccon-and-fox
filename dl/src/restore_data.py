"""Работа Б. Данные для восстановления пропущенных кадров руки.

Объект — окно из `window` подряд идущих кадров, в которых MediaPipe нашёл ведущую руку
(21 точка × xyz). Такие окна дают «истину», к которой можно сравнивать восстановление:
пропуски создаются искусственно, уже после разбиения по участникам.

Из каждой записи берётся не более одного окна (начало выбирается детерминированно по
sequence_id), чтобы соседние почти одинаковые окна одной записи не завышали объём выборки.
Попутно собирается статистика настоящих пропусков руки внутри записей — она обосновывает
выбранные длины пропусков.
"""
from __future__ import annotations

import json
import os
from multiprocessing import Pool

import numpy as np
import pandas as pd

from .data import HAND_TYPES, assign_split, read_sequence


def runs(mask: np.ndarray):
    """Список (начало, длина) отрезков подряд идущих True."""
    out, start = [], None
    for i, v in enumerate(list(mask) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            out.append((start, i - start))
            start = None
    return out


def extract_window(seq: dict, window: int, seed: int):
    """→ (окно (window, 21, 3) или None, причина, рука, длины внутренних пропусков)."""
    counts = {ht: int((~np.isnan(seq[ht][:, 0, 0])).sum()) for ht in HAND_TYPES}
    hand_type = "left_hand" if counts["left_hand"] > counts["right_hand"] else "right_hand"
    hand = seq[hand_type].copy()
    present = ~np.isnan(hand[:, 0, 0])
    gaps = []
    if present.any():
        first, last = np.flatnonzero(present)[[0, -1]]
        gaps = [length for _, length in runs(~present[first:last + 1])]
    if hand_type == "left_hand":
        hand[..., 0] = 1.0 - hand[..., 0]
    starts = [s + k for s, length in runs(present) if length >= window for k in range(length - window + 1)]
    if not starts:
        return None, f"нет {window} подряд кадров с рукой", hand_type, gaps
    s = starts[np.random.RandomState(seed % (2 ** 31)).randint(len(starts))]
    return hand[s:s + window].astype(np.float32), None, hand_type, gaps


def _work(args):
    path, window, seed = args
    try:
        return extract_window(read_sequence(path), window, seed)
    except Exception as e:
        return None, f"ошибка чтения: {e}", "", []


def prepare(cfg: dict, data_dir: str, out_dir: str, workers: int | None = None) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    meta = pd.read_csv(os.path.join(data_dir, "train.csv"))
    if cfg.get("max_records"):
        meta = meta.sample(n=min(cfg["max_records"], len(meta)), random_state=cfg["split"]["seed"])
    meta = meta.reset_index(drop=True)
    split_of = assign_split(meta["participant_id"].to_numpy(), cfg["split"]["test_participants"],
                            cfg["split"]["val_participants"], cfg["split"]["seed"])
    jobs = [(os.path.join(data_dir, p), cfg["window"], int(sid)) for p, sid in zip(meta["path"], meta["sequence_id"])]
    with Pool(workers or os.cpu_count()) as pool:
        results = pool.map(_work, jobs, chunksize=64)

    W, keep, log, all_gaps = [], [], [], []
    for i, (w, reason, hand, gaps) in enumerate(results):
        r = meta.iloc[i]
        split = split_of[int(r["participant_id"])]
        if split == "train":
            all_gaps += gaps  # статистика пропусков — только по обучающей части
        log.append({"sequence_id": int(r["sequence_id"]), "participant_id": int(r["participant_id"]),
                    "sign": r["sign"], "split": split if w is not None else "excluded", "hand": hand,
                    "real_gaps": len(gaps), "excluded_reason": reason or ""})
        if w is not None:
            W.append(w)
            keep.append(i)
    kept = meta.iloc[keep]
    np.savez_compressed(os.path.join(out_dir, "windows.npz"), W=np.stack(W),
                        sequence_id=kept["sequence_id"].to_numpy(np.int64),
                        participant_id=kept["participant_id"].to_numpy(np.int64),
                        split=np.array([split_of[int(p)] for p in kept["participant_id"]]))
    log = pd.DataFrame(log)
    log.to_csv(os.path.join(out_dir, "split.csv"), index=False)
    g = np.array(all_gaps) if all_gaps else np.zeros(0, int)
    passport = {
        "source": "Kaggle: Google — Isolated Sign Language Recognition (asl-signs), train.csv",
        "window_frames": cfg["window"], "records_total": int(len(meta)), "windows_kept": int(len(kept)),
        "excluded": log[log["split"] == "excluded"]["excluded_reason"].value_counts().to_dict(),
        "participants": {s: sorted(int(p) for p, v in split_of.items() if v == s) for s in ("train", "val", "test")},
        "windows_per_split": log["split"].value_counts().to_dict(),
        "left_hand_share": float((log["hand"] == "left_hand").mean()),
        "real_gaps_train": {
            "records_with_gap_share": float((log[log["split"] == "train"]["real_gaps"] > 0).mean()),
            "gaps_total": int(len(g)),
            "length_share": {"1": float((g == 1).mean()) if len(g) else 0.0,
                             "2-3": float(((g >= 2) & (g <= 3)).mean()) if len(g) else 0.0,
                             "4-8": float(((g >= 4) & (g <= 8)).mean()) if len(g) else 0.0,
                             ">8": float((g > 8).mean()) if len(g) else 0.0},
            "median": float(np.median(g)) if len(g) else 0.0,
        },
    }
    with open(os.path.join(out_dir, "dataset_passport.json"), "w", encoding="utf-8") as fh:
        json.dump(passport, fh, ensure_ascii=False, indent=2)
    pd.Series(g).value_counts().sort_index().rename("count").to_csv(os.path.join(out_dir, "real_gap_lengths.csv"))
    return passport


def load(out_dir: str) -> dict:
    d = np.load(os.path.join(out_dir, "windows.npz"))
    return {k: d[k] for k in d.files}
