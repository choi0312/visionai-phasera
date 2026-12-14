"""Fetch the pinned public MLX model into the project, with size/hash checks."""

import hashlib
import json
import subprocess
from pathlib import Path

MODEL = "mlx-community/Qwen3-VL-4B-Instruct-4bit"
REV = "2fd8dacbdb8f1e54b8c005f081ec5bf79c56376b"
BASE = Path(__file__).resolve().parents[1] / ".local/model"


def verified(path, meta):
    if not path.is_file() or path.stat().st_size != meta["size"]:
        return False
    if "lfs" in meta:
        with path.open("rb") as fp:
            return (
                hashlib.file_digest(fp, "sha256").hexdigest() == meta["lfs"]["sha256"]
            )
    data = path.read_bytes()
    header = f"blob {len(data)}\0".encode()
    return hashlib.sha1(header + data).hexdigest() == meta["blobId"]


def fetch():
    BASE.mkdir(parents=True, exist_ok=True)
    curl = ["curl", "-fsSL", "--retry", "3", "--connect-timeout", "20"]
    files = json.loads(
        subprocess.check_output(
            curl
            + [f"https://huggingface.co/api/models/{MODEL}/revision/{REV}?blobs=true"]
        )
    )["siblings"]
    for f in sorted(files, key=lambda f: -f.get("size", 0)):
        name = f["rfilename"]
        if (
            not name.endswith((".jinja", ".json", ".safetensors", ".txt", "README.md"))
            or Path(name).name != name
        ):
            continue
        dst = BASE / name
        if verified(dst, f):
            continue
        tmp = dst.with_suffix(dst.suffix + ".part")
        print("Downloading", name, f.get("size"), flush=True)
        url = f"https://huggingface.co/{MODEL}/resolve/{REV}/{name}"
        for attempt in range(5):
            if tmp.exists() and tmp.stat().st_size >= f["size"]:
                if verified(tmp, f):
                    break
                tmp.unlink()
            response = subprocess.run(
                curl
                + [
                    "--speed-time",
                    "60",
                    "--speed-limit",
                    "1024",
                    "-C",
                    "-",
                    "-o",
                    str(tmp),
                    url,
                ],
                check=False,
            )
            if response.returncode == 33:
                tmp.unlink(missing_ok=True)
            if verified(tmp, f):
                break
        else:
            raise RuntimeError(f"{name} failed verification. Restart to resume.")
        tmp.replace(dst)
    (BASE / ".ready").write_text(REV)


if __name__ == "__main__":
    fetch()
