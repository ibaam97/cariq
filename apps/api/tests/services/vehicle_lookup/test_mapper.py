# This fixture is a REAL captured response, costing one of 100 lookups. Do not regenerate it.
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from app.services.vehicle_lookup.mapper import map_identity_response

FIXTURE_PATH = Path(__file__).parents[2] / "fixtures" / "motorcheck_identity_vin_ie.json"


def test_full_output_matches_step_4_spec() -> None:
    raw = json.loads(FIXTURE_PATH.read_text())

    result = map_identity_response(raw, reg_normalised="07D68055")

    assert result.reg_normalised == "07D68055"
    assert result.make == "Audi"
    assert result.model == "Q7"
    assert result.version == "3.0 V6 TDI 233BHP SE"
    assert result.reg_date == date(2007, 7, 6)
    assert result.year == 2007
    assert result.fuel_type == "Diesel"
    assert result.colour == "Black"
    assert result.transmission == "Automatic"
    assert result.engine_cc == 2967
    assert result.doors == 5
    assert result.vin == "WAUZZZ4L17D101375"
    assert result.nct_expiry == date(2020, 11, 5)
    assert result.tax_expiry == date(2027, 7, 31)
    assert result.insurance_expiry is None
    assert result.has_legal_dates is True
    assert result.data_age_warning is True


def test_colour_regression_guard() -> None:
    raw = json.loads(FIXTURE_PATH.read_text())
    result = map_identity_response(raw, reg_normalised="07D68055")
    assert result.colour == "Black"


def test_version_is_byte_identical_to_fixture() -> None:
    raw = json.loads(FIXTURE_PATH.read_text())
    raw_version = raw["vehicle"]["version"]
    result = map_identity_response(raw, reg_normalised="07D68055")
    assert result.version == raw_version
    assert result.version == "3.0 V6 TDI 233BHP SE"


def test_transmission_normalisation() -> None:
    raw = json.loads(FIXTURE_PATH.read_text())

    raw["vehicle"]["transmission"] = "A"
    assert map_identity_response(raw, reg_normalised="07D68055").transmission == "Automatic"

    raw["vehicle"]["transmission"] = "M"
    assert map_identity_response(raw, reg_normalised="07D68055").transmission == "Manual"

    raw["vehicle"]["transmission"] = "X"
    assert map_identity_response(raw, reg_normalised="07D68055").transmission == "X"


def test_excluded_fields_are_absent_from_result() -> None:
    raw = json.loads(FIXTURE_PATH.read_text())
    result = map_identity_response(raw, reg_normalised="07D68055")
    dump = result.model_dump()

    excluded = [
        "no_of_owners",
        "vlc_no",
        "nct_cert_no",
        "engine_no",
        "sale_date",
        "previous_reg",
        "tax_class",
        "nct_pass_date",
        "crwExpDate",
        "bhp",
        "countryOfManufacture",
        "seats",
    ]
    for key in excluded:
        assert key not in dump


def test_variant_fixture_with_all_legal_dates_null() -> None:
    raw = {
        "vehicle": {
            "reg": "161D17417",
            "make": "Ford",
            "model": "Focus",
            "NCT_expiry_date": None,
            "tax_expiry_date": None,
            "insuranceExpDate": None,
        }
    }

    result = map_identity_response(raw, reg_normalised="161D17417")

    assert result.has_legal_dates is False
    assert result.data_age_warning is False


def test_reg_date_fallback_to_reg_date_ie() -> None:
    raw = {
        "vehicle": {
            "reg": "07D68055",
            "reg_date": None,
            "reg_date_ie": "2007-07-06",
        }
    }

    result = map_identity_response(raw, reg_normalised="07D68055")

    assert result.reg_date == date(2007, 7, 6)
