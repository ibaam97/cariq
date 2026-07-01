from __future__ import annotations

from app.services.diagnosis.prompt_loader import render_system_prompt


def build_system_prompt(car_context: str, user_context: str) -> str:
    return render_system_prompt(car_context=car_context, user_context=user_context)


def annotate_user_message(message: str, questions_remaining: int) -> str:
    return f"{message}\n\n[Questions remaining: {questions_remaining}]"


def build_messages(
    history: list[dict[str, str]],
    new_user_message: str,
    questions_remaining: int,
) -> list[dict[str, str]]:
    annotated_message = annotate_user_message(new_user_message, questions_remaining)
    return [*history, {"role": "user", "content": annotated_message}]