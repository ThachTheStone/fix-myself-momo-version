from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eval.run_eval import _score_case, _score_effective_args  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    for row in report["results"]:
        valid = row["error"] is None and (
            bool(row["expected"]) or bool(row.get("assistantText", "").strip())
        )
        tool_ok, args_ok = _score_case(row["expected"], row["actual"]) if valid else (False, False)
        row["toolOk"], row["argsOk"] = tool_ok, args_ok
        row["effectiveArgsOk"] = valid and _score_effective_args(row["expected"], row["actual"])
    total = len(report["results"])
    for field, key in [
        ("toolCorrect", "toolOk"),
        ("argsCorrect", "argsOk"),
        ("effectiveArgsCorrect", "effectiveArgsOk"),
    ]:
        report[field] = sum(bool(row[key]) for row in report["results"])
    report["toolAccuracy"] = round(report["toolCorrect"] / total, 4) if total else 0
    report["argsAccuracy"] = round(report["argsCorrect"] / total, 4) if total else 0
    completed = report["completed"]
    report["toolAccuracyCompleted"] = (
        round(report["toolCorrect"] / completed, 4) if completed else None
    )
    report["argsAccuracyCompleted"] = (
        round(report["argsCorrect"] / completed, 4) if completed else None
    )
    report["rescoredWith"] = "normalized exact title, query, and message"
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"{args.report}: tool={report['toolCorrect']}/{total}, "
        f"strict={report['argsCorrect']}/{total}, "
        f"effective={report['effectiveArgsCorrect']}/{total}"
    )


if __name__ == "__main__":
    main()
