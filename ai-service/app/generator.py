import json
import re
from typing import Any

from openai import OpenAI

from app.config import Settings


def _parse_model_json(content: str) -> dict[str, Any]:
    cleaned = content.strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    return _extract_json_payload(content)


def _extract_json_payload(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
        cleaned = re.sub(r"```$", "", cleaned).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("Model did not return JSON")
    return json.loads(cleaned[start : end + 1])


def _normalize_quiz_mode(raw: str) -> str:
    m = (raw or "standard").strip().lower()
    if m in ("jeopardy", "svoya_igra", "своя_игра"):
        return "jeopardy"
    return "standard"


def _prompts_standard(prompt: str, context_text: str, n: int, n_open: int, n_mcq: int) -> tuple[str, str]:
    system = (
        "You generate quiz JSON only. Return a valid JSON object with key 'questions'. "
        f"CRITICAL: The questions array MUST contain exactly {n} items — no more, no fewer.\n"
        f"Of these, exactly {n_open} must have type \"open_single\" and exactly {n_mcq} must have type \"mcq\". "
        "Do not merge types; count must match.\n"
        "1) type \"mcq\": unless the user's task explicitly asks for a different number of options, "
        "provide exactly 4 answers per MCQ. Exactly one answer is_correct: true.\n"
        "2) type \"open_single\": exactly one answer with is_correct: true (the canonical answer text).\n"
        "Each question: text, type, difficulty (easy|medium|hard), answers[]. "
        "Base every question ONLY on the provided context; do not invent facts outside it."
    )
    user = (
        f"Task: {prompt}\n\n"
        f"Context (single source — user files OR encyclopedia; use only this material):\n{context_text}\n\n"
        "Output strictly JSON. Example shapes:\n"
        '{"questions":['
        '{"text":"...","type":"mcq","difficulty":"medium",'
        '"answers":['
        '{"text":"A","is_correct":false},{"text":"B","is_correct":false},'
        '{"text":"C","is_correct":true},{"text":"D","is_correct":false}'
        "]},"
        '{"text":"...","type":"open_single","difficulty":"hard",'
        '"answers":[{"text":"Expected short answer","is_correct":true}]}'
        "]}"
    )
    return system, user


def _prompts_jeopardy(prompt: str, context_text: str, n: int) -> tuple[str, str]:
    system = (
        "You generate JSON for a Jeopardy-style quiz (Russian «Своя игра»). "
        "Return ONLY a JSON object with key 'questions' (array). "
        f"CRITICAL: The questions array MUST contain exactly {n} items — no more, no fewer.\n"
        "Each item MUST have:\n"
        "- text: the clue shown to players (formulate as a statement to guess the answer, Jeopardy-style is OK);\n"
        "- type: always the string 'jeopardy';\n"
        "- difficulty: 'easy' | 'medium' | 'hard';\n"
        "- round_title: name of the round (e.g. 'Первый раунд', 'Второй раунд', 'Финал'). "
        "Use the SAME round_title for all questions that belong to the same round;\n"
        "- category_title: theme of the column (e.g. 'Космос', 'Литература'). "
        "Within one round, use several distinct category_title values like real Jeopardy topics; "
        "repeat the same category_title across different point values in that column;\n"
        "- points: integer nominal value for the cell. "
        "Typical first round: 100,200,300,400,500 (or 200,400,600,800,1000). "
        "Second round often doubles. "
        "Within the same round+category, use each nominal at most once (one question per cell);\n"
        "- answers: array with EXACTLY ONE object: {\\\"text\\\": \\\"...\\\", \\\"is_correct\\\": true} "
        "(the single acceptable answer phrase).\n"
        "Do not include mcq-style wrong options. Language: match the user's language (Russian if the task is in Russian). "
        "Base every clue ONLY on the provided context."
    )
    user = (
        f"Задача: {prompt}\n\n"
        f"Контекст (единственный источник — файлы или энциклопедия):\n{context_text}\n\n"
        "Верни строго один JSON-объект. Пример структуры элемента:\n"
        '{"questions":['
        '{"text":"Эта планета известна кольцами.","type":"jeopardy","difficulty":"medium",'
        '"round_title":"Первый раунд","category_title":"Космос","points":300,'
        '"answers":[{"text":"Сатурн","is_correct":true}]}'
        "]}\n"
        "Соблюдай: разные category_title для тем в одном раунде; согласованные round_title; "
        "корректные номиналы points по правилам своя игра."
    )
    return system, user


def _standard_open_mcq_split(n: int) -> tuple[int, int]:
    """~1/3 open_single, rest mcq; at least one mcq when n>=2."""
    if n <= 0:
        return 0, 0
    n_open = max(0, min(n, round(n / 3)))
    n_mcq = n - n_open
    if n_mcq == 0 and n > 0:
        n_open = max(0, n - 1)
        n_mcq = n - n_open
    return n_open, n_mcq


def _call_responses_json(
    client: OpenAI,
    *,
    model: str,
    instructions: str,
    user_input: str,
) -> str:
    kwargs: dict[str, Any] = {
        "model": model,
        "instructions": instructions,
        "input": user_input,
        "temperature": 0.4,
        "text": {"format": {"type": "json_object"}},
        "store": False,
    }
    try:
        response = client.responses.create(**kwargs, max_output_tokens=16_384)
    except TypeError:
        response = client.responses.create(**kwargs)
    if getattr(response, "error", None) is not None:
        err = response.error
        msg = getattr(err, "message", None) or str(err)
        raise ValueError(f"OpenAI response error: {msg}")
    content = (response.output_text or "").strip()
    if not content:
        raise ValueError("Empty model response")
    return content


def generate_quiz_questions(
    settings: Settings,
    prompt: str,
    context_text: str,
    quiz_mode: str = "standard",
    *,
    target_question_count: int = 10,
) -> list[dict[str, Any]]:
    if not settings.openai_api_key:
        raise ValueError("OPENAI_API_KEY is not configured")

    n = max(1, min(50, int(target_question_count)))
    mode = _normalize_quiz_mode(quiz_mode)
    if mode == "jeopardy":
        system_prompt, user_prompt = _prompts_jeopardy(prompt, context_text, n)
    else:
        n_open, n_mcq = _standard_open_mcq_split(n)
        system_prompt, user_prompt = _prompts_standard(prompt, context_text, n, n_open, n_mcq)

    client_kwargs: dict[str, Any] = {"api_key": settings.openai_api_key}
    if settings.openai_base_url:
        client_kwargs["base_url"] = settings.openai_base_url

    client = OpenAI(**client_kwargs)

    extra = ""
    last_count = 0
    max_attempts = 4
    for attempt in range(max_attempts):
        user = user_prompt + extra
        content = _call_responses_json(
            client,
            model=settings.openai_model,
            instructions=system_prompt,
            user_input=user,
        )
        data = _parse_model_json(content)
        generated = data.get("questions")
        if not isinstance(generated, list) or not generated:
            extra = (
                "\n\nYour previous reply was invalid: missing or empty 'questions' array. "
                f"Return ONE JSON object with key 'questions' containing exactly {n} objects."
            )
            continue

        questions = [q for q in generated if isinstance(q, dict)]
        last_count = len(questions)
        if last_count == n:
            return questions
        if last_count > n:
            return questions[:n]
        missing = n - last_count
        extra = (
            f"\n\nYour last JSON had only {last_count} items in 'questions' but exactly {n} are required. "
            f"Regenerate the FULL JSON from scratch with exactly {n} questions (add {missing} more). "
            "Do not omit questions to save space."
        )

    raise ValueError(
        f"Model returned {last_count} questions after {max_attempts} attempts, expected exactly {n}."
    )
