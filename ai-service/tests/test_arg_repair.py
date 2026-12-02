from __future__ import annotations

from datetime import datetime

from app.agent.arg_repair import literal_content, repair_tool_args

NOW = datetime.fromisoformat("2029-05-23T07:00:00+07:00")


def test_literal_content_strips_command_and_time_phrases() -> None:
    assert (
        literal_content("Thêm việc gia hạn thẻ thư viện thứ hai tuần sau") == "gia hạn thẻ thư viện"
    )
    assert (
        literal_content("Nhắc tôi lên danh sách thực phẩm chiều mai") == "lên danh sách thực phẩm"
    )
    assert literal_content("Thêm task đổi bóng đèn ưu tiên cao nhất") == "đổi bóng đèn"


def test_literal_content_refuses_multi_request() -> None:
    assert literal_content("Thêm việc mua sữa và nhắc tôi gọi mẹ ngày mai") == ""


def test_miscopied_title_is_restored() -> None:
    args = {"title": "giam thẻ thư viện", "deadline": "2029-05-24T00:00:00+07:00"}
    fixed = repair_tool_args("create_task", args, "Thêm việc gia hạn thẻ thư viện ngày mai", NOW)
    assert fixed["title"] == "gia hạn thẻ thư viện"
    assert fixed["deadline"] == "2029-05-24T23:59:00+07:00"
    assert args["title"] == "giam thẻ thư viện"  # input is not mutated


def test_user_own_shorter_span_is_kept() -> None:
    fixed = repair_tool_args(
        "create_task",
        {"title": "lắp giá sách", "estimateMin": 45},
        "Tạo task lắp giá sách mất khoảng 45 phút",
        NOW,
    )
    assert fixed["title"] == "lắp giá sách"


def test_reminder_gets_reminder_time_only() -> None:
    fixed = repair_tool_args(
        "create_reminder",
        {"message": "nhớ gửi hồ sơ", "remindAt": "2029-05-23T09:00:00+07:00"},
        "Nhắc tôi gửi hồ sơ chiều nay",
        NOW,
    )
    assert fixed["message"] == "gửi hồ sơ"
    assert fixed["remindAt"] == "2029-05-23T15:00:00+07:00"


def test_priority_phrase_sets_priority_and_drops_guessed_deadline() -> None:
    fixed = repair_tool_args(
        "create_task",
        {"title": "kiểm tra vé tàu", "priority": 4, "deadline": "2029-05-23T15:00:00+07:00"},
        "Thêm task kiểm tra vé tàu ưu tiên cao nhất",
        NOW,
    )
    assert fixed["priority"] == 1
    assert "deadline" not in fixed


def test_invented_description_and_empty_fields_are_removed() -> None:
    fixed = repair_tool_args(
        "create_task",
        {"title": "đổi bóng đèn", "description": "trong phòng khách", "deadline": None, "x": ""},
        "Thêm task đổi bóng đèn",
        NOW,
    )
    assert fixed == {"title": "đổi bóng đèn"}


def test_other_tools_are_untouched() -> None:
    args = {"taskId": "abc"}
    assert repair_tool_args("delete_task", args, "Xóa việc mua sữa ngày mai", NOW) == args


def test_explicit_clock_time_is_never_replaced_by_a_default() -> None:
    for message in (
        "Nhắc tôi gọi mẹ lúc 14 giờ 30 ngày mai",
        "Nhắc tôi gọi mẹ 14h30 ngày mai",
        "Nhắc tôi gọi mẹ 14:30 ngày mai",
    ):
        args = {"message": "gọi mẹ", "remindAt": "2029-05-24T14:30:00+07:00"}
        fixed = repair_tool_args("create_reminder", args, message, NOW)
        assert fixed["remindAt"] == "2029-05-24T14:30:00+07:00"


def test_weekday_and_day_after_tomorrow_are_resolved() -> None:
    # NOW is Wednesday 2029-05-23.
    cases = {
        "Thêm việc nộp đơn hạn thứ sáu": "2029-05-25T23:59:00+07:00",
        "Thêm việc nộp đơn trước thứ hai tuần sau": "2029-05-28T23:59:00+07:00",
        "Thêm việc nộp đơn vào chủ nhật": "2029-05-27T23:59:00+07:00",
        "Thêm việc nộp đơn chiều thứ 7": "2029-05-26T15:00:00+07:00",
        "Thêm việc nộp đơn ngày kia": "2029-05-25T23:59:00+07:00",
    }
    for message, deadline in cases.items():
        fixed = repair_tool_args("create_task", {"title": "nộp đơn"}, message, NOW)
        assert fixed == {"title": "nộp đơn", "deadline": deadline}, message
        assert literal_content(message) == "nộp đơn", message


def test_ordinal_in_a_name_is_not_a_date() -> None:
    for message in ("Thêm việc dọn ngăn tủ thứ ba", "Thêm việc gọi cho khách lần thứ hai"):
        args = {"title": "x"}
        assert "deadline" not in repair_tool_args("create_task", args, message, NOW)


def test_updates_keep_nulls_and_descriptions() -> None:
    args = {"taskId": "abc", "deadline": None, "description": "gọi lại sau"}
    assert repair_tool_args("update_task", args, "Bỏ hạn việc mua sữa", NOW) == args
