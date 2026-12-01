"""Compare a routing rule using saved model responses; does not invoke any model."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.llm.specialists import priority_specialist_route
from eval.run_eval import _score_case, _score_effective_args


def replay(base: dict, specialist: dict) -> dict:
    others = {row["id"]: row for row in specialist["results"]}
    if (
        len(others) != len(specialist["results"])
        or len(others) != len(base["results"])
        or len({row["id"] for row in base["results"]}) != len(base["results"])
    ):
        raise ValueError("Report sizes differ or contain duplicate IDs")
    total = len(base["results"])
    scores = {"base": [0, 0], "specialist": [0, 0], "routed": [0, 0]}
    routed_count = 0
    for row in base["results"]:
        alternative = others.get(row["id"])
        if alternative is None or any(
            row.get(k) != alternative.get(k) for k in ("message", "expected")
        ):
            raise ValueError(f"Mismatched case {row['id']}")
        chosen = priority_specialist_route(row["message"])
        routed_count += int(chosen)
        for label, item in (
            ("base", row),
            ("specialist", alternative),
            ("routed", alternative if chosen else row),
        ):
            tool_ok, _ = _score_case(item["expected"], item["actual"])
            effective_ok = _score_effective_args(item["expected"], item["actual"])
            valid_response = bool(item["expected"]) or bool(item.get("assistantText", "").strip())
            scores[label][0] += int(item.get("error") is None and tool_ok and valid_response)
            scores[label][1] += int(item.get("error") is None and effective_ok and valid_response)
    return {
        "total": total,
        "specialistRoutes": routed_count,
        "scores": {
            k: {"toolCorrect": v[0], "effectiveArgsCorrect": v[1]} for k, v in scores.items()
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("specialist", type=Path)
    args = parser.parse_args()
    reports = [
        json.loads(path.read_text(encoding="utf-8")) for path in (args.base, args.specialist)
    ]
    print(json.dumps(replay(*reports), indent=2))
