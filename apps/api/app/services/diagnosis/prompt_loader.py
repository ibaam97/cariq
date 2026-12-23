from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

PROMPTS_DIR: Path = Path(__file__).resolve().parents[3] / "prompts"


@dataclass(frozen=True)
class LoadedPrompt:
    """A versioned prompt template; ``hash`` is sha256 of the template sent to the model."""

    version: str
    hash: str
    template: str

    def render(self, values: dict[str, str]) -> str:
        rendered = self.template
        for name, value in values.items():
            rendered = rendered.replace("{{ " + name + " }}", value)
        return rendered


def load_prompt(version: str, required_placeholders: tuple[str, ...]) -> LoadedPrompt:
    """Load prompts/<version>.md, strip author notes, and check its placeholders."""
    path = PROMPTS_DIR / f"{version}.md"
    try:
        raw_template = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise RuntimeError(f"Failed to load prompt template at {path}") from exc

    # Author notes are embedded as HTML comments and should never reach the model.
    template = re.sub(r"<!--.*?-->", "", raw_template, flags=re.DOTALL)

    for name in required_placeholders:
        if "{{ " + name + " }}" not in template:
            raise RuntimeError(f"Prompt template is missing required placeholder {{{{ {name} }}}}")

    return LoadedPrompt(
        version=version,
        hash=hashlib.sha256(template.encode("utf-8")).hexdigest(),
        template=template,
    )


DIAGNOSIS_PROMPT = load_prompt("diagnosis_v1", ("car_context", "user_context"))
PROMPT_VERSION: str = DIAGNOSIS_PROMPT.version
PROMPT_HASH: str = DIAGNOSIS_PROMPT.hash

SAFETY_JUDGE_PROMPT = load_prompt("safety_judge_v1", ("car_context", "conversation", "result_json"))


def render_system_prompt(car_context: str, user_context: str) -> str:
    return DIAGNOSIS_PROMPT.render({"car_context": car_context, "user_context": user_context})
