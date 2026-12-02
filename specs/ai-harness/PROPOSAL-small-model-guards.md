---
type: proposal
title: "Đề xuất: bước bảo vệ bằng code cho model nhỏ (sửa tham số, dự phòng yêu cầu xoá, chặn tạo nhầm khi tìm kiếm)"
id: "FSP-HARNESS-PROP-SMALL-GUARDS"
status: draft
tags: [spec, proposal, ai-harness, agent-loop, small-model]
---

# Đề xuất: bước bảo vệ bằng code cho model nhỏ

Tệp đích `specs/ai-harness/PROPOSAL-small-model-guards.md`; luật phân vùng: [`../CLAUDE.md`](../CLAUDE.md). Soạn 2026-12-02. **Chờ 👤 duyệt**; chưa sửa tệp spec nào khác. Khi duyệt, chép các khối ở mục 2 vào tệp đích rồi xoá tệp này.

> [!IMPORTANT]
> Mục 2.3 thêm khoá cấu hình vào `05-spec.md` mục 4.4. Theo `specs/CLAUDE.md`, đổi hợp đồng ở mục 4 phải báo cả ba ban. Code của `QĐ-HARNESS-020`/`021` đã được commit (`e1f97b9`) và merge trước khi báo; code của `QĐ-HARNESS-022` đã push lên nhánh `huu-hoang`; code của `QĐ-HARNESS-023` mới ở bản làm việc cục bộ.

## 1. Vấn đề và số đo

Model nhỏ đang thử là LoRA V9 (nền Qwen2.5 3B). Số đo chi tiết và giới hạn: `ai-service/training/RESULTS.md`.

| Vấn đề | Bằng chứng |
|---|---|
| Chọn đúng tool nhưng chép sai tên việc, sai giờ mặc định, tự bịa trường | `final-independent`: đúng tool 95,5%, đúng tham số 70,2% |
| Lệnh xoá: gọi `delete_task` với `{}`, bị schema từ chối, rồi trả lời "không tìm thấy" dù chưa tìm | End-to-end với backend giả, nhiều cách nói |
| Lệnh tìm: gọi `create_task`, tạo task rác ở chế độ Auto | End-to-end với V9 và backend giả: 3/15 câu tìm |

## 2. Nội dung đề xuất thêm vào spec

### 2.1 `03-decisions.md`

**QĐ-HARNESS-020 — Sửa tham số của model nhỏ bằng code (đề xuất, 2026-12-02)**

Khi `SMALL_REPAIR_ARGS` bật, lượt do model nhỏ xử lý, nguồn `chat`: trước `run_tool`, AI service sửa tham số từ chính tin nhắn `user` hiện tại. Không thêm, đổi hay bỏ tool call. Sau khi sửa, tham số vẫn qua schema (`[INV-HARNESS-07]`) và `permission.check()` (`[INV-HARNESS-01]`).

| Tool | Được sửa |
|---|---|
| `create_task` | `title`, `deadline`, `priority`; bỏ trường rỗng/`null`; bỏ `description` người dùng không viết |
| `create_reminder` | `message`, `remindAt`; bỏ trường rỗng/`null` |
| `search_tasks` | `query` |
| Mọi tool khác | Giữ nguyên |

- Văn bản (`title`, `message`, `query`) chỉ bị thay khi chuỗi model đưa ra không có trong tin nhắn và tin nhắn theo mẫu lệnh đơn nhận ra được.
- Giờ chỉ được đặt khi câu bắt đầu bằng mẫu lệnh nhận ra được và **kết thúc** bằng đúng một cụm: hôm nay, ngày mai, ngày kia, sáng/chiều/tối nay hoặc mai, thứ trong tuần (cần từ dẫn hoặc "tuần sau"). Câu có giờ cụ thể ("14 giờ 30", "14h", "14:30") không bị áp giờ mặc định. Quy ước giờ theo `QĐ-HARNESS-009`.
- `priority` chỉ đặt cho "ưu tiên cao nhất" (1) và "ưu tiên thấp nhất" (4) ở cuối câu tạo task; nếu câu không có từ chỉ thời gian thì bỏ `deadline` model đoán.

Loại bỏ: chỉ thêm gợi ý vào prompt (đo trên V9 làm giảm: đúng tool 76,5%, đúng tham số 60,2%); tiếp tục huấn luyện trước khi xử lý lỗi chép chữ (các bản sau V9 có hồi quy).

**QĐ-HARNESS-021 — Dự phòng cho lệnh xoá một task (đề xuất, 2026-12-02)**

Khi `SMALL_DELETE_FALLBACK` bật và đủ mọi điều kiện: model nhỏ, nguồn `chat`, bước đầu của lượt, model không gọi tool hoặc mọi lời gọi là `delete_task` thiếu `taskId`, tin nhắn là lệnh xoá đơn một task, `MAX_TOOL_STEPS` ≥ 2. Khi đó AI service bỏ câu trả lời của model và:

1. Chạy `search_tasks` qua `run_tool`.
2. Đúng một kết quả và tên khớp hoàn toàn (không phân biệt hoa thường) ⇒ `delete_task` qua `run_tool` ⇒ `pending_action` ở mọi chế độ (`[INV-HARNESS-02]`).
3. Nhiều kết quả hoặc chỉ khớp một phần ⇒ liệt kê tối đa 5 tên và hỏi lại.
4. Không có kết quả ⇒ báo đã tìm nhưng không thấy.

Lệnh xoá nhiều task, theo điều kiện, tham chiếu mơ hồ ("việc này") hoặc xoá lời nhắc không đi nhánh này. Câu trả lời của nhánh do code soạn.

Loại bỏ: gọi lại model với lời nhắc "hãy dùng tool" (không bảo đảm kết quả); để code xoá khi chỉ khớp một phần (dễ xoá nhầm).

**QĐ-HARNESS-022 — Lệnh tìm không được tạo mới (đề xuất, 2026-12-02)**

Khi `SMALL_SEARCH_GUARD` bật: model nhỏ, nguồn `chat`, tin nhắn là lệnh tìm đơn một task, và phản hồi của model có `create_task` hoặc `create_reminder` (ở bất kỳ bước nào, còn lượt gọi tool). Khi đó AI service bỏ **toàn bộ** phản hồi đó, chạy `search_tasks` qua `run_tool` với tên lấy từ tin nhắn, rồi trả lời bằng câu do code soạn (liệt kê tối đa 5 tên, hoặc báo không thấy). Đây là ngoại lệ so với `QĐ-HARNESS-020`: bước này **thay** tool call, chỉ theo hướng từ ghi sang đọc.

Lệnh ghép, có điều kiện, số nhiều hoặc tham chiếu mơ hồ không đi nhánh này.

Loại bỏ: chặn rồi chỉ hỏi lại (người dùng phải gõ lại yêu cầu đã rõ).

**QĐ-HARNESS-023 — Lệnh hiểu trọn vẹn do code thực hiện (đề xuất, 2026-12-02)**

Khi `SMALL_COMMAND_PARSER` bật: model nhỏ, nguồn `chat`, bước đầu, và `app/agent/command_parser.py` hiểu **toàn bộ** tin nhắn. Khi đó AI service bỏ phản hồi của model, tự tạo tool call, chạy từng cái qua `run_tool` và trả lời bằng câu do code soạn. Khác `QĐ-HARNESS-020`: code **chọn** tool.

- Một lệnh: tạo task, tạo nhắc nhở, tìm, xoá một task.
- Nhiều lệnh (tối đa 5): nối bằng dấu `;` `,` `.` hoặc "rồi", "sau đó", "đồng thời", "và" trước một động từ lệnh; hoặc danh sách "Thêm N việc: a, b, c".
- "Tìm task X, nếu chỉ có một kết quả thì …": hoàn thành, đổi ưu tiên, đặt nhắc nhở, dời hạn, đổi tên, xoá. Chỉ làm khi tìm được đúng một kết quả.
- Trên 5 thao tác, hoặc vượt `MAX_TOOL_STEPS`: không chạy gì, hướng dẫn người dùng tự thêm trong ứng dụng hoặc chia nhỏ.
- Bất kỳ phần nào không chắc (thời gian đã qua, giờ 1–6 không rõ buổi, thứ đứng trơ bằng chữ, điều kiện khác, tham chiếu "đó/này", mã task, câu hỏi, không dấu) ⇒ giữ nguyên luồng model.
- Quy ước thêm: "ưu tiên cao" = 1 (theo `eval/cases.jsonl` c27), "ưu tiên thấp" = 4 (giả định, cần 👤 xác nhận), "Việc gấp:" = 1.

Quyền không đổi: `[INV-HARNESS-01]`, `[INV-HARNESS-02]`; ở chế độ Ask mỗi thao tác ghi tạo một `pending_action`.

Loại bỏ: huấn luyện thêm LoRA trong ngày (chưa kịp đo hồi quy); để model xử lý nhiều bước (V9 đúng 1/16 trên `multistep-new-test`).

### 2.2 `05-spec.md` mục 3.1 và `modules/01-agent-loop.md`

Thêm sau bước nhận kết quả model, trước `run_tool`:

```python
resp = await router.complete(msgs, tools)
if command_parser_applies() and (plan := parse_plan(message, now)):  # QĐ-HARNESS-023
    yield from run_plan(plan)
    return
if search_guard_applies(resp, message):                  # QĐ-HARNESS-022
    yield from search_only(message)
    return
if delete_fallback_applies(resp, step, message):          # QĐ-HARNESS-021
    yield from search_then_request_delete(message)        # mọi tool qua run_tool
    return
for call in resp.tool_calls:
    args = repair(call, message, now) if repair_applies() else call.arguments   # QĐ-HARNESS-020
    result = await run_tool(..., args)
```

Sự kiện SSE không đổi (`05-spec.md` mục 4.1).

### 2.3 `05-spec.md` mục 4.4

| Khoá | Kiểu | Mặc định | Ý nghĩa |
|---|---|---|---|
| `SMALL_REPAIR_ARGS` | bool | `false` | Bật `QĐ-HARNESS-020` |
| `SMALL_DELETE_FALLBACK` | bool | `false` | Bật `QĐ-HARNESS-021` |
| `SMALL_SEARCH_GUARD` | bool | `false` | Bật `QĐ-HARNESS-022` |
| `SMALL_COMMAND_PARSER` | bool | `false` | Bật `QĐ-HARNESS-023` |

### 2.4 `05-spec.md` mục 5 (ca biên)

| # | Tình huống | Hành vi khi bật cờ |
|---|---|---|
| 17 | "Thêm việc gia hạn thẻ thư viện ngày mai", model ghi `title` "giam the thue vien" | `title` = "gia hạn thẻ thư viện", `deadline` 23:59 ngày mai |
| 18 | "Nhắc tôi gọi mẹ lúc 14 giờ 30 ngày mai" | Giữ giờ model đưa ra; không áp 08:00 |
| 19 | "Thêm việc dọn ngăn tủ thứ ba" | Bước sửa không đặt `deadline` từ số thứ tự |
| 20 | "Xoá việc mua sữa", model gọi `delete_task {}`, có đúng một task "mua sữa" | `search_tasks` rồi `pending_action`; chưa xoá gì |
| 21 | Như trên nhưng có "mua sữa" và "mua sữa chua" | Hỏi lại; không gọi `delete_task` |
| 22 | "Tìm giúp mình task mua sữa với", model gọi `create_task` | Chỉ `search_tasks`; không tạo gì, không có `pending_action` |
| 23 | "Thêm 3 việc: a, b, c" | Ba `create_task`; Ask ⇒ ba `pending_action` |
| 24 | Sáu thao tác trong một tin | Không gọi tool; trả lời hướng dẫn |
| 25 | "Tìm task X, nếu chỉ có một kết quả thì …" nhưng có hai kết quả | Liệt kê, không ghi gì |

## 3. Kiểm chứng đề xuất (thêm vào `06-verification.md` khi duyệt)

- `pytest tests/test_arg_repair.py tests/test_delete_fallback.py tests/test_search_guard.py tests/test_command_parser.py`.
- Eval trên bộ câu **mới, do người không viết bước sửa soạn**; ngưỡng tổng thể giữ nguyên (90% tool, 85% tham số). Số hiện có chưa đủ: `holdout-v2` đo lần đầu 76,4%; các số cao hơn đo trên bộ đã dùng để sửa.
- End-to-end với backend .NET và Supabase thật (hiện mới thử backend giả).

## 4. Rủi ro và việc 👤 cần quyết

| Câu hỏi | Ghi chú |
|---|---|
| Có chấp nhận code ghi đè giá trị model theo quy ước giờ không? | Quy ước khớp `prompt.py`; chưa xác nhận với người dùng thật |
| Mẫu câu trong code là tiếng Việt có dấu, danh sách đóng | Cách nói ngoài mẫu vẫn do model xử lý |
| Bật cờ ở bản nộp hay chỉ môi trường dev? | README ghi hạn nộp bản chính trước 20:00 ngày 02/12/2026 và không sửa bản đang chạy sau 23:59 ngày 03/12/2026 |
| `SMALL_MODEL_NAME` dùng LoRA V9 ở đâu? | Chỉ đổi trong `.env` cục bộ; `QĐ-HARNESS-019` vẫn ghi model chưa đạt nghiệm thu |
