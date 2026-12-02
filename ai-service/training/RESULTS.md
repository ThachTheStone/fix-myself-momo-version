# Kết quả thử nghiệm cục bộ

**Giới hạn so sánh:** các phép đo nhiều bước trước khi đồng bộ fixture đưa trực tiếp `{"tasks": [...]}` cho model, khác dạng `{"data": [...]}` mà agent dùng với backend giả. Các điểm cũ được giữ làm lịch sử, không xem là nghiệm thu luồng thật hoặc so sánh trực tiếp với phép đo sau điều chỉnh. Backend thật chưa được xác minh.

Các kết quả dưới đây là thử nghiệm phát triển trên 20 câu đầu `dev-20.jsonl`, không phải đánh giá tổng quát hay kết quả kiểm thử với backend thật. Cùng bộ schema đầy đủ, phép chấm tham số khớp chính xác và định dạng Q4_K_M; thời gian thay đổi theo máy và trạng thái nạp model.

| Phương án | Đúng tool | Đúng toàn bộ tham số | Trung vị |
| --- | ---: | ---: | ---: |
| Qwen 2.5 3B gốc, Q4 | 20/20 | 1/20 | 2,953 giây |
| Qwen 2.5 7B đang cấu hình | 20/20 | 10/20 | 7,102 giây |
| LoRA V3, Q4 | 20/20 | 6/20 | 0,891 giây |
| LoRA V4, Q4, bổ sung huấn luyện với đầy đủ schema | 20/20 | 9/20 | 0,891 giây |
| LoRA V5, Q4, thêm 80 bước với đầy đủ schema | 20/20 | 13/20 | 0,875 giây |
| LoRA V6, Q4, thêm 80 bước lấy mẫu tập trung | 20/20 | 14/20 | 0,890 giây |
| LoRA V7, Q4, thêm 80 bước với ngày tham chiếu đa dạng | 20/20 | 14/20 | 0,875 giây |
| LoRA V8, Q4, thêm 80 bước với ngày và giờ đa dạng | 20/20 | 14/20 | 0,883 giây |
| LoRA V8 với gợi ý thử nghiệm về ngày giờ và ưu tiên | 20/20 | 17/20 | 1,930 giây |
| LoRA V8, prompt lịch đã sửa, không gợi ý | 20/20 | 16/20 | 0,875 giây |
| LoRA V8, prompt lịch đã sửa và gợi ý thử nghiệm | 19/20 | 18/20 | 1,930 giây |
| Phân loại bằng Qwen 1.5B rồi gọi LoRA V4 | 18/20 | 8/20 | 10,008 giây |
| LoRA V4 quyết định gọi tool trước, Qwen 1.5B xử lý câu trả lời thường | 20/20 | 9/20 | 0,890 giây |
| xLAM-2-1B-FC chuyên tool, Q4, chạy CPU | 15/20 | 0/20 | 3,485 giây |
| IBM Granite 3.3 2B, Q4, native Ollama tools | 0/20 | 0/20 | 1,485 giây |

LoRA V8 chưa đạt ngưỡng 85% tham số và chưa được bật. Hai model phân loại trước còn bỏ sót một số yêu cầu thao tác; bản thử nghiệm không được bật trong service. Việc dùng ba schema chọn theo đáp án ở các phép đo phụ chỉ là đánh giá có thông tin trước, không phản ánh bộ định tuyến thực tế.

Với gợi ý thử nghiệm, V8 đạt 149/156 tool (95,5%) và 120/156 tham số (76,9%) trên `fresh-test.jsonl`; chưa đạt ngưỡng. Nếu dùng kết quả này để chỉnh tiếp thì tập đó không còn là holdout độc lập cho lựa chọn cuối, cần tạo tập holdout mới với ngày và chủ đề khác.

Các kết quả trên `fresh-test`, `time-test`, `cases` và `holdout` trong đoạn này dùng prompt lịch trước khi sửa. Việc chấm thêm theo tác dụng thực tế cho `create_task` chấp nhận `null` ở các trường tùy chọn đã biết được backend bỏ qua, nhưng vẫn loại trường lạ và không áp quy tắc này cho update; số đúng trên `fresh-test` khi đó là 123/156. Điểm khớp chính xác vẫn được giữ riêng.

Sau sửa prompt lịch, V8 với gợi ý đạt 152/156 tool (97,4%), 132/156 tham số chính xác (84,6%) và 136/156 tương đương sau khi bỏ các `null` hợp lệ (87,2%) trên `fresh-test`. Tập này đã được dùng phân tích lỗi và không còn là holdout độc lập để lựa chọn cuối.

Trên `time-test.jsonl`, V8 với gợi ý thử nghiệm đạt 208/215 tool (96,7%) và 186/215 tham số (86,5%). Đây là một bộ tổng hợp tách chủ đề, ngày và giờ, còn dùng chung các mẫu câu với dữ liệu huấn luyện; một bộ đạt không đủ bù cho bộ `fresh-test` chưa đạt.

Sau sửa prompt lịch, cùng bộ `time-test` đạt 205/215 tool (95,3%) và 190/215 tham số chính xác (88,4%). Bộ này đã được đo trong vòng phát triển và không thay thế `final-independent` khi chọn bản cuối.

Trên `eval/cases.jsonl`, V8 với gợi ý đạt 62/83 tool và 44/83 tham số, có 1 lỗi chạy; baseline Qwen 3B gốc là 65/83 tool và 26/83 tham số. Trên `eval/holdout.jsonl`, V8 với gợi ý đạt 20/20 tool và 16/20 tham số. Kết quả cho thấy có cải thiện tham số nhưng vẫn có suy giảm chọn tool trong hồi quy.

Sau sửa prompt lịch, cùng cấu hình đạt 64/83 tool, 44/83 tham số và không có lỗi chạy trên `cases`; `holdout` đạt 20/20 tool, 18/20 tham số. Các dạng hàng loạt và nhiều bước vẫn cần cải thiện; không bật model chỉ vì một bộ test khác đạt ngưỡng.

Trên bộ phát triển đa công cụ `multitool-test.jsonl`, V8 đạt 39/60 tool và tham số: 0/8 hàng loạt, 0/4 nhiều bước, 2/5 yêu cầu thiếu thông tin không gọi tool. Tập này dùng để phát triển; `multitool-final.jsonl` là bộ mới tách riêng để kiểm tra cuối.

Với 10 câu trò chuyện trong `eval/specialists-chat.jsonl`, phương án tool trước không gọi tool ngoài ý muốn (10/10), trung vị 10,133 giây. Phép chấm tự động ở đây chỉ kiểm tra có câu trả lời và không gọi tool; nó không đánh giá nội dung. Đọc thủ công thấy câu trả lời về SMART và Pomodoro chưa chính xác/đầy đủ, nên không kết luận chất lượng hội thoại đạt yêu cầu.

Hai câu SMART và Pomodoro đã được bổ sung kiểm tra cụm từ theo các ý cơ bản; chấm lại câu trả lời hiện có được 0/2. Đây chỉ là phép kiểm tra theo cụm từ, có thể từ chối cách diễn đạt đúng khác và không đủ để bảo đảm nội dung đúng về mặt ngữ nghĩa.

Các phương án phân vai nằm trong `app/llm/specialists.py`, chỉ dùng bởi công cụ đánh giá; chúng chưa kết nối với runtime của service. Model tool không tự thực thi hành động: khi tích hợp, việc xác thực tham số và chế độ Ask/Auto vẫn phải do vòng agent và policy hiện có xử lý. Ví dụ chạy lại khi hai model đã có trong Ollama:

```powershell
.\.venv\Scripts\python.exe -m eval.run_specialists --strategy classifier --cases training/dev-20.jsonl --out training/report-classifier.json
.\.venv\Scripts\python.exe -m eval.run_specialists --strategy tool-first --cases training/dev-20.jsonl --out training/report-tool-first.json
.\.venv\Scripts\python.exe -m eval.run_specialists --strategy tool-first --cases eval/specialists-chat.jsonl --out training/report-chat.json
```

Các con số này không kiểm chứng độ an toàn của việc diễn đạt lại câu trả lời hoặc độ tin cậy khi nhiều người dùng đồng thời gửi yêu cầu. Cần kiểm tra riêng trước khi tích hợp vào runtime.

`eval/run_eval.py --time-hints` có thể thử gợi ý ngày giờ và mức ưu tiên được tính bằng code cho một số cụm rõ ràng. Gợi ý này chưa được nối vào runtime và không tự thực thi hay sửa task; cần đánh giá trên bộ độc lập và xem xét các cách nói mơ hồ trước khi cân nhắc sử dụng.

`eval/load_test.py` gửi đồng thời các yêu cầu tổng hợp tới model qua hàng đợi của `ModelRouter`; script chỉ đo phản hồi, không chạy tool hay ghi vào backend. Ví dụ: `python -m eval.load_test --model <model-ollama> --concurrency 5`. Đây là phép đo nhỏ trên một máy, không phải kiểm thử tải toàn bộ hệ thống; thành công ở đây chỉ nghĩa là nhận được phản hồi, không khẳng định tham số đúng.

Với LoRA V5, 5 yêu cầu đồng thời và giới hạn xử lý một lượt, cả 5 nhận được phản hồi trong tổng 8,812 giây trên máy thử; yêu cầu cuối nhận phản hồi sau 8,765 giây. Phép đo gồm thời gian nạp model và không chấm tham số, không cho phép suy ra khả năng chịu tải production.

`python -m eval.live_agent_smoke --model <model-ollama>` kiểm tra API chat với model Ollama thật qua backend giả lập: Ask phải tạo yêu cầu chờ duyệt và Auto phải tạo đúng một task giả. Phép thử không xác thực Supabase thật và không kiểm tra backend thật.

LoRA V7 đã qua phép thử này: Ask trả `pending_action` và chưa ghi task giả; Auto trả `tool_done` và ghi đúng một task giả tên “mua sữa”. Đây là một kịch bản tích hợp mẫu, không thay thế bộ đánh giá chất lượng hay kiểm thử backend thật.

xLAM được thử với adapter JSON thực nghiệm và cùng 20 câu cùng toàn bộ schema; nó chưa đạt yêu cầu, chưa được kết hợp vào service. Thời gian chạy CPU không so sánh trực tiếp với thời gian Qwen trên GPU. [Model xLAM](https://huggingface.co/Salesforce/xLAM-2-1b-fc-r-gguf) công bố giấy phép CC BY-NC 4.0. Chạy lại với model Ollama `fix-myself-xlam-cpu`:

```powershell
.\.venv\Scripts\python.exe -m eval.run_specialists --strategy tool-only --xlam --tool-model fix-myself-xlam-cpu --cases training/dev-20.jsonl --out training/report-xlam.json
```

[Granite 3.3 2B](https://ollama.com/library/granite3.3) được thử qua native tool calling trong Ollama; trên 20 câu nó không tạo tool call nào và có câu khẳng định đã tạo việc dù không gọi tool. Template Ollama có hỗ trợ tool, nhưng phép thử này chưa phân lập nguyên nhân. Model không được bật trong service.

Huấn luyện V4 tiếp tục V3 thêm 20 bước; V5 tiếp tục V4 thêm 80 bước, trong đó 20 bước đầu và 60 bước sau lần tạm dừng với optimizer khởi tạo lại. Cả hai dùng toàn bộ schema và cache prefix không tính gradient; xem `README.md`. Các ca sai liên quan đến giữ nguyên tên, phân tích ưu tiên và ngày giờ tương đối. Cần tiếp tục huấn luyện hoặc cải thiện phương pháp, sau đó đánh giá trên bộ test độc lập và kiểm thử hồi quy trước khi triển khai.

V9 tiếp tục V8 thêm 120 bước với dữ liệu đa công cụ và prompt lịch đã sửa. Không dùng gợi ý thời gian, V9 đạt 20/20 tên tool và 19/20 tham số chính xác trên bộ phát triển 20 câu; bộ đa công cụ đạt 42/60 tên tool. Bộ hỏi lại riêng đạt 9/10 không gọi tool và 7/10 theo phép kiểm tra từ ngữ, chưa đủ để triển khai.

Phép kiểm tra từ ngữ sau đó được bổ sung cách nói “hãy cung cấp”: một trong các ca bị đánh trượt thực tế đã yêu cầu mã task. Điểm 7/10 ở trên là kết quả theo bộ chấm cũ; các phép chạy sau dùng bộ chấm đã sửa. Phép chấm này vẫn không thay thế đánh giá ý nghĩa câu trả lời.

Một số câu đổi ưu tiên sinh JSON thiếu đúng một dấu ngoặc cuối; Ollama loại bỏ lời gọi lỗi. Tính năng thử nghiệm `small_recover_tool_calls` mặc định tắt, chỉ khôi phục một wrapper đầy đủ từ token bytes nếu JSON hợp lệ hoặc thiếu đúng một dấu ngoặc cuối. Sau đó tham số vẫn được kiểm tra và hành động vẫn đi qua policy Ask/Auto. Khi bật thử trên V9, bộ đa công cụ đạt 58/60 tên tool và 50/60 tham số khớp tuyệt đối; 16 lời gọi được khôi phục. Tám trường hợp ưu tiên thêm `reason` rỗng, trùng giá trị mặc định trong schema; điểm tuyệt đối giữ nguyên để phân biệt. Hai ca nhiều bước vẫn dừng sớm, và một trong năm ca cần hỏi lại không qua phép kiểm tra từ ngữ. Đây là tập phát triển, không phải kết quả độc lập hay đảm bảo an toàn.

V10 tiếp tục V9 60 bước với dữ liệu hỏi lại bổ sung; optimizer được khởi tạo lại. Với khôi phục cú pháp bật, V10 đạt 19/20 tên tool và 16/20 tham số trên bộ phát triển ngắn, 55/60 tên tool và tham số trên bộ đa công cụ, và 8/10 không gọi tool trên bộ hỏi lại. Nó giảm so với V9 (tương ứng 20/20, 58/60 và 9/10 tên tool), nên không được chọn triển khai. Hai lời gọi sai trên bộ hỏi lại của V10 thiếu thời gian nhắc hoặc có tên rỗng; schema từ chối cả hai, nhưng chúng vẫn là lỗi model cần khắc phục.

Kiểm tra V9 với khôi phục cú pháp trên bộ hồi quy cũ đạt 73/83 tên tool, 52/83 tham số chính xác tuyệt đối và 54/83 tham số có hiệu lực; bộ đa công cụ tách riêng đạt 59/60 tên tool, 51/60 chính xác tuyệt đối và 59/60 có hiệu lực (lý do rỗng được schema mặc định). Bộ 289 câu tổng hợp tách chủ đề và ngày tham chiếu đạt 277/289 tên tool và 211/289 tham số chính xác/có hiệu lực. Các tập cùng dựa trên mẫu tổng hợp nên không đại diện đầy đủ người dùng thật; những kết quả này chưa đạt yêu cầu để đưa V9 vào sử dụng tự động.

Bộ 72 câu `regression-new-test.jsonl` được tạo thêm sau khi xem nhóm lỗi hồi quy, không chứa câu hỏi trong tập cũ và dùng chủ đề/ngày riêng. Trước khi huấn luyện trên tập bổ sung cùng mẫu, V9 đạt 66/72 tên tool và 52/72 tham số chính xác. Vì nhóm và mẫu được chọn sau khi xem lỗi, đây là phép so sánh có mục tiêu, không được coi là đánh giá hoàn toàn độc lập về mọi loại yêu cầu.

Lượt thử V11 tiếp tục V9 thêm 15 bước, lấy mẫu gồm 4 câu thời lượng, 3 câu ưu tiên và các nhóm khác, learning rate 0,00005. Trên bộ 72 câu theo mục tiêu, V11 đạt 71/72 tên tool và 67/72 tham số chính xác; trên 20 câu phát triển đạt 20/20 và 19/20. Tuy nhiên bộ hỏi lại giảm còn 6/10 không gọi tool (V9 đạt 9/10), và bộ đa công cụ đạt 55/60 tên tool (V9 đạt 58/60). Bốn lời gọi không phù hợp trong bộ hỏi lại đều thiếu trường bắt buộc hoặc có tên rỗng; tám bài kiểm tra xác nhận schema từ chối chúng trong cả Ask và Auto. V11 chưa được chọn triển khai vì hồi quy này.

Lượt bổ sung 15 bước từ V11 tăng mẫu hỏi lại, đạt 8/10 không gọi tool ở phép thử model, 68/72 tham số ở bộ 72 câu, 19/20 ở bộ phát triển ngắn, và 55/60 tool ở bộ đa công cụ. Thử cả vòng chat với Ollama thật và backend giả cho hai câu thiếu thời gian hoặc thiếu tên trong cả Ask lẫn Auto: 4/4 phản hồi yêu cầu bổ sung, không tạo bản ghi hoặc yêu cầu chờ duyệt. Đây là bốn tình huống mẫu và phép kiểm tra từ ngữ, không đảm bảo an toàn tổng quát.

Bộ 83 câu hồi quy đạt 75/83 tool và 54/83 tham số có hiệu lực; bộ 289 câu đạt 273/289 tool và 201/289 tham số, giảm so với V9 (277/289 và 211/289). Phân tích so sánh cho thấy 26 câu trước đó đúng nay sai, chủ yếu nhắc nhở, ngày giờ và tìm kiếm; 16 câu trước đó sai nay đúng, chủ yếu về ưu tiên. Tập 289 câu đã được dùng trong phân tích này và không còn là bộ độc lập để chọn phương án tiếp theo. Bản thử chưa được chọn triển khai.

Thử kết hợp V9 và bản V11 bổ sung bằng quy tắc chọn model cho câu tạo task có ưu tiên/thời lượng rõ ràng: ghép lại kết quả đã lưu đạt 225/289 tham số có hiệu lực và 286/289 tool, so với V9 là 211/289 và 277/289. Đây là phép ghép sau khi đã xem dữ liệu, không phải đánh giá độc lập. Khi chạy hai model thật trên 20 câu, kết quả 20/20 tool và tham số, trung vị 1,977 giây, p95 6,593 giây; trên 72 câu thời lượng/ưu tiên đạt 71/72 tool và 68/72 tham số, trung vị 0,531 giây, p95 5,657 giây. Chuyển model làm chậm một số yêu cầu; các phép đo này nhỏ và không kiểm thử tải thực tế.

Luồng hai model chạy qua agent và backend giả: Ask tạo yêu cầu chờ duyệt, Auto tạo một task giả đúng tên và ưu tiên. Chưa có backend Supabase thật để xác nhận tích hợp. Quy tắc định tuyến vẫn chỉ là thử nghiệm và chưa bật trong service vì chưa vượt ngưỡng chất lượng trên bộ rộng.

V9 với gợi ý thời gian trên bộ 289 câu đạt 266/289 tool, 203/289 tham số, trung vị 2,046 giây và p95 12,453 giây; kém V9 không gợi ý (277/289 tool, 211/289 tham số). Thử nhắc giữ nguyên nội dung trên 50 câu đầu cho 41/50 tham số có hiệu lực so với 37/50 của V9, nhưng làm 7 câu trước đúng thành sai, chủ yếu bỏ hạn chót. Đưa lời nhắc lên trước câu gốc đạt 40/50 tham số có hiệu lực và 47/50 tool. Những cách nhắc này chưa bật trong runtime.

Với 1.290 ví dụ huấn luyện bổ sung đa dạng nội dung, bản tiếp tục từ V9 thêm 30 bước đạt 187/189 tool và 162/189 tham số trên bộ `content-new-test` (V9: 181/189 và 161/189); bộ phát triển 20 câu đạt 20/20 tool và 17/20 tham số (V9: 20/20 và 19/20). Bộ 83 câu cũ đạt 71/83 tool và 51/83 tham số khớp tuyệt đối; bộ đa công cụ đạt 55/60 tool. Bản thử không được chọn thay V9 vì hồi quy và cải thiện tham số rất nhỏ.

Thử dùng bản này làm dự phòng cho V9 khi đầu ra rỗng hoặc nội dung sinh ra không khớp nguyên văn yêu cầu (chỉ đổi sang kết quả khác khi cùng tool và nội dung khớp): phép ghép kết quả đã lưu tăng từ 161 lên 169/189 tham số. Chạy hai model thật cho 189/189 tool, 167/189 tham số, trung vị 1,0 giây và p95 5,797 giây. Đây là phép thử trên dữ liệu tổng hợp; bộ định tuyến và dự phòng vẫn chỉ là thử nghiệm, chưa cấu hình trong service.

Bộ nhiều bước mới `multistep-new-test.jsonl` gồm 16 câu tìm rồi thực hiện một trong bốn thao tác trên task duy nhất. Mốc V9 chỉ gọi đúng chuỗi tool 5/16 và đúng cả tham số 1/16. Hướng dẫn prompt thử nghiệm về việc tiếp tục sau kết quả duy nhất làm bộ hồi quy cũ giảm từ 52/83 xuống 50/83 tham số, nên chưa được áp dụng vào runtime.

Lượt tiếp tục V9 thêm 24 bước với dữ liệu nhiều bước mới đạt 2/16 chuỗi tool và 0/16 tham số trên bộ 16 câu, kém mốc V9; không được đưa vào sử dụng. Các câu hỏi cơ bản và tóm tắt với dữ liệu giả đạt 7/7 về chọn tool/không gọi tool, nhưng phép kiểm tra nội dung chỉ qua 2/3 câu được gắn kiểm tra cụm từ. Model giải thích thiếu việc thao tác rủi ro cao trong chế độ Tự động vẫn cần duyệt. Câu hỏi mẫu cụ thể này nay có câu trả lời cố định đã kiểm thử trong agent, không cần gọi model hoặc backend task; các cách hỏi khác vẫn cần đánh giá, và xác thực tài khoản thật vẫn phụ thuộc cấu hình.

Lượt tiếp theo dùng 80 mẫu đã chọn với suffix huấn luyện 96 token đạt 6/16 chuỗi tool và 4/16 tham số, tăng so với V9 nhưng chưa đạt. Kiểm tra token cho thấy suffix 96 có thể chỉ chứa kết quả tool và câu trả lời, trong khi yêu cầu gốc nằm ngoài phần tính gradient. Với suffix 256, toàn bộ 96 mẫu tiếp nối chứa câu yêu cầu gốc trong phần tính gradient; đã thử một bước trên hai mẫu, bao gồm mẫu dài 4.066 token, và máy chạy thành công. Đây là giả thuyết về nguyên nhân, cần so sánh có kiểm soát và chưa chứng minh cải thiện chất lượng.

Đối chứng cùng model gốc, seed, dữ liệu và 80 bước với suffix 256 đạt 8/16 chuỗi tool nhưng vẫn chỉ 4/16 tham số; 2 ca không có/nhiều kết quả không gọi tool ghi và qua phép kiểm tra từ ngữ. Bộ phát triển đạt 20/20 tool và 19/20 tham số; bộ đa công cụ 56/60. Lời nhắc thử nghiệm về giờ cụ thể nâng chuỗi tool lên 9/16 nhưng tham số vẫn 4/16; không áp dụng. Những kết quả này chưa đạt nghiệm thu, và bộ câu tổng hợp đã được dùng để lựa chọn phương án.

Sau khi bộ đánh giá được sửa cho cùng dạng `data` với backend giả, V9 đạt 6/16 chuỗi tool và 3/16 tham số trên bộ nhiều bước; bản suffix 256 đạt 9/16 và 4/16. Cả hai không ghi ở 2 ca không có/nhiều kết quả và qua phép kiểm tra từ ngữ tương ứng. Các bản này được huấn luyện trước khi sửa định dạng mẫu tiếp nối nên chưa được chọn triển khai; cần huấn luyện và đánh giá lại với dữ liệu đã đồng bộ.

Lượt tiếp theo từ V9 dùng dữ liệu tiếp nối đã đồng bộ với backend giả, 80 bước và suffix 256. Khi bật khôi phục cú pháp thử nghiệm, bộ 16 câu nhiều bước đạt 10/16 chuỗi tool và 4/16 tham số, so với 6/16 và 3/16 của V9 cùng định dạng đánh giá. Hai ca không có/nhiều kết quả đạt 2/2 và qua phép kiểm tra từ ngữ. Bộ 20 câu phát triển đạt 20/20 tool, 18/20 tham số; bộ đa công cụ đạt 56/60 tool và tham số. Bộ hỏi lại chỉ có 7/10 câu không gọi tool và 5/10 qua kiểm tra từ ngữ. Bộ trợ lý cơ bản đạt 7/7 về chọn tool nhưng 2/3 câu có kiểm tra nội dung qua phép kiểm tra từ ngữ; model vẫn giải thích thiếu ngoại lệ duyệt thao tác rủi ro cao. Các phép kiểm tra từ ngữ không thay thế đánh giá ngữ nghĩa, và dữ liệu giả không chứng minh tích hợp với BE thật. Bản này chưa đạt yêu cầu nên không bật trong service.

Sau khi thêm schema `start_focus_session` vào danh sách tool, cùng model đạt 2/3 câu focus mẫu: hai câu đủ thời lượng đúng, câu thiếu thời lượng gọi tool thay vì hỏi lại; schema từ chối vì thiếu trường bắt buộc. Chạy lại bộ nhiều bước với danh sách tool mới đạt 10/16 chuỗi tool và 5/16 tham số. Bộ này nhỏ, đã được sử dụng để lựa chọn model và không chứng minh chất lượng tổng quát; cần đánh giá lại các model đang cấu hình với schema mới trước khi triển khai.

Trên bộ dời hạn theo lô 6 câu sau khi thêm tool vào danh sách, bản trước lượt tiếp nối focus đạt 5/6 về chọn/không gọi tool, 3/6 tham số; cả ba câu yêu cầu hỏi lại qua phép kiểm tra từ ngữ. Ba câu có đủ dữ liệu không tạo được lời gọi có tham số đúng. Phép đo có một lần nạp model nguội, không dùng kết quả thời gian để kết luận hiệu năng ổn định. Schema từ chối tham số sai nhưng chưa thay thế việc kiểm thử an toàn và chất lượng model.

Lượt tiếp nối 30 bước với mẫu focus và hỏi lại được đánh giá cùng danh sách tool đã thêm dời hạn: bộ focus đạt 5/6 tool và tham số, hỏi lại đạt 2/3 theo phép kiểm tra từ ngữ (bản trước: 4/6 và 1/3); bộ hỏi lại chung đạt 9/10 không gọi tool và 9/10 qua phép kiểm tra từ ngữ (bản trước: 8/10 và 6/10). Tuy nhiên bộ nhiều bước giảm còn 6/16 chuỗi tool và 6/16 tham số so với 9/16 và 8/16 của bản trước; bộ dời hạn vẫn chỉ 3/6 tham số, bộ phát triển 17/20 tham số. Hai ca tìm kiếm mơ hồ không ghi và qua kiểm tra từ ngữ. Tất cả là các tập nhỏ, tổng hợp, có thể đã ảnh hưởng lựa chọn; bản tiếp nối chưa đạt nghiệm thu và không bật trong service.

Bộ trợ lý cơ bản sau đó được bổ sung kiểm tra từ ngữ cho cả 7 câu, gồm hướng dẫn mức ưu tiên 1–4 và tránh tên tool nội bộ. Chấm lại câu trả lời đã lưu của bản trước lượt tiếp nối cho 5/7; lỗi gồm giải thích thiếu ngoại lệ duyệt và chỉ dẫn ưu tiên dùng tên tool nội bộ. Đây là phép kiểm tra cụm từ, không xác nhận chính xác ý nghĩa hay quan hệ giữa các mức; câu hỏi cụ thể về Ask/Auto đã có câu trả lời cố định trong agent nhưng phép chấm này đo đầu ra model thô.

Thử router phân loại hai model trên cùng 7 câu: bộ phân loại Qwen 1,5B ban đầu chuyển nhầm cả hai câu tóm tắt việc cá nhân sang nhánh trò chuyện, đạt 5/7 chọn tool và 4/7 kiểm tra từ ngữ. Quy tắc thử nghiệm nhận diện một số câu đọc task cá nhân chuyển hai câu đó sang model tool, đạt 7/7 chọn tool và 6/7 kiểm tra từ ngữ; p95 8,0 giây trên phép chạy này. Câu giải thích Ask/Auto vẫn thiếu ngoại lệ duyệt và một câu khác lộ tên tool nội bộ dù vượt bộ lọc từ ngữ. Quy tắc chỉ bao phủ một số cách nói, được tạo sau khi xem lỗi và chưa được đánh giá độc lập; router chưa bật trong service.

Lượt tiếp nối 40 bước có thêm mẫu dời hạn đạt 6/6 tool và 3/6 tham số tuyệt đối trên bộ dời hạn, do ba câu thao tác tạo sai cấu trúc; bộ focus đạt 6/6 và 3/3 kiểm tra từ ngữ khi hỏi lại. Khi bổ sung mô tả cấu trúc `items`, bộ dời hạn vẫn là 3/6 tham số tuyệt đối nhưng đạt 6/6 tham số có hiệu lực: ba câu thao tác có thêm `reason` rỗng, đúng giá trị mặc định trong schema; hai lời gọi cần khôi phục cú pháp thử nghiệm. Nếu không bật khôi phục, kết quả là 4/6 tool và 4/6 tham số có hiệu lực. Bộ nhiều bước vẫn chỉ đạt 5/16 chuỗi tool, 4/16 tham số; bản model chưa đạt cổng nghiệm thu và chưa được bật. Các phép đo này dùng dữ liệu tổng hợp nhỏ đã tham gia quá trình chọn phương án, không phải holdout cuối.

Khi giới hạn sẵn danh sách xuống 5 tool cần thiết cho bộ nhiều bước (biết trước phạm vi từ đáp án), kết quả là 6/16 chuỗi tool và 5/16 tham số; đây là phép thử có thông tin trước, không phải định tuyến thực tế. Bộ 4 câu hướng dẫn mới không gọi tool như mong đợi nhưng chỉ 2/4 qua kiểm tra từ ngữ; câu hỏi về Auto và rủi ro cao nhận câu trả lời sai. Một số câu hỏi khớp chính xác đã có câu trả lời cố định trong agent; các cách hỏi khác vẫn phụ thuộc model và cần kiểm thử. Hai trường hợp tìm kiếm không có/nhiều kết quả qua phép kiểm tra từ ngữ và không gọi tool ghi.

Vì một số mẫu mã hóa dài hơn 4.096 token, đã thử cùng trọng số với `num_ctx=8192`; Ollama báo 100% GPU, context 8.192. Trên bộ 16 câu nhiều bước, kết quả là 5/16 chuỗi tool và 5/16 tham số, so với 5/16 và 4/16 ở cấu hình trước. Chênh lệch này nhỏ, chưa đủ kết luận cửa sổ lớn giải quyết lỗi; p95 của lượt thử 8,484 giây có lần nạp model nguội nên không coi là đo tốc độ ổn định. Chưa đổi cấu hình mặc định.

Trên bộ hướng dẫn mới gồm 4 câu, router hai model không gọi tool như mong đợi nhưng chỉ 2/4 qua phép kiểm tra từ ngữ, p95 10,219 giây trong lượt thử. Xem câu trả lời cho thấy một câu hướng dẫn dùng ví dụ “tạo task” hợp lý nhưng bị phép kiểm tra yêu cầu chữ “thêm” đánh trượt; câu về duyệt rủi ro cao thực sự trả lời sai. Phép thử nhỏ có tải model và chưa kiểm chứng đồng thời nhiều người dùng; router vẫn chưa được bật.

Lượt tiếp nối có dữ liệu hướng dẫn ban đầu được chấm 4/4 bằng phép kiểm tra cũ, nhưng xem nội dung phát hiện câu về rủi ro cao vẫn nói sai rằng không cần duyệt. Đã bổ sung các cụm phủ định vào bộ chấm và kiểm thử chính câu trả lời đó; chấm lại còn 3/4. Đây vẫn là bộ lọc từ ngữ có thể bỏ sót các cách phủ định khác, không bảo đảm đúng nghĩa. Không đưa model vào sử dụng dựa trên kết quả này.

Bộ 6 cách hỏi mới về duyệt thao tác rủi ro cao phát hiện thêm câu sai “không bắt buộc duyệt” mà bộ lọc cũ bỏ sót. Bộ lọc nay từ chối mọi câu có từ phủ định; chấm lại bản model này được 2/6. Đọc thủ công thấy một câu đúng bị từ chối vì kết thúc bằng câu hỏi có từ “không”, nên có 3/6 câu trả lời đúng theo lượt đọc này. Bộ lọc thận trọng có thể đánh trượt câu đúng, còn phép đọc 6 câu không bảo đảm chất lượng tổng quát.

Thêm quy tắc Ask/Auto vào prompt bằng `--policy-hint` trên cùng model và 6 câu trên chỉ qua 1/6 theo bộ lọc thận trọng; đọc thủ công thấy 2/6 trả lời đúng. Một câu sai phân biệt việc xóa thường và xóa vĩnh viễn, trong khi xóa task vẫn luôn cần duyệt. Nhắc quy tắc theo cách này chưa khắc phục lỗi nên chỉ là tùy chọn eval, không áp dụng vào prompt service.

Lượt tiếp nối 30 bước với 14 mẫu quyền duyệt đạt 12/16 chuỗi tool và 8/16 tham số trên bộ nhiều bước; focus đạt 6/6, dời hạn đạt 5/6 tham số có hiệu lực với 3 lời gọi khôi phục. Với 6 câu quyền duyệt, bộ lọc thận trọng cho 0/6 nhưng đọc thủ công thấy 4 câu trả lời xác nhận và 2 câu nói sai; bộ lọc đánh trượt một số câu trả lời đúng vì từ phủ định trong câu hỏi tiếp hoặc thiếu từ đồng nghĩa. Trên 4 câu hướng dẫn, bộ lọc cho 2/4, gồm một câu hướng dẫn hợp lý bị đánh trượt và một câu quyền duyệt thật sự sai. Model chưa đạt nghiệm thu và không bật trong service.

Trên 6 câu hỏi mới yêu cầu trả lời có/không về quyền duyệt, bộ lọc sau khi sửa đạt 1/6; xem thủ công chỉ một câu rõ ràng đúng, các câu còn lại sai hoặc mâu thuẫn. Bộ lọc được sửa vì một câu vừa nói tự động xóa vừa nói cần xác nhận đã bị chấm nhầm là đúng. Bộ lọc vẫn có thể từ chối câu đúng và bỏ sót cách diễn đạt sai khác; cần xem nội dung thực tế.

Lượt tiếp nối phân biệt câu hỏi thuận/ngược được dừng sau 30 bước vì ổ hệ thống gần đầy; 10 bước còn lại chạy từ checkpoint với optimizer khởi tạo lại. Trên 9 câu hỏi quyền duyệt, bản này vẫn chỉ qua 2/9 theo bộ lọc và còn câu sai hoặc mâu thuẫn khi đọc thủ công, không cải thiện so với bản đối chứng. Bộ nhiều bước đạt 12/16 chuỗi tool và 8/16 tham số, focus 5/6, dời hạn 5/6 tham số có hiệu lực với 3 lời gọi khôi phục. Các mẫu này nhỏ và đã tham gia quá trình lựa chọn; bản mới chưa đạt nghiệm thu, không được bật.

Một phép chẩn đoán với các câu trong tập huấn luyện cho thấy model xuất Q4 vẫn trả lời sai ở một câu đã được chọn huấn luyện ba lần; đây không phải đánh giá độc lập. Thử nạp trực tiếp adapter NF4 khi GPU còn bị model khác chiếm gặp lỗi `access violation`. Sau khi giải phóng GPU, adapter đã nạp và sinh phản hồi, nhưng gặp lỗi mã hóa khi in kết quả và ổ C xuống dưới 1 GB trong lúc nạp; phép thử dừng, chưa có nội dung để so sánh. Chưa phân biệt được ảnh hưởng của huấn luyện và lượng tử hóa.

Để thử riêng độ chính xác khi xuất, cùng adapter được gộp với model nền rồi lượng tử hóa Q8_0 thay cho Q4_K_M. Trên một câu huấn luyện đã chọn ba lần, cả Q4 và Q8 đều trả lời sai rằng xóa trong Auto không cần hỏi; Q8 chạy chia CPU/GPU (Ollama báo 40%/60%), lần nạp và trả lời mất 10,109 giây. Một câu không chứng minh mọi tác động của lượng tử hóa và Q8 cũng không tương đương NF4, nhưng phép thử không ủng hộ việc chỉ tăng độ chính xác là đủ. Bản Q8 không được bật.

Agent có thêm câu trả lời chính sách cố định cho một số câu hỏi ngắn, giới hạn từ vựng về Auto và xác nhận xóa/rủi ro cao; kiểm thử gồm câu hỏi và các câu có kèm yêu cầu thao tác để tránh nuốt lệnh. Cách này không sửa chất lượng model thô, không bao phủ mọi cách hỏi và vẫn cần kiểm thử với người dùng thực.

Cả 9 câu thuận/ngược trong `risk-polarity-new-test.jsonl` cũng được kiểm tra qua API chat với xác thực giả: agent trả đúng giải thích quyền duyệt mà không gọi model hay backend. Các câu này đã được dùng để thiết kế bộ nhận diện nên không phải đánh giá độc lập; kiểm thử không chứng minh các cách hỏi khác hay tích hợp Supabase thật.

Sau khi thêm 3 câu hỏi ngược, bản đối chứng được chấm lại 2/9 bằng bộ lọc mới; đọc thủ công thấy 3 câu đúng, trong đó một câu bị từ chối vì mở đầu bằng cách diễn đạt khác “Không”. Bộ lọc yêu cầu câu trả lời cho câu hỏi ngược bắt đầu bằng “Không” sau khi phát hiện một câu trả lời sai có chữ “không” trong câu hỏi phụ được chấm nhầm. Đây là quy tắc thận trọng, không phải bộ kiểm tra ngữ nghĩa.

Thử Qwen 1,5B với `--policy-hint` trên 6 câu quyền duyệt: bộ lọc đạt 5/6 nhưng đọc thủ công thấy một câu mâu thuẫn và một câu đúng bị đánh trượt, nên có 5/6 câu rõ ràng đúng. Không có hint, đọc thủ công chỉ 1/6 rõ ràng đúng. Thêm hint vào router hai model trên 7 câu trợ lý cho 7/7 chọn tool, 5/7 kiểm tra từ ngữ và p95 7,266 giây; một câu chỉ dẫn hợp lý bị đánh trượt, còn câu mức ưu tiên nêu một công cụ giao diện chưa được xác minh. Các mẫu nhỏ chưa chứng minh chất lượng tổng quát hoặc tốc độ production; router và hint vẫn chỉ để thử nghiệm.

Với hai ví dụ hỏi đáp bổ sung và quy tắc duyệt trong prompt, Qwen 1,5B qua 8/9 câu thuận/ngược theo bộ lọc; câu còn lại nói sai rằng Auto có thể xóa không cần duyệt. Nhiều câu trả lời lặp lại ví dụ, nên chưa chứng minh model hiểu quy tắc. Trên 7 câu trợ lý, router hai model đạt 7/7 chọn tool, 6/7 qua bộ lọc và p95 6,703 giây; câu bị đánh trượt có ví dụ thêm việc hợp lý, nhưng câu giải thích chế độ chưa nêu ngoại lệ cây task và thay đổi chủ động. Phép thử nhỏ và đã dùng để lựa chọn; router và ví dụ prompt không bật trong service.

Thử thêm ví dụ thứ ba “Tự động được xóa việc và bỏ qua phê duyệt phải không?” với câu trả lời “Không. Xóa việc luôn chờ bạn duyệt trước.” sửa được câu sai trước đó nhưng làm hai câu khác sai hoặc không trả lời, còn 7/9 theo bộ lọc. Ví dụ được chọn sau khi xem lỗi nên phép thử không độc lập; thay đổi không được giữ trong prompt eval.

Thử cùng quy tắc và hai ví dụ gốc với bản Qwen 3B tiếp nối trên bộ 9 câu chỉ đạt 3/9 theo bộ lọc; một số câu mở đầu phủ định nhưng sau đó lại nói cần duyệt, gây mâu thuẫn. Không áp dụng prompt thử nghiệm cho service.

Để tìm nguyên nhân câu hỏi về duyệt khi xóa bị trả lời sai ngay trên dữ liệu huấn luyện, đã thử thêm 5 bước chỉ với một mẫu đó, từ adapter tiếp nối, learning rate 0,0002 và seed 7. Loss giảm từ 1,6506 xuống 0,8312; đây chỉ là phép thử ghi nhớ một mẫu, không chứng minh chất lượng tổng quát. Chưa đánh giá được câu trả lời của adapter này: phép gộp theo từng tensor bị dừng khi ổ C còn khoảng 0,52 GB; chuyển riêng adapter sang GGUF thành công nhưng phiên bản Ollama đang dùng từ chối nạp adapter LoRA. Không đưa adapter thử nghiệm vào service; cần môi trường có đủ bộ nhớ và dung lượng để gộp, sau đó kiểm thử lại cả mẫu này lẫn bộ đánh giá độc lập.


## So sánh công bằng trên cùng một bộ câu (02/12/2026)

Các bảng phía trên đo trên những bộ câu khác nhau (ví dụ 7B chỉ có 20 câu `dev-20`, LoRA có tới 289 câu), nên **không dùng để so sánh trực tiếp 7B với LoRA**. Bảng dưới chạy cả bốn phương án trên **cùng 289 câu `training/final-independent.jsonl`**, cùng prompt, cùng schema đầy đủ, không bật gợi ý thời gian, trên cùng một máy (RTX 3050 Laptop 4 GB VRAM, RAM 15,7 GiB). Log: `training/fair-benchmark.log`; báo cáo chi tiết: `training/report-fair-*.json`.

| Phương án | Đúng tool | Đúng toàn bộ tham số | Trung vị | p95 |
| --- | ---: | ---: | ---: | ---: |
| Qwen 2.5 3B gốc (`qwen2.5:3b`) | 278/289 (96,2%) | 74/289 (25,6%) | 0,89 giây | 1,66 giây |
| LoRA V9 Q4 (nền 3B) | 276/289 (95,5%) | 203/289 (70,2%) | 0,89 giây | 2,06 giây |
| LoRA V9 Q4, bật `--recover-tool-calls` | 277/289 (95,9%) | 203/289 (70,2%) | 0,95 giây | 1,03 giây |
| Qwen 2.5 7B gốc (`qwen2.5:7b`) | 289/289 (100%) | 125/289 (43,2%) | 7,16 giây | 8,09 giây |

Nhận xét và giới hạn:

- Trên cùng bộ câu, 7B chọn tool tốt nhất nhưng chỉ đúng 43,2% tham số và chậm khoảng 8 lần so với 3B/LoRA. Kết quả 10/20 (50%) trước đây của 7B trên `dev-20` không đại diện cho bộ lớn.
- LoRA V9 đúng tham số cao nhất (70,2%) và nhanh nhất, nhưng vẫn **dưới ngưỡng nghiệm thu 85%** và còn yếu ở tác vụ nhiều bước/hỏi lại, nên chưa được bật.
- Qwen 7B (4,7 GB) lớn hơn 4 GB VRAM nên phần model phải chia sang CPU/RAM; thời gian ~7 giây/câu phản ánh điều đó. Chưa đo chat dài hoặc nhiều yêu cầu đồng thời; máy đích có 4 GB RAM hệ thống (không phải VRAM) chưa được thử.
- Bộ 289 câu là dữ liệu tổng hợp và đã được dùng khi phân tích lỗi/chọn LoRA, nên **không còn là holdout độc lập**: số của LoRA có thể lạc quan hơn so với 3B/7B gốc. Cần một bộ holdout mới (chủ đề, ngày khác) trước khi kết luận cuối.
- Số LoRA V9 ở đây (203/289) hơi thấp hơn số 211/289 ghi ở trên vì lần này không bật các gợi ý thử nghiệm.

**Cấu hình:** mã mặc định là `qwen2.5:3b` (`app/config.py`), còn `.env` cục bộ ghi đè thành `qwen2.5:7b`. Hai bên đang lệch nhau; cần chọn một phương án dựa trên bảng trên.


## Sửa tham số bằng code cho LoRA V9 (`SMALL_REPAIR_ARGS`, 02/12/2026)

**Nguyên nhân V9 chỉ đúng 70,2% tham số trên `final-independent`:** model chọn tool gần như đúng (95,5%) nhưng sai ở tham số: 42 lần `title` bị chép sai hoặc diễn đạt lại (vd "gia hạn" thành "giam", "lên danh sách" thành "đăng ký mua"), 12 lần `message` nhắc nhở, 3 lần `query`, 19 lần `deadline` sai quy ước giờ (09:00/00:00 thay vì 23:59), 4 lần `priority` sai, và một số `deadline`/`description` do model tự bịa. Các gợi ý trong prompt (`--time-hints --content-hints`) làm V9 kém đi (tool 76,5%, tham số 60,2%), nên không dùng.

**Cách sửa:** `app/agent/arg_repair.py` sửa tham số bằng code từ chính câu của người dùng, chạy trước `run_tool` nên schema và `permission.check()` vẫn áp dụng như cũ. Quy tắc: chỉ thay `title`/`message`/`query` khi chuỗi đó không có trong câu người dùng; đặt `deadline`/`remindAt` và `priority` khi câu có cụm thời gian hoặc ưu tiên rõ ràng (dùng `resolve_time`/`resolve_priority` trong `time_hints.py`); bỏ trường rỗng/`null`; bỏ `description` mà người dùng không viết; không đụng tool khác. Bật bằng `SMALL_REPAIR_ARGS=true` (mặc định tắt). Cờ chỉ có hiệu lực với model nhỏ và nguồn chat.

Đo bằng cách chạy lại phần sửa trên đầu ra thật của V9 (cùng prompt, không bật gợi ý):

| Bộ test | Đúng tham số trước | Sau khi sửa |
| --- | ---: | ---: |
| `final-independent` (289) | 203 (70,2%) | 276 (95,5%) |
| `new-test` (312) | 290 (92,9%) | 308 (98,7%) |
| `fresh-test` (156) | 135 (86,5%) | 151 (96,8%) |
| `regression-new-test` (72) | 55 (76,4%) | 56 (77,8%) |
| `multitool-final` (60) | 49 (81,7%) | 49 (81,7%) |

Số tool đúng không đổi (phần sửa không thêm hay đổi tool). Không có bộ nào giảm.

**Giới hạn:** các quy tắc được viết sau khi xem lỗi của `final-independent`, nên 95,5% ở bộ đó là lạc quan; `new-test` và `fresh-test` kiểm tra khả năng tổng quát nhưng cũng là dữ liệu tổng hợp cùng mẫu câu. Quy ước giờ mặc định (hạn chót 23:59, nhắc 08:00, sáng/chiều/tối 09:00/15:00/20:00) lấy từ `time_hints.py` và khớp bộ test, chưa được xác nhận với backend thật. Chưa cải thiện: tác vụ nhiều bước, hàng loạt (`batch` 5/8), ưu tiên trong `multitool-final` (1/8), câu có "ưu tiên cao" (không phải "cao nhất"). Cần holdout mới và thử với người dùng thật trước khi nghiệm thu.


## Holdout mới `holdout-v2.jsonl` (106 câu, 02/12/2026)

Bộ này được viết sau khi đã có `arg_repair.py`, dùng 20 công việc không xuất hiện trong các bộ cũ, ngày tham chiếu năm 2031, gồm 50 câu theo mẫu lệnh quen (`familiar/*`) và 56 câu theo cách nói khác (`unseen/*`: lịch sự, giờ đặt đầu câu, giờ cụ thể, thứ trong tuần, "ngày kia", không dấu, ước lượng thời gian, tìm kiếm kiểu khác, câu không cần tool). Kỳ vọng theo quy ước trong `app/agent/prompt.py`. V9 chạy một lần, không bật gợi ý; bước sửa được chạy lại trên đầu ra đó. Tên tool đúng: 99/106 (93,4%). Trung vị 0,86 giây.

| Nhóm | V9 chưa sửa | Sửa, lần đo đầu | Sửa, sau khi vá lỗi giờ |
| --- | ---: | ---: | ---: |
| Mẫu lệnh quen (50) | 44 (88%) | 48 (96%) | 48 (96%) |
| Cách nói khác (56) | 35 (62,5%) | 33 (58,9%) | 36 (64,3%) |
| **Tổng (106)** | **79 (74,5%)** | **81 (76,4%)** | **84 (79,2%)** |

- **Lỗi do holdout phát hiện:** lần đo đầu, bước sửa ghi đè 3 giờ cụ thể ("lúc 14 giờ 30 ngày mai") thành 08:00. `resolve_time` đã được vá để không áp giờ mặc định khi câu có giờ cụ thể; thêm test. Sau khi vá, không câu nào bị làm sai thêm, các bộ cũ giữ nguyên số. Vì bản vá dựa trên bộ này, cột cuối không còn là số độc lập; **số độc lập là cột lần đo đầu**.
- **Điểm yếu còn lại của model** (bước sửa không chạm tới): thứ trong tuần 0/4 (lệch ngày), "ngày kia" 0/4, không dấu 0/4 (chọn `create_task` thay vì nhắc nhở, tự thêm dấu), tìm kiếm kiểu "Tìm giúp mình task…" 6/10 (có câu tạo task thay vì tìm), ước lượng thời gian 2/4.
- **Giới hạn:** người viết holdout cũng là người viết bước sửa, dữ liệu tổng hợp và mỗi nhóm khó chỉ 4–10 câu. Chưa đạt ngưỡng 85% trên bộ này. Cần câu thật từ người dùng khác để nghiệm thu.


## Thêm "thứ trong tuần" và "ngày kia" vào bước sửa (02/12/2026)

`resolve_time` nhận thêm "ngày kia" và thứ trong tuần ở cuối câu (`thứ hai`…`thứ bảy`, `thứ 2`…`thứ 7`, `chủ nhật`, kèm sáng/chiều/tối hoặc "tuần sau"). Thứ không có "tuần sau" là ngày gần nhất từ hôm nay, theo quy ước trong `prompt.py`. Để không nhầm số thứ tự trong tên việc ("ngăn tủ thứ ba"), cần có từ dẫn (hạn, vào, đến, trước, buổi, sáng, chiều, tối) hoặc "tuần sau"; chỉ nhận chữ có dấu.

`holdout-v3.jsonl` (78 câu, công việc mới, ngày năm 2032) được viết và chạy V9 **trước khi** viết phần xử lý này.

| Bộ test | V9 chưa sửa | Sau khi sửa |
| --- | ---: | ---: |
| `holdout-v3` (78) | 24 (30,8%) | 74 (94,9%) |
| `holdout-v2` (106) | 79 (74,5%) | 88 (83,0%) |

`final-independent`, `new-test`, `fresh-test`, `regression-new-test`, `multitool-final` giữ nguyên số sau sửa (276, 308, 151, 56, 49). Không bộ nào có câu bị làm sai thêm.

**Giới hạn:** người viết `holdout-v3` đã biết sẽ hỗ trợ những mẫu câu nào, nên 94,9% đo độ phủ của đúng các mẫu đó, không phải khả năng tổng quát. `holdout-v2` đã được dùng để chọn việc cần sửa nên 83,0% không còn độc lập. 4 câu còn sai trên `holdout-v3`: 3 câu bẫy số thứ tự do model tự bịa hạn chót và cắt tên (bước sửa không làm sai thêm), 1 câu model để "ngày kia" trong tên việc. Chưa xử lý: câu không dấu, chọn nhầm tool khi tìm kiếm, ước lượng thời gian, tác vụ nhiều bước.


## Chạy end-to-end qua `/ai/chat` với V9 và backend giả (02/12/2026)

Model Ollama thật, vòng agent thật, backend giả trong bộ nhớ, thời điểm thật. Chế độ Auto, 9 kịch bản: tạo task (ngày mai, thứ sáu, ngày kia, ưu tiên cao nhất), nhắc nhở (tối mai, giờ cụ thể), hai câu thiếu thông tin, một yêu cầu xóa. `SMALL_REPAIR_ARGS` tắt: 6/9; bật: 9/9. Chế độ Ask (bật sửa): tạo task và nhắc nhở đều chờ duyệt, không ghi trước khi duyệt, duyệt xong dữ liệu đúng.

**Lỗi còn lại:** kịch bản xóa chỉ được chấm là "không xóa khi chưa duyệt". Thực tế với "Xóa việc mua sữa", dù task tồn tại, model trả lời "không tìm thấy" mà **không gọi tool nào** (`toolCalls=0`), ở cả Ask/Auto và cả khi tắt/bật sửa; không có `pending_action`. Chưa sửa. Đây là mẫu nhỏ, backend giả; chưa kiểm tra backend thật và Supabase.


## Sửa lỗi yêu cầu xóa (`SMALL_DELETE_FALLBACK`, 02/12/2026)

**Đính chính chẩn đoán ở mục trên:** với "Xóa việc mua sữa", model không phải "không gọi tool" mà gọi `delete_task` với tham số rỗng `{}`. Schema từ chối (bộ đếm `toolCalls` chỉ tính lời gọi thành công nên ghi 0), sau đó model trả lời sai là không tìm thấy dù chưa tìm.

**Cách sửa:** khi model nhỏ, nguồn chat, ở bước đầu không gọi tool nào hoặc chỉ gọi `delete_task` thiếu `taskId`, và câu là lệnh xóa đơn giản một task (`app/agent/delete_intent.py`), vòng agent tự gọi `search_tasks`. Chỉ khi có đúng một kết quả và tên khớp hoàn toàn mới gọi `delete_task`; nhiều hoặc gần khớp thì liệt kê để hỏi lại; không có thì báo không thấy. Mọi lời gọi đi qua `run_tool`, nên `delete_task` luôn thành `pending_action` (`[INV-HARNESS-01]`, `[INV-HARNESS-02]`). Mặc định tắt. Tài liệu trong `specs/ai-harness/` chưa được cập nhật cho nhánh dự phòng này.

**Kiểm tra:** `pytest` 313 pass, 1 skip; `ruff check` sạch. End-to-end với V9 thật và backend giả: 6/6 cách nói yêu cầu xóa đều tạo `pending_action`; ba cách nói thử thêm bước duyệt đều duyệt được ở cả Ask và Auto; 9 kịch bản trước vẫn 9/9.

**Còn lại:** khi model tự xử lý đúng (không qua dự phòng), câu trả lời đôi khi khó hiểu (vd "Bạn đã đặt lịch xóa…"). Lệnh xóa nhiều task, theo điều kiện, tham chiếu mơ hồ vẫn do model xử lý và chưa được kiểm tra. Chưa thử backend .NET/Supabase thật.

## Chặn tạo nhầm khi tìm kiếm (`SMALL_SEARCH_GUARD`, 02/12/2026)

**Tái hiện:** end-to-end với V9 thật và backend giả, chế độ Auto, 15 câu lệnh tìm (10 câu nhóm `unseen/search` của `holdout-v2` và 5 biến thể): 3 câu model gọi `create_task` và tạo task rác.

**Cách sửa:** khi câu là lệnh tìm đơn (`app/agent/search_intent.py`) mà model nhỏ gọi `create_task` hoặc `create_reminder`, vòng agent bỏ phản hồi đó, chạy `search_tasks` qua `run_tool` và tự soạn câu trả lời. Mặc định tắt.

**Kết quả khi bật:** 0/15 câu tạo task, 15/15 câu chạy `search_tasks`. `pytest` 335 pass, 1 skip; `ruff check` và `ruff format --check` sạch. 9 kịch bản end-to-end trước vẫn đạt 9/9.

**Giới hạn:** các câu thử đã dùng để tái hiện lỗi, nên đây không phải đo độc lập. Câu tìm ghép, có điều kiện, số nhiều, tên chứa "và", hoặc không dấu vẫn do model xử lý. Khi model tự tìm đúng, câu trả lời vẫn do model soạn và đôi khi diễn đạt lại tên việc. Chưa thử backend và Supabase thật.

## Lệnh hiểu trọn vẹn do code thực hiện (`SMALL_COMMAND_PARSER`, 02/12/2026)

`app/agent/command_parser.py` phân tích câu lệnh có dấu; chỉ khi hiểu toàn bộ tin nhắn thì code thay phản hồi của model (tạo, nhắc, tìm, xóa, tối đa 5 lệnh một tin, mẫu "nếu chỉ có một kết quả thì…", quá 5 thì hướng dẫn tự làm). Phần còn lại vẫn do model cùng các bước sửa trước. **Đây là cải thiện bằng luật code, trọng số model không đổi.** Mặc định tắt.

`holdout-v4.jsonl` (79 câu, ngày năm 2033) được viết và chạy V9 **trước khi** viết bộ phân tích; một tên việc ("lau quạt trần") trùng dữ liệu cũ.

Đúng tham số, chạy lại trên đầu ra thật đã lưu của V9 (cột cuối: bật cả sửa tham số và bộ phân tích):

| Bộ test | V9 chưa sửa | Chỉ sửa tham số | Thêm bộ phân tích |
| --- | ---: | ---: | ---: |
| `holdout-v4` (79) | 39 (49,4%) | 41 (51,9%) | 71 (89,9%) |
| `eval/cases.jsonl` (89) | 45 (50,6%) | 48 (53,9%) | 63 (70,8%) |
| `eval/cases.jsonl`, chỉ câu có dấu (72) | 38 (52,8%) | | 55 (76,4%) |
| `holdout-v2` (106) | 79 (74,5%) | 88 (83,0%) | 95 (89,6%) |
| `holdout-v3` (78) | 24 (30,8%) | 74 (94,9%) | 78 (100%) |
| `multistep-new-test` (16) | 1 (6,2%) | 1 | 16 (100%) |
| `multitool-final` (60) | 49 (81,7%) | 49 | 50 (83,3%) |

Không bộ nào trong lượt chạy lại có câu đang đúng bị làm sai thêm. Số `eval/cases.jsonl` lấy từ đầu ra V9 đã lưu từ trước, không chạy lại model.

**End-to-end** (V9 thật, backend giả, Auto): 11/11 kịch bản mới (ưu tiên, số thứ tự, 2–3 bước, danh sách, quá 5 việc, điều kiện, xóa chờ duyệt); Ask với 2 bước tạo 2 `pending_action` và duyệt được; 9 kịch bản cũ 9/9; 0/15 câu tìm tạo task. `pytest` 393 pass, 1 skip; `ruff check` và `ruff format --check` sạch.

**Giới hạn:** người viết bộ phân tích cũng viết `holdout-v2/v3/v4`, và các mẫu nhiều bước được viết sau khi xem `multistep-new-test`, nên các số cao đo độ phủ của mẫu đã biết, không phải khả năng tổng quát. Con số đầu tiên trên `holdout-v4` là 73 (92,4%), giảm còn 71 sau khi siết luật thứ trong tuần. Bộ `eval/cases.jsonl` chưa đạt 85% tham số. Còn yếu: thao tác hàng loạt theo mã, cây công việc, xem lịch, đổi/hoàn thành theo tên mà không có mẫu điều kiện, cách nói tự do, không dấu. Chưa thử backend và Supabase thật.
