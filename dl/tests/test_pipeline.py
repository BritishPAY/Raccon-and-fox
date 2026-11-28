"""Проверки из раздела 4.2 методички. Запуск: python tests/test_pipeline.py [--out-dir outputs]

1. разбиение: множества участников train/val/test не пересекаются;
2. корректный вход: прогноз имеет форму (1, K) и сумма вероятностей = 1;
3. пограничный случай: запись без руки исключается с понятной причиной; запись из одного кадра обрабатывается;
4. неверный вход: тензор неправильной формы → ValueError с объяснением;
5. сохранённые веса: прогноз до и после повторной загрузки совпадает.
"""
import argparse
import json
import os
import sys

import numpy as np
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from src.data import D, load_prepared, sequence_features  # noqa: E402
from src.train import load_net  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "outputs"))
    out = ap.parse_args().out_dir
    cfg = json.load(open(os.path.join(out, "environment.json"), encoding="utf-8"))["config"]
    sel = json.load(open(os.path.join(out, "selection.json"), encoding="utf-8"))
    data = load_prepared(out)
    K, T = len(cfg["signs"]), cfg["frames"]

    parts = {s: set(data["participant_id"][data["split"] == s].tolist()) for s in ("train", "val", "test")}
    assert not (parts["train"] & parts["val"]) and not (parts["train"] & parts["test"]) and not (parts["val"] & parts["test"])
    print("1. участники не пересекаются:", {k: len(v) for k, v in parts.items()})

    path = os.path.join(out, "runs", f"{sel['chosen_arch']}_s{cfg['train']['seeds'][0]}", "model.pt")
    model = load_net(path)
    x = torch.from_numpy(data["X"][data["split"] == "test"][:1])
    with torch.no_grad():
        p = torch.softmax(model(x), 1)
    assert p.shape == (1, K) and abs(float(p.sum()) - 1) < 1e-5
    print("2. корректный вход: форма", tuple(p.shape), "прогноз", cfg["signs"][int(p.argmax())])

    empty = {"left_hand": np.full((10, 21, 3), np.nan, np.float32), "right_hand": np.full((10, 21, 3), np.nan, np.float32),
             "face": np.zeros((10, 3, 3), np.float32)}
    f, reason, _ = sequence_features(empty, T, cfg["min_hand_frames"])
    assert f is None and reason
    one = dict(empty, right_hand=np.random.rand(1, 21, 3).astype(np.float32), left_hand=np.full((1, 21, 3), np.nan, np.float32),
               face=np.random.rand(1, 3, 3).astype(np.float32))
    f1, _, _ = sequence_features(one, T, 1)
    assert f1.shape == (T, D) and np.isfinite(f1).all()
    print("3. запись без руки исключена:", reason, "| запись из одного кадра → форма", f1.shape)

    for bad in (torch.zeros(1, T, D + 1), torch.zeros(T, D)):
        try:
            model(bad)
            raise AssertionError("неверный вход не отклонён")
        except ValueError as e:
            print("4. неверный вход", tuple(bad.shape), "→ ValueError:", e)

    xb = torch.from_numpy(data["X"][data["split"] == "test"][:32])
    with torch.no_grad():
        a, b = model(xb), load_net(path)(xb)
    assert torch.allclose(a, b, atol=1e-6)
    print("5. прогнозы до и после загрузки весов совпадают, max |Δ| =", float((a - b).abs().max()))
    print("все проверки пройдены")


if __name__ == "__main__":
    main()
