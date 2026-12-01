from datetime import datetime, timedelta

import pytest

from app.agent.prompt import build_calendar_table, build_system_prompt


@pytest.mark.parametrize("weekday", range(7))
def test_next_week_monday_is_the_next_calendar_week_for_every_day(weekday):
    # 2028-03-06 is a Monday.
    now = datetime.fromisoformat("2028-03-06T08:00:00+07:00") + timedelta(days=weekday)
    table = build_calendar_table(now)
    next_monday = (now + timedelta(days=7 - now.weekday())).date().isoformat()
    assert f"Thứ 2 tuần sau (t2) = {next_monday}" in table
    assert table.count("Thứ 2 tuần sau (t2)") == 1


def test_sunday_tomorrow_is_also_monday_next_week():
    table = build_calendar_table(datetime.fromisoformat("2028-03-12T08:00:00+07:00"))
    assert "Ngày mai" in table
    assert "Thứ 2 tuần sau (t2) = 2028-03-13" in table


def test_next_week_crosses_year_boundary_and_is_defined_in_prompt():
    now = datetime.fromisoformat("2026-12-31T08:00:00+07:00")
    assert "Thứ 2 tuần sau (t2) = 2027-01-04" in build_calendar_table(now)
    assert "thứ hai đến chủ nhật" in build_system_prompt(now).lower()


@pytest.mark.parametrize("weekday", range(7))
def test_all_weekdays_in_next_week_have_exact_dates(weekday):
    now = datetime.fromisoformat("2028-03-06T08:00:00+07:00") + timedelta(days=weekday)
    monday = now.date() + timedelta(days=7 - now.weekday())
    table = build_calendar_table(now)
    labels = [
        ("Thứ 2", "t2"),
        ("Thứ 3", "t3"),
        ("Thứ 4", "t4"),
        ("Thứ 5", "t5"),
        ("Thứ 6", "t6"),
        ("Thứ 7", "t7"),
        ("Chủ nhật", "cn"),
    ]
    for offset, (label, short) in enumerate(labels):
        assert f"{label} tuần sau ({short}) = {monday + timedelta(days=offset)}" in table
