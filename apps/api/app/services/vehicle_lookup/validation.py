from __future__ import annotations

import re

IRISH_REG_PATTERN = re.compile(r"^(?:\d{2}|\d{3})[A-Z]{1,2}\d{1,5}$")


def normalise_reg(raw: str) -> str:
    return re.sub(r"[\s-]", "", raw).upper()


# TODO: confirm with MotorCheck whether 404s are chargeable
def is_plausible_irish_reg(reg: str) -> bool:
    return bool(IRISH_REG_PATTERN.fullmatch(reg))
