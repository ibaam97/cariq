from __future__ import annotations

import hashlib
import re
from pathlib import Path

PROMPT_VERSION: str = "diagnosis_v1"
PROMPT_PATH: Path = Path(__file__).resolve().parents[3] / "prompts" / "diagnosis_v1.md"


def _load_static_template() -> str:
    try:
        raw_template = PROMPT_PATH.read_text(encoding="utf-8")
    except OSError as exc:
        raise RuntimeError(f"Failed to load prompt template at {PROMPT_PATH}") from exc

    # Author notes are embedded as HTML comments and should never reach the model.
    stripped_template = re.sub(r"<!--.*?-->", "", raw_template, flags=re.DOTALL)

    if "{{ car_context }}" not in stripped_template:
        raise RuntimeError("Prompt template is missing required placeholder {{ car_context }}")
    if "{{ user_context }}" not in stripped_template:
        raise RuntimeError("Prompt template is missing required placeholder {{ user_context }}")

    return stripped_template


_STATIC_TEMPLATE: str = _load_static_template()
PROMPT_HASH: str = hashlib.sha256(_STATIC_TEMPLATE.encode("utf-8")).hexdigest()


def render_system_prompt(car_context: str, user_context: str) -> str:
    return _STATIC_TEMPLATE.replace("{{ car_context }}", car_context).replace(
        "{{ user_context }}", user_context
    )
