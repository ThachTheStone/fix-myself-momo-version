# Qwen 2.5 3B — thử nghiệm QLoRA

Mục tiêu: cải thiện lời gọi tool tiếng Việt và tham số, đặc biệt là thời gian tương đối, tên task và nhắc nhở. Mọi dữ liệu ở đây là dữ liệu tổng hợp, không chứa dữ liệu cá nhân thực. Adapter được tạo riêng và không tự thay model `qwen2.5:3b`.

Model nền [Qwen2.5-3B-Instruct](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE) được phát hành theo Qwen Research License, giới hạn cho mục đích phi thương mại; sử dụng thương mại cần giấy phép riêng. Điều kiện phân phối model hoặc bản sửa đổi được quy định trong giấy phép gốc.

## Dữ liệu và kiểm thử

- `train.jsonl`: 2.106 ví dụ huấn luyện tạo bởi `generate_data.py`, gồm các ngày và cách diễn đạt khác nhau.
- `train-augmented.jsonl`: 2.832 ví dụ tổng hợp bổ sung trên 48 ngày tham chiếu khác; chủ đề lấy từ tập train, không trùng ngày tham chiếu hoặc nội dung với các tập kiểm thử. Tập này chỉ tham gia khi chỉ định `--additional-data training/train-augmented.jsonl`.
- `train-time-varied.jsonl`: 2.602 ví dụ train với giờ tham chiếu 05:45, 07:00, 10:30, 14:15 và 19:00. Các nhãn thời gian đã nằm trong quá khứ so với giờ tham chiếu được loại bỏ.
- `train-multitool.jsonl`: 902 ví dụ tổng hợp cho các tool đọc/sửa/xóa, đổi ưu tiên hàng loạt, tiếp tục sau kết quả tìm kiếm và hỏi lại khi thiếu thông tin. Một số ví dụ được lặp có chủ đích để tăng tần suất câu hỏi làm rõ.
- `train-clarification.jsonl`: 25 cách diễn đạt bổ sung cho yêu cầu thiếu thông tin; tập này chưa tự động được dùng, phải chỉ định khi huấn luyện.
- `train-focus.jsonl`: 14 câu tổng hợp về phiên tập trung, gồm 8 câu có thời lượng và 6 câu cần hỏi lại; `focus-new-test.jsonl` gồm 6 câu khác để so sánh. Tạo lại bằng `python -m training.generate_focus_data`. Tập nhỏ chỉ kiểm tra có mục tiêu và không chứng minh khả năng tổng quát.
- `train-reschedule.jsonl`: 10 câu tổng hợp dời hạn theo lô và hỏi lại; `reschedule-new-test.jsonl` gồm 6 câu khác. Tạo lại bằng `python -m training.generate_reschedule_data`. Đây là tập thử có mục tiêu, chưa đại diện cách dùng thực tế.
- `train-assistant-help.jsonl`: 8 câu tổng hợp hỏi về chức năng, cách thêm việc, mức ưu tiên và xác nhận; `assistant-help-new-test.jsonl` gồm 4 cách hỏi khác. Tạo lại bằng `python -m training.generate_assistant_help`. Kiểm tra từ ngữ trên tập nhỏ không thay thế chấm nội dung.
- `train-risk-help.jsonl`: 14 cách hỏi tổng hợp về quyền duyệt thao tác rủi ro cao; `risk-help-new-test.jsonl` gồm 6 cách hỏi khác. Tạo lại bằng `python -m training.generate_risk_help`. Bộ kiểm tra từ ngữ ưu tiên bắt câu phủ định, vẫn cần đọc nội dung và kiểm thử cách diễn đạt khác.
- `train-risk-polarity.jsonl`: 14 câu tổng hợp về quyền duyệt, có câu hỏi cần trả lời “Có” và câu hỏi ngược cần trả lời “Không”; `risk-polarity-new-test.jsonl` gồm 9 câu khác theo cả hai chiều. Tạo lại bằng `python -m training.generate_risk_polarity`; vẫn phải đọc nội dung do bộ kiểm tra từ ngữ chỉ là phép lọc thận trọng.
- `train-regression.jsonl`: 504 ví dụ tổng hợp bổ sung về thời lượng, ưu tiên và giữ tên task, tạo bằng `generate_regression_data.py`; `regression-new-test.jsonl` gồm 72 câu với chủ đề và ngày khác, dành để kiểm tra. Các ví dụ huấn luyện lặp cách diễn đạt qua nhiều ngày, không phải 504 câu độc lập.
- `train-content-diverse.jsonl`: 1.290 ví dụ tổng hợp với 48 chủ đề bổ sung; `content-new-test.jsonl` có 189 câu với 8 chủ đề và ngày khác, tạo bằng `generate_content_diversity.py`. Hai tập vẫn dùng chung mẫu câu tổng hợp nên không thay thế kiểm thử bằng lời nói của người dùng thật.
- `train-multistep-diverse.jsonl`: 192 mẫu tổng hợp về tìm rồi hoàn thành, đổi ưu tiên, sửa hạn hoặc tạo nhắc nhở; `multistep-new-test.jsonl` có 16 câu với chủ đề, mã task và ngày riêng. Các ví dụ huấn luyện gồm cả bước tìm kiếm và bước tiếp theo sau kết quả giả lập; kết quả các lượt thử được ghi trong `RESULTS.md`.

Kết quả tìm task ở mẫu huấn luyện tiếp nối dùng dạng `{"data": [...]}` như agent nhận từ backend giả. Tệp test giữ fixture `{"tasks": [...]}` cho dễ đọc; bộ đánh giá chuyển sang dạng agent trước khi gửi model. Backend thật chưa có nên cấu trúc dữ liệu thực tế vẫn cần xác minh khi tích hợp.
- `new-test.jsonl`: 312 câu kiểm tra mới với nội dung và mốc ngày tách riêng khỏi tập train. 20 câu đầu (`dev-20.jsonl`) dùng để quyết định các vòng tiếp theo; 292 câu còn lại (`final-test.jsonl`) là phần còn lại, nhưng có thể cùng chủ đề/câu chữ với tập dev ở ngày khác.
- `fresh-test.jsonl`: 156 câu mới có cả chủ đề lẫn ngày khác tập train và tập thử nhanh, dùng cho kiểm tra tổng quát cuối. Không dùng các bộ test để huấn luyện.
- `time-test.jsonl`: 215 câu test giờ tham chiếu đa dạng, với chủ đề và ngày riêng. Các tập vẫn là dữ liệu tổng hợp dùng chung kiểu câu, không thay thế kiểm thử với yêu cầu thực tế.
- `final-independent.jsonl`: 289 câu holdout mới có chủ đề, ngày và giờ riêng sau khi bộ `fresh-test` đã được dùng phân tích lỗi. Chỉ dùng cho đánh giá cuối, không dùng để chọn hoặc huấn luyện model; nếu dùng nó để chỉnh tiếp phải tạo holdout mới.
- `multitool-test.jsonl`: 60 câu phát triển riêng để so sánh các vòng đa công cụ; `multitool-final.jsonl` có 60 câu riêng về mã, chủ đề và ngày để kiểm tra cuối. Không đưa các tệp test vào train.
- `clarification-test.jsonl`: 10 câu thiếu thông tin khác để kiểm tra xem model hỏi rõ hoặc từ chối thay vì tự gọi tool; đây là tập phát triển, không thay thế đánh giá ngữ nghĩa thủ công.
- `../eval/cases.jsonl` và `../eval/holdout.jsonl`: kiểm thử hồi quy đã có, giữ nguyên và không dùng để huấn luyện.
- `tool-schema.json`: ảnh chụp schema tool service được dùng để tạo prompt huấn luyện.
- `tests/test_lora_data.py`: kiểm tra tách bộ dữ liệu, nhãn theo schema, thời gian và khả năng tái tạo.
- `tests/test_multitool_data.py` và `training/check_multitool_encoding.py`: kiểm tra schema, tách tập và mã hóa đầy đủ các mẫu tool, hỏi rõ và tiếp tục sau kết quả tool.

Trước khi huấn luyện, model gốc trên 312 câu mới chọn đúng tool 304/312; đúng tham số chính xác 114/312 với phép chấm chuẩn hóa chữ hoa/dấu nhưng yêu cầu nội dung khớp hoàn toàn. Kết quả chi tiết nằm trong `baseline-new-test-exact.json` (file cục bộ, Git ignore).

Không chỉnh nhãn hay chọn tham số dựa vào kết quả của bộ kiểm tra mới rồi dùng lại nó như một holdout độc lập. Nếu dùng các bộ test để chọn nhiều vòng mô hình, phải tạo thêm một bộ holdout cuối mới, tách chủ đề và câu chữ, trước khi kết luận về khả năng tổng quát.

## Huấn luyện

Môi trường thử riêng `training/.venv`: Python 3.12, PyTorch 2.7.1 CUDA 12.6, transformers 4.51.3, peft 0.15.2, accelerate 1.6.0, bitsandbytes 0.46.1, tzdata và truststore. Cấu hình NF4 4-bit, LoRA rank 8 trên `q_proj` và `v_proj`, gradient checkpointing; chỉ tính loss trên phần assistant, không cắt ngắn mẫu. Vì GPU chỉ có 4 GB, mỗi mẫu train dùng schema của tool đích và một tool đối chiếu; đánh giá bắt buộc dùng đầy đủ danh sách tool của service. Môi trường và trọng số tải về không được commit.

Phiên bản các thư viện thử nghiệm được ghi trong `requirements.txt`. Cài PyTorch CUDA phù hợp với máy trước, sau đó cài các thư viện còn lại:

```powershell
py -3.12 -m venv training/.venv
.\training\.venv\Scripts\python.exe -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cu126
.\training\.venv\Scripts\python.exe -m pip install -r training/requirements.txt
```

Tùy chọn `--full-tools` huấn luyện với toàn bộ schema. Để vừa bộ nhớ GPU 4 GB, phần đầu prompt được tính theo từng đoạn và lưu cache mà không tính gradient; gradient chỉ đi qua phần đuôi và câu trả lời. Đây là phép xấp xỉ, không tương đương huấn luyện ngược qua toàn bộ prompt. `check_prefix_cache.py` kiểm tra logits của phần đuôi và gradient trong mô hình thử nhỏ. Các checkpoint và thời lượng thực tế cần được ghi lại khi chạy; loss thấp không chứng minh chất lượng sử dụng.

Token và nhãn đã mã hóa được giữ trong mảng số nguyên gọn thay vì danh sách số Python để giảm RAM khi tập train lớn. `python -m training.check_compact_tokens` so sánh token, nhãn và tensor với dữ liệu gốc; phép kiểm tra này cần môi trường train và model nền đã có trong cache.

Script xác định thứ tự mẫu từ seed và chỉ mã hóa những mẫu sẽ dùng trong lượt chạy. Từng mẫu được chọn vẫn được kiểm tra độ dài và không bị cắt; những mẫu chưa được chọn chưa được kiểm tra độ dài trong lượt đó. Metadata ghi cả số dòng train và số mẫu duy nhất đã mã hóa.

```powershell
python training/generate_data.py
python -m training.generate_time_data
python -m training.generate_final_holdout
python -m training.generate_multitool
python -m training.generate_clarification
.\.venv\Scripts\python.exe -m pytest tests/test_lora_data.py tests/test_eval_scoring.py -q
.\training\.venv\Scripts\python.exe -u training/train_lora.py --max-steps 1 --accumulation 1 --output training/runs/smoke
.\training\.venv\Scripts\python.exe -u training/train_lora.py --max-steps 10 --accumulation 1 --save-every 5 --output training/runs/qwen25-3b-v2
```

Có thể tiếp tục từ adapter bằng `--resume-adapter training/runs/qwen25-3b-v2 --start-example 10`; optimizer khởi tạo lại, nên đây là lượt huấn luyện tiếp theo chứ không phải khôi phục chính xác trạng thái optimizer.

Tham số `--focus-repeats 3` giữ toàn bộ dữ liệu train được chọn và tăng tần suất một số mẫu tạo task có ngày tương đối hoặc ưu tiên cao nhất. Việc lấy mẫu chỉ dùng `train.jsonl` cùng tập bổ sung nếu được chỉ định, có seed tái tạo, không thêm câu từ bộ test; mức lặp và seed được ghi vào metadata của lượt chạy. Đây là thay đổi phân phối dữ liệu, cần kiểm tra hồi quy để phát hiện việc model quên dạng yêu cầu khác.

Có thể lặp `--additional-data` để chọn nhiều tập bổ sung; không đưa bất kỳ tệp `*test*.jsonl` nào vào lệnh huấn luyện. Script lưu SHA-256 của từng tập, prompt và schema; nó từ chối lưu adapter cuối nếu các tệp này thay đổi trong lúc chạy.

Ở lượt thử hỏi lại tiếp theo V11, tập `training/runs/clarification-upsampling-500.jsonl` được tạo bằng cách lặp nguyên nội dung `train-clarification.jsonl` 500 lần; đây là tăng xác suất chọn mẫu, không phải 12.500 câu độc lập. Tệp trung gian nằm trong `runs` và không được commit; có thể tạo lại từ dữ liệu gốc trước khi tái lập lượt chạy.

Các tập trung gian `training/runs/multistep-followups-300.jsonl` và `multistep-followups-aligned-300.jsonl` được tạo bằng cách chọn 96 dòng có `messages` trong `train-multistep-diverse.jsonl`, rồi lặp 300 lần theo thứ tự gốc. Tập đầu dùng dữ liệu trước khi sửa envelope; tập `aligned` dùng dữ liệu sau khi sửa. Đây là tăng tần suất mẫu sau kết quả tool, không phải thêm câu độc lập; file tạm không nằm trong Git và SHA-256 được ghi trong metadata huấn luyện.

Với các mẫu có lịch sử tool, suffix quá ngắn có thể để câu yêu cầu gốc ngoài phần tính gradient. `python -m training.check_multitool_encoding` kiểm tra 96 mẫu này nằm trong suffix 256 token; dùng cùng `--train-suffix-tokens 256` khi thử nghiệm và kiểm thử kết quả, vì độ dài ngữ cảnh không tự bảo đảm chất lượng.

Sau khi thêm tool phiên tập trung, một số mẫu đầy đủ schema dài hơn 4.096 token; phép kiểm tra mã hóa dùng giới hạn 4.608. Khi huấn luyện các mẫu này với toàn bộ tool, chỉ định `--max-length 4608`; script vẫn từ chối mẫu dài hơn giới hạn, không tự cắt ngữ cảnh.

Lượt thử tiếp nối dùng `training/runs/focus-upsampling-1000.jsonl` và `clarification-upsampling-400.jsonl`, lần lượt là nội dung `train-focus.jsonl` lặp 1.000 lần và `train-clarification.jsonl` lặp 400 lần. Đây chỉ là tăng xác suất lấy mẫu, không phải thêm câu độc lập; các tệp tạm không commit và hash được lưu trong metadata lượt chạy.

Lượt tiếp theo thử `focus-upsampling-1200.jsonl`, `reschedule-upsampling-5000.jsonl`, `clarification-upsampling-500.jsonl` và `multistep-followups-aligned-500.jsonl`: lần lượt lặp 1.200, 5.000, 500 và 500 lần các dòng gốc tương ứng; tập cuối chỉ gồm 96 dòng tiếp nối có `messages`. Các tệp nằm trong `training/runs/` và không phải dữ liệu độc lập mới.

Lượt bổ sung hướng dẫn dùng `help-upsampling-5000.jsonl` (lặp `train-assistant-help.jsonl` 5.000 lần), `reschedule-upsampling-2500.jsonl` (lặp 2.500 lần) và `multistep-followups-aligned-1000.jsonl` (96 dòng tiếp nối lặp 1.000 lần), cùng các tập trung gian focus/clarification đã mô tả. Các lần lặp chỉ thay đổi tần suất chọn mẫu; hash dữ liệu và tham số được lưu trong metadata.

Lượt sửa câu trả lời về quyền duyệt dùng `risk-upsampling-5000.jsonl`, `help-upsampling-2000.jsonl` và `multistep-followups-aligned-700.jsonl`, lần lượt lặp tập quyền duyệt 5.000 lần, tập hướng dẫn 2.000 lần và 96 mẫu tiếp nối 700 lần. Các tệp trung gian chỉ tăng tần suất, không phải câu độc lập; kết quả phải so với các bộ kiểm thử tách riêng.

Lượt sửa phân biệt câu hỏi thuận/ngược dùng `risk-polarity-upsampling-5000.jsonl` và `risk-upsampling-2500.jsonl`, là các tập gốc tương ứng được lặp 5.000 và 2.500 lần. Các tập trung gian nằm trong `training/runs/`, không phải câu độc lập và có hash trong metadata lượt chạy.

Lượt này được dừng sau checkpoint 30/40 khi ổ hệ thống gần hết chỗ do áp lực bộ nhớ. Bộ nạp nay dùng chung đối tượng cho các dòng JSON giống hệt nhau mà vẫn giữ số dòng, thứ tự và thứ tự lấy mẫu; trên tập đang dùng, 247.436 dòng có 10.417 đối tượng, đỉnh cấp phát Python đo bằng `tracemalloc` khoảng 17,6 MiB. Tiếp tục từ `checkpoint-30` với cùng tập dữ liệu, seed 117 và `--start-example 30`; optimizer khởi tạo lại, nên không phải khôi phục chính xác trạng thái tối ưu hóa của lượt bị dừng.

Tùy chọn `--recover-tool-calls` của `eval/run_eval.py` thử khôi phục một lời gọi tool bị thiếu đúng dấu `}` cuối từ token bytes do endpoint trả về. Runtime chỉ bật bằng `SMALL_RECOVER_TOOL_CALLS=true` và mặc định tắt; endpoint phải hỗ trợ logprobs. Việc khôi phục không bỏ qua kiểm tra schema hay chính sách Ask/Auto. Chỉ cân nhắc bật sau khi đánh giá model và endpoint cụ thể; kết quả thử V9 cùng các giới hạn nằm trong `RESULTS.md`.

Tùy chọn eval `--policy-hint` thử thêm mô tả quy tắc duyệt Ask/Auto vào prompt. Tùy chọn này chỉ phục vụ so sánh model, mặc định tắt và chưa thay đổi prompt của service; cần kiểm thử câu trả lời, hồi quy và thời gian trước khi cân nhắc áp dụng.

`--policy-examples` bổ sung hai ví dụ hỏi đáp về quyền duyệt trong eval, có thể dùng cùng `--policy-hint`. Đây là phép thử prompt, không phải huấn luyện hoặc cấu hình runtime; các câu đánh giá phải tách khỏi ví dụ và cần đọc nội dung, kể cả khi bộ lọc từ ngữ báo đạt.

## Xuất bản thử cho Ollama

Model gốc [Qwen2.5-3B-Instruct](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE) dùng Qwen Research License, có giới hạn mục đích sử dụng. Cần kiểm tra điều kiện giấy phép trước khi phân phối adapter hoặc dùng cho mục đích thương mại.

Trên máy thử, Ollama 0.40.19 không nạp trực tiếp adapter theo lệnh cũ. Quy trình đã dùng là ghép adapter vào bản gốc, chuyển GGUF BF16, lượng tử hóa Q4_K_M và giữ template tool của model gốc. Đây là bản thử, chỉ bật sau khi qua các kiểm thử bên dưới. Các bước cần đủ dung lượng cho nhiều bản model trung gian; không commit các tệp lớn trong `runs`.

Ví dụ PowerShell từ thư mục `ai-service` (thay đường dẫn adapter và `llama-quantize.exe` cho phù hợp; thư mục output chưa được tồn tại):

```powershell
git clone https://github.com/ggml-org/llama.cpp training/.cache/llama.cpp
git -C training/.cache/llama.cpp checkout e1b9f46453a9145b8b932761af7451b52e0d0a08
.\training\.venv\Scripts\python.exe -m pip install -r training/.cache/llama.cpp/requirements/requirements-convert_hf_to_gguf.txt
$base = 'training/.cache/hub/models--Qwen--Qwen2.5-3B-Instruct/snapshots/aa8e72537993ba99e69dfaafa59ed015b17504d1'
$adapter = 'training/runs/<thu-muc-adapter>'
$quantize = 'C:/duong-dan/llama-quantize.exe'
.\training\.venv\Scripts\python.exe training/merge_lora.py --adapter $adapter --base $base --output training/runs/candidate-merged
.\training\.venv\Scripts\python.exe training/.cache/llama.cpp/convert_hf_to_gguf.py training/runs/candidate-merged --outtype bf16 --outfile training/runs/candidate-bf16.gguf --use-temp-file
& $quantize training/runs/candidate-bf16.gguf training/runs/candidate-q4.gguf Q4_K_M 2
$template = (ollama show qwen2.5:3b --modelfile) -join "`n"
$template -replace '(?m)^FROM .+$', 'FROM ./candidate-q4.gguf' | Set-Content training/runs/candidate.Modelfile -Encoding utf8
ollama create fix-myself-candidate -f training/runs/candidate.Modelfile
```

`llama-quantize` có thể được build từ llama.cpp hoặc lấy từ [bản phát hành chính thức](https://github.com/ggml-org/llama.cpp/releases). Cần kiểm tra từng lệnh thành công trước khi chạy lệnh tiếp theo; không thay template của Qwen bằng template mặc định khác. Model cơ sở, converter, adapter và bộ lượng tử hóa cần tương thích với nhau.

Kiểm tra adapter và đánh giá ba bộ riêng bằng cùng bộ chấm sau khi import vào Ollama. Chỉ cân nhắc chọn adapter khi đạt chỉ tiêu dự án (tool ≥90%, tham số ≥85%), các câu trước đây sai được sửa, và không có suy giảm nghiêm trọng trên ca hồi quy. Nếu chưa đạt, phân tích lỗi, cải thiện dữ liệu/huấn luyện và đánh giá lại; không thay model đang dùng chỉ vì đã chạy xong một lượt train.
