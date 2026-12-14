"""Phasera's inspection service."""

import asyncio
import hashlib
import hmac
import io
import json
import logging
import os
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import inference
import numpy as np
import runpod_client
from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from vision import DATA, assess, segment, spatial

ROOT = DATA.parents[1]
ACCESS = os.environ.get("PHASERA_AUTH_HASH", "")
if runpod_client.ENABLED and (len(ACCESS) != 64 or not runpod_client.ready()):
    raise RuntimeError("Cloud access settings missing")
SESSION_SECRET = secrets.token_bytes(32)


def signed(deadline):
    return hmac.digest(SESSION_SECRET, str(deadline).encode(), "sha256").hex()


def session_valid(request):
    t, _, sig = request.cookies.get("__Host-ps", "").partition(".")
    return (
        t.isascii()
        and t.isdigit()
        and len(t) <= 12
        and int(t) > time.time()
        and hmac.compare_digest(sig.encode(), signed(t).encode())
    )


DB = Path(os.environ.get("PHASERA_DB", ROOT / ".local/inspections.db"))
DB.parent.mkdir(parents=True, exist_ok=True)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
)
MAX = 20 * 1024**2
CHECKS = [
    "조직 분포 검토 완료",
    "조대한 초정 Si 확인 필요",
    "Al₃Ni 밀집 구역 확인 필요",
    "공정 Si 형상 재관찰",
    "탄성계수 실측 요청",
]
MODEL = "Qwen3-VL-8B · RunPod" if runpod_client.ENABLED else "Qwen3-VL-4B · MLX 4bit"


class Login(BaseModel):
    password: str = Field(max_length=128)


@app.post("/api/login")
def login(body: Login):
    if not ACCESS or not hmac.compare_digest(
        hashlib.sha256(body.password.encode()).hexdigest(), ACCESS
    ):
        raise HTTPException(401, "접속 암호가 일치하지 않습니다.")
    exp = int(time.time()) + 43200
    resp = Response(status_code=204)
    resp.set_cookie(
        "__Host-ps",
        f"{exp}.{signed(exp)}",
        httponly=True,
        secure=True,
        samesite="strict",
        max_age=43200,
        path="/",
    )
    return resp


@app.post("/api/logout")
def logout():
    resp = Response(status_code=204)
    resp.delete_cookie(
        "__Host-ps", path="/", secure=True, httponly=True, samesite="strict"
    )
    return resp


@app.middleware("http")
async def authorize(request: Request, call_next):
    if (
        ACCESS
        and request.url.path.startswith("/api/")
        and request.url.path != "/api/login"
        and not session_valid(request)
    ):
        return Response(status_code=401)
    if request.method == "POST" and (
        request.headers.get("x-phasera") != "inspection"
        or request.headers.get("sec-fetch-site") == "cross-site"
    ):
        return Response(status_code=403)
    if int(request.headers.get("content-length", "0")) > MAX + 65536:
        return Response(status_code=413)
    resp = await call_next(request)
    if request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


@contextmanager
def db():
    connection = sqlite3.connect(DB, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def setup():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS specs(category TEXT PRIMARY KEY,name TEXT,guide TEXT,spec TEXT,code TEXT);
        CREATE TABLE IF NOT EXISTS refs(id TEXT PRIMARY KEY,category TEXT,photo BLOB,vector BLOB);
        CREATE TABLE IF NOT EXISTS inspections(id TEXT PRIMARY KEY,meta TEXT NOT NULL,photo BLOB,thumb BLOB,mask BLOB,created REAL,approved REAL);
        """)
        if not c.execute("SELECT count(*) FROM specs").fetchone()[0]:
            criteria = json.loads((DATA / "criteria.json").read_text())
            seed = json.loads((DATA / "reference.json").read_text())
            for idx, (category, (name, guide)) in enumerate(criteria.items(), 1):
                c.execute(
                    "INSERT INTO specs VALUES (?,?,?,?,?)",
                    (category, name, guide, seed["specs"][category], f"QC-{idx:02d}"),
                )
            for ref in seed["refs"]:
                photo = (DATA / "refs" / (ref["id"] + ".png")).read_bytes()
                vec = spatial(Image.open(io.BytesIO(photo))).astype("<f4")
                c.execute(
                    "INSERT INTO refs VALUES (?,?,?,?)",
                    (ref["id"], ref["category"], photo, vec.tobytes()),
                )
        c.execute(
            "DELETE FROM inspections WHERE approved IS NULL AND created<?",
            (time.time() - 7200,),
        )


setup()


@app.get("/api/start")
def startup():
    with db() as c:
        categories = []
        for r in c.execute("SELECT code,name,guide,category FROM specs ORDER BY code"):
            ids = [
                x[0]
                for x in c.execute(
                    "SELECT id FROM refs WHERE category=? ORDER BY id", (r["category"],)
                )
            ]
            categories.append(dict(r, refs=ids))
        records = [
            json.loads(r[0])
            for r in c.execute(
                "SELECT meta FROM inspections WHERE approved IS NOT NULL ORDER BY approved DESC"
            )
        ]
    return {
        "categories": categories,
        "records": records,
        "checks": CHECKS,
        "model": MODEL,
        "ready": inference.ready(),
        "secured": bool(ACCESS),
    }


_waking = asyncio.Lock()
_last_ready = 0.0


@app.post("/api/prepare")
async def prepare():
    global _last_ready
    if not runpod_client.ENABLED:
        raise HTTPException(404)
    async with _waking:
        if not _last_ready or time.monotonic() - _last_ready > 25:
            try:
                await asyncio.to_thread(runpod_client.warm)
            except Exception as exc:
                raise HTTPException(
                    503, "외관 모델 응답이 지연됐습니다. 잠시 후 다시 시도하세요."
                ) from exc
            _last_ready = time.monotonic()
        return {"ready": True}


@app.get("/api/ref/{rid}")
def reference(rid: str):
    with db() as c:
        row = c.execute("SELECT photo FROM refs WHERE id=?", (rid,)).fetchone()
    if not row:
        raise HTTPException(404)
    return Response(row[0], media_type="image/png")


@app.get("/api/image/{iid}/{kind}")
def image(iid: str, kind: Literal["photo", "mask", "thumb"]):
    with db() as c:
        row = c.execute(f"SELECT {kind} FROM inspections WHERE id=?", (iid,)).fetchone()
    if not row or not row[0]:
        raise HTTPException(404)
    return Response(row[0], media_type="image/jpeg" if kind == "thumb" else "image/png")


def encode(photo, thumb=False):
    buf = io.BytesIO()
    if thumb:
        photo = photo.copy()
        photo.thumbnail((480, 360))
    photo.save(buf, "JPEG" if thumb else "PNG", quality=92)
    return buf.getvalue()


def decode(data):
    try:
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as im:
            if im.width * im.height > 26000000 or min(im.size) < 64:
                raise ValueError()
            return ImageOps.exif_transpose(im).convert("RGB")
    except (ValueError, UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise HTTPException(
            422, "가로·세로 64px 이상, 2,600만 화소 이하의 PNG, JPG, WebP를 사용하세요."
        )


def retrieve_spec(category):
    with db() as c:
        rule = c.execute("SELECT * FROM specs WHERE category=?", (category,)).fetchone()
        if not rule:
            raise ValueError("unregistered")
        return dict(rule)


def retrieve_images(category, photo):
    with db() as c:
        items = c.execute("SELECT * FROM refs WHERE category=?", (category,)).fetchall()
    query = spatial(photo)
    best = sorted(
        items,
        key=lambda r: np.linalg.norm(query - np.frombuffer(r["vector"], dtype="<f4")),
    )[:2]
    if len(best) != 2:
        raise ValueError("missing normal references")
    return (
        [r["id"] for r in best],
        [Image.open(io.BytesIO(r["photo"])).convert("RGB") for r in best],
    )


def event(kind, **kwargs):
    return json.dumps(dict(kind=kind, **kwargs), ensure_ascii=False) + "\n"


async def pipeline(im, name, override, show_path=False):
    start = time.monotonic()
    timeline = []

    def stage(key, label, **fields):
        item = {
            "key": key,
            "label": label,
            "ms": round((time.monotonic() - start) * 1000),
        }
        timeline.append(item)
        return event("stage", step=item, **fields)

    try:
        yield stage("input", "이미지 특징 추출")
        detected, evidence = await asyncio.to_thread(assess, im)
        cat = override or detected
        if not cat:
            yield event(
                "error",
                error="등록된 품목과 유사도가 낮습니다. 품목을 직접 지정하거나 다른 사진을 선택하세요.",
            )
            return
        alloy = cat == "alloy"
        info = {
            "id": uuid.uuid4().hex,
            "filename": name[:120],
            "category": cat,
            "manual": bool(override),
            "detected": detected,
            "routing": evidence,
            "path": "vision" if alloy else "mllm",
            "model": "KoMaP · 경량 U-Net" if alloy else MODEL,
            "width": im.width,
            "height": im.height,
        }
        with db() as c:
            label = c.execute(
                "SELECT name FROM specs WHERE category=?", (cat,)
            ).fetchone()
        if not alloy and not label:
            raise ValueError("unknown category")
        info["name"] = "알루미늄 합금" if alloy else label[0]
        yield stage(
            "route",
            ("직접 지정" if override else "품목 식별") + " · " + info["name"],
            data=info,
        )
        # Keep the route visible so the operator can correct it before billing starts.
        if show_path:
            await asyncio.sleep(5.6)
        selected = time.monotonic()

        async def visible_until(seconds):
            # Only pace the interactive stream. Actual processing counts towards the minimum.
            remaining = selected + seconds - time.monotonic()
            if show_path and remaining > 0:
                await asyncio.sleep(remaining)

        yield stage("model", "모델 선택 · " + ("U-Net" if alloy else "Qwen3-VL"))
        mask = None
        if alloy:
            yield stage("segment", "전용 U-Net · 4개 조직 분할")
            cover, phases = await asyncio.to_thread(segment, im)
            mask = encode(cover)
            info["phases"] = phases
            await visible_until(0.95)
            yield stage("measure", "188,416개 픽셀 집계")
            await visible_until(1.55)
        else:
            rule = await asyncio.to_thread(retrieve_spec, cat)
            info.update(code=rule["code"], guide=rule["guide"])
            await visible_until(0.5)
            yield stage("knowledge", "검사 기준 조회 · " + rule["code"], data=info)
            ids, images = await asyncio.to_thread(retrieve_images, cat, im)
            info["refs"] = ids
            await visible_until(1.3)
            yield stage("references", "정상 참조 2장 검색", data=info)
            if not inference.ready():
                yield event(
                    "error",
                    error="외관 검사 모델을 준비 중입니다. 잠시 후 다시 시도하세요.",
                )
                return
            loop = asyncio.get_running_loop()
            q = asyncio.Queue()

            def emit(k, v):
                loop.call_soon_threadsafe(q.put_nowait, (k, v))

            await visible_until(2.1)
            yield stage("queue", "추론 작업 배정")
            next_text = 0.0
            fut = loop.run_in_executor(
                inference.pool, inference.infer, im, images, rule, emit
            )
            fut.add_done_callback(lambda _: q.put_nowait(("end", "")))
            while True:
                try:
                    k, v = await asyncio.wait_for(q.get(), timeout=8)
                except TimeoutError:
                    yield event("heartbeat")
                    continue
                if k == "end":
                    break
                if k == "token":
                    if show_path and v:
                        await asyncio.sleep(max(0, next_text - time.monotonic()))
                        next_text = time.monotonic() + 0.045
                    yield event("token", text=v)
                else:
                    yield stage(k, v)
            info.update(await fut)
            await visible_until(4.25)
        yield stage("review", "작업자 검토 대기")
        info.update(steps=timeline, elapsed=round(time.monotonic() - start, 2))
        photo, thumb = await asyncio.to_thread(lambda: (encode(im), encode(im, True)))
        with db() as c:
            c.execute(
                "DELETE FROM inspections WHERE approved IS NULL AND created<?",
                (time.time() - 7200,),
            )
            c.execute(
                "INSERT INTO inspections VALUES (?,?,?,?,?,?,NULL)",
                (
                    info["id"],
                    json.dumps(info, ensure_ascii=False),
                    photo,
                    thumb,
                    mask,
                    time.time(),
                ),
            )
        yield event("result", data=info)
    except Exception:
        logging.getLogger(__name__).exception("Inspection failed")
        yield event(
            "error",
            error="판정을 완료하지 못했습니다. 품목과 사진을 확인하고 다시 검사하세요. 미완료 건은 승인되지 않습니다.",
        )


@app.post("/api/analyze")
async def analyze(
    file: UploadFile,
    category: str = Form(default=""),
    show_path: bool = Form(default=False),
):
    payload = await file.read(MAX + 1)
    if len(payload) > MAX:
        raise HTTPException(413, "20MB 이하의 파일을 선택하세요.")
    im = await asyncio.to_thread(decode, payload)
    return StreamingResponse(
        pipeline(im, file.filename or "검사 이미지", category, show_path),
        media_type="application/x-ndjson",
        headers={"X-Accel-Buffering": "no"},
    )


class Review(BaseModel):
    confirmed: bool = False
    verdict: Literal["normal", "anomaly", "review"] | None = None
    checks: list[str] = Field(default_factory=list, max_length=5)
    note: str = Field(default="", max_length=500)


@app.post("/api/approve/{iid}")
def approve(iid: str, review: Review):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT meta,approved FROM inspections WHERE id=?", (iid,)
        ).fetchone()
        if not row:
            raise HTTPException(404, "검토 시간이 만료되었습니다. 다시 검사하세요.")
        data = json.loads(row["meta"])
        if row["approved"]:
            return data
        checks = list(dict.fromkeys(review.checks))
        note = review.note.strip()
        if data["path"] == "vision":
            if (
                not checks
                or not set(checks) <= set(CHECKS)
                or (CHECKS[0] in checks and len(checks) > 1)
            ):
                raise HTTPException(422, "검토 기준을 다시 선택하세요.")
            verdict = (
                "complete"
                if CHECKS[0] in checks
                else "test"
                if CHECKS[-1] in checks
                else "review"
            )
        else:
            if not review.confirmed:
                raise HTTPException(422, "원본과 판정 근거 검토를 확인하세요.")
            verdict = review.verdict
            if not verdict or checks or (verdict != data["suggestion"] and not note):
                raise HTTPException(422, "판정 변경 사유를 입력하세요.")
        seq = (
            c.execute(
                "SELECT count(*) FROM inspections WHERE approved IS NOT NULL"
            ).fetchone()[0]
            + 1
        )
        data.update(
            verdict=verdict,
            confirmed=True,
            checks=checks,
            note=note,
            number=f"QC-{seq:04d}",
            approved=datetime.now(UTC).isoformat(),
        )
        c.execute(
            "UPDATE inspections SET meta=?, approved=? WHERE id=?",
            (json.dumps(data, ensure_ascii=False), time.time(), iid),
        )
        return data


if (ROOT / "dist/index.html").is_file():
    app.mount("/", StaticFiles(directory=ROOT / "dist", html=True), name="ui")
