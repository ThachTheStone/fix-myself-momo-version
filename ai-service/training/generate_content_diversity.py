"""Create synthetic task content variations with separate topics and dates."""

from __future__ import annotations

import json
from pathlib import Path

from training.generate_data import make_rows, normalize
from training.generate_time_data import varied

ROOT = Path(__file__).resolve().parent
TRAIN_ACTIONS = [
    "in phiếu giao hàng",
    "cập nhật bảng giá",
    "kiểm tra đèn sân",
    "đặt lịch tiêm phòng",
    "gửi giấy xác nhận",
    "đọc quy trình mới",
    "xếp hộp dụng cụ",
    "làm sạch bộ lọc",
    "mua hộp đựng đồ",
    "liên hệ đội bảo trì",
    "chuẩn bị tài liệu họp",
    "đóng gói quà tặng",
    "đăng ký suất ăn",
    "chụp ảnh sản phẩm",
    "xem kết quả xét nghiệm",
    "vẽ sơ đồ phòng",
    "đặt vé xem kịch",
    "sửa dây kéo túi",
    "thay nước bình hoa",
    "gọi tổng đài điện",
    "kiểm kê phụ kiện",
    "ghi chú số công tơ",
    "mua giấy in",
    "lên thực đơn bữa sáng",
    "lắp bóng đèn hành lang",
    "rửa hộp cơm",
    "lưu bản sao hóa đơn",
    "gửi đề xuất mới",
    "chọn ngày họp lớp",
    "gắn nhãn tủ thuốc",
    "đặt chỗ gửi xe",
    "kiểm tra hạn bảo hành",
    "bổ sung mực viết",
    "mang áo đi giặt",
    "xác nhận lịch giao hàng",
    "sắp xếp ảnh gia đình",
    "điều chỉnh ghế làm việc",
    "nạp tiền điện thoại",
    "chuẩn bị dụng cụ học",
    "phân loại thư",
    "đọc hợp đồng bảo hiểm",
    "kiểm tra nhiệt độ tủ",
    "gửi thiệp chúc mừng",
    "xem lại ghi chú",
    "vệ sinh bàn phím",
    "mua dây buộc",
    "thay khăn bàn",
    "đo kích thước cửa sổ",
]
TEST_ACTIONS = [
    "đóng gói bộ cốc",
    "sửa bản nhạc",
    "nộp giấy chứng nhận",
    "kiểm tra khóa vali",
    "tưới chậu bạc hà",
    "chọn ảnh bìa",
    "đặt mua tem thư",
    "kiểm tra phích cắm",
]


def main() -> None:
    train = varied(
        make_rows(TRAIN_ACTIONS, ["2033-02-10", "2033-07-12"], 521, "train"), "content_train"
    )
    test = varied(
        make_rows(TEST_ACTIONS, ["2034-04-19", "2034-09-20"], 522, "content_test"), "content_test"
    )
    existing_paths = [
        p
        for p in ROOT.glob("*.jsonl")
        if p.name not in {"train-content-diverse.jsonl", "content-new-test.jsonl"}
    ]
    existing_paths += [ROOT.parent / "eval/cases.jsonl", ROOT.parent / "eval/holdout.jsonl"]
    existing = [
        json.loads(line)
        for path in existing_paths
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    prior_text = {normalize(row["message"]) for row in existing}
    train_text = {normalize(row["message"]) for row in train}
    test_text = {normalize(row["message"]) for row in test}
    prior_dates = {row["now"][:10] for row in existing}
    if train_text & (test_text | prior_text) or test_text & prior_text:
        raise ValueError("Content splits overlap existing messages")
    if ({row["now"][:10] for row in train} | {row["now"][:10] for row in test}) & prior_dates:
        raise ValueError("Content split dates overlap existing dates")
    for name, rows in (("train-content-diverse.jsonl", train), ("content-new-test.jsonl", test)):
        (ROOT / name).write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
        )
        print(name, len(rows))


if __name__ == "__main__":
    main()
