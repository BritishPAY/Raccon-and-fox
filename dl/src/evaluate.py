"""Итоговая проверка на тесте и разбор ошибок.

Тест используется один раз: для базовой модели и для архитектуры, выбранной
по валидации (selection.json). Невыбранная архитектура на тесте не оценивается.
"""
from __future__ import annotations

import json
import os

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, f1_score, precision_recall_fscore_support

from .models import window_stats
from .train import load_net, macro_f1, predict_proba

HAND_EDGES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11),
              (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (0, 17), (17, 18), (18, 19), (19, 20)]


def fmt(v, nd=4):
    return "—" if v is None else f"{v:.{nd}f}".replace(".", ",")


def evaluate(data: dict, cfg: dict, out_dir: str) -> dict:
    sel = json.load(open(os.path.join(out_dir, "selection.json"), encoding="utf-8"))
    classes, K = cfg["signs"], len(cfg["signs"])
    te = data["split"] == "test"
    Xte, yte = data["X"][te], data["y"][te]
    seq, part = data["sequence_id"][te], data["participant_id"][te]
    n = int(te.sum())
    fig_dir = os.path.join(out_dir, "figures")
    os.makedirs(fig_dir, exist_ok=True)

    base = joblib.load(os.path.join(out_dir, "baseline.joblib"))
    base_prob = base.predict_proba(window_stats(Xte))
    base_pred = base.classes_[base_prob.argmax(1)]

    arch = sel["chosen_arch"]
    seeds = cfg["train"]["seeds"]
    nets = {s: load_net(os.path.join(out_dir, "runs", f"{arch}_s{s}", "model.pt")) for s in seeds}
    probs = {s: predict_proba(m, Xte) for s, m in nets.items()}

    # ---- таблица сравнения (как таблица 3 методички) ----
    rows = [{"model": f"Логистическая регрессия (mean+std), C={sel['baseline']['C']}",
             "val_macro_f1": sel["baseline"]["val_macro_f1"], "test_macro_f1": macro_f1(yte, base_pred, K),
             "test_accuracy": float((base_pred == yte).mean()), "test_errors": int((base_pred != yte).sum())}]
    for r in sel["nets"]:
        tested = r["arch"] == arch
        p = probs[r["seed"]].argmax(1) if tested else None
        rows.append({"model": f"{r['arch'].upper()}, seed {r['seed']}", "val_macro_f1": r["val_macro_f1"],
                     "test_macro_f1": macro_f1(yte, p, K) if tested else None,
                     "test_accuracy": float((p == yte).mean()) if tested else None,
                     "test_errors": int((p != yte).sum()) if tested else None})
    table = pd.DataFrame(rows)
    table.to_csv(os.path.join(out_dir, "results_table.csv"), index=False)
    test_f1 = [macro_f1(yte, probs[s].argmax(1), K) for s in seeds]
    summary = {"test_size": n, "test_participants": sorted(set(part.tolist())), "chosen_arch": arch,
               "baseline_test_macro_f1": rows[0]["test_macro_f1"],
               "net_test_macro_f1_per_seed": dict(zip(map(str, seeds), test_f1)),
               "net_test_macro_f1_mean": float(np.mean(test_f1)),
               "net_test_macro_f1_std": float(np.std(test_f1, ddof=1)) if len(seeds) > 1 else 0.0}
    with open(os.path.join(out_dir, "results_table.md"), "w", encoding="utf-8") as fh:
        fh.write(f"Тест: {n} записей, участники {summary['test_participants']}\n\n")
        fh.write("| Модель | Macro-F1 валидация | Macro-F1 тест | Accuracy тест | Ошибки из " + str(n) + " |\n")
        fh.write("|---|---|---|---|---|\n")
        for r in rows:
            fh.write(f"| {r['model']} | {fmt(r['val_macro_f1'])} | {fmt(r['test_macro_f1'])} | "
                     f"{fmt(r['test_accuracy'])} | {'—' if r['test_errors'] is None else r['test_errors']} |\n")
        fh.write(f"\n{arch.upper()} на тесте: среднее {fmt(summary['net_test_macro_f1_mean'])}, "
                 f"СКО {fmt(summary['net_test_macro_f1_std'])} по {len(seeds)} начальным состояниям.\n")

    # ---- разбор ошибок для первой сети (seed = seeds[0]) ----
    s0 = seeds[0]
    prob = probs[s0]
    pred = prob.argmax(1)
    summary["analysis_seed"] = s0
    summary["fixed_vs_baseline"] = int(((pred == yte) & (base_pred != yte)).sum())
    summary["lost_vs_baseline"] = int(((pred != yte) & (base_pred == yte)).sum())

    pb, rb, fb, sup = precision_recall_fscore_support(yte, base_pred, labels=np.arange(K), zero_division=0)
    pn, rn, fn, _ = precision_recall_fscore_support(yte, pred, labels=np.arange(K), zero_division=0)
    per_class = pd.DataFrame({"sign": classes, "support": sup, "baseline_f1": fb, "net_precision": pn,
                              "net_recall": rn, "net_f1": fn}).sort_values("net_f1")
    per_class.to_csv(os.path.join(out_dir, "per_class.csv"), index=False)

    cm = confusion_matrix(yte, pred, labels=np.arange(K))
    pd.DataFrame(cm, index=classes, columns=classes).to_csv(os.path.join(out_dir, "confusion_matrix.csv"))
    pairs = [(classes[i], classes[j], int(cm[i, j]), int(cm[j, i])) for i in range(K) for j in range(i + 1, K)]
    pairs = sorted(pairs, key=lambda t: -(t[2] + t[3]))[:10]
    pd.DataFrame(pairs, columns=["a", "b", "a_as_b", "b_as_a"]).to_csv(
        os.path.join(out_dir, "confused_pairs.csv"), index=False)
    summary["top_confused_pairs"] = pairs[:5]

    top3 = np.argsort(-prob, axis=1)[:, :3]
    err = np.flatnonzero(pred != yte)
    errors = pd.DataFrame({
        "sequence_id": seq[err], "participant_id": part[err], "true": [classes[i] for i in yte[err]],
        "pred": [classes[i] for i in pred[err]], "p_pred": prob[err, pred[err]], "p_true": prob[err, yte[err]],
        "top3": [", ".join(classes[k] for k in t) for t in top3[err]],
        "baseline_pred": [classes[i] for i in base_pred[err]],
    }).sort_values("p_pred", ascending=False)
    errors.to_csv(os.path.join(out_dir, "errors.csv"), index=False)

    by_part = pd.DataFrame([{"participant_id": int(p), "records": int((part == p).sum()),
                             "baseline_macro_f1": f1_score(yte[part == p], base_pred[part == p], average="macro"),
                             "net_macro_f1": f1_score(yte[part == p], pred[part == p], average="macro")}
                            for p in sorted(set(part.tolist()))])
    by_part.to_csv(os.path.join(out_dir, "per_participant.csv"), index=False)

    plot_curves(out_dir, arch, seeds, fig_dir)
    plot_confusion(cm, classes, os.path.join(fig_dir, "confusion_matrix.png"))
    if len(pairs) and pairs[0][2] + pairs[0][3] > 0:
        plot_pair_examples(data, te, pred, classes, pairs[0], os.path.join(fig_dir, "confused_pair.png"))

    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)
    return summary


# ---------- рисунки ----------
def plot_curves(out_dir, arch, seeds, fig_dir):
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    for s in seeds:
        log = pd.read_csv(os.path.join(out_dir, "runs", f"{arch}_s{s}", "log.csv"))
        ax[0].plot(log["epoch"], log["train_loss"], label=f"обучение, seed {s}")
        ax[0].plot(log["epoch"], log["val_loss"], "--", label=f"валидация, seed {s}")
        ax[1].plot(log["epoch"], log["val_macro_f1"], label=f"seed {s}")
    ax[0].set(xlabel="Эпоха", ylabel="Перекрёстная энтропия", title=f"{arch.upper()}: функция потерь")
    ax[1].set(xlabel="Эпоха", ylabel="Macro-F1, валидация", title=f"{arch.upper()}: macro-F1 на валидации")
    for a in ax:
        a.grid(alpha=0.3)
        a.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(fig_dir, "learning_curves.png"), dpi=150)
    plt.close(fig)


def plot_confusion(cm, classes, path):
    norm = cm / np.maximum(cm.sum(1, keepdims=True), 1)
    fig, ax = plt.subplots(figsize=(10, 9))
    im = ax.imshow(norm, cmap="Blues", vmin=0, vmax=1)
    ax.set_xticks(range(len(classes)), classes, rotation=90, fontsize=8)
    ax.set_yticks(range(len(classes)), classes, fontsize=8)
    ax.set(xlabel="Предсказанный жест", ylabel="Истинный жест")
    for i in range(len(classes)):
        for j in range(len(classes)):
            if cm[i, j]:
                ax.text(j, i, cm[i, j], ha="center", va="center", fontsize=6,
                        color="white" if norm[i, j] > 0.5 else "black")
    fig.colorbar(im, ax=ax, fraction=0.046, label="Доля записей истинного класса")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def draw_hand(ax, frame_feats, color):
    pts = np.vstack([np.zeros(3), frame_feats[:60].reshape(20, 3)])
    for a, b in HAND_EDGES:
        ax.plot([pts[a, 0], pts[b, 0]], [pts[a, 1], pts[b, 1]], color=color, lw=1.5)
    ax.scatter(pts[:, 0], pts[:, 1], s=6, color=color)


def plot_pair_examples(data, te, pred, classes, pair, path):
    """Для самой путаемой пары: ошибочная запись и верно распознанная запись того класса, в который её отнесли."""
    a, b = classes.index(pair[0]), classes.index(pair[1])
    X, y, seq = data["X"][te], data["y"][te], data["sequence_id"][te]
    wrong = np.flatnonzero(((y == a) & (pred == b)) | ((y == b) & (pred == a)))
    if not len(wrong):
        return
    i = wrong[0]
    ok = np.flatnonzero((y == pred[i]) & (pred == y[i]))
    rows = [(i, f"seq {seq[i]}: истинный «{classes[y[i]]}», прогноз «{classes[pred[i]]}»", "tab:red")]
    if len(ok):
        j = ok[0]
        rows.append((j, f"seq {seq[j]}: «{classes[y[j]]}», распознан верно", "tab:green"))
    T = X.shape[1]
    steps = np.linspace(0, T - 1, 4).astype(int)
    fig, axes = plt.subplots(len(rows), 5, figsize=(13, 2.8 * len(rows)), squeeze=False)
    for r, (k, title, color) in enumerate(rows):
        for c, t in enumerate(steps):
            ax = axes[r, c]
            draw_hand(ax, X[k, t], color)
            ax.set_title(f"кадр {t + 1} из {T}", fontsize=8)
            ax.invert_yaxis()
            ax.set_aspect("equal")
            ax.axis("off")
        ax = axes[r, 4]
        ax.plot(X[k, :, 60], X[k, :, 61], color=color, marker=".")
        ax.scatter([0], [0], marker="x", color="black")
        ax.set_title("запястье относительно носа", fontsize=8)
        ax.invert_yaxis()
        ax.set_aspect("equal")
        axes[r, 0].text(-0.1, 1.25, title, transform=axes[r, 0].transAxes, fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
