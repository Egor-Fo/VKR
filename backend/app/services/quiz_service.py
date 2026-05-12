import shutil
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Quiz
from app.mongo_store import delete_for_quiz, ensure_empty, save_structure, working_copy
from app.question_media import delete_file_for_url, media_root, validated_image_url, write_question_image
from app.quiz_catalog import (
    QUESTION_TYPE_HUNDRED,
    QUESTION_TYPE_JEOPARDY,
    QUESTION_TYPE_MCQ,
    QUESTION_TYPE_OPEN,
    QUIZ_TYPE_JEOPARDY,
    QUIZ_TYPE_STANDARD,
    assert_question_type_allowed,
    allowed_question_types,
    normalize_quiz_type,
)
from app.schemas.answer import AnswerCreate, AnswerUpdate
from app.schemas.question import QuestionCreate, QuestionUpdate
from app.schemas.quiz import QuizCreate, QuizUpdate
from app.services.ai_client import call_ai_generate_questions


def _touch_quiz_updated(db: Session, quiz: Quiz) -> None:
    quiz.updated_at = datetime.now(timezone.utc)
    db.add(quiz)
    db.commit()
    db.refresh(quiz)


def _find_question(structure: dict[str, Any], question_id: str) -> dict[str, Any] | None:
    for question in structure["questions"]:
        if question.get("id") == question_id:
            return question
    return None


def _find_answer(question: dict[str, Any], answer_id: str) -> dict[str, Any] | None:
    for answer in question.get("answers", []):
        if answer.get("id") == answer_id:
            return answer
    return None


def _parse_points(raw: object) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _normalize_answer_item(answer: dict[str, Any]) -> dict[str, Any]:
    text = str(answer.get("text", "")).strip()
    return {
        "id": str(answer.get("id") or uuid.uuid4()),
        "text": text,
        "is_correct": bool(answer.get("is_correct", False)),
        "points": _parse_points(answer.get("points")),
    }


def _default_question_seed(quiz_type: str, qtype: str) -> dict[str, Any]:
    assert_question_type_allowed(quiz_type, qtype)
    base: dict[str, Any] = {"text": "Новый вопрос", "type": qtype, "difficulty": "medium", "answers": []}
    if qtype == QUESTION_TYPE_JEOPARDY:
        base["points"] = 200
        base["answers"] = [{"text": "Верный ответ", "is_correct": True, "points": None}]
    elif qtype == QUESTION_TYPE_HUNDRED:
        for p in (100, 80, 60, 40, 20, 10):
            base["answers"].append({"text": f"Ответ ({p} очк.)", "is_correct": False, "points": p})
    elif qtype == QUESTION_TYPE_MCQ:
        base["answers"] = [
            {"text": "Вариант A", "is_correct": True, "points": None},
            {"text": "Вариант B", "is_correct": False, "points": None},
        ]
    elif qtype == QUESTION_TYPE_OPEN:
        base["answers"] = [{"text": "Ожидаемый ответ", "is_correct": True, "points": None}]
    return base


def _normalize_hundred_question(question: dict[str, Any], qid: str, text: str, difficulty: str) -> dict[str, Any]:
    answers_in = question.get("answers") or []
    default_points = [100, 80, 60, 40, 20, 10]
    slots: list[dict[str, Any]] = []
    for i in range(6):
        src = answers_in[i] if i < len(answers_in) else {}
        a = _normalize_answer_item(src if isinstance(src, dict) else {})
        if a["points"] is None:
            a["points"] = default_points[i]
        a["is_correct"] = False
        if not a["text"]:
            a["text"] = f"Ответ ({a['points']} очк.)"
        slots.append(a)
    return {
        "id": qid,
        "text": text,
        "type": QUESTION_TYPE_HUNDRED,
        "difficulty": difficulty,
        "points": None,
        "answers": slots,
    }


def _normalize_jeopardy_question(question: dict[str, Any], qid: str, text: str, difficulty: str) -> dict[str, Any]:
    pts = _parse_points(question.get("points"))
    jp = pts if pts is not None else 200
    jp = max(1, jp)
    answers_in = question.get("answers") or []
    if not answers_in:
        answers_in = [{"text": "Верный ответ", "is_correct": True}]
    norm = [_normalize_answer_item(a) for a in answers_in[:1] if isinstance(a, dict)]
    if not norm:
        norm = [_normalize_answer_item({"text": "Верный ответ", "is_correct": True})]
    norm[0]["is_correct"] = True
    norm[0]["points"] = None
    if not norm[0]["text"]:
        norm[0]["text"] = "Верный ответ"
    rt = str(question.get("round_title") or "").strip() or "Раунд 1"
    ct = str(question.get("category_title") or "").strip() or "Тема"
    return {
        "id": qid,
        "text": text,
        "type": QUESTION_TYPE_JEOPARDY,
        "difficulty": difficulty,
        "points": jp,
        "round_title": rt,
        "category_title": ct,
        "answers": norm,
    }


def _normalize_mcq_or_open(
    question: dict[str, Any], qid: str, text: str, difficulty: str, qtype: str
) -> dict[str, Any]:
    answers_in = question.get("answers") or []
    norm = [_normalize_answer_item(a) for a in answers_in if isinstance(a, dict)]
    norm = [a for a in norm if a["text"]]
    if qtype == QUESTION_TYPE_OPEN:
        if len(norm) == 0:
            norm = [_normalize_answer_item({"text": "Ожидаемый ответ", "is_correct": True})]
        norm = norm[:1]
        norm[0]["is_correct"] = True
        norm[0]["points"] = None
    else:
        if len(norm) < 2:
            norm = [
                _normalize_answer_item({"text": "Вариант A", "is_correct": True}),
                _normalize_answer_item({"text": "Вариант B", "is_correct": False}),
            ]
        for a in norm:
            a["points"] = None
        if not any(a["is_correct"] for a in norm):
            norm[0]["is_correct"] = True
        seen = False
        for a in norm:
            if a["is_correct"]:
                if seen:
                    a["is_correct"] = False
                else:
                    seen = True
        if not seen and norm:
            norm[0]["is_correct"] = True
    return {
        "id": qid,
        "text": text,
        "type": qtype,
        "difficulty": difficulty,
        "points": None,
        "answers": norm,
    }


def _merge_image_url(question_in: dict[str, Any], normalized_out: dict[str, Any]) -> dict[str, Any]:
    u = validated_image_url(question_in.get("image_url"))
    if u:
        normalized_out["image_url"] = u
    else:
        normalized_out.pop("image_url", None)
    return normalized_out


def _normalize_question(question: dict[str, Any], quiz_type: str) -> dict[str, Any]:
    allowed = allowed_question_types(quiz_type)
    qtype_raw = str(question.get("type", allowed[0])).strip() or allowed[0]
    if qtype_raw not in allowed:
        raise ValueError(f"Тип вопроса {qtype_raw!r} недопустим для этого квиза. Допустимо: {', '.join(allowed)}")
    qid = str(question.get("id") or uuid.uuid4())
    text = str(question.get("text", "")).strip() or "Новый вопрос"
    difficulty = str(question.get("difficulty", "medium")).strip() or "medium"
    if qtype_raw == QUESTION_TYPE_HUNDRED:
        out = _normalize_hundred_question(question, qid, text, difficulty)
    elif qtype_raw == QUESTION_TYPE_JEOPARDY:
        out = _normalize_jeopardy_question(question, qid, text, difficulty)
    else:
        out = _normalize_mcq_or_open(question, qid, text, difficulty, qtype_raw)
    return _merge_image_url(question, out)


def create_quiz(db: Session, data: QuizCreate, owner_id: int) -> Quiz:
    qt = normalize_quiz_type(data.quiz_type)
    now = datetime.now(timezone.utc)
    # Postgres: migration may omit DB default on updated_at; set explicitly on INSERT.
    quiz = Quiz(title=data.title.strip(), owner_id=owner_id, quiz_type=qt, updated_at=now)
    db.add(quiz)
    db.commit()
    db.refresh(quiz)
    ensure_empty(quiz.id)
    return quiz


def list_quizzes(db: Session, owner_id: int) -> list[Quiz]:
    return list(
        db.scalars(
            select(Quiz).where(Quiz.owner_id == owner_id).order_by(Quiz.updated_at.desc(), Quiz.id.desc())
        )
    )


def get_owned_quiz(db: Session, quiz_id: int, owner_id: int) -> Quiz | None:
    quiz = db.get(Quiz, quiz_id)
    if quiz is None or quiz.owner_id != owner_id:
        return None
    return quiz


def update_quiz(db: Session, quiz: Quiz, data: QuizUpdate) -> Quiz:
    if data.title is not None:
        quiz.title = data.title.strip()
    if data.quiz_type is not None:
        st = working_copy(quiz.id)
        if st["questions"]:
            raise ValueError("Тип квиза можно сменить только если в нём ещё нет вопросов.")
        quiz.quiz_type = normalize_quiz_type(data.quiz_type)
    quiz.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(quiz)
    return quiz


def replace_structure(db: Session, quiz: Quiz, structure_payload: dict[str, Any]) -> Quiz:
    raw_questions = structure_payload.get("questions", [])
    normalized_questions: list[dict[str, Any]] = []
    if isinstance(raw_questions, list):
        for q in raw_questions:
            if isinstance(q, dict):
                normalized_questions.append(_normalize_question(q, quiz.quiz_type))
    save_structure(quiz.id, {"questions": normalized_questions})
    _touch_quiz_updated(db, quiz)
    return quiz


def delete_quiz(db: Session, quiz: Quiz) -> None:
    qid = quiz.id
    db.delete(quiz)
    db.commit()
    delete_for_quiz(qid)
    media_dir = media_root() / str(qid)
    if media_dir.is_dir():
        shutil.rmtree(media_dir, ignore_errors=True)


def add_question(db: Session, quiz: Quiz, data: QuestionCreate) -> dict[str, Any]:
    allowed = allowed_question_types(quiz.quiz_type)
    qtype = (data.type or allowed[0]).strip()
    if len(allowed) == 1:
        qtype = allowed[0]
    assert_question_type_allowed(quiz.quiz_type, qtype)
    seed = _default_question_seed(quiz.quiz_type, qtype)
    seed["text"] = data.text.strip()
    seed["difficulty"] = (data.difficulty or "medium").strip()
    if data.points is not None and qtype == QUESTION_TYPE_JEOPARDY:
        seed["points"] = data.points
    if qtype == QUESTION_TYPE_JEOPARDY:
        if data.round_title is not None and data.round_title.strip():
            seed["round_title"] = data.round_title.strip()
        if data.category_title is not None and data.category_title.strip():
            seed["category_title"] = data.category_title.strip()
    structure = working_copy(quiz.id)
    question = _normalize_question({**seed, "id": None}, quiz.quiz_type)
    structure["questions"].insert(0, question)
    save_structure(quiz.id, structure)
    _touch_quiz_updated(db, quiz)
    return question


def update_question(db: Session, quiz: Quiz, question_id: str, data: QuestionUpdate) -> dict[str, Any] | None:
    structure = working_copy(quiz.id)
    question = _find_question(structure, question_id)
    if question is None:
        return None
    if data.type is not None:
        new_t = data.type.strip()
        if new_t != question.get("type"):
            assert_question_type_allowed(quiz.quiz_type, new_t)
            seed = _default_question_seed(quiz.quiz_type, new_t)
            seed["text"] = (data.text or question["text"] or "").strip() or question["text"]
            seed["difficulty"] = (data.difficulty or question.get("difficulty") or "medium").strip()
            if new_t == QUESTION_TYPE_JEOPARDY:
                seed["points"] = (
                    data.points if data.points is not None else question.get("points") or 200
                )
                seed["round_title"] = question.get("round_title")
                seed["category_title"] = question.get("category_title")
            merged = {**seed, "id": question["id"]}
            if question.get("image_url"):
                merged["image_url"] = question["image_url"]
            replacement = _normalize_question(merged, quiz.quiz_type)
            idx = structure["questions"].index(question)
            structure["questions"][idx] = replacement
            save_structure(quiz.id, structure)
            _touch_quiz_updated(db, quiz)
            return replacement
    if data.text is not None:
        question["text"] = data.text.strip()
    if data.difficulty is not None:
        question["difficulty"] = data.difficulty.strip()
    if data.points is not None and question.get("type") == QUESTION_TYPE_JEOPARDY:
        question["points"] = data.points
    if question.get("type") == QUESTION_TYPE_JEOPARDY:
        if data.round_title is not None:
            question["round_title"] = data.round_title.strip()
        if data.category_title is not None:
            question["category_title"] = data.category_title.strip()
    idx = structure["questions"].index(question)
    structure["questions"][idx] = _normalize_question(dict(question), quiz.quiz_type)
    save_structure(quiz.id, structure)
    _touch_quiz_updated(db, quiz)
    return structure["questions"][idx]


def set_question_image_bytes(
    db: Session, quiz: Quiz, question_id: str, data: bytes, content_type: str | None
) -> dict[str, Any] | None:
    structure = working_copy(quiz.id)
    question = _find_question(structure, question_id)
    if question is None:
        return None
    old_url = question.get("image_url")
    new_url = write_question_image(quiz.id, data, content_type)
    if old_url and str(old_url) != new_url:
        delete_file_for_url(str(old_url), quiz_id=quiz.id)
    question["image_url"] = new_url
    idx = structure["questions"].index(question)
    structure["questions"][idx] = _normalize_question(dict(question), quiz.quiz_type)
    save_structure(quiz.id, structure)
    _touch_quiz_updated(db, quiz)
    return structure["questions"][idx]


def clear_question_image(db: Session, quiz: Quiz, question_id: str) -> dict[str, Any] | None:
    structure = working_copy(quiz.id)
    question = _find_question(structure, question_id)
    if question is None:
        return None
    delete_file_for_url(question.get("image_url"), quiz_id=quiz.id)
    question.pop("image_url", None)
    idx = structure["questions"].index(question)
    structure["questions"][idx] = _normalize_question(dict(question), quiz.quiz_type)
    save_structure(quiz.id, structure)
    _touch_quiz_updated(db, quiz)
    return structure["questions"][idx]


def delete_question(db: Session, quiz: Quiz, question_id: str) -> bool:
    structure = working_copy(quiz.id)
    victim = _find_question(structure, question_id)
    if victim is not None:
        delete_file_for_url(victim.get("image_url"), quiz_id=quiz.id)
    before = len(structure["questions"])
    structure["questions"] = [q for q in structure["questions"] if q.get("id") != question_id]
    if len(structure["questions"]) == before:
        return False
    save_structure(quiz.id, structure)
    _touch_quiz_updated(db, quiz)
    return True


def add_answer(db: Session, quiz: Quiz, question_id: str, data: AnswerCreate) -> dict[str, Any] | None:
    structure = working_copy(quiz.id)
    question = _find_question(structure, question_id)
    if question is None:
        return None
    qtype = question.get("type")
    answers = question.setdefault("answers", [])
    if qtype == QUESTION_TYPE_HUNDRED:
        if len(answers) >= 6:
            raise ValueError("У вопроса «100 к 1» может быть только 6 ответов.")
    if qtype in (QUESTION_TYPE_OPEN, QUESTION_TYPE_JEOPARDY):
        if len(answers) >= 1:
            raise ValueError("Для этого типа вопроса только один вариант ответа.")
    answer = {
        "id": str(uuid.uuid4()),
        "text": data.text.strip(),
        "is_correct": bool(data.is_correct),
        "points": data.points if qtype == QUESTION_TYPE_HUNDRED else None,
    }
    if qtype == QUESTION_TYPE_HUNDRED and answer["points"] is None:
        existing = [a.get("points") for a in answers if isinstance(a, dict) and a.get("points") is not None]
        m = min(existing) if existing else 10
        answer["points"] = max(1, m - 10)
    answers.append(answer)
    if qtype == QUESTION_TYPE_MCQ:
        if data.is_correct:
            for item in answers:
                item["is_correct"] = item["id"] == answer["id"]
        elif len(answers) == 1:
            answers[0]["is_correct"] = True
    if qtype in (QUESTION_TYPE_OPEN, QUESTION_TYPE_JEOPARDY):
        for item in answers:
            item["is_correct"] = False
        answers[-1]["is_correct"] = True
    idx = structure["questions"].index(question)
    structure["questions"][idx] = _normalize_question(dict(question), quiz.quiz_type)
    save_structure(quiz.id, structure)
    _touch_quiz_updated(db, quiz)
    return _find_answer(structure["questions"][idx], answer["id"])


def update_answer(
    db: Session,
    quiz: Quiz,
    question_id: str,
    answer_id: str,
    data: AnswerUpdate,
) -> dict[str, Any] | None:
    structure = working_copy(quiz.id)
    question = _find_question(structure, question_id)
    if question is None:
        return None
    answer = _find_answer(question, answer_id)
    if answer is None:
        return None
    qtype = question.get("type")
    if data.text is not None:
        answer["text"] = data.text.strip()
    if data.points is not None and qtype == QUESTION_TYPE_HUNDRED:
        answer["points"] = data.points
    if data.is_correct is not None and qtype == QUESTION_TYPE_MCQ:
        if data.is_correct:
            for item in question.get("answers", []):
                item["is_correct"] = item["id"] == answer_id
        else:
            answer["is_correct"] = False
            answers = question.get("answers", [])
            if answers and not any(a.get("is_correct") for a in answers):
                answers[0]["is_correct"] = True
    idx_q = structure["questions"].index(question)
    structure["questions"][idx_q] = _normalize_question(dict(question), quiz.quiz_type)
    save_structure(quiz.id, structure)
    _touch_quiz_updated(db, quiz)
    return _find_answer(structure["questions"][idx_q], answer_id)


def delete_answer(db: Session, quiz: Quiz, question_id: str, answer_id: str) -> bool:
    structure = working_copy(quiz.id)
    question = _find_question(structure, question_id)
    if question is None:
        return False
    qtype = question.get("type")
    if qtype == QUESTION_TYPE_HUNDRED:
        raise ValueError("В режиме «100 к 1» нельзя удалять строки — всегда ровно 6 ответов.")
    answers = question.get("answers", [])
    if qtype in (QUESTION_TYPE_OPEN, QUESTION_TYPE_JEOPARDY) and len(answers) <= 1:
        raise ValueError("Нужен хотя бы один ответ.")
    before = len(answers)
    question["answers"] = [a for a in answers if a.get("id") != answer_id]
    if len(question["answers"]) == before:
        return False
    if question["answers"] and qtype == QUESTION_TYPE_MCQ and not any(a.get("is_correct") for a in question["answers"]):
        question["answers"][0]["is_correct"] = True
    idx_q = structure["questions"].index(question)
    structure["questions"][idx_q] = _normalize_question(dict(question), quiz.quiz_type)
    save_structure(quiz.id, structure)
    _touch_quiz_updated(db, quiz)
    return True


def generate_questions_with_ai(
    db: Session,
    quiz: Quiz,
    prompt: str,
    context_text: str,
    *,
    target_question_count: int,
) -> int:
    if quiz.quiz_type not in (QUIZ_TYPE_STANDARD, QUIZ_TYPE_JEOPARDY):
        raise ValueError(
            "Генерация через AI доступна для типов «Стандарт» и «Своя игра»."
        )

    ai_mode = "jeopardy" if quiz.quiz_type == QUIZ_TYPE_JEOPARDY else "standard"
    generated = call_ai_generate_questions(
        prompt,
        context_text,
        quiz_mode=ai_mode,
        target_question_count=target_question_count,
    )
    if not generated:
        raise ValueError("AI service returned empty questions")

    valid = [q for q in generated if isinstance(q, dict)]
    if len(valid) != target_question_count:
        raise ValueError(
            f"Ожидалось ровно {target_question_count} вопросов, модель вернула {len(valid)}. "
            "Укажите число явно (например «создай 10 вопросов») и повторите запрос."
        )

    structure = working_copy(quiz.id)
    added = 0
    for question in valid:
        qn = dict(question)
        if quiz.quiz_type == QUIZ_TYPE_STANDARD:
            qn.setdefault("type", QUESTION_TYPE_MCQ)
        else:
            qn.setdefault("type", QUESTION_TYPE_JEOPARDY)
        structure["questions"].append(_normalize_question(qn, quiz.quiz_type))
        added += 1

    if added == 0:
        raise ValueError("AI returned invalid questions")

    save_structure(quiz.id, structure)
    _touch_quiz_updated(db, quiz)
    return added
