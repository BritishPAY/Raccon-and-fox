"""Проверки работы Б (раздел 4.2 методички). Запуск: python tests/test_restore.py --out-dir outputs_restore

1. окна разных частей принадлежат разным участникам;
2. известные кадры автоэнкодер не меняет, а стёртые заполняет конечными числами;
3. пограничный случай: пропуск из одного кадра; запись без 16 подряд кадров с рукой исключается;
4. неверный вход → ValueError;
5. прогноз до и после повторной загрузки весов совпадает;
6. нормализация не «подсматривает» в стёртые кадры.
"""
import argparse
import json
import os
import sys

import numpy as np
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from src.restore import D, gap_mask, interpolate, load_model, model_input, normalize  # noqa: E402
from src.restore_data import extract_window, load  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "outputs_restore"))
    out = ap.parse_args().out_dir
    cfg = json.load(open(os.path.join(out, "environment.json"), encoding="utf-8"))["config"]
    sel = json.load(open(os.path.join(out, "selection.json"), encoding="utf-8"))
    data = load(out)
    T = cfg["window"]

    parts = {s: set(data["participant_id"][data["split"] == s].tolist()) for s in ("train", "val", "test")}
    assert not (parts["train"] & parts["val"] or parts["train"] & parts["test"] or parts["val"] & parts["test"])
    print("1. участники не пересекаются:", {k: len(v) for k, v in parts.items()})

    path = os.path.join(out, "runs", f"ae_b{sel['chosen_bottleneck']}_s{cfg['train']['seeds'][0]}", "model.pt")
    model = load_model(path)
    W = data["W"][data["split"] == "test"][:16]
    M = np.stack([gap_mask(T, 6, 5)] * len(W))
    X, _, _ = normalize(W, M)
    with torch.no_grad():
        P = model(torch.from_numpy(model_input(interpolate(X, M), M))).numpy()
    assert np.allclose(P[~M], X[~M]) and np.isfinite(P).all()
    print("2. известные кадры не изменены, стёртые заполнены; форма", P.shape)

    M1 = np.stack([gap_mask(T, 1, 1)] * len(W))
    X1, _, _ = normalize(W, M1)
    with torch.no_grad():
        P1 = model(torch.from_numpy(model_input(interpolate(X1, M1), M1))).numpy()
    assert np.isfinite(P1).all()
    short = {"left_hand": np.full((10, 21, 3), np.nan, np.float32), "right_hand": np.random.rand(10, 21, 3).astype(np.float32),
             "face": np.zeros((10, 3, 3), np.float32)}
    w, reason, _, _ = extract_window(short, T, 1)
    assert w is None and reason
    print("3. пропуск из одного кадра у края обработан; короткая запись исключена:", reason)

    for bad in (torch.zeros(1, T, D), torch.zeros(1, T - 1, D + 1), torch.zeros(T, D + 1)):
        try:
            model(bad)
            raise AssertionError("неверный вход не отклонён")
        except ValueError as e:
            print("4. неверный вход", tuple(bad.shape), "→ ValueError:", e)

    with torch.no_grad():
        x = torch.from_numpy(model_input(interpolate(X, M), M))
        a, b = model(x), load_model(path)(x)
    assert torch.allclose(a, b, atol=1e-6)
    print("5. прогнозы до и после загрузки весов совпадают")

    W2 = W.copy()
    W2[M] += 100.0  # испортим стёртые кадры: вход модели не должен измениться
    X2, _, _ = normalize(W2, M)
    assert np.allclose(interpolate(X2, M), interpolate(X, M), atol=1e-5)
    print("6. стёртые кадры не влияют на нормализацию и вход модели")
    print("все проверки пройдены")


if __name__ == "__main__":
    main()
