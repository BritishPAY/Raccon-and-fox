"""Подготовка данных: ISLR (Kaggle «Google — Isolated Sign Language Recognition»)
→ последовательности признаков ведущей руки фиксированной длины.

Один объект = одна запись жеста (sequence_id). Вход модели — массив
(T кадров × D признаков), выход — индекс жеста из config["signs"].

Признаки одного кадра (D = 64), порядок фиксирован (FEATURE_NAMES):
  * 60 — форма руки: точки 1..20 относительно запястья (точка 0),
         делённые на длину «запястье → основание среднего пальца» (0 → 9);
  * 2  — место: запястье относительно кончика носа, в единицах расстояния
         между внешними уголками глаз (face 33 и 263);
  * 1  — размер руки относительно лица (|0→9| / межглазное расстояние);
  * 1  — была ли рука найдена в исходном кадре (1) или кадр интерполирован (0).
Левая ведущая рука зеркалится (x → 1 − x), чтобы левши и правши давали
одинаковые признаки. Те же преобразования нужно повторить в браузере
(см. export_onnx.py и signify_model.json).
"""
from __future__ import annotations

import json
import os
from multiprocessing import Pool

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HAND_TYPES = ("left_hand", "right_hand")
NOSE, EYE_R, EYE_L = 1, 33, 263  # индексы точек face mesh
FEATURE_NAMES = (
    [f"shape_{i}_{a}" for i in range(1, 21) for a in "xyz"]
    + ["loc_x", "loc_y", "hand_size", "present"]
)
D = len(FEATURE_NAMES)


def read_sequence(path: str) -> dict:
    """Читает один parquet ISLR. Возвращает руки (F,21,3) и 3 точки лица (F,3,3), NaN = нет."""
    t = pq.read_table(path, columns=["frame", "type", "landmark_index", "x", "y", "z"]).to_pandas()
    frames = np.sort(t["frame"].unique())
    fidx = {f: i for i, f in enumerate(frames)}
    F = len(frames)
    out = {}
    for ht in HAND_TYPES:
        a = np.full((F, 21, 3), np.nan, dtype=np.float32)
        s = t[t["type"] == ht]
        if len(s):
            a[s["frame"].map(fidx).to_numpy(), s["landmark_index"].to_numpy()] = s[["x", "y", "z"]].to_numpy()
        out[ht] = a
    face = np.full((F, 3, 3), np.nan, dtype=np.float32)
    s = t[(t["type"] == "face") & t["landmark_index"].isin([NOSE, EYE_R, EYE_L])]
    if len(s):
        pos = s["landmark_index"].map({NOSE: 0, EYE_R: 1, EYE_L: 2}).to_numpy()
        face[s["frame"].map(fidx).to_numpy(), pos] = s[["x", "y", "z"]].to_numpy()
    out["face"] = face
    return out


def _interp_missing(a: np.ndarray, present: np.ndarray) -> np.ndarray:
    """Линейно заполняет кадры без точек по соседним найденным кадрам (по каждой координате)."""
    idx = np.flatnonzero(present)
    if len(idx) == 0:
        return np.zeros_like(a)
    flat = a.reshape(len(a), -1)
    t = np.arange(len(a))
    res = np.stack([np.interp(t, idx, flat[idx, j]) for j in range(flat.shape[1])], axis=1)
    return res.reshape(a.shape).astype(np.float32)


def sequence_features(seq: dict, frames: int, min_hand_frames: int):
    """(T, D) признаков или (None, причина исключения)."""
    counts = {ht: int((~np.isnan(seq[ht][:, 0, 0])).sum()) for ht in HAND_TYPES}
    hand_type = "left_hand" if counts["left_hand"] > counts["right_hand"] else "right_hand"
    hand, face = seq[hand_type].copy(), seq["face"].copy()
    present = ~np.isnan(hand[:, 0, 0])
    if present.sum() < min_hand_frames:
        return None, f"рука найдена менее чем в {min_hand_frames} кадрах", hand_type
    if hand_type == "left_hand":  # зеркалим, чтобы ведущая рука всегда была «правой»
        hand[..., 0] = 1.0 - hand[..., 0]
        face[..., 0] = 1.0 - face[..., 0]
        face = face[:, [0, 2, 1]]  # глаза меняются местами
    # обрезаем до интервала от первого до последнего кадра с рукой
    first, last = np.flatnonzero(present)[[0, -1]]
    hand, face, present = hand[first:last + 1], face[first:last + 1], present[first:last + 1]
    hand = _interp_missing(hand, present)
    face_ok = ~np.isnan(face[:, 0, 0])
    has_face = face_ok.any()
    face = _interp_missing(face, face_ok) if has_face else np.zeros_like(face)

    wrist = hand[:, 0]
    scale = np.linalg.norm(hand[:, 9] - wrist, axis=1, keepdims=True) + 1e-6
    shape = ((hand[:, 1:] - wrist[:, None]) / scale[:, None]).reshape(len(hand), 60)
    if has_face:
        eye = np.linalg.norm(face[:, 1, :2] - face[:, 2, :2], axis=1, keepdims=True) + 1e-6
        loc = np.clip((wrist[:, :2] - face[:, 0, :2]) / eye, -10, 10)
        size = np.clip(scale / eye, 0, 10)
    else:
        loc, size = np.zeros((len(hand), 2), np.float32), np.zeros((len(hand), 1), np.float32)
    feats = np.concatenate([shape, loc, size, present[:, None].astype(np.float32)], axis=1)
    return resample(feats, frames), None, hand_type


def resample(x: np.ndarray, frames: int) -> np.ndarray:
    """Приводит последовательность (L, D) к длине frames линейной интерполяцией по времени."""
    L = len(x)
    if L == 1:
        return np.repeat(x, frames, axis=0).astype(np.float32)
    pos = np.linspace(0, L - 1, frames)
    lo = np.floor(pos).astype(int)
    hi = np.minimum(lo + 1, L - 1)
    w = (pos - lo)[:, None]
    out = x[lo] * (1 - w) + x[hi] * w
    out[:, -1] = x[np.rint(pos).astype(int), -1]  # признак present — ближайший кадр
    return out.astype(np.float32)


def _work(args):
    path, frames, min_hand = args
    try:
        f, reason, hand = sequence_features(read_sequence(path), frames, min_hand)
    except Exception as e:  # повреждённый файл не должен останавливать подготовку
        return None, f"ошибка чтения: {e}", ""
    return f, reason, hand


def assign_split(participants: np.ndarray, n_test: int, n_val: int, seed: int) -> dict:
    """Разбиение по участникам: все записи одного человека попадают в одну часть."""
    uniq = np.array(sorted(set(participants.tolist())))
    if len(uniq) < n_test + n_val + 1:
        raise ValueError(f"участников {len(uniq)}, а нужно больше {n_test + n_val}")
    rng = np.random.RandomState(seed)
    perm = rng.permutation(uniq)
    part = {}
    for p in perm[:n_test]:
        part[int(p)] = "test"
    for p in perm[n_test:n_test + n_val]:
        part[int(p)] = "val"
    for p in perm[n_test + n_val:]:
        part[int(p)] = "train"
    return part


def prepare(cfg: dict, data_dir: str, out_dir: str, workers: int | None = None) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    meta = pd.read_csv(os.path.join(data_dir, "train.csv"))
    available = sorted(meta["sign"].unique())
    missing = [s for s in cfg["signs"] if s not in available]
    if missing:
        raise ValueError(f"Нет таких жестов в train.csv: {missing}. Доступны: {available}")
    meta = meta[meta["sign"].isin(cfg["signs"])].reset_index(drop=True)
    classes = list(cfg["signs"])
    split_of = assign_split(meta["participant_id"].to_numpy(), cfg["split"]["test_participants"],
                            cfg["split"]["val_participants"], cfg["split"]["seed"])

    jobs = [(os.path.join(data_dir, p), cfg["frames"], cfg["min_hand_frames"]) for p in meta["path"]]
    with Pool(workers or os.cpu_count()) as pool:
        results = pool.map(_work, jobs, chunksize=32)

    X, keep, log = [], [], []
    for i, (f, reason, hand) in enumerate(results):
        r = meta.iloc[i]
        split = split_of[int(r["participant_id"])]
        log.append({"sequence_id": int(r["sequence_id"]), "participant_id": int(r["participant_id"]),
                    "sign": r["sign"], "split": split if f is not None else "excluded",
                    "hand": hand, "excluded_reason": reason or ""})
        if f is not None:
            X.append(f)
            keep.append(i)
    kept = meta.iloc[keep]
    np.savez_compressed(
        os.path.join(out_dir, "dataset.npz"),
        X=np.stack(X).astype(np.float32),
        y=kept["sign"].map({s: k for k, s in enumerate(classes)}).to_numpy(np.int64),
        sequence_id=kept["sequence_id"].to_numpy(np.int64),
        participant_id=kept["participant_id"].to_numpy(np.int64),
        split=np.array([split_of[int(p)] for p in kept["participant_id"]]),
    )
    log = pd.DataFrame(log)
    log.to_csv(os.path.join(out_dir, "split.csv"), index=False)
    passport = {
        "source": "Kaggle: Google — Isolated Sign Language Recognition (asl-signs), train.csv",
        "classes": classes,
        "feature_names": FEATURE_NAMES,
        "frames": cfg["frames"],
        "records_total": int(len(meta)),
        "records_kept": int(len(kept)),
        "excluded": log[log["split"] == "excluded"]["excluded_reason"].value_counts().to_dict(),
        "participants": {s: sorted(int(p) for p, v in split_of.items() if v == s) for s in ("train", "val", "test")},
        "records_per_split": log["split"].value_counts().to_dict(),
        "records_per_class_and_split": log[log["split"] != "excluded"].groupby(["sign", "split"]).size()
            .unstack(fill_value=0).to_dict(orient="index"),
        "left_hand_share": float((log["hand"] == "left_hand").mean()),
    }
    with open(os.path.join(out_dir, "dataset_passport.json"), "w", encoding="utf-8") as fh:
        json.dump(passport, fh, ensure_ascii=False, indent=2)
    return passport


def load_prepared(out_dir: str) -> dict:
    d = np.load(os.path.join(out_dir, "dataset.npz"))
    return {k: d[k] for k in d.files}
