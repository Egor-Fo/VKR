"""Quiz question payloads stored in MongoDB (PostgreSQL holds quiz rows + users)."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from pymongo import MongoClient
from pymongo.collection import Collection

from app.config import get_settings

_client: MongoClient | None = None


def _collection() -> Collection:
    global _client
    settings = get_settings()
    if _client is None:
        _client = MongoClient(settings.mongodb_url)
        coll = _client[settings.mongodb_db_name]["quiz_contents"]
        coll.create_index("quiz_id", unique=True)
    return _client[settings.mongodb_db_name]["quiz_contents"]


def get_structure(quiz_id: int) -> dict[str, Any]:
    doc = _collection().find_one({"quiz_id": quiz_id})
    if not doc:
        return {"questions": []}
    qs = doc.get("questions", [])
    return {"questions": qs if isinstance(qs, list) else []}


def save_structure(quiz_id: int, structure: dict[str, Any]) -> None:
    questions = structure.get("questions", [])
    if not isinstance(questions, list):
        questions = []
    _collection().update_one(
        {"quiz_id": quiz_id},
        {"$set": {"quiz_id": quiz_id, "questions": questions}},
        upsert=True,
    )


def delete_for_quiz(quiz_id: int) -> None:
    _collection().delete_one({"quiz_id": quiz_id})


def ensure_empty(quiz_id: int) -> None:
    save_structure(quiz_id, {"questions": []})


def working_copy(quiz_id: int) -> dict[str, Any]:
    return deepcopy(get_structure(quiz_id))


def get_question_counts(quiz_ids: list[int]) -> dict[int, int]:
    """Length of questions[] per quiz_id (missing doc → 0)."""
    if not quiz_ids:
        return {}
    coll = _collection()
    out: dict[int, int] = {qid: 0 for qid in quiz_ids}
    for doc in coll.find({"quiz_id": {"$in": quiz_ids}}, {"quiz_id": 1, "questions": 1}):
        qid = doc.get("quiz_id")
        if qid not in out:
            continue
        qs = doc.get("questions", [])
        out[qid] = len(qs) if isinstance(qs, list) else 0
    return out
