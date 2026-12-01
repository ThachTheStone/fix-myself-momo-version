# AI service

Service FastAPI nhận yêu cầu trợ lý, gọi model và thực thi tool qua backend theo chính sách Ask/Auto. Hành động rủi ro cao và cây task luôn cần duyệt. Các chức năng thao tác dữ liệu cần backend tương thích và xác thực Supabase; kết quả kiểm thử bằng backend giả không xác nhận tích hợp thật.

## Chạy và kiểm thử

Xem [DEBUG.md](DEBUG.md) để cấu hình môi trường, chạy service, kiểm thử và kết nối. Danh sách yêu cầu và trạng thái triển khai nằm trong [kế hoạch AI harness](../specs/ai-harness/04-plan.md). Model LoRA thử nghiệm **chưa đạt nghiệm thu và chưa được bật**; xem [kết quả](training/RESULTS.md).

## Model, dữ liệu và tài sản có sẵn

- Cấu hình mẫu dùng `qwen2.5:3b` qua Ollama. Model nền Qwen2.5-3B-Instruct và các adapter tạo từ nó chịu [Qwen Research License](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE), giới hạn mục đích phi thương mại; xem trực tiếp giấy phép trước khi sử dụng hoặc phân phối. Tên model đang chạy phụ thuộc cấu hình môi trường, không mặc định là adapter thử nghiệm.
- Các tập huấn luyện và đánh giá trong `training/` và `eval/` chứa ví dụ tổng hợp; xem [hướng dẫn dữ liệu](training/README.md) để biết cách tạo, tách tập và các giới hạn. Chúng không chứng minh chất lượng với dữ liệu thực tế.
- Tài sản có sẵn được sử dụng gồm model nền Qwen, Ollama, các thư viện mã nguồn mở khai báo trong [pyproject.toml](pyproject.toml), và ứng dụng planner hiện có trong repository. Trọng số model và môi trường huấn luyện cục bộ không nằm trong mã nguồn này.
- OpenAI Codex được dùng để hỗ trợ phát triển và kiểm thử trong đợt công việc này. Danh sách công cụ của các thành viên khác cần được nhóm bổ sung trước khi nộp.
