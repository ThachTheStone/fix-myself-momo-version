"""Create a new synthetic holdout after previous sets were used for analysis."""

from __future__ import annotations

import json
from pathlib import Path

from training.generate_data import make_rows, normalize
from training.generate_time_data import varied

ROOT = Path(__file__).resolve().parent
ACTIONS = [
    "đổi mật khẩu wifi",
    "lên danh sách thực phẩm",
    "đặt lịch thay dầu",
    "kiểm tra vé tàu",
    "gửi hồ sơ học bổng",
    "chuẩn bị túi du lịch",
    "vệ sinh máy lọc",
    "gia hạn thẻ thư viện",
]
DAYS = ["2028-06-14", "2029-05-23", "2030-11-06"]


def main() -> None:
    paths = [
        ROOT / "train.jsonl",
        ROOT / "train-augmented.jsonl",
        ROOT / "train-time-varied.jsonl",
        ROOT / "new-test.jsonl",
        ROOT / "fresh-test.jsonl",
        ROOT / "time-test.jsonl",
        ROOT.parent / "eval/cases.jsonl",
        ROOT.parent / "eval/holdout.jsonl",
    ]
    existing = [
        json.loads(line)
        for path in paths
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    rows = varied(make_rows(ACTIONS, DAYS, 81, "final"), "final_independent")
    if {normalize(row["message"]) for row in rows} & {
        normalize(row["message"]) for row in existing
    }:
        raise ValueError("Final holdout messages overlap existing data")
    if {row["now"][:10] for row in rows} & {row["now"][:10] for row in existing}:
        raise ValueError("Final holdout reference dates overlap existing data")
    (ROOT / "final-independent.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
    )
    print("final-independent.jsonl", len(rows), "examples")


if __name__ == "__main__":
    main()
