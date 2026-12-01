from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from app.tools.schemas import CreateReminderArgs, CreateTaskArgs, SearchTasksArgs
from training.generate_data import make_augmented_rows, make_rows, normalize
from training.generate_final_holdout import ACTIONS as FINAL_ACTIONS
from training.generate_final_holdout import DAYS as FINAL_DAYS
from training.generate_time_data import varied
from training.sampling import is_focused_task, selected_indices, training_indices
from training.sampling import read_rows as read_compact_rows

ROOT = Path(__file__).resolve().parents[1]


def read_rows(path: Path) -> list[dict]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def test_generated_splits_are_disjoint_and_do_not_reuse_existing_eval_messages() -> None:
    train = read_rows(ROOT / "training/train.jsonl")
    augmented = read_rows(ROOT / "training/train-augmented.jsonl")
    new = read_rows(ROOT / "training/new-test.jsonl")
    fresh = read_rows(ROOT / "training/fresh-test.jsonl")
    old = read_rows(ROOT / "eval/cases.jsonl") + read_rows(ROOT / "eval/holdout.jsonl")
    train_messages = {normalize(row["message"]) for row in train}
    augmented_messages = {normalize(row["message"]) for row in augmented}
    new_messages = {normalize(row["message"]) for row in new}
    fresh_messages = {normalize(row["message"]) for row in fresh}
    assert fresh_messages.isdisjoint(train_messages | new_messages)
    assert augmented_messages.isdisjoint(new_messages | fresh_messages)
    assert augmented_messages.isdisjoint(normalize(row["message"]) for row in old)
    assert {row["now"][:10] for row in augmented}.isdisjoint(
        row["now"][:10] for row in train + new + fresh + old
    )
    assert fresh_messages.isdisjoint(normalize(row["message"]) for row in old)
    assert train_messages.isdisjoint(new_messages)
    assert train_messages.isdisjoint(normalize(row["message"]) for row in old)
    assert new_messages.isdisjoint(normalize(row["message"]) for row in old)
    assert len({row["id"] for row in train}) == len(train)
    assert len({row["id"] for row in augmented}) == len(augmented)
    assert len({row["id"] for row in new}) == len(new)


def test_training_labels_follow_tool_schema_and_clock() -> None:
    schemas = {
        "create_task": CreateTaskArgs,
        "create_reminder": CreateReminderArgs,
        "search_tasks": SearchTasksArgs,
    }
    for name in (
        "train.jsonl",
        "train-augmented.jsonl",
        "train-time-varied.jsonl",
        "new-test.jsonl",
        "fresh-test.jsonl",
        "time-test.jsonl",
        "final-independent.jsonl",
        "train-content-diverse.jsonl",
        "content-new-test.jsonl",
    ):
        for row in read_rows(ROOT / "training" / name):
            now = datetime.fromisoformat(row["now"])
            step = row["expect"][0]
            parsed = schemas[step["tool"]].model_validate(step["args"], context={"now": now})
            result = parsed.model_dump(by_alias=True, exclude_none=True)
            deadline = result.get("deadline") or result.get("remindAt")
            if deadline:
                assert deadline.tzinfo is not None and deadline >= now


def test_content_diversity_splits_are_separate_from_existing_data() -> None:
    train = read_rows(ROOT / "training/train-content-diverse.jsonl")
    test = read_rows(ROOT / "training/content-new-test.jsonl")
    other_paths = [
        path
        for path in (ROOT / "training").glob("*.jsonl")
        if path.name not in {"train-content-diverse.jsonl", "content-new-test.jsonl"}
    ] + [ROOT / "eval/cases.jsonl", ROOT / "eval/holdout.jsonl"]
    others = [row for path in other_paths for row in read_rows(path)]
    old_text = {normalize(row["message"]) for row in others}
    train_text = {normalize(row["message"]) for row in train}
    test_text = {normalize(row["message"]) for row in test}
    assert train_text.isdisjoint(test_text | old_text) and test_text.isdisjoint(old_text)
    assert {row["now"][:10] for row in train}.isdisjoint(row["now"][:10] for row in test + others)
    assert {row["now"][:10] for row in test}.isdisjoint(row["now"][:10] for row in others)
    assert len({row["id"] for row in train + test}) == len(train) + len(test)


def test_generation_is_reproducible() -> None:
    assert make_rows(["một việc"], ["2026-05-06"], 42, "train") == make_rows(
        ["một việc"], ["2026-05-06"], 42, "train"
    )
    assert make_augmented_rows({"2026-01-01"}) == make_augmented_rows({"2026-01-01"})


def test_focused_sampling_only_repeats_training_rows_and_remains_reproducible() -> None:
    rows = read_rows(ROOT / "training/train.jsonl")
    indices = training_indices(rows, repeats=3, seed=42)
    assert indices == training_indices(rows, repeats=3, seed=42)
    assert set(indices) == set(range(len(rows)))
    assert len(indices) == len(rows) + 2 * sum(is_focused_task(row) for row in rows)
    assert any(is_focused_task(row) for row in rows)
    assert any(not is_focused_task(row) for row in rows)
    assert not is_focused_task({"message": "Nhắc hôm nay", "expect": [{"tool": "create_reminder"}]})
    assert not is_focused_task({"message": "Chưa rõ task nào", "expect": []})


def test_selected_indices_match_full_shuffle_including_wraparound() -> None:
    rows = read_rows(ROOT / "training/train.jsonl")[:20]
    shuffled = training_indices(rows, repeats=3, seed=42)
    start, count = len(shuffled) - 3, 12
    expected = [shuffled[(start + offset) % len(shuffled)] for offset in range(count)]
    assert selected_indices(rows, repeats=3, seed=42, start=start, count=count) == expected


def test_repeated_rows_share_storage_without_changing_samples(tmp_path) -> None:
    first = {"message": "Tạo task mua sữa ngày mai", "expect": [{"tool": "create_task"}]}
    second = {"message": "Xin chào", "expect": []}
    path = tmp_path / "repeated.jsonl"
    path.write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in [first, second, first]) + "\n",
        encoding="utf-8",
    )
    rows = read_compact_rows(path)
    assert rows == [first, second, first]
    assert rows[0] is rows[2]
    assert selected_indices(rows, repeats=3, seed=42, start=2, count=12) == selected_indices(
        [first, second, first], repeats=3, seed=42, start=2, count=12
    )


def test_varied_time_dataset_and_holdout_are_separate_and_reproducible() -> None:
    augmented = read_rows(ROOT / "training/train-augmented.jsonl")
    varied_train = read_rows(ROOT / "training/train-time-varied.jsonl")
    time_test = read_rows(ROOT / "training/time-test.jsonl")
    others = sum(
        (
            read_rows(ROOT / path)
            for path in (
                "training/train.jsonl",
                "training/train-augmented.jsonl",
                "training/new-test.jsonl",
                "training/fresh-test.jsonl",
                "eval/cases.jsonl",
                "eval/holdout.jsonl",
            )
        ),
        [],
    )
    assert varied_train == varied(augmented, "time_train")
    assert {row["now"][11:16] for row in varied_train} == {
        "05:45",
        "07:00",
        "10:30",
        "14:15",
        "19:00",
    }
    assert {normalize(row["message"]) for row in time_test}.isdisjoint(
        normalize(row["message"]) for row in others + varied_train
    )
    assert {row["now"][:10] for row in time_test}.isdisjoint(row["now"][:10] for row in others)


def test_final_holdout_is_reproducible_and_disjoint_from_all_prior_sets() -> None:
    final = read_rows(ROOT / "training/final-independent.jsonl")
    paths = (
        "training/train.jsonl",
        "training/train-augmented.jsonl",
        "training/train-time-varied.jsonl",
        "training/new-test.jsonl",
        "training/fresh-test.jsonl",
        "training/time-test.jsonl",
        "eval/cases.jsonl",
        "eval/holdout.jsonl",
    )
    existing = [row for path in paths for row in read_rows(ROOT / path)]
    assert final == varied(make_rows(FINAL_ACTIONS, FINAL_DAYS, 81, "final"), "final_independent")
    assert {normalize(row["message"]) for row in final}.isdisjoint(
        normalize(row["message"]) for row in existing
    )
    assert {row["now"][:10] for row in final}.isdisjoint(row["now"][:10] for row in existing)


def test_generated_relative_times_match_reference_dates() -> None:
    from datetime import timedelta

    phrases = [
        ("hôm nay", 0, 23, 59),
        ("ngày mai", 1, 23, 59),
        ("sáng nay", 0, 9, 0),
        ("chiều nay", 0, 15, 0),
        ("tối nay", 0, 20, 0),
        ("sáng mai", 1, 9, 0),
        ("chiều mai", 1, 15, 0),
        ("tối mai", 1, 20, 0),
    ]
    for dataset in (
        "train.jsonl",
        "train-augmented.jsonl",
        "train-time-varied.jsonl",
        "new-test.jsonl",
        "fresh-test.jsonl",
        "time-test.jsonl",
        "final-independent.jsonl",
    ):
        for row in read_rows(ROOT / "training" / dataset):
            now = datetime.fromisoformat(row["now"])
            args = row["expect"][0]["args"]
            target_text = args.get("deadline") or args.get("remindAt")
            if not target_text:
                continue
            target = datetime.fromisoformat(target_text)
            message = normalize(row["message"])
            if message.endswith("thứ hai tuần sau"):
                expected = (now + timedelta(days=7 - now.weekday())).replace(hour=23, minute=59)
                assert target == expected
                continue
            found = [
                (phrase, days, hour, minute)
                for phrase, days, hour, minute in phrases
                if message.endswith(phrase)
            ]
            # Unaccented training examples use identical labels and are validated above.
            if not found:
                continue
            phrase, days, hour, minute = found[0]
            if "remindAt" in args and phrase in {"hôm nay", "ngày mai"}:
                hour, minute = 8, 0
            assert target == (now + timedelta(days=days)).replace(hour=hour, minute=minute)


def test_training_tool_schema_matches_runtime() -> None:
    from app.tools.server_tools import build_p0_registry

    saved = json.loads((ROOT / "training/tool-schema.json").read_text(encoding="utf-8"))
    assert saved == build_p0_registry().specs()


def test_new_training_data_are_separate_and_valid() -> None:
    from datetime import datetime

    from app.tools.server_tools import build_p0_registry

    registry = build_p0_registry()
    test_files = list((ROOT / "training").glob("*test*.jsonl")) + [
        ROOT / "eval/cases.jsonl",
        ROOT / "eval/holdout.jsonl",
        ROOT / "eval/user-assistant-basics.jsonl",
    ]
    evaluation_messages = {
        normalize(row["message"]) for path in test_files for row in read_rows(path)
    }
    for name in ("focus", "reschedule", "assistant-help", "risk-help", "risk-polarity"):
        train = read_rows(ROOT / f"training/train-{name}.jsonl")
        test = read_rows(ROOT / f"training/{name}-new-test.jsonl")
        assert {row["message"] for row in train}.isdisjoint(row["message"] for row in test)
        assert {normalize(row["message"]) for row in train}.isdisjoint(evaluation_messages)
        for row in train + test:
            for step in row["expect"]:
                tool = registry.get(step["tool"])
                assert tool is not None
                tool.args_model.model_validate(
                    step["args"], context={"now": datetime.fromisoformat(row["now"])}
                )
        assert all(row.get("answer") for row in train if not row["expect"])


def test_development_and_final_sets_partition_new_test() -> None:
    new = read_rows(ROOT / "training/new-test.jsonl")
    dev = read_rows(ROOT / "training/dev-20.jsonl")
    final = read_rows(ROOT / "training/final-test.jsonl")
    assert new == dev + final
    assert {row["id"] for row in dev}.isdisjoint(row["id"] for row in final)
