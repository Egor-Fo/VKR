"""Flatten quiz for play order; sanitize questions; score answers."""

from __future__ import annotations

import copy
from typing import Any

from app.quiz_catalog import QUESTION_TYPE_HUNDRED

from app.play.constants import MAX_SCORE, QUESTION_TIME_SEC


def flatten_play_questions(quiz_type: str, questions: list[Any]) -> list[dict[str, Any]]:
    if not isinstance(questions, list):
        return []
    raw = [q for q in questions if isinstance(q, dict)]
    if quiz_type == "jeopardy":
        return sorted(
            raw,
            key=lambda q: (
                str(q.get("round_title") or "Раунд 1"),
                str(q.get("category_title") or "Тема"),
                int(q.get("points") or 0),
            ),
        )
    return raw


def question_for_clients(question: dict[str, Any], *, host: bool) -> dict[str, Any]:
    """Strip correctness for players; host sees same as players during question (fair play)."""
    q = {
        "id": question.get("id"),
        "text": question.get("text"),
        "type": question.get("type"),
        "difficulty": question.get("difficulty"),
        "points": question.get("points"),
        "round_title": question.get("round_title"),
        "category_title": question.get("category_title"),
    }
    iu = question.get("image_url")
    if isinstance(iu, str) and iu.strip().startswith("/media/questions/"):
        q["image_url"] = iu.strip()
    answers_out = []
    for a in question.get("answers") or []:
        if not isinstance(a, dict):
            continue
        item = {"id": a.get("id"), "text": a.get("text")}
        if a.get("points") is not None:
            item["points"] = a.get("points")
        if host:
            item["is_correct"] = bool(a.get("is_correct"))
        answers_out.append(item)
    q["answers"] = answers_out
    return {k: v for k, v in q.items() if v is not None}


def reveal_question(question: dict[str, Any]) -> dict[str, Any]:
    """After round: show correct answer(s)."""
    correct_ids = [a.get("id") for a in question.get("answers") or [] if a.get("is_correct")]
    correct_texts = [a.get("text") for a in question.get("answers") or [] if a.get("is_correct")]
    return {
        "correct_answer_ids": [x for x in correct_ids if x],
        "correct_answer_texts": [x for x in correct_texts if x],
    }


def is_answer_correct(question: dict[str, Any], payload: dict[str, Any]) -> bool:
    qtype = question.get("type")
    if qtype == "mcq":
        aid = payload.get("answer_id")
        for a in question.get("answers") or []:
            if isinstance(a, dict) and a.get("id") == aid:
                return bool(a.get("is_correct"))
        return False
    if qtype in ("open_single", "jeopardy"):
        text = (payload.get("text") or "").strip().lower()
        if not text:
            return False
        for a in question.get("answers") or []:
            if isinstance(a, dict) and a.get("is_correct"):
                if text == (a.get("text") or "").strip().lower():
                    return True
        return False
    if qtype == QUESTION_TYPE_HUNDRED:
        ordered = sorted(
            [a for a in question.get("answers") or [] if isinstance(a, dict)],
            key=lambda x: -(x.get("points") or 0),
        )
        if not ordered:
            return False
        top_id = ordered[0].get("id")
        return payload.get("answer_id") == top_id
    return False


def points_for_correct(elapsed_sec: float) -> int:
    """More points if answered faster (Kahoot-style)."""
    elapsed = max(0.0, min(float(elapsed_sec), float(QUESTION_TIME_SEC)))
    ratio = (QUESTION_TIME_SEC - elapsed) / QUESTION_TIME_SEC
    return int(MAX_SCORE * ratio)


def snapshot_quiz_for_room(quiz_row: Any, structure: dict[str, Any]) -> tuple[str, str, list[dict[str, Any]]]:
    title = getattr(quiz_row, "title", "") or ""
    quiz_type = getattr(quiz_row, "quiz_type", "standard") or "standard"
    qs = structure.get("questions") if isinstance(structure, dict) else []
    flat = flatten_play_questions(quiz_type, qs if isinstance(qs, list) else [])
    # Deep copy so play session does not mutate mongo-backed dicts by reference
    return title, quiz_type, [copy.deepcopy(q) for q in flat]
