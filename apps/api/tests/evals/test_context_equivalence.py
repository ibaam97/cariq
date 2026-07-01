from app.services.diagnosis.context import annotate_user_message


def test_eval_annotation_matches_pre_refactor_literal_format() -> None:
    expected = "sample\n\n[" + "Questions" + " remaining: 4]"
    assert annotate_user_message("sample", 4) == expected