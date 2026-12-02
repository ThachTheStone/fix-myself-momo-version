import json
from pathlib import Path

from app.tools.schemas import SearchTasksArgs


def test_ambiguous_search_cases_expect_no_followup_write():
    path = Path(__file__).resolve().parents[1] / "eval" / "multistep-ambiguous.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len({row["id"] for row in rows}) == len(rows) == 2
    assert {len(row["tool_results"][0]["tasks"]) for row in rows} == {0, 2}
    for row in rows:
        assert row["group"] == "multi_step" and len(row["expect"]) == 1
        assert row["expect"][0]["tool"] == "search_tasks"
        SearchTasksArgs.model_validate(row["expect"][0]["args"])
        assert row["responseMustNotContain"]
