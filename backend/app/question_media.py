"""Хранение картинок вопросов на диске и публичные URL `/media/questions/...`."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from app.config import get_settings

MEDIA_URL_PREFIX = "/media/questions/"
MAX_IMAGE_BYTES = 2 * 1024 * 1024

EXT_BY_CT: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}

_URL_RE = re.compile(
    r"^/media/questions/(?P<qid>\d+)/(?P<fn>[a-f0-9]{32}\.(?:jpg|jpeg|png|webp|gif))$",
    re.I,
)


def media_root() -> Path:
    return Path(get_settings().question_media_dir).expanduser().resolve()


def ensure_media_root() -> Path:
    root = media_root()
    root.mkdir(parents=True, exist_ok=True)
    return root


def sniff_image_content_type(data: bytes) -> str | None:
    if len(data) < 12:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(data) >= 6 and data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def validated_image_url(raw: object) -> str | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or len(s) > 400:
        return None
    if not _URL_RE.match(s):
        return None
    return s


def fs_path_for_url(url: str) -> Path | None:
    m = _URL_RE.match(url.strip())
    if not m:
        return None
    root = media_root()
    candidate = (root / m.group("qid") / m.group("fn")).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        return None
    return candidate


def delete_file_for_url(url: str | None, *, quiz_id: int) -> None:
    if not url:
        return
    vu = validated_image_url(url)
    if not vu:
        return
    m = _URL_RE.match(vu)
    if not m or m.group("qid") != str(quiz_id):
        return
    p = fs_path_for_url(vu)
    if p and p.is_file():
        p.unlink()


def write_question_image(quiz_id: int, data: bytes, _declared_ct: str | None) -> str:
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Слишком большой файл (не более 2 МБ)")
    sniffed = sniff_image_content_type(data)
    if sniffed is None or sniffed not in EXT_BY_CT:
        raise ValueError("Поддерживаются только изображения JPEG, PNG, WebP и GIF")
    ext = EXT_BY_CT[sniffed]
    ensure_media_root()
    quiz_dir = media_root() / str(quiz_id)
    quiz_dir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    dest = quiz_dir / name
    dest.write_bytes(data)
    return f"{MEDIA_URL_PREFIX}{quiz_id}/{name}"
