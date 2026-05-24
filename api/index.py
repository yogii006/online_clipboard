"""Vercel serverless entrypoint (ASGI via Mangum)."""

import os
from pathlib import Path

# Writable temp storage on Vercel lambdas (not shared across instances).
os.environ.setdefault("CLIP_DATA_DIR", "/tmp/online-clipboard/clips")
Path(os.environ["CLIP_DATA_DIR"]).mkdir(parents=True, exist_ok=True)

from mangum import Mangum

from backend.main import app

handler = Mangum(app, lifespan="auto")
