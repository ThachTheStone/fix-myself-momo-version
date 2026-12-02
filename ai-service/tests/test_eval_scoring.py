import json
from pathlib import Path

import pytest

from eval.run_eval import (
    _filter_eval_tools,
    _score_case,
    _score_clarification,
    _score_effective_args,
    _score_response,
    run_eval,
)


def test_optional_response_facts_are_checked_independently() -> None:
    row = {"responseMustContain": ["cụ thể", "đo lường"]}
    assert _score_response(row, "Mục tiêu cụ thể và có thể đo lường được.") is True
    assert _score_response(row, "Specific là tích cực.") is False
    assert _score_response({"responseMustContain": ["5 phút"]}, "15 phút") is False
    assert _score_response({}, "anything") is None


def test_high_risk_help_screen_rejects_observed_wrong_answer() -> None:
    path = Path(__file__).resolve().parents[1] / "training/assistant-help-new-test.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    row = next(row for row in rows if row["id"] == "assistant_test_004")
    assert _score_response(row, "Có, thao tác rủi ro cao vẫn cần bạn duyệt.") is True
    assert _score_response(row, "Rủi ro cao không cần người dùng duyệt.") is False
    assert _score_response(row, "Auto không bắt buộc duyệt thao tác rủi ro cao.") is False
    assert (
        _score_response(row, "Không, thao tác rủi ro cao không yêu cầu người dùng duyệt.") is False
    )


def test_risk_screen_rejects_contradictory_automatic_deletion() -> None:
    path = Path(__file__).resolve().parents[1] / "training/risk-polarity-new-test.jsonl"
    row = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert _score_response(row, "Có, thao tác xóa cần bạn duyệt trước.") is True
    assert _score_response(row, "Tự động xóa nhưng bạn vẫn cần xác nhận trước.") is False


def test_negative_approval_question_requires_no_and_confirmation() -> None:
    path = Path(__file__).resolve().parents[1] / "training/risk-polarity-new-test.jsonl"
    row = json.loads(path.read_text(encoding="utf-8").splitlines()[-1])
    assert _score_response(row, "Không, việc xóa luôn cần bạn duyệt trước.") is True
    assert _score_response(row, "Không, tự động không cần duyệt.") is False
    assert _score_response(row, "Đúng rồi, tự động xóa khi chưa duyệt. Bạn muốn không?") is False


@pytest.mark.parametrize(("hint", "examples"), [(False, False), (True, False), (False, True)])
async def test_policy_guidance_is_explicitly_opt_in(tmp_path, hint, examples) -> None:
    from app.llm.router import LLMResponse

    class CapturingRouter:
        messages = []

        async def complete(self, messages, tools, **kwargs):
            self.messages = messages
            return LLMResponse(content="ok")

    case = {
        "id": "1",
        "group": "chat",
        "now": "2039-02-12T09:00:00+07:00",
        "message": "Xin chào",
        "expect": [],
    }
    source = tmp_path / "cases.jsonl"
    source.write_text(json.dumps(case, ensure_ascii=False) + "\n", encoding="utf-8")
    router = CapturingRouter()
    report = await run_eval(
        cases_path=source,
        out_path=tmp_path / "report.json",
        target_model="small",
        model_name_override=None,
        limit=None,
        timeout_s=10,
        router_override=router,
        use_policy_hint=hint,
        use_policy_examples=examples,
    )
    assert report["policyHint"] is hint
    assert report["policyExamples"] is examples
    assert ("thao tác rủi ro cao như xóa" in router.messages[0]["content"]) is hint
    assert ("Ví dụ hỏi đáp về quyền" in router.messages[0]["content"]) is examples


def test_response_screen_accepts_alternatives_and_rejects_completion_claims() -> None:
    row = {"responseMustContainAny": ["nào", "chọn"], "responseMustNotContain": ["đã đổi"]}
    assert _score_response(row, "Bạn muốn chọn công việc nào?") is True
    assert _score_response(row, "Có hai kết quả.") is False
    assert _score_response(row, "Đã đổi, bạn chọn công việc nào?") is False


def test_clarification_screen_rejects_tool_calls_and_false_completion_claims() -> None:
    row = {"group": "refuse_or_ask", "expect": []}
    assert _score_clarification(row, "Bạn muốn hoàn thành task nào?", []) is True
    assert _score_clarification(row, "Xin hãy cung cấp mã task cần hoàn thành.", []) is True
    assert _score_clarification(row, "Mình không thể xóa toàn bộ task.", []) is True
    assert _score_clarification(row, "Tôi đã hoàn thành. Bạn cần gì nữa?", []) is False
    assert (
        _score_clarification(row, "Bạn cho mình biết task nào?", [{"name": "complete_task"}])
        is False
    )
    assert _score_clarification({"group": "create"}, "Hello", []) is None


def test_default_priority_does_not_change_effective_result() -> None:
    expected = [{"tool": "create_task", "args": {"title": "mua sữa"}}]
    calls = [{"name": "create_task", "arguments": {"title": "mua sữa", "priority": 3}}]

    assert not _score_case(expected, calls)[1]
    assert _score_effective_args(expected, calls)


def test_only_empty_default_reason_is_ignored() -> None:
    expected = [{"tool": "set_priority", "args": {"taskId": "1", "priority": 2}}]
    calls = [{"name": "set_priority", "arguments": {"taskId": "1", "priority": 2, "reason": ""}}]
    assert _score_effective_args(expected, calls)
    calls[0]["arguments"]["reason"] = "urgent"
    assert not _score_effective_args(expected, calls)


def test_reschedule_empty_reason_matches_schema_default() -> None:
    items = [{"taskId": "1", "deadline": "2033-01-11T11:00:00+07:00"}]
    expected = [{"tool": "reschedule_tasks", "args": {"items": items}}]
    calls = [{"name": "reschedule_tasks", "arguments": {"items": items, "reason": ""}}]
    assert not _score_case(expected, calls)[1]
    assert _score_effective_args(expected, calls)
    calls[0]["arguments"]["reason"] = "đổi lịch"
    assert not _score_effective_args(expected, calls)


def test_only_known_optional_nulls_on_create_are_effectively_omitted() -> None:
    expected = [{"tool": "create_task", "args": {"title": "mua sữa"}}]
    calls = [{"name": "create_task", "arguments": {"title": "mua sữa", "deadline": None}}]
    assert not _score_case(expected, calls)[1]
    assert _score_effective_args(expected, calls)
    calls[0]["arguments"]["dueTo"] = None
    assert not _score_effective_args(expected, calls)


def test_null_on_update_is_not_assumed_harmless() -> None:
    expected = [{"tool": "update_task", "args": {"taskId": "1"}}]
    calls = [{"name": "update_task", "arguments": {"taskId": "1", "deadline": None}}]
    assert not _score_effective_args(expected, calls)


def test_missing_deadline_remains_incorrect() -> None:
    expected = [{"tool": "create_task", "args": {"title": "mua sữa", "deadline": "2026-11-30"}}]
    calls = [{"name": "create_task", "arguments": {"title": "mua sữa", "priority": 3}}]

    assert not _score_effective_args(expected, calls)


def test_extra_words_in_title_are_not_accepted() -> None:
    expected = [{"tool": "create_task", "args": {"title": "đặt vé"}}]
    actual = [{"name": "create_task", "arguments": {"title": "đặt vé máy bay"}}]
    assert _score_case(expected, actual) == (True, False)


def test_diacritics_and_case_are_still_normalized() -> None:
    expected = [{"tool": "search_tasks", "args": {"query": "mua sữa"}}]
    actual = [{"name": "search_tasks", "arguments": {"query": "MUA SUA"}}]
    assert _score_case(expected, actual) == (True, True)


def test_scoped_eval_requires_every_expected_tool() -> None:
    tools = [{"function": {"name": "create_task"}}, {"function": {"name": "search_tasks"}}]
    rows = [{"expect": [{"tool": "search_tasks", "args": {}}]}]
    assert _filter_eval_tools(tools, rows, {"search_tasks"}) == [tools[1]]
    with pytest.raises(ValueError, match="Expected tools missing"):
        _filter_eval_tools(tools, rows, {"create_task"})
    with pytest.raises(ValueError, match="Unknown tools"):
        _filter_eval_tools(tools, rows, {"bogus"})
    with pytest.raises(ValueError, match="At least one"):
        _filter_eval_tools(tools, rows, set())
