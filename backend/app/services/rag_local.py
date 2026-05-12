"""Local embedding-based retrieval over user document text (no vector DB)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np

# Lazy embedders keyed by model name (models download on first use)
_embedders: dict[str, object] = {}


def _cosine_sim(query_vec: np.ndarray, doc_matrix: np.ndarray) -> np.ndarray:
    qn = np.linalg.norm(query_vec)
    if qn == 0:
        return np.zeros(doc_matrix.shape[0])
    dn = np.linalg.norm(doc_matrix, axis=1)
    dn = np.where(dn == 0, 1e-9, dn)
    return (doc_matrix @ query_vec) / (dn * qn)


def _chunk_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    text = (text or "").strip()
    if not text:
        return []
    chunks: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        end = min(i + chunk_size, n)
        piece = text[i:end]
        if end < n:
            split_at = piece.rfind("\n\n")
            if split_at > chunk_size // 3:
                piece = piece[: split_at + 2]
                end = i + split_at + 2
        piece = piece.strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        i = max(i + 1, end - overlap)
    return chunks


@dataclass(frozen=True)
class _Chunk:
    source: str
    index: int
    text: str


def _get_embedder(model_name: str):
    if model_name not in _embedders:
        from fastembed import TextEmbedding

        _embedders[model_name] = TextEmbedding(model_name=model_name)
    return _embedders[model_name]


def build_rag_context(
    *,
    file_sections: Sequence[tuple[str, str]],
    query: str,
    model_name: str,
    top_k: int,
    chunk_size: int,
    chunk_overlap: int,
) -> tuple[str, dict[str, Any]]:
    """
    :param file_sections: (filename, plain_text) pairs from user uploads.
    :param query: user prompt for similarity search.
    :returns: (context string, stats for logging).
    """
    empty_meta: dict[str, Any] = {"rag_mode": "skipped", "total_chunks": 0, "retrieved_chunks": 0}
    if top_k <= 0 or not file_sections:
        return "", empty_meta

    all_chunks: list[_Chunk] = []
    for fname, body in file_sections:
        for idx, ch in enumerate(_chunk_text(body, chunk_size, chunk_overlap)):
            all_chunks.append(_Chunk(source=fname, index=idx, text=ch))

    if not all_chunks:
        return "", {**empty_meta, "rag_mode": "no_chunks"}

    q = (query or "").strip()
    if not q:
        lines: list[str] = []
        take = min(top_k, len(all_chunks))
        for c in all_chunks[:take]:
            lines.append(f"### {c.source} (chunk {c.index})\n{c.text}")
        return "\n\n".join(lines), {
            "rag_mode": "no_query_fallback",
            "embedding_model": model_name,
            "total_chunks": len(all_chunks),
            "retrieved_chunks": take,
        }

    embedder = _get_embedder(model_name)
    texts = [c.text for c in all_chunks]
    doc_emb = np.array(list(embedder.embed(texts)), dtype=np.float32)
    q_emb = np.array(list(embedder.embed([q])), dtype=np.float32)[0]
    scores = _cosine_sim(q_emb, doc_emb)
    order = np.argsort(-scores)[:top_k]

    lines = []
    for rank, j in enumerate(order):
        c = all_chunks[int(j)]
        sc = float(scores[int(j)])
        lines.append(f"### {c.source} (chunk {c.index}, score={sc:.3f})\n{c.text}")
    return "\n\n".join(lines), {
        "rag_mode": "embedding_retrieval",
        "embedding_model": model_name,
        "total_chunks": len(all_chunks),
        "retrieved_chunks": len(lines),
    }
