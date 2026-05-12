from __future__ import annotations

import logging
from typing import Any, Sequence

from app.config import Settings
from app.services.rag_local import build_rag_context
from app.services.url_context import fetch_url_page_text
from app.services.wiki_context import fetch_wiki_context

log = logging.getLogger(__name__)


def _trim_tail(s: str, max_len: int) -> str:
    if len(s) <= max_len:
        return s
    return s[: max_len - 80].rstrip() + "\n\n[… контекст обрезан по лимиту …]"


def build_ai_generation_context(
    *,
    prompt: str,
    file_sections: Sequence[tuple[str, str]],
    settings: Settings,
    source_url: str | None = None,
) -> tuple[str, dict[str, Any]]:
    """
    :param file_sections: (filename, extracted_text) for each uploaded file.
    :param source_url: optional HTTP(S) page — text is extracted with BeautifulSoup and added to context.
    :returns: (context_text, provenance dict for structured logging).
    """
    prompt = (prompt or "").strip()
    budget = max(4_000, settings.ai_context_max_chars)

    provenance: dict[str, Any] = {
        "user_files_count": len(file_sections),
        "user_files_mode": "none",
        "context_primary_source": "none",
        "rag_enabled_setting": settings.rag_enabled,
        "wiki_requested": bool(settings.wiki_context_enabled and prompt),
        "wiki_non_empty": False,
        "source_url_requested": bool((source_url or "").strip()),
        "url_fetched": False,
        "url_error": None,
        "rag_stats": {},
        "context_chars_rag": 0,
        "context_chars_url": 0,
        "context_chars_wiki": 0,
        "context_chars_final": 0,
        "truncated": False,
    }

    url_block = ""
    su = (source_url or "").strip()
    if su:
        try:
            url_block = fetch_url_page_text(
                su,
                user_agent=settings.http_user_agent,
                timeout=settings.ai_source_url_timeout,
                max_chars=settings.ai_source_url_max_chars,
            )
            provenance["url_fetched"] = True
        except Exception as exc:
            provenance["url_error"] = str(exc)
            log.warning("URL context fetch failed: %s", exc)

    rag_block = ""
    wiki_block = ""

    if file_sections:
        if settings.rag_enabled:
            try:
                rag_block, rag_meta = build_rag_context(
                    file_sections=file_sections,
                    query=prompt,
                    model_name=settings.rag_embedding_model,
                    top_k=settings.rag_top_k,
                    chunk_size=settings.rag_chunk_size,
                    chunk_overlap=settings.rag_chunk_overlap,
                )
                provenance["user_files_mode"] = "rag"
                provenance["rag_stats"] = rag_meta
            except Exception:
                log.exception("Local RAG failed; falling back to full file text")
                rag_block = "\n\n".join(f"# {name}\n{text}" for name, text in file_sections)
                provenance["user_files_mode"] = "rag_fallback_full_text"
                provenance["rag_stats"] = {"rag_mode": "error_fallback"}
        else:
            parts = [f"# {name}\n{text}" for name, text in file_sections]
            rag_block = "\n\n".join(parts)
            provenance["user_files_mode"] = "full_text_no_rag"

        if not rag_block.strip():
            rag_block = "\n\n".join(f"# {name}\n{text}" for name, text in file_sections)
            provenance["user_files_mode"] = "full_text_rag_empty"
    else:
        if settings.wiki_context_enabled and prompt:
            try:
                wiki_block = fetch_wiki_context(
                    prompt,
                    user_agent=settings.http_user_agent,
                    language=settings.wiki_language,
                    max_entities=settings.wiki_max_entities,
                    timeout=settings.wiki_timeout,
                )
            except Exception:
                log.exception("Wikipedia / Wikidata context failed")
                wiki_block = ""

    provenance["wiki_non_empty"] = bool(wiki_block.strip())
    if file_sections:
        provenance["context_primary_source"] = "user_files"
    elif wiki_block.strip():
        provenance["context_primary_source"] = "wikidata_wikipedia"
    elif url_block.strip():
        provenance["context_primary_source"] = "web_url"

    chunks: list[str] = []
    if rag_block.strip():
        chunks.append("## User files (retrieved passages)\n" + rag_block.strip())
    if url_block.strip():
        chunks.append(f"## Web page (user URL)\nSource: {su}\n\n{url_block.strip()}")
    if wiki_block.strip():
        chunks.append("## Wikidata / Wikipedia\n" + wiki_block.strip())

    if not chunks:
        return "", provenance

    merged = "\n\n".join(chunks)
    provenance["context_chars_rag"] = len(rag_block.strip())
    provenance["context_chars_url"] = len(url_block.strip())
    provenance["context_chars_wiki"] = len(wiki_block.strip())

    if len(merged) <= budget:
        provenance["context_chars_final"] = len(merged)
        return merged, provenance

    provenance["truncated"] = True
    out = _trim_tail(merged, budget)
    provenance["context_chars_final"] = len(out)
    return out, provenance
