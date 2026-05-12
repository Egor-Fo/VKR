"""Extract plain text from uploaded context files (AI generation)."""

from __future__ import annotations

import io
import re
import subprocess
import tempfile
from typing import Final

from docx import Document
from pptx import Presentation
from pypdf import PdfReader

# Per-file cap to keep prompts bounded (chars)
_MAX_CHARS_PER_FILE: Final[int] = 120_000

_ALLOWED_SUFFIXES: Final[frozenset[str]] = frozenset(
    {".txt", ".pdf", ".doc", ".docx", ".pptx"}
)


def _truncate(s: str) -> str:
    if len(s) <= _MAX_CHARS_PER_FILE:
        return s
    return s[:_MAX_CHARS_PER_FILE] + "\n\n[… обрезано по лимиту размера …]"


def _extract_txt(raw: bytes) -> str:
    return raw.decode("utf-8", errors="ignore")


def _extract_pdf(raw: bytes) -> str:
    reader = PdfReader(io.BytesIO(raw))
    parts: list[str] = []
    for page in reader.pages:
        try:
            t = page.extract_text() or ""
        except Exception:
            t = ""
        parts.append(t)
    return "\n".join(parts)


def _extract_docx(raw: bytes) -> str:
    doc = Document(io.BytesIO(raw))
    parts: list[str] = []
    for p in doc.paragraphs:
        if (p.text or "").strip():
            parts.append(p.text.strip())
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                t = (cell.text or "").strip()
                if t:
                    parts.append(t)
    return "\n".join(parts)


def _extract_pptx(raw: bytes) -> str:
    prs = Presentation(io.BytesIO(raw))
    parts: list[str] = []
    for slide in prs.slides:
        for shape in slide.shapes:
            try:
                if not getattr(shape, "has_text_frame", False):
                    continue
                for para in shape.text_frame.paragraphs:
                    t = (para.text or "").strip()
                    if t:
                        parts.append(t)
            except (AttributeError, TypeError, ValueError):
                continue
    return "\n".join(parts)


def _extract_doc_legacy(raw: bytes) -> str:
    """Word 97–2003 (.doc) via antiword (installed in Docker image)."""
    with tempfile.NamedTemporaryFile(suffix=".doc", delete=True) as tmp:
        tmp.write(raw)
        tmp.flush()
        try:
            proc = subprocess.run(
                ["antiword", tmp.name],
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
        except FileNotFoundError as e:
            raise ValueError(
                "Для .doc нужен пакет antiword (в Docker образе backend он установлен)."
            ) from e
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            raise ValueError(f"Не удалось прочитать .doc: {err or proc.returncode}")
        return proc.stdout or ""


def extract_text_from_upload(filename: str, raw: bytes) -> str:
    name = (filename or "upload").strip()
    lower = name.lower()
    ext = lower[lower.rfind(".") :] if "." in lower else ""
    if ext not in _ALLOWED_SUFFIXES:
        raise ValueError(
            f"Неподдерживаемый тип файла «{ext or lower}». "
            f"Допустимо: {', '.join(sorted(_ALLOWED_SUFFIXES))}"
        )

    if ext == ".txt":
        text = _extract_txt(raw)
    elif ext == ".pdf":
        text = _extract_pdf(raw)
    elif ext == ".docx":
        text = _extract_docx(raw)
    elif ext == ".pptx":
        text = _extract_pptx(raw)
    elif ext == ".doc":
        text = _extract_doc_legacy(raw)
    else:
        raise ValueError(f"Неизвестное расширение: {ext}")

    text = text.replace("\x00", " ")
    text = re.sub(r"\n{4,}", "\n\n\n", text).strip()
    if not text:
        raise ValueError(f"Файл «{name}» не содержит извлекаемого текста.")
    return _truncate(text)
