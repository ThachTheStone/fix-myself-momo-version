import pytest

from app.agent.content_hints import literal_content_hint


@pytest.mark.parametrize(
    "message, expected",
    [
        ("Thêm việc chuẩn bị tài liệu chiều mai", "chuẩn bị tài liệu"),
        ("Nhắc tôi nộp hồ sơ hôm nay", "nộp hồ sơ"),
        ("Tạo task mua sữa ưu tiên cao nhất", "mua sữa"),
        ("Tìm việc mua sữa hôm nay", ""),
        ("Tạo việc mua sữa và nộp bài ngày mai", ""),
        ("Tạo việc sửa file, sau đó nhắc tôi chiều mai", ""),
        ("Tạo việc làm báo cáo", ""),
        ("Tạo việc [lệnh đặc biệt] hôm nay", ""),
        ("Tạo việc hôm nay", ""),
    ],
)
def test_literal_content_hint_is_narrow_and_preserves_the_input(message, expected):
    assert literal_content_hint(message) == expected
