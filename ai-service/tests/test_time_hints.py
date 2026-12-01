from datetime import datetime

import pytest

from app.agent.time_hints import priority_hint, time_hint


@pytest.mark.parametrize(
    "message,expected",
    [
        ("Thêm việc kiểm tra chiều nay", "deadline=2027-04-07T15:00:00+07:00"),
        ("them task kiem tra ngay mai", "deadline=2027-04-08T23:59:00+07:00"),
        ("Nhắc tôi kiểm tra ngày mai", "remindAt=2027-04-08T08:00:00+07:00"),
        ("Tạo việc kiểm tra thứ hai tuần sau", "deadline=2027-04-12T23:59:00+07:00"),
        ("Nhắc tôi kiểm tra thứ hai tuần sau", "remindAt=2027-04-12T08:00:00+07:00"),
    ],
)
def test_unambiguous_dates(message, expected):
    assert expected in time_hint(message, datetime.fromisoformat("2027-04-07T08:00:00+07:00"))


@pytest.mark.parametrize(
    "message,now",
    [
        ("Giải thích ngày mai", "2027-04-07T08:00:00+07:00"),
        ("Thêm việc hôm nay chuyển sang ngày mai", "2027-04-07T08:00:00+07:00"),
        ("Thêm việc kiểm tra sáng nay", "2027-04-07T10:00:00+07:00"),
        ("Tìm việc kiểm tra ngày mai", "2027-04-07T08:00:00+07:00"),
        ("Thêm việc kiểm tra sáng ngày mai", "2027-04-07T08:00:00+07:00"),
    ],
)
def test_ambiguous_or_past_dates_are_not_guessed(message, now):
    assert time_hint(message, datetime.fromisoformat(now)) == ""


def test_timezone_and_year_boundary_are_resolved_before_calculation():
    now = datetime.fromisoformat("2026-12-31T17:00:00+00:00")
    assert "deadline=2027-01-02T23:59:00+07:00" in time_hint("Thêm việc báo cáo ngày mai", now)


def test_priority_hints_require_explicit_create_and_priority():
    assert "priority=1" in priority_hint("Thêm task nộp báo cáo ưu tiên cao nhất")
    assert "priority=4" in priority_hint("Tạo việc mua bút ưu tiên thấp nhất")
    assert priority_hint("Tìm task ưu tiên cao nhất") == ""
    assert priority_hint("Thêm task x ưu tiên thấp nhất và ưu tiên cao nhất") == ""
