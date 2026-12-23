from __future__ import annotations

import importlib
import re

from app.services.diagnosis import prompt_loader


def test_prompt_hash_is_64_char_lowercase_hex() -> None:
    assert re.fullmatch(r"[0-9a-f]{64}", prompt_loader.PROMPT_HASH) is not None


def test_prompt_hash_is_stable_across_reimports() -> None:
    first_hash = prompt_loader.PROMPT_HASH
    reloaded_module = importlib.reload(prompt_loader)
    second_hash = reloaded_module.PROMPT_HASH

    assert first_hash == second_hash


def test_prompt_hash_is_static_and_not_affected_by_rendered_context() -> None:
    baseline_hash = prompt_loader.PROMPT_HASH

    first_prompt = prompt_loader.render_system_prompt("CAR_A", "USER_A")
    second_prompt = prompt_loader.render_system_prompt("CAR_B", "USER_B")

    assert first_prompt != second_prompt
    assert baseline_hash == prompt_loader.PROMPT_HASH


def test_render_system_prompt_substitutes_both_placeholders() -> None:
    rendered = prompt_loader.render_system_prompt("CAR_X", "USER_Y")

    assert "CAR_X" in rendered
    assert "USER_Y" in rendered
    assert "{{ car_context }}" not in rendered
    assert "{{ user_context }}" not in rendered


def test_html_comments_are_stripped_from_rendered_output() -> None:
    rendered = prompt_loader.render_system_prompt("CAR_CTX", "USER_CTX")

    assert "<!--" not in rendered
    assert "-->" not in rendered
    assert "e.g. 2014 Ford Focus" not in rendered
    assert "e.g. Country: United Kingdom" not in rendered
