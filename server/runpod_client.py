"""Image inference on the private Phasera endpoint. Credentials stay on the server."""

import base64
import io
import json
import os
import re

import requests

ENDPOINT = os.environ.get("PHASERA_ENDPOINT", "")
REMOTE_MODEL = "Qwen/Qwen3-VL-8B-Instruct"
ENABLED = os.environ.get("PHASERA_BACKEND") == "runpod"


def ready():
    return bool(
        re.fullmatch("[a-zA-Z0-9_-]{6,64}", ENDPOINT)
        and os.environ.get("RUNPOD_API_KEY")
    )


def encode(im, bound):
    frame = im.copy()
    frame.thumbnail((bound, bound))
    data = io.BytesIO()
    frame.save(data, format="JPEG", quality=96)
    payload = base64.b64encode(data.getvalue()).decode()
    return {
        "type": "image_url",
        "image_url": {"url": "data:image/jpeg;base64," + payload},
    }


def remote(photo, normal, criteria, emit):
    if not ready():
        raise RuntimeError("Endpoint not configured")
    msg = [encode(photo, 640)] + [encode(i, 384) for i in normal]
    msg.append(
        {
            "type": "text",
            "text": "Inspect only the first photo. Photos 2 & 3 are normal references. Rule: "
            + criteria["spec"]
            + " "
            + criteria["guide"]
            + " Respond only in two lines. First line exactly one of NORMAL, ANOMALY or UNCERTAIN. Second line a short Korean sentence citing observed differences with location. No headings.",
        }
    )
    payload = {
        "model": REMOTE_MODEL,
        "messages": [{"role": "user", "content": msg}],
        "max_tokens": 175,
        "temperature": 0,
        "stream": True,
    }
    headers = {"Authorization": "Bearer " + os.environ["RUNPOD_API_KEY"]}
    emit("connect", "RunPod GPU 요청 · Qwen3-VL")
    endpoint = f"https://api.runpod.ai/v2/{ENDPOINT}/openai/v1/chat/completions"
    with requests.post(
        endpoint,
        headers=headers,
        json=payload,
        stream=True,
        timeout=(12, 420),
        allow_redirects=False,
    ) as r:
        if r.status_code != 200:
            raise RuntimeError("RunPod HTTP " + str(r.status_code))
        emit("infer", "입력 1장과 정상 2장 비교 요청")
        out = ""
        ended = False
        for row in r.iter_lines(decode_unicode=False):
            if not row.startswith(b"data:"):
                continue
            token = row[5:].strip()
            if token == b"[DONE]":
                break
            packet = json.loads(token)
            if packet.get("error"):
                raise RuntimeError("RunPod worker failed")
            choices = packet.get("choices")
            if not choices:
                continue
            part = choices[0]
            delta = part.get("delta", {}).get("content") or ""
            if delta and not out:
                emit("respond", "판정 근거 수신")
            out += delta
            if "\n" in out.strip():
                emit("token", out.strip().split("\n", 1)[1].strip())
            if part.get("finish_reason") == "stop":
                ended = True
        if not ended:
            raise ValueError("Incomplete RunPod response")
        return out


def warm():
    """An operator can wake the model without sending any inspection photographs."""
    url = f"https://api.runpod.ai/v2/{ENDPOINT}/openai/v1/chat/completions"
    with requests.post(
        url,
        headers={"Authorization": "Bearer " + os.environ["RUNPOD_API_KEY"]},
        json={
            "model": REMOTE_MODEL,
            "messages": [{"role": "user", "content": "Say OK."}],
            "max_tokens": 3,
            "temperature": 0,
            "stream": True,
        },
        stream=True,
        timeout=(12, 420),
        allow_redirects=False,
    ) as response:
        if response.status_code != 200:
            raise RuntimeError("Model preparation failed")
        for line in response.iter_lines(decode_unicode=False):
            if line.startswith(b"data:") and b"[DONE]" not in line:
                choices = json.loads(line[5:]).get("choices", [])
                if choices and choices[0].get("finish_reason") in {"stop", "length"}:
                    return True
    raise RuntimeError("No model response")
