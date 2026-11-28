"""Работа Б одной командой: окна из ISLR → интерполяция против автоэнкодера → тест → ONNX.

    python run_restore.py --data-dir /kaggle/input/competitions/asl-signs --out-dir outputs_restore
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from run_all import versions  # noqa: E402
from src.restore import export_onnx, run  # noqa: E402
from src.restore_data import load, prepare  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(ROOT, "config_restore.json"))
    ap.add_argument("--data-dir")
    ap.add_argument("--out-dir")
    ap.add_argument("--skip-prepare", action="store_true")
    ap.add_argument("--epochs", type=int, help="ограничить число эпох (только для пробного запуска)")
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding="utf-8"))
    data_dir = a.data_dir or cfg["data_dir"]
    out_dir = a.out_dir or os.path.join(ROOT, cfg["out_dir"])
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    json.dump({"versions": versions(), "config": cfg, "data_dir": data_dir, "epochs_override": a.epochs},
              open(os.path.join(out_dir, "environment.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    if not a.skip_prepare:
        p = prepare(cfg, data_dir, out_dir)
        print(f"[1/3] окна: {p['windows_kept']} из {p['records_total']} записей; по частям {p['windows_per_split']}; "
              f"настоящие пропуски: {p['real_gaps_train']}", flush=True)
    data = load(out_dir)
    s = run(data, cfg, out_dir, epochs=a.epochs)
    for r in s["results"]:
        print(f"[2/3] тест L={r['gap_frames']}: интерполяция {r['interp_mae']:.4f}, автоэнкодер "
              f"{r['ae_mae_mean']:.4f}±{r['ae_mae_std']:.4f} (горло {s['chosen_bottleneck']}); лучше в "
              f"{r['ae_better_windows']}, хуже в {r['ae_worse_windows']} из {r['windows']} окон", flush=True)
    diff = export_onnx(out_dir, cfg, s["chosen_bottleneck"])
    print(f"[3/3] ONNX: max |Δ| = {diff:.2e}; готово за {time.time() - t0:.0f} с; результаты в {out_dir}")


if __name__ == "__main__":
    main()
