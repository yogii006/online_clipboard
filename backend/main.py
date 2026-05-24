"""Online clipboard API — ephemeral paste & share by code."""

from __future__ import annotations

import asyncio
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from backend.storage import TTL_SECONDS, ClipStorage

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("CLIP_DATA_DIR", str(BASE_DIR / "data" / "clips")))
FRONTEND_DIR = BASE_DIR / "frontend"
MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB

storage = ClipStorage(DATA_DIR)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async def cleanup_loop() -> None:
        while True:
            storage.cleanup_expired()
            await asyncio.sleep(30)

    task = asyncio.create_task(cleanup_loop())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title="Online Clipboard",
    description="Paste anything, get a code, fetch from any device. Items expire after 5 minutes.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok", "ttl_seconds": TTL_SECONDS}


@app.post("/api/clips")
async def create_clip(
    file: UploadFile | None = File(None),
    text: str | None = Form(None),
    mode: str = Form("multi"),
) -> dict:
    single_use = mode.strip().lower() == "single"
    if mode.strip().lower() not in ("single", "multi"):
        raise HTTPException(status_code=400, detail="mode must be 'single' or 'multi'.")
    if file is None and (text is None or text == ""):
        raise HTTPException(status_code=400, detail="Provide a file or text content.")

    if file is not None and text:
        raise HTTPException(
            status_code=400,
            detail="Send either a file or text, not both in one request.",
        )

    if file is not None:
        content = await file.read()
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"File too large. Maximum size is {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
            )
        mime_type = file.content_type or "application/octet-stream"
        filename = file.filename
        is_text = mime_type.startswith("text/")
        meta = storage.save(
            content, mime_type, filename, is_text=is_text, single_use=single_use
        )
    else:
        content = text.encode("utf-8")
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Text content too large.")
        meta = storage.save(
            content,
            "text/plain; charset=utf-8",
            "paste.txt",
            is_text=True,
            single_use=single_use,
        )

    return {
        "code": meta.code,
        "expires_at": meta.expires_at,
        "ttl_seconds": TTL_SECONDS,
        "single_use": meta.single_use,
        "mode": "single" if meta.single_use else "multi",
        "mime_type": meta.mime_type,
        "filename": meta.filename,
        "size": meta.size,
        "retrieve_url": f"/api/clips/{meta.code}",
        "meta_url": f"/api/clips/{meta.code}/meta",
    }


@app.get("/api/clips/{code}/meta")
async def clip_meta(code: str) -> dict:
    meta = storage.get_meta(code)
    if meta is None:
        raise HTTPException(status_code=404, detail="Clip not found or expired.")
    remaining = max(0, int(meta.expires_at - time.time()))
    return {
        **meta.to_dict(),
        "seconds_remaining": remaining,
        "mode": "single" if meta.single_use else "multi",
    }


@app.get("/api/clips/{code}")
async def get_clip(code: str, download: bool = False) -> Response:
    result = storage.get(code)
    if result is None:
        raise HTTPException(status_code=404, detail="Clip not found or expired.")

    meta, content = result
    headers: dict[str, str] = {
        "X-Clip-Code": meta.code,
        "X-Clip-Expires-At": str(int(meta.expires_at)),
        "X-Clip-Single-Use": "true" if meta.single_use else "false",
    }

    if meta.is_text and not download:
        return Response(
            content=content.decode("utf-8"),
            media_type=meta.mime_type,
            headers=headers,
        )

    filename = meta.filename or f"clip-{meta.code}"
    disposition = "attachment" if download else "inline"
    headers["Content-Disposition"] = f'{disposition}; filename="{filename}"'

    return Response(content=content, media_type=meta.mime_type, headers=headers)


if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
