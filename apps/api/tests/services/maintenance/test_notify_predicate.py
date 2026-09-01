from __future__ import annotations

from datetime import date

from app.services.maintenance.notifications import (
    NOTIFY_THROTTLE_DAYS,
    notification_kind,
    should_notify,
)


def test_should_notify_false_when_not_yet_due() -> None:
    assert should_notify(
        next_due_date=date(2026, 8, 10),
        last_notified_at=None,
        status="pending",
        today=date(2026, 8, 6),
    ) is False


def test_should_notify_true_when_due_today_and_never_notified() -> None:
    assert should_notify(
        next_due_date=date(2026, 8, 6),
        last_notified_at=None,
        status="pending",
        today=date(2026, 8, 6),
    ) is True


def test_should_notify_false_when_due_today_and_already_notified_today() -> None:
    assert should_notify(
        next_due_date=date(2026, 8, 6),
        last_notified_at=date(2026, 8, 6),
        status="pending",
        today=date(2026, 8, 6),
    ) is False


def test_should_notify_false_when_overdue_but_throttled() -> None:
    assert should_notify(
        next_due_date=date(2026, 8, 1),
        last_notified_at=date(2026, 8, 3),
        status="pending",
        today=date(2026, 8, 6),
    ) is False


def test_should_notify_true_when_overdue_and_throttle_window_elapsed() -> None:
    assert should_notify(
        next_due_date=date(2026, 7, 20),
        last_notified_at=date(2026, 7, 29),
        status="pending",
        today=date(2026, 8, 6),
    ) is True


def test_should_notify_false_for_completed_status() -> None:
    assert should_notify(
        next_due_date=date(2026, 8, 1),
        last_notified_at=None,
        status="completed",
        today=date(2026, 8, 6),
    ) is False


def test_should_notify_false_for_dismissed_status() -> None:
    assert should_notify(
        next_due_date=date(2026, 8, 1),
        last_notified_at=None,
        status="dismissed",
        today=date(2026, 8, 6),
    ) is False


def test_should_notify_true_at_exact_throttle_boundary() -> None:
    assert NOTIFY_THROTTLE_DAYS == 7
    assert should_notify(
        next_due_date=date(2026, 7, 25),
        last_notified_at=date(2026, 7, 30),
        status="pending",
        today=date(2026, 8, 6),
    ) is True


def test_notification_kind_returns_due_when_due_today() -> None:
    assert notification_kind(date(2026, 8, 6), date(2026, 8, 6)) == "due"


def test_notification_kind_returns_overdue_when_due_date_has_passed() -> None:
    assert notification_kind(date(2026, 8, 5), date(2026, 8, 6)) == "overdue"