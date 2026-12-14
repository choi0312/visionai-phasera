"""MLX inference stays on one worker thread. Only the public verdict + evidence are emitted."""

import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor

import runpod_client
from model_download import BASE, REV

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="qwen")
_runtime = None
_timer = None


def ready():
    if runpod_client.ENABLED:
        return runpod_client.ready()
    return (BASE / ".ready").exists() and (BASE / ".ready").read_text().strip() == REV


def release():
    global _runtime
    if _runtime is not None:
        import gc

        import mlx.core as mx

        _runtime = None
        gc.collect()
        mx.clear_cache()


def infer(photo, normal, criteria, emit):
    global _runtime, _timer
    if not ready():
        raise RuntimeError("model not ready")
    if runpod_client.ENABLED:
        return parse_verdict(runpod_client.remote(photo, normal, criteria, emit))
    if _timer:
        _timer.cancel()
    try:
        if _runtime is None:
            emit("load", "Qwen3-VL 모델 로딩")
            from mlx_vlm import load

            _runtime = load(str(BASE))
        from mlx_vlm import stream_generate
        from mlx_vlm.prompt_utils import apply_chat_template

        model, processor = _runtime
        prompt = f"""You are inspecting a {criteria["category"]} in image 1. Only classify image 1.
Images 2 and 3 are verified NORMAL reference photos. Compare corresponding parts, ignoring small orientation and lighting differences. Look for localized structural breaks or foreign material. Never infer defects from the filename. Use only visible evidence.
Inspection spec: {criteria["spec"]}
{criteria["guide"]}
Return exactly two lines. First line must be one of NORMAL, ANOMALY, UNCERTAIN. Second line must be a short Korean sentence describing a specific visible feature and its location that explains why the target matches or differs from the references. No headings or reasoning steps."""
        text = apply_chat_template(processor, model.config, prompt, num_images=3)
        images = [photo.copy(), *normal]
        for i, bound in zip(images, [640, 384, 384]):
            i.thumbnail((bound, bound))
        emit("infer", "입력 1장과 정상 2장 비교")
        out = ""
        for part in stream_generate(
            model,
            processor,
            text,
            image=images,
            max_tokens=140,
            temperature=0.0,
            verbose=False,
        ):
            out += part.text
            if "\n" in out.strip():
                emit("token", out.strip().split("\n", 1)[1].strip())
        return parse_verdict(out)
    finally:
        _timer = threading.Timer(180, lambda: pool.submit(release))
        _timer.daemon = True
        _timer.start()


def parse_verdict(out):
    hit = re.match(
        r"^[\s*#\-]*(NORMAL|ANOMALY|UNCERTAIN)\b[\s:*\-]*(.+)",
        out,
        re.IGNORECASE | re.DOTALL,
    )
    if not hit or len(hit[2].strip()) < 4:
        raise ValueError("invalid model output")
    return {
        "suggestion": {
            "NORMAL": "normal",
            "ANOMALY": "anomaly",
            "UNCERTAIN": "review",
        }[hit[1].upper()],
        "reason": hit[2].strip(),
    }
