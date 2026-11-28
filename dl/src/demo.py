"""Демонстрация для защиты: одна запись ISLR → три наиболее вероятных жеста.

python -m src.demo --record train_landmark_files/<participant>/<sequence>.parquet
"""
from __future__ import annotations

import argparse
import json
import os

import numpy as np
import pandas as pd
import torch

from .data import read_sequence, sequence_features
from .train import load_net

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", required=True, help="путь к parquet относительно --data-dir или абсолютный")
    ap.add_argument("--config", default=os.path.join(ROOT, "config.json"))
    ap.add_argument("--data-dir")
    ap.add_argument("--out-dir")
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding="utf-8"))
    data_dir, out_dir = a.data_dir or cfg["data_dir"], a.out_dir or os.path.join(ROOT, cfg["out_dir"])
    sel = json.load(open(os.path.join(out_dir, "selection.json"), encoding="utf-8"))
    model = load_net(os.path.join(out_dir, "runs", f"{sel['chosen_arch']}_s{cfg['train']['seeds'][0]}", "model.pt"))

    path = a.record if os.path.isabs(a.record) else os.path.join(data_dir, a.record)
    feats, reason, hand = sequence_features(read_sequence(path), cfg["frames"], cfg["min_hand_frames"])
    if feats is None:
        print("Запись не подходит:", reason)
        return
    with torch.no_grad():
        p = torch.softmax(model(torch.from_numpy(feats[None])), dim=1).numpy()[0]
    print(f"Ведущая рука: {hand}; модель: {sel['chosen_arch'].upper()}")
    for k in np.argsort(-p)[:3]:
        print(f"  {cfg['signs'][k]:<10} {p[k]:.3f}")
    meta = pd.read_csv(os.path.join(data_dir, "train.csv"))
    rel = os.path.relpath(path, data_dir)
    row = meta[meta["path"] == rel]
    if len(row):
        r = row.iloc[0]
        split = pd.read_csv(os.path.join(out_dir, "split.csv")).set_index("sequence_id")["split"].get(int(r["sequence_id"]))
        print(f"Известная метка: {r['sign']} (участник {r['participant_id']}, часть выборки: {split})")


if __name__ == "__main__":
    main()
