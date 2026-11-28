"""Модели: базовая (логистическая регрессия по среднему и разбросу) и две нейросети.

Обе сети получают вход (B, T, D) и возвращают логиты (B, K). Нормализация
признаков (среднее и СКО по обучающей части) хранится внутри модели как буфер,
поэтому сохранённые веса и ONNX-файл принимают «сырые» признаки из data.py.
"""
from __future__ import annotations

import numpy as np
import torch
from torch import nn
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


# ---------- базовый метод ----------
def window_stats(X: np.ndarray) -> np.ndarray:
    """(N, T, D) → (N, 2D): среднее и стандартное отклонение каждого признака по времени."""
    return np.concatenate([X.mean(axis=1), X.std(axis=1)], axis=1)


def make_baseline(C: float, seed: int = 42):
    return make_pipeline(StandardScaler(), LogisticRegression(C=C, max_iter=3000, random_state=seed))


# ---------- нейросети ----------
class Normalize(nn.Module):
    def __init__(self, mean: np.ndarray, std: np.ndarray):
        super().__init__()
        self.register_buffer("mean", torch.as_tensor(mean, dtype=torch.float32))
        self.register_buffer("std", torch.as_tensor(np.maximum(std, 1e-6), dtype=torch.float32))

    def forward(self, x):
        return (x - self.mean) / self.std


def _check_input(x: torch.Tensor, d: int):
    if x.dim() != 3 or x.shape[-1] != d:
        raise ValueError(f"ожидается тензор (batch, кадры, {d}), получено {tuple(x.shape)}")


class GRUClassifier(nn.Module):
    """Двунаправленная GRU; выходы по времени сводятся средним и максимумом."""

    def __init__(self, d_in, n_classes, mean, std, hidden=128, layers=2, dropout=0.3):
        super().__init__()
        self.d_in = d_in
        self.norm = Normalize(mean, std)
        self.gru = nn.GRU(d_in, hidden, num_layers=layers, batch_first=True,
                          bidirectional=True, dropout=dropout if layers > 1 else 0.0)
        self.head = nn.Sequential(nn.Dropout(dropout), nn.Linear(4 * hidden, n_classes))

    def forward(self, x):
        _check_input(x, self.d_in)
        h, _ = self.gru(self.norm(x))  # (B, T, 2H)
        return self.head(torch.cat([h.mean(dim=1), h.amax(dim=1)], dim=1))


class CNNClassifier(nn.Module):
    """Одномерная свёрточная сеть по времени: три свёртки, затем среднее и максимум."""

    def __init__(self, d_in, n_classes, mean, std, channels=128, kernel=5, dropout=0.3):
        super().__init__()
        self.d_in = d_in
        self.norm = Normalize(mean, std)
        p = kernel // 2

        def block(cin, cout, k, pad):
            return nn.Sequential(nn.Conv1d(cin, cout, k, padding=pad), nn.BatchNorm1d(cout), nn.ReLU())

        self.conv = nn.Sequential(block(d_in, channels, kernel, p), block(channels, channels, kernel, p),
                                  block(channels, channels, 3, 1))
        self.head = nn.Sequential(nn.Dropout(dropout), nn.Linear(2 * channels, n_classes))

    def forward(self, x):
        _check_input(x, self.d_in)
        h = self.conv(self.norm(x).transpose(1, 2))  # (B, C, T)
        return self.head(torch.cat([h.mean(dim=2), h.amax(dim=2)], dim=1))


ARCHS = {"gru": GRUClassifier, "cnn": CNNClassifier}


def build(arch: str, d_in: int, n_classes: int, mean, std, params: dict) -> nn.Module:
    return ARCHS[arch](d_in, n_classes, mean, std, **params)


def n_params(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)
