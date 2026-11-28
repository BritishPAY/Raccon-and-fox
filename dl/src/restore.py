"""Работа Б. Восстановление пропущенных кадров руки: линейная интерполяция против
свёрточного шумоподавляющего автоэнкодера.

Постановка. Окно из T кадров (21 точка × xyz). Внутри окна стирается отрезок из L подряд
кадров (L = 2 «короткий пропуск», L = 6 «длинный»), по краям остаются известные кадры.
Нужно восстановить координаты в стёртых кадрах.

Единицы. Каждое окно приводится к собственной системе координат по ИЗВЕСТНЫМ кадрам:
начало — среднее положение запястья, единица длины — медианная длина ладони |0→9|.
Ошибка MAE измеряется в длинах ладони только по стёртым кадрам (по всем 63 координатам).

Автоэнкодер получает окно, где пропуск уже заполнен линейной интерполяцией, плюс признак
«кадр стёрт», и предсказывает поправку к интерполяции. Известные кадры не меняются.
"""
from __future__ import annotations

import json
import os
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from torch import nn

from .evaluate import HAND_EDGES

D = 63  # 21 точка × xyz


# ---------- пропуски, нормализация, базовый метод ----------
def gap_mask(T: int, L: int, start: int) -> np.ndarray:
    m = np.zeros(T, bool)
    m[start:start + L] = True
    return m


def random_starts(n: int, T: int, L: int, rng: np.random.RandomState) -> np.ndarray:
    """Начало пропуска так, чтобы слева и справа остался хотя бы один известный кадр."""
    return rng.randint(1, T - L, size=n)  # start ∈ [1, T−L−1]


def normalize(W: np.ndarray, M: np.ndarray):
    """W (N,T,21,3), M (N,T) True = стёрт. Параметры считаются только по известным кадрам."""
    known = ~M
    wrist = W[:, :, 0, :]
    center = (wrist * known[..., None]).sum(1) / known.sum(1, keepdims=True)
    palm = np.linalg.norm(W[:, :, 9] - W[:, :, 0], axis=-1)
    palm = np.where(known, palm, np.nan)
    scale = np.nanmedian(palm, axis=1) + 1e-6
    Wn = (W - center[:, None, None, :]) / scale[:, None, None, None]
    return Wn.reshape(len(W), W.shape[1], D).astype(np.float32), center, scale


def interpolate(X: np.ndarray, M: np.ndarray) -> np.ndarray:
    """Линейная интерполяция стёртых кадров по ближайшим известным (то, что делает Signify сейчас).

    В эксперименте в каждом окне один сплошной пропуск с известными кадрами по краям,
    поэтому интерполяция считается сразу для всех окон: между кадрами s−1 и s+L.
    """
    N, T, _ = X.shape
    L = M.sum(1)
    s = M.argmax(1)
    assert ((M.cumsum(1) * M).max(1) == L).all() and (s > 0).all() and (s + L < T).all(), "один внутренний пропуск"
    left, right = X[np.arange(N), s - 1], X[np.arange(N), s + L]  # (N, D)
    t = np.arange(T)[None, :]
    w = ((t - (s - 1)[:, None]) / (L + 1)[:, None]).astype(np.float32)  # доля пути от левого края
    fill = left[:, None, :] * (1 - w[..., None]) + right[:, None, :] * w[..., None]
    return np.where(M[..., None], fill, X).astype(np.float32)


def model_input(X_interp: np.ndarray, M: np.ndarray) -> np.ndarray:
    return np.concatenate([X_interp, M[..., None].astype(np.float32)], axis=2)


def mae_masked(pred: np.ndarray, true: np.ndarray, M: np.ndarray) -> np.ndarray:
    """MAE по стёртым кадрам каждого окна (N,) в длинах ладони."""
    err = np.abs(pred - true).mean(axis=2)  # (N, T)
    return (err * M).sum(1) / M.sum(1)


# ---------- модель ----------
class ConvAutoencoder(nn.Module):
    """1D-свёрточный автоэнкодер по времени: T → T/2 → T/4 (узкое горло) → T/2 → T."""

    def __init__(self, channels: int = 128, bottleneck: int = 64):
        super().__init__()
        c, b = channels, bottleneck
        self.encoder = nn.Sequential(
            nn.Conv1d(D + 1, c, 3, padding=1), nn.ReLU(),
            nn.Conv1d(c, c, 3, stride=2, padding=1), nn.ReLU(),
            nn.Conv1d(c, b, 3, stride=2, padding=1), nn.ReLU())
        self.decoder = nn.Sequential(
            nn.ConvTranspose1d(b, c, 4, stride=2, padding=1), nn.ReLU(),
            nn.ConvTranspose1d(c, c, 4, stride=2, padding=1), nn.ReLU(),
            nn.Conv1d(c, D, 3, padding=1))

    def forward(self, x):
        if x.dim() != 3 or x.shape[-1] != D + 1 or x.shape[1] % 4:
            raise ValueError(f"ожидается (batch, T кратно 4, {D + 1}), получено {tuple(x.shape)}")
        h = x.transpose(1, 2)
        delta = self.decoder(self.encoder(h)).transpose(1, 2)  # поправка к интерполяции
        m = x[..., -1:]
        return x[..., :D] + delta * m  # известные кадры не меняются


def n_params(model):
    return sum(p.numel() for p in model.parameters())


def rotate_xy(W: np.ndarray, rng, max_deg: float) -> np.ndarray:
    a = np.deg2rad(rng.uniform(-max_deg, max_deg, len(W)))[:, None, None]
    out = W.copy()
    x, y = W[..., 0], W[..., 1]
    out[..., 0], out[..., 1] = np.cos(a) * x - np.sin(a) * y, np.sin(a) * x + np.cos(a) * y
    return out


def fixed_eval_set(W, L, seed):
    rng = np.random.RandomState(seed + 1000 * L)
    starts = random_starts(len(W), W.shape[1], L, rng)
    M = np.stack([gap_mask(W.shape[1], L, s) for s in starts])
    X, _, _ = normalize(W, M)
    return X, M, interpolate(X, M)


def predict(model, X_interp, M, batch=1024):
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(M), batch):
            out.append(model(torch.from_numpy(model_input(X_interp[i:i + batch], M[i:i + batch]))).numpy())
    return np.concatenate(out)


# ---------- обучение ----------
def train_one(bottleneck, seed, data, cfg, out_dir, evalsets, epochs=None):
    torch.manual_seed(seed)
    np.random.seed(seed)
    torch.use_deterministic_algorithms(True, warn_only=True)
    rng = np.random.RandomState(seed)
    tc = cfg["train"]
    Wtr = data["W"][data["split"] == "train"]
    T = Wtr.shape[1]
    model = ConvAutoencoder(cfg["model"]["channels"], bottleneck)
    opt = torch.optim.Adam(model.parameters(), lr=tc["lr"], weight_decay=tc["weight_decay"])
    run_dir = os.path.join(out_dir, "runs", f"ae_b{bottleneck}_s{seed}")
    os.makedirs(run_dir, exist_ok=True)
    lo, hi = cfg["train_gap_range"]
    best, best_state, best_epoch, wait, log = np.inf, None, 0, 0, []
    for epoch in range(1, (epochs or tc["epochs"]) + 1):
        t0 = time.time()
        model.train()
        order = rng.permutation(len(Wtr))
        total = 0.0
        for i in range(0, len(order), tc["batch_size"]):
            Wb = rotate_xy(Wtr[order[i:i + tc["batch_size"]]], rng, tc["rotate_deg"])
            Ls = rng.randint(lo, hi + 1, size=len(Wb))
            M = np.zeros((len(Wb), T), bool)
            for k, L in enumerate(Ls):
                s = rng.randint(1, T - L)
                M[k, s:s + L] = True
            X, _, _ = normalize(Wb, M)
            Xi = interpolate(X, M)
            pred = model(torch.from_numpy(model_input(Xi, M)))
            mt = torch.from_numpy(M.astype(np.float32))[..., None]
            loss = ((pred - torch.from_numpy(X)).abs() * mt).sum() / (mt.sum() * D)  # MAE по стёртым кадрам
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(Wb)
        row = {"epoch": epoch, "train_mae": total / len(Wtr), "seconds": 0.0}
        for L, (X, M, Xi) in evalsets["val"].items():
            row[f"val_mae_L{L}"] = float(mae_masked(predict(model, Xi, M), X, M).mean())
        score = float(np.mean([row[f"val_mae_L{L}"] for L in evalsets["val"]]))
        row["val_mae_mean"], row["seconds"] = score, round(time.time() - t0, 2)
        log.append(row)
        if score < best:
            best, best_epoch, wait = score, epoch, 0
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        else:
            wait += 1
            if wait >= tc["patience"]:
                break
    model.load_state_dict(best_state)
    torch.save({"bottleneck": bottleneck, "channels": cfg["model"]["channels"], "seed": seed,
                "state_dict": model.state_dict()}, os.path.join(run_dir, "model.pt"))
    pd.DataFrame(log).to_csv(os.path.join(run_dir, "log.csv"), index=False)
    res = {"bottleneck": bottleneck, "seed": seed, "best_epoch": best_epoch, "epochs_run": len(log),
           "val_mae_mean": best, "n_params": n_params(model)}
    res.update({f"val_mae_L{L}": log[best_epoch - 1][f"val_mae_L{L}"] for L in evalsets["val"]})
    return res


def load_model(path):
    ck = torch.load(path, map_location="cpu", weights_only=False)
    m = ConvAutoencoder(ck["channels"], ck["bottleneck"])
    m.load_state_dict(ck["state_dict"])
    m.eval()
    return m


# ---------- полный эксперимент ----------
def run(data, cfg, out_dir, epochs=None):
    seeds, levels = cfg["train"]["seeds"], cfg["gap_levels"]
    evalsets = {part: {L: fixed_eval_set(data["W"][data["split"] == part], L, cfg["split"]["seed"]) for L in levels}
                for part in ("val", "test")}
    # базовый метод на валидации (параметров нет — только для сравнения)
    base_val = {L: float(mae_masked(Xi, X, M).mean()) for L, (X, M, Xi) in evalsets["val"].items()}
    runs_ = [train_one(b, s, data, cfg, out_dir, evalsets, epochs)
             for b in cfg["model"]["bottleneck_grid"] for s in seeds]
    df = pd.DataFrame(runs_)
    df.to_csv(os.path.join(out_dir, "ae_val.csv"), index=False)
    summ = df.groupby("bottleneck")["val_mae_mean"].agg(["mean", "std"]).reset_index()
    chosen = int(summ.sort_values("mean", kind="stable").iloc[0]["bottleneck"])  # выбор только по валидации
    sel = {"baseline_val": base_val, "runs": runs_, "val_summary": summ.to_dict(orient="records"),
           "chosen_bottleneck": chosen}
    json.dump(sel, open(os.path.join(out_dir, "selection.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    # ---- тест: интерполяция и выбранный автоэнкодер ----
    test_idx = np.flatnonzero(data["split"] == "test")
    models = {s: load_model(os.path.join(out_dir, "runs", f"ae_b{chosen}_s{s}", "model.pt")) for s in seeds}
    rows, per_seed, details = [], {}, {}
    for L, (X, M, Xi) in evalsets["test"].items():
        e_base = mae_masked(Xi, X, M)
        e_ae = {s: mae_masked(predict(m, Xi, M), X, M) for s, m in models.items()}
        per_seed[L] = {str(s): float(e.mean()) for s, e in e_ae.items()}
        e0 = e_ae[seeds[0]]
        details[L] = (X, M, Xi, e_base, e0)
        rows.append({"gap_frames": L, "windows": int(len(M)), "interp_mae": float(e_base.mean()),
                     "ae_mae_mean": float(np.mean(list(per_seed[L].values()))),
                     "ae_mae_std": float(np.std(list(per_seed[L].values()), ddof=1)) if len(seeds) > 1 else 0.0,
                     "ae_better_windows": int((e0 < e_base).sum()), "ae_worse_windows": int((e0 > e_base).sum()),
                     "interp_median": float(np.median(e_base)), "ae_median": float(np.median(e0))})
    table = pd.DataFrame(rows)
    table["relative_change_pct"] = 100 * (table["ae_mae_mean"] - table["interp_mae"]) / table["interp_mae"]
    table.to_csv(os.path.join(out_dir, "results_table.csv"), index=False)

    # ошибка по точкам руки (длинный пропуск, первая модель)
    Lmax = max(levels)
    X, M, Xi, e_base, e0 = details[Lmax]
    pred0 = predict(models[seeds[0]], Xi, M)
    def per_point(P):
        e = np.abs(P - X).reshape(len(X), X.shape[1], 21, 3).mean(3)
        return (e * M[..., None]).sum((0, 1)) / M.sum()
    pts = pd.DataFrame({"point": range(21), "interp_mae": per_point(Xi), "ae_mae": per_point(pred0)})
    pts.to_csv(os.path.join(out_dir, "per_point.csv"), index=False)

    # по участникам
    part = data["participant_id"][test_idx]
    bp = []
    for L, (X, M, Xi, eb, ea) in details.items():
        for p in sorted(set(part.tolist())):
            k = part == p
            bp.append({"gap_frames": L, "participant_id": int(p), "windows": int(k.sum()),
                       "interp_mae": float(eb[k].mean()), "ae_mae": float(ea[k].mean())})
    pd.DataFrame(bp).to_csv(os.path.join(out_dir, "per_participant.csv"), index=False)

    # зависимость ошибки от длины пропуска 1..8 (модель уже выбрана; тест только читается)
    curve = []
    Wte = data["W"][test_idx]
    for L in range(1, cfg["train_gap_range"][1] + 1):
        X, M, Xi = fixed_eval_set(Wte, L, cfg["split"]["seed"] + 7)
        curve.append({"gap_frames": L, "interp_mae": float(mae_masked(Xi, X, M).mean()),
                      "ae_mae": float(mae_masked(predict(models[seeds[0]], Xi, M), X, M).mean())})
    pd.DataFrame(curve).to_csv(os.path.join(out_dir, "gap_length_curve.csv"), index=False)

    # худшие случаи для разбора
    X, M, Xi, eb, ea = details[Lmax]
    worst = np.argsort(-ea)[:20]
    pd.DataFrame({"sequence_id": data["sequence_id"][test_idx][worst], "participant_id": part[worst],
                  "interp_mae": eb[worst], "ae_mae": ea[worst]}).to_csv(os.path.join(out_dir, "worst_windows.csv"), index=False)

    fig_dir = os.path.join(out_dir, "figures")
    os.makedirs(fig_dir, exist_ok=True)
    plot_curves(out_dir, chosen, seeds, levels, base_val, fig_dir)
    plot_gap_curve(pd.DataFrame(curve), os.path.join(fig_dir, "gap_length_curve.png"))
    gain = eb - ea
    plot_example(X, M, Xi, pred0, int(np.argmax(gain)), "автоэнкодер лучше всего", os.path.join(fig_dir, "example_best.png"))
    plot_example(X, M, Xi, pred0, int(np.argmin(gain)), "автоэнкодер хуже всего", os.path.join(fig_dir, "example_worst.png"))

    summary = {"test_windows": int(len(test_idx)), "test_participants": sorted(set(part.tolist())),
               "chosen_bottleneck": chosen, "results": rows, "ae_test_mae_per_seed": per_seed}
    json.dump(summary, open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    with open(os.path.join(out_dir, "results_table.md"), "w", encoding="utf-8") as fh:
        f = lambda v: f"{v:.4f}".replace(".", ",")
        fh.write(f"Тест: {len(test_idx)} окон, участники {summary['test_participants']}; MAE в длинах ладони\n\n")
        fh.write("| Метод | " + " | ".join(f"MAE валид., L={L}" for L in levels) + " | "
                 + " | ".join(f"MAE тест, L={L}" for L in levels) + " |\n|---|" + "---|" * (2 * len(levels)) + "\n")
        fh.write("| Линейная интерполяция | " + " | ".join(f(base_val[L]) for L in levels) + " | "
                 + " | ".join(f(r["interp_mae"]) for r in rows) + " |\n")
        for r in runs_:
            tested = r["bottleneck"] == chosen
            fh.write(f"| Автоэнкодер, горло {r['bottleneck']}, seed {r['seed']} | "
                     + " | ".join(f(r[f'val_mae_L{L}']) for L in levels) + " | "
                     + " | ".join(f(per_seed[L][str(r['seed'])]) if tested else "—" for L in levels) + " |\n")
    return summary


# ---------- рисунки ----------
def plot_curves(out_dir, b, seeds, levels, base_val, fig_dir):
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    for s in seeds:
        log = pd.read_csv(os.path.join(out_dir, "runs", f"ae_b{b}_s{s}", "log.csv"))
        ax[0].plot(log["epoch"], log["train_mae"], label=f"обучение, seed {s}")
        ax[0].plot(log["epoch"], log["val_mae_mean"], "--", label=f"валидация, seed {s}")
        for L in levels:
            ax[1].plot(log["epoch"], log[f"val_mae_L{L}"], label=f"L={L}, seed {s}")
    for L in levels:
        ax[1].axhline(base_val[L], color="grey", ls=":", lw=1)
        ax[1].text(1, base_val[L], f" интерполяция, L={L}", fontsize=7, va="bottom", color="grey")
    ax[0].set(xlabel="Эпоха", ylabel="MAE, длины ладони", title=f"Автоэнкодер (горло {b}): ошибка")
    ax[1].set(xlabel="Эпоха", ylabel="MAE на валидации, длины ладони", title="Валидация по длине пропуска")
    for a in ax:
        a.grid(alpha=0.3)
        a.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(fig_dir, "learning_curves.png"), dpi=150)
    plt.close(fig)


def plot_gap_curve(df, path):
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.plot(df["gap_frames"], df["interp_mae"], "o-", label="Линейная интерполяция")
    ax.plot(df["gap_frames"], df["ae_mae"], "s-", label="Автоэнкодер")
    ax.set(xlabel="Длина пропуска, кадров", ylabel="MAE на тесте, длины ладони")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_example(X, M, Xi, P, i, title, path):
    T = X.shape[1]
    miss = np.flatnonzero(M[i])
    mid = miss[len(miss) // 2]
    fig, ax = plt.subplots(1, 3, figsize=(13, 4))
    tip = 8 * 3  # кончик указательного пальца, x
    for k, (name, A, style) in enumerate([("истина", X, "k-"), ("интерполяция", Xi, "b--"), ("автоэнкодер", P, "r-")]):
        ax[0].plot(range(T), A[i, :, tip], style, label=name)
        ax[1].plot(range(T), A[i, :, tip + 1], style, label=name)
    for a, lab in zip(ax[:2], ["x", "y"]):
        a.axvspan(miss[0] - 0.5, miss[-1] + 0.5, color="orange", alpha=0.2, label="стёртые кадры")
        a.set(xlabel="Кадр", ylabel=f"{lab} кончика указательного, длины ладони")
        a.grid(alpha=0.3)
    ax[0].legend(fontsize=8)
    for name, A, color in [("истина", X, "black"), ("интерполяция", Xi, "tab:blue"), ("автоэнкодер", P, "tab:red")]:
        pts = A[i, mid].reshape(21, 3)
        for a_, b_ in HAND_EDGES:
            ax[2].plot([pts[a_, 0], pts[b_, 0]], [pts[a_, 1], pts[b_, 1]], color=color, lw=1.3)
        ax[2].plot([], [], color=color, label=name)
    ax[2].invert_yaxis()
    ax[2].set_aspect("equal")
    ax[2].set_title(f"кадр {mid + 1} (середина пропуска)", fontsize=9)
    ax[2].legend(fontsize=8)
    ax[2].axis("off")
    e_i = np.abs(Xi[i] - X[i]).mean(1)[M[i]].mean()
    e_a = np.abs(P[i] - X[i]).mean(1)[M[i]].mean()
    fig.suptitle(f"{title}: MAE интерполяции {e_i:.3f}, автоэнкодера {e_a:.3f} длин ладони", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def export_onnx(out_dir, cfg, chosen):
    model = load_model(os.path.join(out_dir, "runs", f"ae_b{chosen}_s{cfg['train']['seeds'][0]}", "model.pt"))
    T = cfg["window"]
    path = os.path.join(out_dir, "signify_restore.onnx")
    kw = dict(input_names=["window"], output_names=["restored"], opset_version=17,
              dynamic_axes={"window": {0: "batch"}, "restored": {0: "batch"}})
    try:
        torch.onnx.export(model, torch.zeros(1, T, D + 1), path, dynamo=False, **kw)
    except TypeError:
        torch.onnx.export(model, torch.zeros(1, T, D + 1), path, **kw)
    import onnxruntime as ort
    x = np.random.RandomState(0).randn(8, T, D + 1).astype(np.float32)
    x[..., -1] = 0
    x[:, 5:9, -1] = 1
    with torch.no_grad():
        ref = model(torch.from_numpy(x)).numpy()
    got = ort.InferenceSession(path, providers=["CPUExecutionProvider"]).run(None, {"window": x})[0]
    return float(np.abs(ref - got).max())
