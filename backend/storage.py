"""Ephemeral clip storage with 5-minute TTL."""

from __future__ import annotations

import json
import secrets
import shutil
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Lock

TTL_SECONDS = 300  # 5 minutes
CODE_LENGTH = 4
CODE_SPACE = 10**CODE_LENGTH  # 0000–9999
MAX_CODE_ATTEMPTS = 100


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
        return self.data_dir / code

    def _is_code_in_use(self, code: str) -> bool:
        """True if an active (non-expired) clip exists for this code."""
        clip_dir = self._clip_dir(code)
        if not clip_dir.exists():
            return False
        if self._load_meta(code) is not None:
            return True
        # Remove stale folder (expired or orphaned)
        if clip_dir.exists():
            shutil.rmtree(clip_dir, ignore_errors=True)
        return False

    def _generate_code(self) -> str:
        for _ in range(MAX_CODE_ATTEMPTS):
            code = f"{secrets.randbelow(CODE_SPACE):0{CODE_LENGTH}d}"
            if not self._is_code_in_use(code):
                return code
        raise RuntimeError("Could not allocate a unique clip code — try again shortly")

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
        with self._lock:
            clip_dir = None
            for _ in range(MAX_CODE_ATTEMPTS):
                code = self._generate_code()
                clip_dir = self._clip_dir(code)
                try:
                    clip_dir.mkdir(parents=True, exist_ok=False)
                    break
                except FileExistsError:
                    clip_dir = None
            if clip_dir is None:
                raise RuntimeError(
                    "Could not allocate a unique clip code — try again shortly"
                )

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
            (clip_dir / "meta.json").write_text(
                json.dumps(meta.to_dict()), encoding="utf-8"
            )
        return meta

    def _normalize_code(self, code: str) -> str | None:
        code = code.strip()
        if len(code) != CODE_LENGTH or not code.isdigit():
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
