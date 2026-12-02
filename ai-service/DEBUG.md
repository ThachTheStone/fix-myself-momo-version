# Chạy và kiểm tra AI service

## Chọn model và giới hạn lượt chat

`ROUTER_MODE=cloud_only` ưu tiên cloud và cloud dự phòng, sau đó dùng local cho chat
nếu cả hai không khả dụng. `ROUTER_MODE=hybrid` ưu tiên local rồi đến cloud.
`ROUTER_MODE=small_only` chỉ dùng local. Cài model local bằng
`ollama pull qwen2.5:3b` và để Ollama chạy khi cần dùng local.

Service kiểm tra endpoint local mỗi 30 giây (`SMALL_HEALTH_INTERVAL_S`): hai lần lỗi liên tiếp đánh dấu model down, ba lần thành công liên tiếp phục hồi. `GET /ai/health` không làm thay đổi bộ đếm này. Ở chế độ hybrid, trạng thái down định tuyến sang cloud; các yêu cầu health chỉ chứng minh endpoint trả lời, không xác nhận model đã được nạp.

Mặc định local xử lý một yêu cầu mỗi lần, chờ tối đa 300 giây để lấy lượt và
180 giây cho mỗi lần gọi model. Có thể điều chỉnh `SMALL_MAX_CONCURRENCY`,
`SMALL_QUEUE_TIMEOUT_S`, `SMALL_TIMEOUT_S` theo máy. `DAILY_MESSAGE_LIMIT=0`
bỏ giới hạn lượt chat của service, còn hạn mức cloud do nhà cung cấp áp dụng.

Eval hiện tại của Qwen2.5 3B chưa đạt tiêu chí chất lượng, đặc biệt với ngày giờ
và yêu cầu nhiều bước. Cần kiểm thử trên máy demo và dữ liệu thật trước khi dùng.

Một số câu hỏi hướng dẫn giới hạn về Ask/Auto, xác nhận thao tác rủi ro cao hoặc thang ưu tiên được trả lời trực tiếp sau xác thực và kiểm tra quota, không cần gọi model hay backend task. Bộ nhận diện từ chối câu có từ ngoài phạm vi, câu ghép hoặc yêu cầu thao tác; các cách hỏi khác vẫn đi qua model.

Chạy các lệnh trong thư mục `ai-service`. Tạo `.env` từ `.env.example` và cấu hình `BE_BASE_URL`, `ROUTER_MODE` và model tương ứng trước khi chạy. Với Docker Desktop và BE/Ollama chạy trên máy host, dùng `http://host.docker.internal:8001` và `http://host.docker.internal:11434/v1`. Với các container chung mạng, dùng tên dịch vụ và cổng nội bộ.

Để ứng dụng web gọi AI service, đặt `CORS_ORIGINS` thành danh sách origin đáng tin cậy cách nhau bằng dấu phẩy, ví dụ `http://localhost:5173`. Để trống thì tắt CORS; không dùng `*` hoặc `null`. Chỉ cấu hình origin của ứng dụng do mình kiểm soát.

Đặt `SUPABASE_URL` và `SUPABASE_ANON_KEY` theo dự án phát hành JWT. AI service xác thực token qua `/auth/v1/user` trước mọi route trừ health, kể cả mock. Thiếu cấu hình hoặc không kết nối được Auth trả 503; token bị từ chối trả 401. Chỉ dùng anon/publishable key, không dùng service role. Cần xác nhận BE phát token của cùng dự án Supabase trước khi tích hợp.

```sh
docker build -t fix-myself-ai .
docker run --rm --name fix-myself-ai --env-file .env -p 127.0.0.1:8000:8000 fix-myself-ai
```

Mở terminal khác để kiểm tra.

```sh
curl -fsS http://127.0.0.1:8000/ai/health
docker logs --tail 100 fix-myself-ai
```

Trên PowerShell có thể dùng `curl.exe` hoặc `Invoke-RestMethod`. Ở chế độ `small_only`, kết quả mong đợi là `{"status":"ok","small":"up","cloud":"off"}`. Nếu `small` là `down`, kiểm tra `SMALL_MODEL_BASE_URL` từ mạng của container và tên model. Trạng thái `cloud: up` phản ánh cấu hình model và API key. Endpoint này kiểm tra tiến trình và trạng thái model, còn kết nối BE/Postgres cần được kiểm tra qua luồng sử dụng tương ứng.

Khi deploy, cấu hình các biến qua môi trường runtime, đặt reverse proxy HTTPS phía trước cổng 8000 và probe `GET /ai/health` qua URL triển khai.

## Khởi tạo Postgres

Dùng phiên quản trị có quyền tạo role và `SET ROLE ai_service` để áp dụng migration trên Supabase Postgres, ưu tiên môi trường thử nghiệm trước.

```sh
psql "$ADMIN_DATABASE_URL" -X -v ON_ERROR_STOP=1 -f migrations/001_ai_schema.sql
psql "$ADMIN_DATABASE_URL" -X -v ON_ERROR_STOP=1 -f migrations/002_pending_retry.sql
psql "$ADMIN_DATABASE_URL" -X -v ON_ERROR_STOP=1 -f migrations/002_conversation_undo.sql
```

Đặt mật khẩu riêng cho `ai_service` bằng `\password ai_service` trong phiên `psql` quản trị. Role dùng `search_path = pg_catalog, ai`. Đặt `SUPABASE_DB_URL` bằng URL của role `ai_service` để runtime dùng Postgres; nếu bỏ trống, runtime dùng bộ nhớ và dữ liệu mất khi khởi động lại. Không dùng chế độ bộ nhớ cho bản online. Nếu migration báo quyền hiệu lực trên `public`, chuyển thông báo cho chủ schema BE để rà ACL, kể cả grant qua `PUBLIC`.

## Chat bản xem trước

Giao diện Assistant trong bản xem trước Vite gọi AI service tại `http://127.0.0.1:8000`, dùng phiên Supabase của mục Account sync. Thêm origin chính xác của Vite vào `CORS_ORIGINS` (ví dụ `http://localhost:5173`), rồi khởi động AI service và backend task thực theo `BE_BASE_URL`. Chọn Ask hoặc Auto cho từng lượt; lựa chọn lưu trên thiết bị. Bản này chưa nối luồng Electron/Android, undo trên giao diện, thông báo/focus trên thiết bị hoặc cập nhật dữ liệu app local từ backend. Không dùng backend giả với dữ liệu người dùng thật.

## Kiểm thử không dùng dịch vụ thật

Các test mặc định dùng model, backend và xác thực giả; chỉ test Postgres riêng dùng
`FIX_MYSELF_TEST_DB_URL` nếu được cấu hình. Trên PowerShell, chạy lệnh sau để không
đọc nhầm cấu hình Auth/DB thật và giữ concurrency bằng 1 cho test router:

```powershell
.\.venv\Scripts\python.exe -c "import os,pytest; os.environ.update(SUPABASE_DB_URL='', SUPABASE_URL='', SUPABASE_ANON_KEY='', SMALL_MAX_CONCURRENCY='1'); raise SystemExit(pytest.main(['tests','-q','-p','no:cacheprovider']))"
```

Kiểm thử giả không chứng minh được kết nối Supabase, backend thật hoặc model thật.

## Chạy eval

```sh
python eval/run_eval.py --model small --out eval/report-small.json
python eval/run_eval.py --model cloud --out eval/report-cloud.json
```

Các ca `multi_step` dùng phản hồi tool giả lập trong `tool_results`, theo thứ tự trong `expect`. Các ca `refuse_or_ask` yêu cầu phản hồi có nội dung và không gọi tool. Có thể đọc `assistantText` trong báo cáo để kiểm tra nội dung từ chối hoặc câu hỏi làm rõ.

Eval `--model cloud` chỉ đo model cloud chính và không fallback sang model dự phòng, để kết quả không trộn nhiều model. Kiểm tra fallback riêng qua router.
