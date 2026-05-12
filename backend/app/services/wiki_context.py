"""Wikidata search + entity facts + Wikipedia summaries (MediaWiki API)."""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import quote

import httpx

log = logging.getLogger(__name__)

WIKIDATA_API = "https://www.wikidata.org/w/api.php"
WIKIPEDIA_API = "https://{lang}.wikipedia.org/w/api.php"

# --- Prompt → search phrases (aligned with ai-eval-service; Russian quiz phrasing) ---

_RU_HEADWORD_NOMINATIVE: dict[str, str] = {
    "истории": "история",
    "историю": "история",
    "математике": "математика",
    "математики": "математика",
    "физике": "физика",
    "физики": "физика",
    "химии": "химия",
    "биологии": "биология",
    "географии": "география",
    "литературы": "литература",
    "музыки": "музыка",
    "россии": "Россия",
    "сша": "США",
    "ссср": "СССР",
    "европы": "Европа",
    "франции": "Франция",
    "германии": "Германия",
    "китая": "Китай",
    "японии": "Япония",
}

_RU_QUIZ_TAIL_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE | re.UNICODE)
    for p in (
        r"^(?:пожалуйста[,]?\s+)?(?:нужно|надо|можешь|хочу)\s+(?:чтобы\s+)?(?:ты\s+)?"
        r"(?:составил|составила|сделал|сделала|дал|дала|задал|задала|сгенерировал|сгенерировала)\s+"
        r"(?:\d+\s+)?вопрос(?:ов|а|ы)?\s+(?:о|про|об|на\s+тему|по\s+теме|по|к|для)\s+(.+)$",
        r"^(?:составь|создай|сгенерируй|придумай|напиши|сделай|дай|задай|подготовь|сформулируй|разработай)\s+"
        r"(?:\d+\s+)?вопрос(?:ов|а|ы)?\s+(?:о|про|об|на\s+тему|по\s+теме|по|к|для)\s+(.+)$",
        r"^(?:составь|создай|сгенерируй|придумай|напиши|сделай|дай|задай|подготовь)\s+"
        r"(?:тест|квиз|викторину)\s+(?:о|про|об|по|на\s+тему|по\s+теме|к|для)\s+(.+)$",
        r"^\d+\s+вопрос(?:ов|а|ы)?\s+(?:о|про|об|на\s+тему|по\s+теме|по|к|для)\s+(.+)$",
        r"^(?:тест|квиз|викторина)\s+(?:о|про|об|по|на\s+тему|по\s+теме|к|для)\s+(.+)$",
        r"^(?:интересные\s+)?факты\s+(?:о|про|об)\s+(.+)$",
        r"^(?:расскажи|объясни|опиши)\s+(?:про|об|о)\s+(.+)$",
    )
)

_RU_QUOTED = re.compile(r"«([^»]{2,120})»|\"([^\"]{2,120})\"")


def _is_russian_wiki(language: str) -> bool:
    return (language or "").strip().lower().startswith("ru")


def _ru_headword_variants(phrase: str) -> list[str]:
    words = phrase.split()
    if not words:
        return []
    first_l = words[0].casefold()
    rep = _RU_HEADWORD_NOMINATIVE.get(first_l)
    if not rep:
        return [phrase]
    tail = " ".join(words[1:])
    alt = f"{rep} {tail}".strip()
    return [phrase, alt] if alt.casefold() != phrase.casefold() else [phrase]


def _phrase_candidates(prompt: str, *, language: str) -> list[str]:
    """Topical search phrases first, full prompt last (Wikidata entity search works on short topics)."""
    p = " ".join(prompt.split())
    if not p:
        return []
    lowered = p.lower()
    seen: set[str] = set()
    out: list[str] = []

    def add(s: str) -> None:
        s = s.strip()
        if len(s) < 2:
            return
        key = s.casefold()
        if key in seen:
            return
        seen.add(key)
        out.append(s[:120])

    if _is_russian_wiki(language):
        for rx in _RU_QUIZ_TAIL_PATTERNS:
            m = rx.match(p)
            if m:
                add(m.group(1).strip())
        for m in _RU_QUOTED.finditer(p):
            inner = (m.group(1) or m.group(2) or "").strip()
            if inner:
                add(inner)

    m_en = re.match(r"^\d+\s+questions?\s+(?:on|about|regarding)\s+(.+)$", p, re.IGNORECASE)
    if m_en:
        add(m_en.group(1).strip())

    for needle in (
        " о ",
        " про ",
        " об ",
        " по ",
        " на тему ",
        " по теме ",
        " насчёт ",
        " насчет ",
        " относительно ",
        " из области ",
        " about ",
        " on ",
        " regarding ",
    ):
        idx = lowered.find(needle)
        if idx >= 0:
            add(p[idx + len(needle) :].strip())

    if _is_russian_wiki(language):
        for c in list(out):
            for v in _ru_headword_variants(c):
                add(v)

    add(p)
    return out

# Human-useful claim predicates (ids only; labels resolved in batch)
_CLAIM_PIDS: tuple[str, ...] = ("P31", "P17", "P131", "P279", "P361", "P527")


def _wb_get(client: httpx.Client, params: dict[str, Any]) -> dict[str, Any] | None:
    try:
        r = client.get(WIKIDATA_API, params={**params, "format": "json"})
        if r.status_code == 429:
            log.warning("Wikidata rate limited (429)")
            return None
        if r.status_code >= 500:
            log.warning("Wikidata server error %s", r.status_code)
            return None
        r.raise_for_status()
        return r.json()
    except httpx.HTTPError as e:
        log.warning("Wikidata request failed: %s", e)
        return None


def _collect_qids_from_claims(entities: dict[str, Any]) -> set[str]:
    out: set[str] = set()
    for _eid, ent in entities.items():
        claims = ent.get("claims") or {}
        if not isinstance(claims, dict):
            continue
        for pid in _CLAIM_PIDS:
            stmts = claims.get(pid)
            if not isinstance(stmts, list):
                continue
            for st in stmts:
                try:
                    dv = (st.get("mainsnak") or {}).get("datavalue")
                    if not dv or dv.get("type") != "wikibase-entityid":
                        continue
                    vid = (dv.get("value") or {}).get("id")
                    if isinstance(vid, str) and vid.startswith("Q"):
                        out.add(vid)
                except (TypeError, AttributeError):
                    continue
    return out


def _label_from_entity(ent: dict[str, Any], lang: str) -> str:
    labels = ent.get("labels") or {}
    if not isinstance(labels, dict):
        return ""
    for key in (lang, "en"):
        v = labels.get(key)
        if isinstance(v, dict) and v.get("value"):
            return str(v["value"])
    return ""


def _format_claim_value(
    pid: str,
    statement: dict[str, Any],
    id_labels: dict[str, str],
) -> str | None:
    try:
        dv = (statement.get("mainsnak") or {}).get("datavalue")
        if not dv:
            return None
        t = dv.get("type")
        if t == "wikibase-entityid":
            qid = (dv.get("value") or {}).get("id")
            if isinstance(qid, str):
                return id_labels.get(qid, qid)
        if t == "string":
            return str(dv.get("value", ""))
        if t == "time":
            val = (dv.get("value") or {}).get("time")
            return str(val) if val else None
        if t == "quantity":
            amt = (dv.get("value") or {}).get("amount")
            return str(amt) if amt else None
    except (TypeError, AttributeError):
        return None
    return None


def _entity_to_lines(
    eid: str,
    ent: dict[str, Any],
    prop_labels: dict[str, str],
    id_labels: dict[str, str],
    lang: str,
) -> list[str]:
    title = _label_from_entity(ent, lang)
    descs = ent.get("descriptions") or {}
    desc = ""
    if isinstance(descs, dict):
        d = descs.get(lang) or descs.get("en")
        if isinstance(d, dict):
            desc = str(d.get("value") or "")

    lines = [f"### {eid}: {title or '—'}"]
    if desc:
        lines.append(desc)

    claims = ent.get("claims") or {}
    if isinstance(claims, dict):
        for pid in _CLAIM_PIDS:
            stmts = claims.get(pid)
            if not isinstance(stmts, list) or not stmts:
                continue
            prop_name = prop_labels.get(pid, pid)
            vals: list[str] = []
            for st in stmts[:3]:
                v = _format_claim_value(pid, st, id_labels)
                if v:
                    vals.append(v)
            if vals:
                lines.append(f"- {prop_name}: {', '.join(vals)}")
    return lines


def _fetch_prop_labels(client: httpx.Client, pids: set[str], lang: str) -> dict[str, str]:
    if not pids:
        return {}
    ids = "|".join(sorted(pids))
    data = _wb_get(
        client,
        {
            "action": "wbgetentities",
            "ids": ids,
            "props": "labels",
            "languages": f"{lang}|en",
        },
    )
    out: dict[str, str] = {}
    if not data or "entities" not in data:
        return out
    for pid, ent in data["entities"].items():
        if not isinstance(ent, dict) or "missing" in ent:
            continue
        lab = _label_from_entity(ent, lang)
        if lab:
            out[pid] = lab
    return out


def _wikipedia_summary(
    client: httpx.Client, title: str, user_agent: str, *, language: str
) -> str | None:
    enc = quote(title.replace(" ", "_"), safe="")
    url = f"https://{language}.wikipedia.org/api/rest_v1/page/summary/{enc}"
    try:
        r = client.get(
            url,
            headers={"User-Agent": user_agent, "Accept": "application/json"},
            follow_redirects=True,
        )
        if r.status_code != 200:
            return None
        data = r.json()
        extract = data.get("extract")
        if isinstance(extract, str) and extract.strip():
            return extract.strip()
    except httpx.HTTPError as e:
        log.debug("Wikipedia summary failed for %s: %s", title, e)
    return None


def _wikipedia_opensearch_titles(
    client: httpx.Client,
    *,
    query: str,
    language: str,
    limit: int,
    user_agent: str,
) -> list[str]:
    try:
        r = client.get(
            WIKIPEDIA_API.format(lang=language),
            params={
                "action": "opensearch",
                "search": query[:120],
                "limit": limit,
                "namespace": 0,
                "format": "json",
            },
            headers={"User-Agent": user_agent},
        )
        r.raise_for_status()
        data = r.json()
    except httpx.HTTPError as e:
        log.debug("Wikipedia opensearch failed: %s", e)
        return []
    if not isinstance(data, list) or len(data) < 2:
        return []
    titles = data[1]
    return [t for t in titles if isinstance(t, str) and t.strip()]


def _wiki_opensearch_context_fallback(
    client: httpx.Client,
    *,
    prompt: str,
    user_agent: str,
    language: str,
    max_entities: int,
) -> str:
    """When wbsearchentities returns nothing for all phrase variants, use Wikipedia search + REST summaries."""
    blocks: list[str] = []
    for q in _phrase_candidates(prompt, language=language):
        titles = _wikipedia_opensearch_titles(
            client, query=q, language=language, limit=max_entities, user_agent=user_agent
        )
        for title in titles[:max_entities]:
            summ = _wikipedia_summary(client, title, user_agent, language=language)
            if summ:
                blocks.append(f"Википедия ({language}): {title}\n{summ}")
        if blocks:
            return "\n\n".join(blocks)
    return ""


def fetch_wiki_context(
    query: str,
    *,
    user_agent: str,
    language: str = "ru",
    max_entities: int = 5,
    timeout: float = 15.0,
    max_query_chars: int = 400,
) -> str:
    q = (query or "").strip()
    if not q:
        return ""
    q = q[:max_query_chars]

    headers = {"User-Agent": user_agent}
    with httpx.Client(timeout=timeout, headers=headers) as client:
        hits: list[Any] = []
        for search_q in _phrase_candidates(q, language=language):
            search = _wb_get(
                client,
                {
                    "action": "wbsearchentities",
                    "search": search_q[:120],
                    "language": language,
                    "limit": max_entities,
                    "continue": "0",
                },
            )
            if not search or "search" not in search:
                continue
            cand_hits = search["search"]
            if isinstance(cand_hits, list) and cand_hits:
                hits = cand_hits
                break

        if not hits:
            return _wiki_opensearch_context_fallback(
                client,
                prompt=q,
                user_agent=user_agent,
                language=language,
                max_entities=max_entities,
            )

        ids = []
        for h in hits[:max_entities]:
            eid = h.get("id")
            if isinstance(eid, str) and eid.startswith("Q"):
                ids.append(eid)
        if not ids:
            return _wiki_opensearch_context_fallback(
                client,
                prompt=q,
                user_agent=user_agent,
                language=language,
                max_entities=max_entities,
            )

        ent_data = _wb_get(
            client,
            {
                "action": "wbgetentities",
                "ids": "|".join(ids),
                "props": "labels|descriptions|claims|sitelinks",
                "languages": f"{language}|en",
            },
        )
        if not ent_data or "entities" not in ent_data:
            return ""

        entities: dict[str, Any] = ent_data["entities"]
        extra_q = _collect_qids_from_claims(entities)
        id_labels: dict[str, str] = {}
        for eid, ent in entities.items():
            if isinstance(ent, dict) and "labels" in ent:
                lab = _label_from_entity(ent, language)
                if lab:
                    id_labels[eid] = lab

        if extra_q:
            batch = _wb_get(
                client,
                {
                    "action": "wbgetentities",
                    "ids": "|".join(sorted(extra_q)[:40]),
                    "props": "labels",
                    "languages": f"{language}|en",
                },
            )
            if batch and "entities" in batch:
                for eid, ent in batch["entities"].items():
                    if isinstance(ent, dict) and "labels" in ent:
                        lab = _label_from_entity(ent, language)
                        if lab:
                            id_labels[eid] = lab

        prop_labels = _fetch_prop_labels(client, set(_CLAIM_PIDS), language)

        sections: list[str] = []
        for eid in ids:
            ent = entities.get(eid)
            if not isinstance(ent, dict) or "missing" in ent:
                continue
            lines = _entity_to_lines(eid, ent, prop_labels, id_labels, language)
            sitelinks = ent.get("sitelinks") or {}
            ru_title = None
            if isinstance(sitelinks, dict):
                sl = sitelinks.get(f"{language}wiki")
                if isinstance(sl, dict):
                    ru_title = sl.get("title")
            if isinstance(ru_title, str) and ru_title:
                summ = _wikipedia_summary(client, ru_title, user_agent, language=language)
                if summ:
                    lines.append(f"Википедия ({language}): {summ}")
            sections.append("\n".join(lines))

        return "\n\n".join(sections).strip()
