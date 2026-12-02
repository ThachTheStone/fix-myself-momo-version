"""Generate training and held-out examples with varied local reference times."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from training.generate_data import make_rows, normalize

ROOT = Path(__file__).resolve().parent
HOLDOUT_ACTIONS = [
    "kiểm tra dây sạc",
    "đặt lịch bảo dưỡng",
    "gửi bảng kê",
    "thay lưỡi gạt mưa",
    "sắp xếp hồ sơ khám",
    "sửa yên xe",
]
HOLDOUT_DAYS = ["2029-02-05", "2029-09-12", "2030-01-19"]
TIMES = [(5, 45), (7, 0), (10, 30), (14, 15), (19, 0)]


def varied(rows: list[dict], prefix: str) -> list[dict]:
    result = []
    for index, source in enumerate(rows):
        row = json.loads(json.dumps(source, ensure_ascii=False))
        now = datetime.fromisoformat(row["now"])
        hour, minute = TIMES[index % len(TIMES)]
        now = now.replace(hour=hour, minute=minute)
        args = row["expect"][0]["args"]
        target = args.get("deadline") or args.get("remindAt")
        if target and datetime.fromisoformat(target) < now:
            continue
        row["now"] = now.isoformat()
        row["id"] = f"{prefix}{len(result) + 1:04d}"
        result.append(row)
    return result


def main() -> None:
    augmented = [
        json.loads(line)
        for line in (ROOT / "train-augmented.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    train = varied(augmented, "time_train")
    holdout = varied(make_rows(HOLDOUT_ACTIONS, HOLDOUT_DAYS, 71, "time"), "time_test")
    existing = []
    for path in (
        ROOT / "train.jsonl",
        ROOT / "train-augmented.jsonl",
        ROOT / "new-test.jsonl",
        ROOT / "fresh-test.jsonl",
        ROOT.parent / "eval/cases.jsonl",
        ROOT.parent / "eval/holdout.jsonl",
    ):
        existing.extend(json.loads(line) for line in path.read_text(encoding="utf-8").splitlines())
    if {normalize(row["message"]) for row in holdout} & {
        normalize(row["message"]) for row in existing
    }:
        raise ValueError("Varied-time holdout messages overlap existing data")
    if {row["now"][:10] for row in holdout} & {row["now"][:10] for row in existing}:
        raise ValueError("Varied-time holdout dates overlap existing data")
    for name, rows in (("train-time-varied.jsonl", train), ("time-test.jsonl", holdout)):
        (ROOT / name).write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8"
        )
        print(name, len(rows), "examples")


if __name__ == "__main__":
    main()
