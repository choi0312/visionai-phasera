"""Evaluate the served U-Net on the local KoMaP validation archive."""

import argparse
import io
import sys
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from vision import phases, segment


def measure(archive):
    palette = np.array([list(bytes.fromhex(row[1][1:])) for row in phases])
    confusion = np.zeros((2, 2), dtype=int)
    with ZipFile(archive) as z:
        keys = sorted(k for k in z.namelist() if k.endswith("_image.png"))
        if not keys:
            raise ValueError("No *_image.png files found")
        for key in keys:
            target = Image.open(io.BytesIO(z.read(key))).convert("RGB")
            mask = key.replace("/images/", "/masks/").replace("_image.png", "_mask.png")
            gold = np.asarray(Image.open(io.BytesIO(z.read(mask))).convert("RGB"))
            primary, eutectic = [
                np.all(gold == palette[i], axis=-1).sum() for i in (1, 3)
            ]
            _, parts = segment(target)
            pred = parts[3]["pixels"] > parts[1]["pixels"]
            confusion[int(eutectic > primary), int(pred)] += 1
    tn, fp, fn, tp = confusion.ravel()
    print(
        f"Accuracy: {(tn + tp) / len(keys):.1%} ({tn + tp}/{len(keys)}) | TP {tp} TN {tn} FP {fp} FN {fn}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("valid", type=Path)
    measure(parser.parse_args().valid)
