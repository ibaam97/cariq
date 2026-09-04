from app.services.vehicle_lookup.validation import is_plausible_irish_reg, normalise_reg


def test_normalise_reg_removes_spaces_and_hyphens() -> None:
    assert normalise_reg(" 07-d 68055 ") == "07D68055"


def test_irish_reg_validation_accepts_current_and_older_shapes() -> None:
    assert is_plausible_irish_reg("12D12345")
    assert is_plausible_irish_reg("121D12345")
    assert is_plausible_irish_reg("07D68055")


def test_irish_reg_validation_rejects_implausible_values() -> None:
    assert not is_plausible_irish_reg("D12345")
    assert not is_plausible_irish_reg("123AB")
    assert not is_plausible_irish_reg("07DABC")
