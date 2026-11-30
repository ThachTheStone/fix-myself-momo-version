from eval.run_eval import _score_case, _score_effective_args


def test_default_priority_does_not_change_effective_result() -> None:
    expected = [{"tool": "create_task", "args": {"title": "mua sữa"}}]
    calls = [{"name": "create_task", "arguments": {"title": "mua sữa", "priority": 3}}]

    assert not _score_case(expected, calls)[1]
    assert _score_effective_args(expected, calls)


def test_missing_deadline_remains_incorrect() -> None:
    expected = [{"tool": "create_task", "args": {"title": "mua sữa", "deadline": "2026-11-30"}}]
    calls = [{"name": "create_task", "arguments": {"title": "mua sữa", "priority": 3}}]

    assert not _score_effective_args(expected, calls)
