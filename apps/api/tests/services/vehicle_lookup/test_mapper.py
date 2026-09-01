from __future__ import annotations

import json
from pathlib import Path

from app.services.vehicle_lookup.mapper import map_identity_response

FIXTURE_PATH = Path(__file__).parents[2] / "fixtures" / "motorcheck_identity_sample.json"


def test_mapper_uses_specific_fields_and_safe_fallbacks() -> None:
    raw = json.loads(FIXTURE_PATH.read_text())

    result = map_identity_response(raw, reg_normalised="07D68055")

    assert result.make == "Volkswagen"
    assert result.model == "Golf"
    assert result.year == 2007
    assert result.nct_expiry.isoformat() == "2026-08-01"
    assert result.tax_expiry.isoformat() == "2026-10-31"
    assert result.insurance_expiry is None
    assert result.data_age_warning is True
    assert "ownerName" not in result.model_fields_set
    assert "ownerCategory" not in result.model_fields_set
    assert "vlcNo" not in result.model_fields_set