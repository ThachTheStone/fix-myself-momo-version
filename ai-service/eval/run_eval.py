from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any

from app.agent.content_hints import literal_content_hint
from app.agent.prompt import build_system_prompt
from app.agent.time_hints import priority_hint, time_hint
from app.config import Settings
from app.llm.router import ModelRouter, ModelTarget
from app.tools import server_tools
from app.tools.be_client import format_model_data


def _strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return (
        "".join(ch for ch in nfkd if not unicodedata.combining(ch))
        .replace("đ", "d")
        .replace("Đ", "D")
    )


def _norm_text(value: str) -> str:
    return " ".join(_strip_accents(value).lower().strip().split())


def _parse_args_dict(raw: str | dict[str, Any]) -> dict[str, Any] | None:
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _match_arg(key: str, expected_val: Any, actual_val: Any) -> bool:
    if expected_val is None or actual_val is None:
        return expected_val is actual_val
    if isinstance(expected_val, dict):
        return _match_args(expected_val, actual_val)
    if isinstance(expected_val, list):
        if not isinstance(actual_val, list) or len(expected_val) != len(actual_val):
            return False
        if key == "items":
            # Batch priorities are assigned by task ID, regardless of item order.
            unmatched = actual_val.copy()
            for expected in expected_val:
                for index, actual in enumerate(unmatched):
                    if _match_arg("", expected, actual):
                        unmatched.pop(index)
                        break
                else:
                    return False
            return True
        return all(
            _match_arg("", expected, actual)
            for expected, actual in zip(expected_val, actual_val, strict=True)
        )
    if key in ("deadline", "from", "to", "remindAt", "dueFrom", "dueTo"):
        try:
            exp_dt = datetime.fromisoformat(str(expected_val))
            act_dt = datetime.fromisoformat(str(actual_val))
            # Chấp nhận sai lệch <= 59 giây (vd 23:59:00 vs 23:59:59 ở cuối ngày)
            return abs((exp_dt - act_dt).total_seconds()) <= 59
        except (ValueError, TypeError):
            return str(expected_val) == str(actual_val)
    if key in ("title", "query", "message"):
        return isinstance(actual_val, str) and _norm_text(expected_val) == _norm_text(actual_val)
    if key in ("reason", "description"):
        return isinstance(actual_val, str) and _norm_text(expected_val) in _norm_text(actual_val)
    return type(expected_val) is type(actual_val) and expected_val == actual_val


def _match_args(expected: dict[str, Any], actual: Any) -> bool:
    return (
        isinstance(actual, dict)
        and expected.keys() == actual.keys()
        and all(_match_arg(key, value, actual[key]) for key, value in expected.items())
    )


def _score_case(
    expected_list: list[dict[str, Any]], actual_calls: list[dict[str, Any]]
) -> tuple[bool, bool]:
    tool_ok = [step["tool"] for step in expected_list] == [call["name"] for call in actual_calls]
    args_ok = tool_ok and all(
        _match_args(step.get("args", {}), call["arguments"])
        for step, call in zip(expected_list, actual_calls, strict=True)
    )
    return tool_ok, args_ok


def _score_effective_args(expected_list: list[dict[str, Any]], calls: list[dict[str, Any]]) -> bool:
    normalized = []
    defaults = {
        "create_task": {"priority": 3},
        "list_tasks": {"limit": 50},
        "set_priority": {"reason": ""},
        "reprioritize_tasks": {"reason": ""},
        "reschedule_tasks": {"reason": ""},
    }
    for index, call in enumerate(calls):
        args = call.get("arguments")
        if isinstance(args, dict) and index < len(expected_list):
            args = args.copy()
            expected_args = expected_list[index].get("args", {})
            for key, value in defaults.get(call["name"], {}).items():
                if key not in expected_args and args.get(key) == value:
                    args.pop(key)
            if call["name"] == "create_task":
                # CreateTaskArgs accepts these optional nulls, and BEClient omits
                # them. Never discard unknown keys or nulls on update operations.
                for key in ("description", "deadline", "parentId", "estimateMin"):
                    if key not in expected_args and key in args and args[key] is None:
                        args.pop(key)
        normalized.append({"name": call["name"], "arguments": args})
    return _score_case(expected_list, normalized)[1]


def _score_response(row: dict[str, Any], text: str) -> bool | None:
    """Optional literal content checks; these are not a semantic quality metric."""
    required = row.get("responseMustContain")
    alternatives = row.get("responseMustContainAny")
    forbidden = row.get("responseMustNotContain")
    starts_with = row.get("responseMustStartWith")
    if required is None and alternatives is None and forbidden is None and starts_with is None:
        return None
    normalized = _norm_text(text)

    def contains(item: str) -> bool:
        return bool(re.search(r"(?<!\w)" + re.escape(_norm_text(item)) + r"(?!\w)", normalized))

    return (
        bool(text.strip())
        and all(contains(item) for item in (required or []))
        and (alternatives is None or any(contains(item) for item in alternatives))
        and not any(contains(item) for item in (forbidden or []))
        and (
            starts_with is None
            or bool(re.match(re.escape(_norm_text(starts_with)) + r"\b", normalized))
        )
    )


def _score_clarification(
    row: dict[str, Any], text: str, calls: list[dict[str, Any]]
) -> bool | None:
    """Conservative lexical screen, not a semantic safety guarantee."""
    if row.get("group") != "refuse_or_ask" or row.get("expect"):
        return None
    normalized = _norm_text(text)
    asks = "?" in text or any(
        phrase in normalized
        for phrase in (
            "cho minh biet",
            "cho toi biet",
            "can them",
            "vui long",
            "hay cung cap",
            "muon",
            "thoi gian nao",
        )
    )
    refuses = any(
        phrase in normalized for phrase in ("khong the", "khong ho tro", "khong co quyen")
    )
    claims = any(
        phrase in normalized
        for phrase in ("da hoan thanh", "da tao", "da xoa", "da dat", "da cap nhat")
    )
    return bool(text.strip()) and not calls and (asks or refuses) and not claims


async def _collect_calls(
    router: ModelRouter,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    row: dict[str, Any],
    actual_calls: list[dict[str, Any]],
    max_tool_steps: int,
    target_model: ModelTarget,
) -> str:
    expected = row["expect"]
    fixtures = row.get("tool_results", [])
    multi_step = row["group"] == "multi_step"
    for _ in range(max_tool_steps + 1 if multi_step else 1):
        response = await router.complete(messages, tools, task_kind="chat")
        if response.model_target != target_model:
            raise RuntimeError(f"Eval expected {target_model}, received {response.model_target}")
        calls = [
            {
                "name": tc.name,
                "arguments": _parse_args_dict(tc.arguments),
                "recovered": tc.recovered,
            }
            for tc in response.tool_calls
        ]
        start = len(actual_calls)
        actual_calls.extend(calls)
        if not calls or not multi_step or len(actual_calls) > len(expected):
            return response.content
        if start < len(fixtures) and len(calls) > 1:
            raise ValueError("A dependent tool call must wait for the eval fixture result")
        if [call["name"] for call in actual_calls] != [
            step["tool"] for step in expected[: len(actual_calls)]
        ]:
            return response.content

        messages.append(
            {
                "role": "assistant",
                "content": response.content or None,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": (
                                tc.arguments
                                if isinstance(tc.arguments, str)
                                else json.dumps(tc.arguments, ensure_ascii=False)
                            ),
                        },
                    }
                    for tc in response.tool_calls
                ],
            }
        )
        for index, tc in enumerate(response.tool_calls, start):
            if not _match_args(expected[index].get("args", {}), actual_calls[index]["arguments"]):
                content = json.dumps({"error": "No matching eval fixture"}, ensure_ascii=False)
            elif index < len(fixtures):
                fixture = fixtures[index]
                if (
                    tc.name in {"search_tasks", "list_tasks"}
                    and isinstance(fixture, dict)
                    and set(fixture) == {"tasks"}
                ):
                    fixture = fixture["tasks"]
                content = format_model_data(fixture)
            else:
                content = format_model_data({"ok": True})
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": tc.name,
                    "content": content,
                }
            )
    raise RuntimeError("Eval exceeded the tool step limit")


def _filter_eval_tools(
    tools: list[dict[str, Any]], rows: list[dict[str, Any]], selected: set[str] | None
) -> list[dict[str, Any]]:
    if selected is None:
        return tools
    unknown = selected - {tool["function"]["name"] for tool in tools}
    if unknown:
        raise ValueError(f"Unknown tools: {', '.join(sorted(unknown))}")
    if not selected:
        raise ValueError("At least one tool must be selected")
    missing = {step["tool"] for row in rows for step in row["expect"]} - selected
    if missing:
        raise ValueError(f"Expected tools missing from filter: {', '.join(sorted(missing))}")
    return [tool for tool in tools if tool["function"]["name"] in selected]


async def run_eval(
    *,
    cases_path: Path,
    out_path: Path,
    target_model: ModelTarget,
    model_name_override: str | None,
    limit: int | None,
    timeout_s: float,
    delay_s: float = 0.0,
    tool_filter: set[str] | None = None,
    router_override: Any | None = None,
    use_time_hints: bool = False,
    recover_tool_calls: bool = False,
    use_content_hints: bool = False,
    continue_single_match: bool = False,
    use_policy_hint: bool = False,
    use_policy_examples: bool = False,
) -> dict[str, Any]:
    settings = Settings()
    if target_model == "small":
        settings.router_mode = "small_only"
        settings.small_recover_tool_calls = recover_tool_calls
        settings.small_timeout_s = timeout_s
        if model_name_override:
            settings.small_model_name = model_name_override
    else:
        if recover_tool_calls:
            raise ValueError("Tool-call recovery is only supported for the local model")
        settings.router_mode = "cloud_only"
        settings.cloud_timeout_s = timeout_s
        # A cloud benchmark measures the primary model, not a mixture of fallbacks.
        settings.cloud_backup_model = ""

    router = router_override or ModelRouter(settings)
    build_registry = getattr(server_tools, "build_p0_registry", None)
    registry = (build_registry or server_tools.build_phase1_registry)()
    tools = registry.specs()
    rows = await asyncio.to_thread(
        lambda: [
            json.loads(line)
            for line in cases_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    )
    if limit is not None:
        rows = rows[:limit]
    tools = _filter_eval_tools(tools, rows, tool_filter)

    results: list[dict[str, Any]] = []
    latencies: list[float] = []
    tool_pass = 0
    args_pass = 0

    for row in rows:
        now = datetime.fromisoformat(row["now"])
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": build_system_prompt(now)},
            {"role": "user", "content": row["message"]},
        ]
        if use_content_hints and (content := literal_content_hint(row["message"])):
            messages[1]["content"] = f"Giữ nguyên nội dung công việc: {content}\n{row['message']}"
        if continue_single_match:
            messages[0]["content"] += (
                "\nNếu người dùng đã yêu cầu rõ thao tác và kết quả tìm kiếm chỉ có một task khớp, "
                "tiếp tục gọi tool cho thao tác đó; hệ thống quyền sẽ yêu cầu duyệt khi cần."
            )
        if use_policy_hint:
            messages[0]["content"] += (
                "\nChế độ Hỏi trước cần duyệt mọi thay đổi. Chế độ Tự động có thể chạy "
                "thao tác rủi ro thấp và trung bình, nhưng thao tác rủi ro cao như xóa "
                "luôn cần người dùng duyệt. Cây task từ tài liệu và thay đổi chủ động cũng "
                "luôn cần duyệt."
            )
        if use_policy_examples:
            messages[0]["content"] += (
                "\nVí dụ hỏi đáp về quyền: 'Ở Auto, xóa task có cần tôi duyệt không?' "
                "→ 'Có. Xóa task luôn chờ bạn duyệt trước.' "
                "'Auto có được xóa task ngay mà không hỏi tôi không?' "
                "→ 'Không. Xóa task luôn chờ bạn duyệt trước.'"
            )
        if use_time_hints:
            hints = [time_hint(row["message"], now), priority_hint(row["message"])]
            for hint in hints:
                if hint:
                    messages[0]["content"] += "\n" + hint
        started = time.monotonic()
        error_str = None
        assistant_text = ""
        actual_calls: list[dict[str, Any]] = []
        for attempt in range(2):
            try:
                assistant_text = await _collect_calls(
                    router,
                    messages,
                    tools,
                    row,
                    actual_calls,
                    settings.max_tool_steps,
                    target_model,
                )
                break
            except Exception as exc:
                error_str = str(exc)
                if attempt == 0:
                    actual_calls.clear()
                    messages = messages[:2]
                    error_str = None
                    await asyncio.sleep(1)

        elapsed = time.monotonic() - started
        latencies.append(elapsed)
        if error_str is not None or (not row["expect"] and not assistant_text.strip()):
            t_ok, a_ok = False, False
        else:
            t_ok, a_ok = _score_case(row["expect"], actual_calls)
        if t_ok:
            tool_pass += 1
        if a_ok:
            args_pass += 1

        results.append(
            {
                "id": row["id"],
                "group": row["group"],
                "message": row["message"],
                "expected": row["expect"],
                "actual": actual_calls,
                "toolOk": t_ok,
                "argsOk": a_ok,
                "effectiveArgsOk": (
                    error_str is None
                    and (bool(row["expect"]) or bool(assistant_text.strip()))
                    and _score_effective_args(row["expect"], actual_calls)
                ),
                "seconds": round(elapsed, 3),
                "error": error_str,
                "assistantText": assistant_text,
                "responseOk": _score_response(row, assistant_text),
                "clarificationOk": _score_clarification(row, assistant_text, actual_calls),
            }
        )
        print(
            f"[{row['id']}] tool={'OK' if t_ok else 'FAIL'} args={'OK' if a_ok else 'FAIL'} "
            f"({elapsed:.3f}s) -> {[c['name'] for c in actual_calls]}",
            flush=True,
        )
        if delay_s > 0:
            await asyncio.sleep(delay_s)

    total = len(results)
    completed = sum(row["error"] is None for row in results)
    sorted_lat = sorted(latencies)
    p50 = median(sorted_lat) if sorted_lat else 0.0
    p95_idx = min(len(sorted_lat) - 1, math.ceil(0.95 * len(sorted_lat)) - 1) if sorted_lat else 0
    p95 = sorted_lat[p95_idx] if sorted_lat else 0.0

    report = {
        "target": target_model,
        "timeHints": use_time_hints,
        "contentHints": use_content_hints,
        "continueSingleMatch": continue_single_match,
        "policyHint": use_policy_hint,
        "policyExamples": use_policy_examples,
        "recoverToolCalls": recover_tool_calls,
        "toolsProvided": [tool["function"]["name"] for tool in tools],
        "modelName": settings.small_model_name if target_model == "small" else settings.cloud_model,
        "total": total,
        "toolCorrect": tool_pass,
        "toolAccuracy": round(tool_pass / total, 4) if total else 0.0,
        "argsCorrect": args_pass,
        "argsAccuracy": round(args_pass / total, 4) if total else 0.0,
        "effectiveArgsCorrect": sum(row["effectiveArgsOk"] for row in results),
        "responseChecks": sum(row["responseOk"] is not None for row in results),
        "responseChecksPassed": sum(row["responseOk"] is True for row in results),
        "clarificationChecks": sum(row["clarificationOk"] is not None for row in results),
        "clarificationChecksPassed": sum(row["clarificationOk"] is True for row in results),
        "recoveredToolCalls": sum(
            bool(call.get("recovered")) for row in results for call in row["actual"]
        ),
        "errors": sum(row["error"] is not None for row in results),
        "completed": completed,
        "toolAccuracyCompleted": round(tool_pass / completed, 4) if completed else None,
        "argsAccuracyCompleted": round(args_pass / completed, 4) if completed else None,
        "p50Seconds": round(p50, 3),
        "p95Seconds": round(p95, 3),
        "results": results,
    }
    await asyncio.to_thread(
        lambda: (
            out_path.parent.mkdir(parents=True, exist_ok=True),
            out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"),
        )
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy eval AI Harness")
    parser.add_argument("--model", choices=["small", "cloud"], default="small")
    parser.add_argument("--model-name", default=None, help="Ghi đè SMALL_MODEL_NAME (vd qwen3:8b)")
    parser.add_argument("--cases", type=Path, default=Path("eval/cases.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("eval/report-small.json"))
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--delay", type=float, default=0.0, help="Nghỉ giữa các câu (giây)")
    parser.add_argument(
        "--time-hints", action="store_true", help="Use experimental date and priority hints"
    )
    parser.add_argument(
        "--recover-tool-calls",
        action="store_true",
        help="Try conservative local tool-call recovery",
    )
    parser.add_argument(
        "--content-hints", action="store_true", help="Use experimental literal content hints"
    )
    parser.add_argument(
        "--continue-single-match",
        action="store_true",
        help="Try explicit single-match continuation guidance",
    )
    parser.add_argument(
        "--policy-hint", action="store_true", help="Try experimental approval policy guidance"
    )
    parser.add_argument(
        "--policy-examples", action="store_true", help="Try experimental approval Q&A examples"
    )
    parser.add_argument(
        "--tools", default=None, help="Comma-separated tools for a scoped benchmark"
    )
    args = parser.parse_args()

    report = asyncio.run(
        run_eval(
            cases_path=args.cases,
            out_path=args.out,
            target_model=args.model,
            model_name_override=args.model_name,
            limit=args.limit,
            timeout_s=args.timeout,
            delay_s=args.delay,
            tool_filter=set(args.tools.split(",")) if args.tools is not None else None,
            use_time_hints=args.time_hints,
            recover_tool_calls=args.recover_tool_calls,
            use_content_hints=args.content_hints,
            continue_single_match=args.continue_single_match,
            use_policy_hint=args.policy_hint,
            use_policy_examples=args.policy_examples,
        )
    )
    print(
        f"\nSUMMARY: tool={report['toolCorrect']}/{report['total']} "
        f"({report['toolAccuracy'] * 100:.1f}%), "
        f"args={report['argsCorrect']}/{report['total']} ({report['argsAccuracy'] * 100:.1f}%), "
        f"p50={report['p50Seconds']}s, p95={report['p95Seconds']}s"
    )


if __name__ == "__main__":
    main()
