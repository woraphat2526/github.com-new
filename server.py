import asyncio, time, uuid
from collections import defaultdict, deque
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE = Path(__file__).parent
OUT = BASE / "downloads"
OUT.mkdir(exist_ok=True)

MAX_SECONDS = 2 * 60 * 60      # ความยาววิดีโอสูงสุด
KEEP_SECONDS = 30 * 60         # เก็บไฟล์ไว้กี่วินาทีก่อนลบ
ALLOWED_BITRATES = {128, 192, 256, 320}
ALLOWED_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com",
                 "music.youtube.com", "youtu.be"}

RATE_LIMIT = 5            # จำนวนครั้งต่อ IP
RATE_WINDOW = 10 * 60     # ต่อกี่วินาที
MAX_PARALLEL = 2          # แปลงพร้อมกันได้กี่งาน
hits = defaultdict(deque)
slots = asyncio.Semaphore(MAX_PARALLEL)

app = FastAPI()


def client_ip(request: Request):
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else request.client.host


def check_rate(ip):
    now = time.time()
    q = hits[ip]
    while q and now - q[0] > RATE_WINDOW:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        wait = int(RATE_WINDOW - (now - q[0])) // 60 + 1
        raise HTTPException(429, f"ใช้งานบ่อยเกินไป ลองใหม่ในอีกประมาณ {wait} นาที")
    q.append(now)


class Req(BaseModel):
    url: str
    bitrate: int = 192


def cleanup():
    now = time.time()
    for f in OUT.glob("*.mp3"):
        if now - f.stat().st_mtime > KEEP_SECONDS:
            f.unlink(missing_ok=True)


def fmt(sec):
    sec = int(sec or 0)
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def convert(url: str, bitrate: int):
    base = {"quiet": True, "noplaylist": True}
    with yt_dlp.YoutubeDL(base) as y:
        info = y.extract_info(url, download=False)
    if (info.get("duration") or 0) > MAX_SECONDS:
        raise ValueError("วิดีโอยาวเกิน 2 ชั่วโมง")
    job = uuid.uuid4().hex
    opts = {
        **base,
        "format": "bestaudio/best",
        "outtmpl": str(OUT / f"{job}.%(ext)s"),
        "postprocessors": [{"key": "FFmpegExtractAudio",
                            "preferredcodec": "mp3",
                            "preferredquality": str(bitrate)}],
    }
    with yt_dlp.YoutubeDL(opts) as y:
        y.download([url])
    return {"title": info.get("title", "audio"),
            "duration": fmt(info.get("duration")),
            "downloadUrl": f"/files/{job}.mp3"}


@app.post("/convert")
async def convert_endpoint(req: Req, request: Request):
    host = (urlparse(req.url.strip()).hostname or "").lower()
    if host not in ALLOWED_HOSTS:
        raise HTTPException(400, "รองรับเฉพาะลิงก์ YouTube")
    if req.bitrate not in ALLOWED_BITRATES:
        raise HTTPException(400, "บิตเรตไม่ถูกต้อง")
    check_rate(client_ip(request))
    cleanup()
    try:
        async with slots:
            return await asyncio.to_thread(convert, req.url.strip(), req.bitrate)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception:
        raise HTTPException(502, "ดึงไฟล์เสียงจากลิงก์นี้ไม่ได้ (วิดีโออาจเป็นส่วนตัว ถูกจำกัดอายุ หรือไม่มีอยู่)")


app.mount("/files", StaticFiles(directory=OUT), name="files")


@app.get("/")
def index():
    return FileResponse(BASE / "index.html")
