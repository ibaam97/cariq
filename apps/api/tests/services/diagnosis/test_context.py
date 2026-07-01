from __future__ import annotations

from app.services.diagnosis.context import annotate_user_message, build_messages


def test_annotate_user_message_exact_format() -> None:
    expected = "x\n\n[" + "Questions" + " remaining: 4]"
    assert annotate_user_message("x", 4) == expected


def test_build_messages_appends_only_new_annotated_message_in_order() -> None:
    history = [
        {"role": "user", "content": "old user"},
        {"role": "assistant", "content": "old assistant"},
    ]

    built = build_messages(history, "new user", 3)

    assert built[0] == history[0]
    assert built[1] == history[1]
    assert built[2] == {
        "role": "user",
        "content": annotate_user_message("new user", 3),
    }
    # history must remain untouched (pure assembly)
    assert history == [
        {"role": "user", "content": "old user"},
        {"role": "assistant", "content": "old assistant"},
    ]