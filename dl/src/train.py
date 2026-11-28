"""Обучение: базовый метод и нейросети. Выбор конфигураций — только по валидации."""
from __future__ import annotations

import json
import os
import time

import joblib
import numpy as np
import pandas as pd
import torch
from torch import nn
from sklearn.metrics import f1_score

from .models import build, make_baseline, n_params, window_stats

N_SHAPE = 60  # первые 60 признаков — форма руки (20 точек × xyz)


def macro_f1(y_true, y_pred, n_classes):
    return float(f1_score(y_true, y_pred, labels=np.arange(n_classes), average="macro", zero_division=0))


def set_seed(seed: int):
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True, warn_only=True)


# ---------- базовый метод ----------
def train_baseline(data: dict, cfg: dict, out_dir: str) -> dict:
    tr, va = data["split"] == "train", data["split"] == "val"
    K = len(cfg["signs"])
    Ftr, Fva = window_stats(data["X"][tr]), window_stats(data["X"][va])
    rows, best = [], None
    for C in cfg["baseline"]["C_grid"]:
        m = make_baseline(C).fit(Ftr, data["y"][tr])
        s = macro_f1(data["y"][va], m.predict(Fva), K)
        rows.append({"C": C, "val_macro_f1": s})
        if best is None or s > best[0]:  # при равенстве остаётся меньшее C (сильнее регуляризация)
            best = (s, C, m)
    pd.DataFrame(rows).to_csv(os.path.join(out_dir, "baseline_val.csv"), index=False)
    joblib.dump(best[2], os.path.join(out_dir, "baseline.joblib"))
    return {"C": best[1], "val_macro_f1": best[0], "grid": rows}


# ---------- аугментация (только обучающая часть) ----------
def augment(x: np.ndarray, a: dict, rng: np.random.RandomState) -> np.ndarray:
    """x: (B, T, D). Поворот формы руки в плоскости кадра, сдвиг места, обрезка по времени, шум."""
    x = x.copy()
    B, T, _ = x.shape
    ang = np.deg2rad(rng.uniform(-a["rotate_deg"], a["rotate_deg"], B))
    c, s = np.cos(ang)[:, None, None], np.sin(ang)[:, None, None]
    pts = x[:, :, :N_SHAPE].reshape(B, T, 20, 3)
    px, py = pts[..., 0].copy(), pts[..., 1].copy()
    pts[..., 0], pts[..., 1] = c * px - s * py, s * px + c * py
    x[:, :, :N_SHAPE] = pts.reshape(B, T, N_SHAPE)
    x[:, :, N_SHAPE:N_SHAPE + 2] += rng.uniform(-a["shift"], a["shift"], (B, 1, 2))  # loc в межглазных единицах
    if a["time_crop"] > 0:  # случайный подотрезок, растянутый обратно до T кадров
        for i in range(B):
            keep = rng.uniform(1 - a["time_crop"], 1.0)
            start = rng.uniform(0, 1 - keep)
            pos = np.clip((start + keep * np.linspace(0, 1, T)) * (T - 1), 0, T - 1)
            lo = np.floor(pos).astype(int)
            hi = np.minimum(lo + 1, T - 1)
            w = (pos - lo)[:, None]
            x[i] = x[i, lo] * (1 - w) + x[i, hi] * w
    x[:, :, :-1] += rng.normal(0, a["noise"], x[:, :, :-1].shape)
    return x.astype(np.float32)


def predict_proba(model: nn.Module, X: np.ndarray, batch: int = 256) -> np.ndarray:
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(X), batch):
            out.append(torch.softmax(model(torch.from_numpy(X[i:i + batch])), dim=1).numpy())
    return np.concatenate(out) if out else np.zeros((0, 0))


# ---------- одна сеть, одно начальное состояние ----------
def train_net(arch: str, seed: int, data: dict, cfg: dict, out_dir: str, epochs: int | None = None) -> dict:
    set_seed(seed)
    rng = np.random.RandomState(seed)
    tr, va = data["split"] == "train", data["split"] == "val"
    Xtr, ytr, Xva, yva = data["X"][tr], data["y"][tr], data["X"][va], data["y"][va]
    K, D = len(cfg["signs"]), Xtr.shape[2]
    flat = Xtr.reshape(-1, D)
    mean, std = flat.mean(0), flat.std(0)
    mean[-1], std[-1] = 0.0, 1.0  # признак present не нормализуем
    model = build(arch, D, K, mean, std, cfg["models"][arch])
    tc = cfg["train"]
    opt = torch.optim.Adam(model.parameters(), lr=tc["lr"], weight_decay=tc["weight_decay"])
    loss_fn = nn.CrossEntropyLoss()
    run_dir = os.path.join(out_dir, "runs", f"{arch}_s{seed}")
    os.makedirs(run_dir, exist_ok=True)

    best_f1, best_epoch, best_state, wait, log = -1.0, 0, None, 0, []
    for epoch in range(1, (epochs or tc["epochs"]) + 1):
        t0 = time.time()
        model.train()
        order = rng.permutation(len(Xtr))
        total = 0.0
        for i in range(0, len(order), tc["batch_size"]):
            idx = order[i:i + tc["batch_size"]]
            xb = torch.from_numpy(augment(Xtr[idx], cfg["augment"], rng))
            yb = torch.from_numpy(ytr[idx])
            opt.zero_grad()
            loss = loss_fn(model(xb), yb)
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
        p = predict_proba(model, Xva)
        val_loss = float(-np.log(p[np.arange(len(yva)), yva] + 1e-12).mean())
        f1 = macro_f1(yva, p.argmax(1), K)
        log.append({"epoch": epoch, "train_loss": total / len(Xtr), "val_loss": val_loss,
                    "val_macro_f1": f1, "val_accuracy": float((p.argmax(1) == yva).mean()),
                    "seconds": round(time.time() - t0, 2)})
        if f1 > best_f1:
            best_f1, best_epoch, wait = f1, epoch, 0
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        else:
            wait += 1
            if wait >= tc["patience"]:  # ранняя остановка
                break
    model.load_state_dict(best_state)  # восстанавливаем лучшие по валидации веса
    torch.save({"arch": arch, "seed": seed, "params": cfg["models"][arch], "d_in": D, "n_classes": K,
                "classes": cfg["signs"], "state_dict": model.state_dict()}, os.path.join(run_dir, "model.pt"))
    pd.DataFrame(log).to_csv(os.path.join(run_dir, "log.csv"), index=False)
    return {"arch": arch, "seed": seed, "best_epoch": best_epoch, "epochs_run": len(log),
            "val_macro_f1": best_f1, "n_params": n_params(model)}


def load_net(path: str) -> nn.Module:
    ck = torch.load(path, map_location="cpu", weights_only=False)
    D, K = ck["d_in"], ck["n_classes"]
    model = build(ck["arch"], D, K, np.zeros(D), np.ones(D), ck["params"])
    model.load_state_dict(ck["state_dict"])
    model.eval()
    return model


def train_all(data: dict, cfg: dict, out_dir: str, epochs: int | None = None) -> dict:
    baseline = train_baseline(data, cfg, out_dir)
    runs = [train_net(a, s, data, cfg, out_dir, epochs) for a in cfg["models"] for s in cfg["train"]["seeds"]]
    df = pd.DataFrame(runs)
    df.to_csv(os.path.join(out_dir, "nets_val.csv"), index=False)
    summary = df.groupby("arch")["val_macro_f1"].agg(["mean", "std"]).reset_index()
    # архитектура выбирается по среднему macro-F1 на валидации; тест до этого момента не используется
    chosen = str(summary.sort_values("mean", ascending=False, kind="stable").iloc[0]["arch"])
    sel = {"baseline": baseline, "nets": runs, "val_summary": summary.to_dict(orient="records"),
           "chosen_arch": chosen}
    with open(os.path.join(out_dir, "selection.json"), "w", encoding="utf-8") as fh:
        json.dump(sel, fh, ensure_ascii=False, indent=2)
    return sel
