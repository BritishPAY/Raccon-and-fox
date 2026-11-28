"""Полный эксперимент одной командой:
подготовка данных → базовая модель → GRU и 1D-CNN (3 начальных состояния) →
выбор по валидации → тест и разбор ошибок → экспорт ONNX для Signify.

    python run_all.py --data-dir /kaggle/input/asl-signs --out-dir outputs
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from src.data import load_prepared, prepare  # noqa: E402
from src.evaluate import evaluate  # noqa: E402
from src.export_onnx import export  # noqa: E402
from src.train import train_all  # noqa: E402


def versions() -> dict:
    import numpy, pandas, sklearn, torch, pyarrow
    return {"python": platform.python_version(), "numpy": numpy.__version__, "pandas": pandas.__version__,
            "scikit-learn": sklearn.__version__, "torch": torch.__version__, "pyarrow": pyarrow.__version__,
            "platform": platform.platform(), "cpu_threads": torch.get_num_threads()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.join(ROOT, "config.json"))
    ap.add_argument("--data-dir")
    ap.add_argument("--out-dir")
    ap.add_argument("--skip-prepare", action="store_true", help="использовать уже готовый outputs/dataset.npz")
    ap.add_argument("--epochs", type=int, help="ограничить число эпох (только для пробного запуска)")
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding="utf-8"))
    data_dir = a.data_dir or cfg["data_dir"]
    out_dir = a.out_dir or os.path.join(ROOT, cfg["out_dir"])
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    with open(os.path.join(out_dir, "environment.json"), "w", encoding="utf-8") as fh:
        json.dump({"versions": versions(), "config": cfg, "data_dir": data_dir, "epochs_override": a.epochs},
                  fh, ensure_ascii=False, indent=2)

    if not a.skip_prepare:
        p = prepare(cfg, data_dir, out_dir)
        print(f"[1/4] данные: {p['records_kept']} из {p['records_total']} записей; по частям {p['records_per_split']}")
    data = load_prepared(out_dir)
    sel = train_all(data, cfg, out_dir, epochs=a.epochs)
    print(f"[2/4] валидация: база {sel['baseline']['val_macro_f1']:.4f} (C={sel['baseline']['C']}); "
          + "; ".join(f"{r['arch']} {r['mean']:.4f}±{r['std']:.4f}" for r in sel["val_summary"])
          + f" → выбрана {sel['chosen_arch'].upper()}")
    res = evaluate(data, cfg, out_dir)
    print(f"[3/4] тест ({res['test_size']} записей): база {res['baseline_test_macro_f1']:.4f}; "
          f"{res['chosen_arch'].upper()} {res['net_test_macro_f1_mean']:.4f}±{res['net_test_macro_f1_std']:.4f}; "
          f"исправлено {res['fixed_vs_baseline']}, новых ошибок {res['lost_vs_baseline']}")
    chk = export(cfg, out_dir, data)
    print(f"[4/4] ONNX: совпадение прогнозов {chk['same_argmax']}, max |Δ| = {chk['max_abs_diff_logits']:.2e}")
    print(f"готово за {time.time() - t0:.0f} с; результаты в {out_dir}")


if __name__ == "__main__":
    main()
