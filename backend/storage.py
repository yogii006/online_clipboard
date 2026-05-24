"""Ephemeral clip storage with 5-minute TTL."""

from __future__ import annotations

import json
import secrets
import shutil
import string
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Lock

TTL_SECONDS = 300  # 5 minutes
CODE_LENGTH = 8
CODE_ALPHABET = string.ascii_uppercase + string.digits


@dataclass
class ClipMeta:
    code: str
    mime_type: str
    filename: str | None
    size: int
    created_at: float
    expires_at: float
    is_text: bool
    single_use: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


class ClipStorage:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()

    def _clip_dir(self, code: str) -> Path:
        return self.data_dir / code.upper()

    def _generate_code(self) -> str:
        for _ in range(50):
            code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
            if not self._clip_dir(code).exists():
                return code
        raise RuntimeError("Could not allocate a unique clip code")

    def save(
        self,
        content: bytes,
        mime_type: str,
        filename: str | None = None,
        *,
        is_text: bool = False,
        single_use: bool = False,
    ) -> ClipMeta:
        now = time.time()
        code = self._generate_code()
        clip_dir = self._clip_dir(code)
        clip_dir.mkdir(parents=True, exist_ok=False)

        (clip_dir / "payload.bin").write_bytes(content)
        meta = ClipMeta(
            code=code,
            mime_type=mime_type,
            filename=filename,
            size=len(content),
            created_at=now,
            expires_at=now + TTL_SECONDS,
            is_text=is_text,
            single_use=single_use,
        )
        (clip_dir / "meta.json").write_text(json.dumps(meta.to_dict()), encoding="utf-8")
        return meta

    def _normalize_code(self, code: str) -> str | None:
        code = code.strip().upper()
        if len(code) != CODE_LENGTH or not all(c in CODE_ALPHABET for c in code):
            return None
        return code

    def _load_meta(self, code: str) -> ClipMeta | None:
        clip_dir = self._clip_dir(code)
        meta_path = clip_dir / "meta.json"
        if not meta_path.exists():
            return None
        meta_dict = json.loads(meta_path.read_text(encoding="utf-8"))
        if "single_use" not in meta_dict:
            meta_dict["single_use"] = False
        meta = ClipMeta(**meta_dict)
        if time.time() > meta.expires_at:
            self._delete_clip(code)
            return None
        return meta

    def get_meta(self, code: str) -> ClipMeta | None:
        code = self._normalize_code(code)
        if code is None:
            return None
        return self._load_meta(code)

    def get(self, code: str, *, consume: bool = True) -> tuple[ClipMeta, bytes] | None:
        code = self._normalize_code(code)
        if code is None:
            return None

        clip_dir = self._clip_dir(code)
        meta_path = clip_dir / "meta.json"
        payload_path = clip_dir / "payload.bin"

        if not meta_path.exists() or not payload_path.exists():
            return None

        meta = self._load_meta(code)
        if meta is None:
            return None

        content = payload_path.read_bytes()

        if consume and meta.single_use:
            self._delete_clip(code)

        return meta, content

    def _delete_clip(self, code: str) -> None:
        clip_dir = self._clip_dir(code)
        if clip_dir.exists():
            shutil.rmtree(clip_dir, ignore_errors=True)

    def cleanup_expired(self) -> int:
        removed = 0
        now = time.time()
        with self._lock:
            if not self.data_dir.exists():
                return 0
            for clip_dir in list(self.data_dir.iterdir()):
                if not clip_dir.is_dir():
                    continue
                meta_path = clip_dir / "meta.json"
                if not meta_path.exists():
                    shutil.rmtree(clip_dir, ignore_errors=True)
                    removed += 1
                    continue
                try:
                    meta_dict = json.loads(meta_path.read_text(encoding="utf-8"))
                    if now > meta_dict.get("expires_at", 0):
                        shutil.rmtree(clip_dir, ignore_errors=True)
                        removed += 1
                except (json.JSONDecodeError, OSError):
                    shutil.rmtree(clip_dir, ignore_errors=True)
                    removed += 1
        return removed
