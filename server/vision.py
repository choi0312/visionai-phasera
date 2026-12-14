"""Local visual routing and the lightweight KoMaP U-Net."""

import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np
import wasmtime
from PIL import Image

DATA = Path(__file__).resolve().parent / "data"
phases = [
    [
        "Al 기지",
        "#997F4C",
        "합금의 바탕입니다. 분할 경계가 끊기거나 누락된 곳을 원본과 비교하세요.",
    ],
    [
        "초정 Si",
        "#4CB24C",
        "굵고 각진 입자가 국소적으로 몰려 있다면 크기와 형상을 추가로 측정하세요.",
    ],
    [
        "Al₃Ni",
        "#194C99",
        "강성에 기여하는 조직입니다. 조대한 초정 입자는 주조성·연신율 검토가 필요합니다.",
    ],
    [
        "공정 Si",
        "#CCCCCC",
        "미세한 줄무늬의 분포를 살피고 길게 이어지거나 뭉친 부분은 확대해 확인하세요.",
    ],
]


@lru_cache
def routing_profile():
    return json.loads((DATA / "profile.json").read_text())


def describe(im):
    w, h = im.size
    a = np.asarray(im.convert("RGB"))[
        ((np.arange(96) + 0.5) * h / 96).astype(int)[:, None],
        ((np.arange(96) + 0.5) * w / 96).astype(int),
    ].astype(float)
    g = a.mean(-1)
    hist = np.bincount((g / 16).astype(int).ravel(), minlength=16) / g.size
    v = [np.mean(a.max(-1) - a.min(-1)) / 48, g.std() / 64]
    for d in [1, 5, 17]:
        for delta in (g[d:] - g[:-d], g[:, d:] - g[:, :-d]):
            b = np.abs(delta)
            v.extend([b.mean() / 50, (b > 18).mean(), (b > 63).mean()])
    return np.round(np.r_[np.sqrt(hist), v], 5)


def spatial(im):
    # Coarse shape, colour and texture. Neither filename nor anomaly labels are features.
    x = np.asarray(im.resize((12, 12), Image.Resampling.BILINEAR), dtype=float) / 255
    return np.r_[describe(im), x.reshape(-1) / 5]


@lru_cache
def catalog():
    return np.load(DATA / "products.npz", allow_pickle=False)


def route(im):
    return assess(im)[0]


def assess(im):
    profile = routing_profile()
    v = spatial(im)
    a, b = [
        np.linalg.norm(np.asarray(profile[k]) - v[:36], axis=1).min()
        for k in ("a", "b")
    ]
    evidence = {
        "alloyDistance": round(float(a), 3),
        "productDistance": round(float(b), 3),
        "limit": round(float(profile["radius"]), 3),
    }
    if a <= profile["radius"] and a < 0.85 * b:
        return "alloy", evidence
    d = np.linalg.norm(catalog()["features"] - v, axis=1)
    order = d.argsort()[:3]
    votes = Counter()
    for i in order:
        votes[str(catalog()["names"][i])] += 1 / (d[i] + 0.0001)
    name = votes.most_common(1)[0][0]
    if d.min() > 0.92 or votes[name] / votes.total() < 0.48:
        return None, evidence
    return name, evidence


@lru_cache
def engine():
    cfg = wasmtime.Config()
    cfg.wasm_simd = True
    e = wasmtime.Engine(cfg)
    return e, wasmtime.Module.from_file(e, str(DATA / "net.wasm"))


def segment(im):
    e, module = engine()
    store = wasmtime.Store(e)
    fn = wasmtime.Instance(store, module, []).exports(store)
    x = np.asarray(
        im.convert("L").resize((512, 368), Image.Resampling.BILINEAR), dtype=np.float64
    )
    x = ((x - x.mean()) / max(10, x.std(ddof=1))).astype("<f4")
    mem = fn["memory"]
    mem.write(store, (DATA / "weights.bin").read_bytes(), fn["weights"](store))
    mem.write(store, x.tobytes(), fn["feed"](store))
    p = fn["run"](store)
    y = np.frombuffer(mem.read(store, p, p + x.size), dtype="uint8").reshape(x.shape)
    palette = np.array(
        [list(bytes.fromhex(c[1:])) for _, c, _ in phases], dtype=np.uint8
    )
    numbers = np.bincount(y.ravel(), minlength=4)
    info = [
        {
            "label": name,
            "color": color,
            "guide": guide,
            "pixels": int(n),
            "percent": round(100 * float(n) / x.size, 2),
        }
        for (name, color, guide), n in zip(phases, numbers)
    ]
    return Image.fromarray(palette[y]), info
