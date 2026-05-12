"""Fetch a public web page and extract readable text (BeautifulSoup) for AI context."""

from __future__ import annotations

import re
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

_BLOCKED_HOSTS = frozenset(
    {
        "localhost",
        "127.0.0.1",
        "0.0.0.0",
        "::1",
    }
)


def fetch_url_page_text(
    url: str,
    *,
    user_agent: str,
    timeout: float,
    max_chars: int,
    max_response_bytes: int = 2_000_000,
) -> str:
    raw = (url or "").strip()
    if not raw:
        raise ValueError("Пустая ссылка")

    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Разрешены только ссылки http:// или https://")

    host = (parsed.hostname or "").lower()
    if host in _BLOCKED_HOSTS or host.endswith(".localhost"):
        raise ValueError("Такой адрес для загрузки недоступен")

    headers = {"User-Agent": user_agent, "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8"}

    with httpx.Client(timeout=timeout, follow_redirects=True, headers=headers) as client:
        with client.stream("GET", raw) as resp:
            resp.raise_for_status()
            ctype = (resp.headers.get("content-type") or "").lower()
            if "html" not in ctype and "text" not in ctype and "xml" not in ctype:
                raise ValueError(f"Не HTML-ответ ({ctype or 'нет content-type'})")
            chunks: list[bytes] = []
            total = 0
            for block in resp.iter_bytes():
                if not block:
                    continue
                total += len(block)
                if total > max_response_bytes:
                    raise ValueError("Страница слишком большая")
                chunks.append(block)
            body = b"".join(chunks)

    soup = BeautifulSoup(body, "html.parser")
    for tag in soup(["script", "style", "noscript", "template", "svg"]):
        tag.decompose()

    text = soup.get_text(separator="\n", strip=True)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise ValueError("На странице не найдено текста для контекста")

    return text[:max_chars]
