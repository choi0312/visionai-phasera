"""Build routing features and normal references using local dataset copies."""

import argparse
import io
import json
import sys
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
from vision import DATA, describe, spatial


def prepare(train, mvtec, normal_root):
    with ZipFile(train) as archive:
        alloy = np.array(
            [
                describe(Image.open(io.BytesIO(archive.read(key))))
                for key in sorted(archive.namelist())
                if key.endswith("_image.png")
            ]
        )
    if len(alloy) < 2:
        raise ValueError("Expected at least two KoMaP *_image.png files")
    dist = np.linalg.norm(alloy[:, None] - alloy[None, :], axis=-1)
    dist[dist == 0] = 100
    radius = float(np.quantile(dist.min(axis=1), 0.975) * 1.1)

    # Only the category (first folder) is retained. The fault name is never a model input.
    sources = (ROOT / "tools/products.txt").read_text().splitlines()
    names, features = [], []
    for key in sources:
        with Image.open(mvtec / key) as im:
            features.append(spatial(im.convert("RGB")))
        names.append(key.split("/")[0])
    features = np.stack(features)
    refs = json.loads((DATA / "reference.json").read_text())["refs"]
    (DATA / "refs").mkdir(exist_ok=True)
    for ref in refs:
        assert "/train/good/" in ref["source"]
        with Image.open(normal_root / ref["source"]) as im:
            photo = im.convert("RGB")
            photo.thumbnail((512, 512), Image.Resampling.LANCZOS)
            photo.save(DATA / "refs" / (ref["id"] + ".png"))
    profile = {"a": alloy.tolist(), "b": features[:, :36].tolist(), "radius": radius}
    (DATA / "profile.json").write_text(json.dumps(profile, separators=(",", ":")))
    np.savez_compressed(DATA / "products.npz", features=features, names=names)
    print(
        f"KoMaP: {len(alloy)}, MVTec: {len(names)}, references: {len(refs)}, radius: {radius:.4f}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", type=Path, required=True, help="KoMaP train.zip")
    parser.add_argument(
        "--mvtec",
        type=Path,
        required=True,
        help="Root containing bottle/, cable/, etc.",
    )
    parser.add_argument(
        "--normal-root", type=Path, help="Optional separate root for train/good/"
    )
    args = parser.parse_args()
    prepare(args.train, args.mvtec, args.normal_root or args.mvtec)
