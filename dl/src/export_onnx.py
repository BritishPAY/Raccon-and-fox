"""Экспорт выбранной сети в ONNX для браузера (Signify, onnxruntime-web) и проверка совпадения прогнозов."""
from __future__ import annotations

import json
import os

import numpy as np
import torch

from .data import FEATURE_NAMES
from .train import load_net


def export(cfg: dict, out_dir: str, data: dict | None = None) -> dict:
    sel = json.load(open(os.path.join(out_dir, "selection.json"), encoding="utf-8"))
    arch, seed = sel["chosen_arch"], cfg["train"]["seeds"][0]
    model = load_net(os.path.join(out_dir, "runs", f"{arch}_s{seed}", "model.pt"))
    T, D = cfg["frames"], len(FEATURE_NAMES)
    path = os.path.join(out_dir, "signify_model.onnx")
    kw = dict(input_names=["features"], output_names=["logits"], opset_version=17,
              dynamic_axes={"features": {0: "batch"}, "logits": {0: "batch"}})
    try:  # в новых версиях PyTorch явно выбираем классический экспорт
        torch.onnx.export(model, torch.zeros(1, T, D), path, dynamo=False, **kw)
    except TypeError:  # старые версии не знают параметра dynamo
        torch.onnx.export(model, torch.zeros(1, T, D), path, **kw)

    import onnxruntime as ort
    sess = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
    x = data["X"][data["split"] == "test"][:64] if data is not None else np.random.randn(8, T, D).astype(np.float32)
    with torch.no_grad():
        ref = model(torch.from_numpy(x)).numpy()
    got = sess.run(None, {"features": x})[0]
    check = {"max_abs_diff_logits": float(np.abs(ref - got).max()),
             "same_argmax": bool((ref.argmax(1) == got.argmax(1)).all()), "checked_records": int(len(x))}

    spec = {"model": os.path.basename(path), "arch": arch, "seed": seed, "classes": cfg["signs"],
            "frames": T, "features": FEATURE_NAMES, "min_hand_frames": cfg["min_hand_frames"],
            "preprocessing": [
                "одна ведущая рука; если это левая рука — x → 1 − x для руки и лица",
                "обрезать запись от первого до последнего кадра с рукой, пропуски интерполировать линейно",
                "shape: точки 1..20 минус запястье (0), делить на |0→9|",
                "loc: (запястье − кончик носа face[1]) / |face[33] − face[263]| по x,y, клип [−10, 10]",
                "hand_size: |0→9| / |face[33] − face[263]|, клип [0, 10]",
                "present: 1, если рука найдена в кадре, иначе 0",
                f"привести к {T} кадрам линейной интерполяцией (present — ближайший кадр)",
                "нормализация уже внутри модели; выход — логиты, softmax на стороне браузера"],
            "check": check}
    with open(os.path.join(out_dir, "signify_model.json"), "w", encoding="utf-8") as fh:
        json.dump(spec, fh, ensure_ascii=False, indent=2)
    return check
