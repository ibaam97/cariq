from __future__ import annotations

from app.models import Car
from app.services.diagnosis.prompt_loader import render_system_prompt


def format_car_context(car: Car) -> str:
    # Built server-side from the owned car so the prompt always carries the
    # vehicle profile — the client never supplies this string.
    parts = [f"{car.year} {car.make} {car.model}", f"fuel: {car.fuel_type}"]
    if car.transmission:
        parts.append(f"transmission: {car.transmission}")
    if car.drivetrain:
        parts.append(f"drivetrain: {car.drivetrain}")
    if car.mileage is not None:
        parts.append(f"mileage: {car.mileage} miles")
    return ", ".join(parts)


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