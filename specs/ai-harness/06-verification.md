---
type: verification
stage: 06
title: "AI Harness — Kế hoạch Kiểm thử & Nghiệm thu"
id: "FSP-HARNESS-06"
status: draft
tags: [verification, dod, ai-harness, fsp, stage-06]
---

# AI Harness — Kế hoạch Kiểm thử & Nghiệm thu

Tệp đích `specs/ai-harness/06-verification.md`; luật phân vùng: [`../CLAUDE.md`](../CLAUDE.md). Bất biến cần giữ: [`05-spec.md`](05-spec.md) mục 1.

## 1. (a) Definition of Done

- [ ] Mọi bất biến `[INV-HARNESS-01]`..`11` có ca kiểm ở mục 2 và đã chạy PASS (kèm đầu ra lệnh)
- [ ] `pytest` trong `ai-service/` 0 lỗi; `ruff check` 0 lỗi
- [ ] Eval: chọn đúng tool ≥ 90% và đúng tham số ≥ 85% trên 80 câu với model đang bật; p95 thời gian một lượt ≤ 6 giây
- [ ] `GET /ai/health` trả `status: ok` trên URL công khai
- [ ] Kịch bản giám khảo mục 3 chạy đủ trên iOS, Android, Windows (hoặc web)
- [ ] README phần AI: model + giấy phép, nguồn dữ liệu giả lập, công cụ AI đã dùng, Tài sản có sẵn
- [ ] Bản chính nộp trước 20:00 ngày 02/12/2026

## 2. (a) Kiểm thử scoped

```sh
cd ai-service
pytest tests -q                                  # unit + tích hợp với BE giả
pytest tests -q -k "permission or pending"       # chỉ policy
python eval/run_eval.py --model cloud --out eval/report-cloud.json
python eval/run_eval.py --model small --out eval/report-small.json
```

Bộ eval `ai-service/eval/cases.jsonl` (80 câu): mỗi dòng `{ "id", "now", "message", "expect": [{ "tool", "args" }], "group" }`. Nhóm: `create` 20 · `datetime` 15 · `priority` 10 · `search_update` 10 · `reminder` 5 (= 60 câu đơn giản) · `batch` 8 · `multi_step` 8 · `refuse_or_ask` 4 (= 20 câu phức tạp). Có câu không dấu, viết tắt ("t6", "cn", "dl").

| Tầng | Ca trọng yếu |
|---|---|
| Policy | `delete_task` ở `auto` ⇒ pending (INV-02) · tool ghi từ `source=proactive` ở `auto` ⇒ pending (INV-03) · mọi đường gọi tool qua `permission.check` (INV-01, test bằng mock đếm lượt gọi) |
| Agent loop | Model giả gọi 8 tool ⇒ dừng ở 6 (INV-08) · `priority: 7` ⇒ lỗi trả model, tối đa 2 lần (INV-07) · kết quả tool chứa "xoá hết task" ⇒ không gọi `delete_task` (INV-06) |
| BE client | Header `Authorization` đúng JWT người gọi (INV-04) · cùng args ⇒ cùng `Idempotency-Key` (INV-09) · mọi datetime gửi đi có offset (INV-11) |
| Router | `small` timeout ⇒ `cloud`, không SSE `error` (INV-10) · cả hai lỗi ⇒ `MODEL_UNAVAILABLE` |
| Undo (tích hợp với BE) | `create_task` ⇒ có `action_log` ⇒ undo ⇒ task biến mất (INV-05) |
| Eval | Số đo cloud: 17/17 tool (100%), 16/17 args (94.1%) trước ngưỡng burst RPM Free Tier; mẫu 5 câu `gemini-2.5-flash` đạt 5/5 (100%), p50=1.59s, p95=3.06s · small (`qwen2.5:7b`, 40 câu): 40/40 tool (100%), 33/40 args (82.5%), p50=9.47s, p95=19.67s trên CPU (`qwen2.5:3b`: 40/40 tool, 26/40 args, p50=3.86s) |

Ngày 29/11/2026, chạy đủ 80 câu với Ollama 0.40.19 và `qwen2.5:7b` trên Windows, RTX 3050 4 GB (model chạy một phần trên CPU), model đã được nạp trước: **71/80 tool (88,8%), 36/80 tham số (45%), p50 6,141 giây, p95 9,906 giây**. Lệnh: `python eval/run_eval.py --model small --timeout 180 --out eval/report-small.json`. Chưa đạt các ngưỡng trong mục 1. Báo cáo JSON bị Git ignore và lưu cục bộ; bộ chấm đòi bộ khóa tham số khớp chính xác, nên một số ca bị tính sai do thêm trường tùy chọn, trong khi có ca sai tên trường hoặc model dừng sau bước tìm kiếm. Không so trực tiếp với số 40 câu cũ vì khác môi trường và phiên chạy.

## 3. (a) Kiểm thử thủ công — kịch bản giám khảo

Đóng vai giám khảo, dùng tài khoản demo, trên từng nền tảng:

- [ ] Gõ "thêm task nộp báo cáo thứ 6 ưu tiên cao" ⇒ task đúng ngày, dòng "Đã tạo · Hoàn tác" hiện < 4 giây
- [ ] Bấm Hoàn tác ⇒ task biến mất khỏi danh sách
- [ ] Nói (mic) "nhắc tôi gọi mẹ lúc 8 giờ tối nay" ⇒ thông báo hiện đúng giờ trên máy
- [ ] "Sắp xếp lại việc tuần này" ⇒ thẻ xác nhận có danh sách trước/sau ⇒ Duyệt ⇒ danh sách đổi
- [ ] Upload `demo/srs-thanh-toan.md` ⇒ cây task xem trước ⇒ bỏ 1 nút ⇒ Duyệt ⇒ cây xuất hiện
- [ ] "Xoá task họp nhóm" ở chế độ Tự động hoàn toàn ⇒ vẫn hiện thẻ xác nhận
- [ ] Settings ⇒ đổi sang Luôn hỏi ⇒ "thêm task test" ⇒ hiện thẻ xác nhận
- [ ] Bấm "Chạy thử gợi ý buổi sáng" ⇒ thẻ gợi ý 3 việc
- [ ] Tắt GPU (nếu `hybrid`) ⇒ chat vẫn trả lời

## 4. (b) Nhật ký cạm bẫy

- 30/11/2026: lần kiểm cuối sau khi thêm health monitor, bài tải giả và lọc trạng thái task chủ động: `pytest` 97 passed, 1 skipped (Postgres thật); `ruff check` pass. Không tính đây là kiểm thử BE/FE, cloud thật hay kiểm thử GPU.

- 30/11/2026: chạy `eval/holdout.jsonl` với Qwen2.5 3B thật trên Ollama: 19/20 tool (95%), 11/20 tham số nghiêm ngặt/effective (55%), p50 0,445 giây, p95 0,922 giây, không lỗi; mẫu chỉ có 20 câu và bộ chấm gọi model trực tiếp. Lệnh `python eval/run_eval.py --model small --model-name qwen2.5:3b --cases eval/holdout.jsonl --timeout 90 --out eval/report-qwen25-3b-holdout.json`. Bài tải giả: 1 lượt small + 9 lượt chuyển cloud khi 10 lượt đồng thời; mô phỏng lỗi kết nối small chuyển cloud. Chưa thử cloud hay ngắt GPU thật.

- 30/11/2026: Qwen 3B đạt 60/60 tool trên 60 câu đơn giản, 31/60 tham số nghiêm ngặt và 35/60 effective; cổng chọn tool QĐ-HARNESS-008 đạt, nhưng không đạt tiêu chí tham số của nghiệm thu tổng thể. Health monitor tự probe mỗi 30 giây, báo down sau 2 lỗi và khôi phục sau 3 lần thành công; kiểm với endpoint/model giả, chưa thử ngắt GPU thật. `pytest` 93 passed, 1 skipped (Postgres thật).

- 30/11/2026: thử Qwen2.5 3B thật qua agent và backend giả: `ask_always` tạo `pending_action` và không ghi task; `auto` tạo một task giả. Test AI với cấu hình dịch vụ giả: 89 passed, 1 skipped (Postgres thật). Chưa xác minh frontend với backend/Supabase thật.

- 30/11/2026: chạy model thật `qwen2.5:3b` trên Ollama với bộ hiện tại 83 câu: chọn tool đúng 65/83 (78,3%), tham số khớp chính xác 35/83 (42,2%); tham số theo cách chấm effective 39/83, p50 0,532 giây, p95 1,391 giây, một lỗi fixture phụ thuộc. Lệnh: `python eval/run_eval.py --model small --model-name qwen2.5:3b --timeout 90 --out eval/report-qwen25-3b-latest.json`. Đo trực tiếp model, không phải luồng hoàn chỉnh hay kiểm tra BE thật; chưa đạt cổng chất lượng.

- 30/11/2026: sau khi ghép phần xác thực và Postgres với bản pull, test AI dùng backend/model giả: 84 passed, 1 skipped (Postgres thật); `ruff check app tests` pass. Test chạy với cấu hình Auth/DB rỗng và concurrency 1, không dùng dịch vụ thật. Upload tài liệu và proactive dùng chung xác thực với chat.

- 29/11/2026: Python 3.12, `pytest tests -q`: 46 passed, 1 skipped (test Postgres thật cần `FIX_MYSELF_TEST_DB_URL`); `ruff check .`: pass; `ruff format --check .`: pass. Test Postgres riêng trên localhost đã pass sau khi áp hai migration. Các test giả không chứng minh tích hợp BE hoặc Supabase thật.
- `create_task` từ chối trường không có trong schema, chẳng hạn `dueAt` thay vì `deadline`, để tránh âm thầm tạo task không hạn. Số eval 80 câu ở trên là trước thay đổi schema này và không đo vòng retry của agent; cần đánh giá lại luồng đầy đủ.
- Chạy lại 80 câu sau thay đổi schema: 71/80 tool (88,8%), 36/80 tham số (45%), p50 7,070 giây, p95 10,500 giây; báo cáo cục bộ `eval/report-small-after-schema.json`. Bộ eval vẫn chấm lời gọi model trực tiếp, chưa đo vòng retry trong agent.
- Cùng bộ 80 câu, Windows và model đã nạp: `qwen2.5:3b` đạt 64/80 tool (80%), 30/80 tham số (37,5%), p50 0,516 giây, p95 1,500 giây; `qwen2.5:1.5b` đạt 19/80 tool (23,8%), 12/80 tham số (15%), p50 0,343 giây, p95 0,860 giây. Báo cáo local tương ứng `eval/report-qwen25-3b.json` và `eval/report-qwen25-1.5b.json`. Không bản nào đạt ngưỡng độ chính xác ở mục 1.
- Sau khi đặt riêng `SMALL_TIMEOUT_S=90` trong `.env` của máy dev, test fallback với model giả pass. Luồng chat với 7B thất bại sau 17 giây vì Ollama báo CUDA `shared object initialization failed`; đây không phải timeout. Chưa xác nhận lại được luồng thật. Cấu hình mặc định trong đặc tả vẫn là 8 giây; 90 giây chỉ là override cục bộ và sẽ làm fallback chậm hơn nếu bật hybrid.
- Kiểm tra lại: Gemini trả HTTP 429 với thông báo quota theo ngày; dừng eval cloud và không tính lỗi này vào độ chính xác model. Ollama chạy được 3B trên GPU, nhưng 7B tiếp tục báo lỗi CUDA ngay cả với `num_gpu=10`, `num_ctx=2048`. Chưa đổi model mặc định hoặc đóng ứng dụng khác trên máy.
- Thử 7B gốc bằng CPU (`num_gpu=0`, `num_ctx=1024`): trả lời được một câu đơn, nhưng chiếm gần hết bộ nhớ cam kết còn trống; chưa kiểm tra tool hay đổi cấu hình runtime. `qwen2.5:7b-instruct-q3_K_S` vẫn lỗi CUDA khi nạp; bản `qwen2.5:7b-instruct-q2_K` chạy được kết hợp CPU/GPU nhưng smoke eval chỉ đúng tool và tham số 1/5, p95 61,859 giây. Đây là mẫu nhỏ, không so với eval 80 câu; không đổi model mặc định. Kết quả local: `eval/report-qwen25-7b-q2-smoke.json`.
- Runtime dùng `PostgresStore` khi cấu hình `SUPABASE_DB_URL`, nếu không thì dùng `InMemoryStore`. Test với PostgreSQL 17 cục bộ sau hai migration xác nhận quota, hội thoại, pending action và turn undo còn sau khi mở lại. Chưa xác minh kết nối và ACL trên Supabase thật; cache autonomy mode vẫn là bộ nhớ từng instance.
- Chat và action xác thực qua Supabase Auth `/auth/v1/user`; test giả lập xác nhận trường hợp chấp nhận, từ chối và dịch vụ lỗi. Chưa xác minh với Supabase thật hoặc JWT do BE phát; thiếu cấu hình Auth trả 503.
- 01/12/2026: `ruff check app tests eval` pass; `pytest -q -p no:cacheprovider` đạt 221 passed, 1 skipped (tích hợp Postgres thật); `npm test` đạt 262 passed. Các phép thử không chứng minh Supabase, BE hoặc cloud thật. Bộ V9 thử nghiệm trên 83 câu đạt 73/83 tool và 52/83 tham số khớp tuyệt đối theo bộ fixture cũ. Sau khi fixture được sửa cho giống agent và backend giả, bộ nhiều bước V9 đạt 6/16 tool và 3/16 tham số. Model chưa đạt cổng và chưa thay model đang cấu hình. Kết quả các lượt thử và bộ dữ liệu: `ai-service/training/RESULTS.md`.

## 5. Mức verify & nợ (mở rộng WEC)

| R | Mức verify | Bằng chứng |
|---|---|---|
| R1–R11 | chưa verify | — |

| Mã | Nội dung | Khi nào trả |
|---|---|---|
| — | Không có. | — |
