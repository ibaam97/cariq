from __future__ import annotations

from app.models import User

COUNTRY_LABELS: dict[str, str] = {
    "GB": "United Kingdom",
    "IE": "Ireland",
}


class UnsupportedCountryError(ValueError):
    pass


def get_user_country(user: User) -> str:
    if user.country not in COUNTRY_LABELS:
        raise UnsupportedCountryError(
            f"Unsupported country code '{user.country}'. Supported countries: GB, IE."
        )
    return user.country


def build_user_context(user: User) -> str:
    country = get_user_country(user)
    return f"Country: {COUNTRY_LABELS[country]}"