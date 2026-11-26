# Báo cáo kiểm tra nhánh `test_merge`

**Ngày kiểm tra:** 25/11/2026  
**Commit:** `a7eca85`  
**Căn cứ:** `specification.txt`, `phase1.txt`, `phase2.txt`; mã nguồn, test, tài liệu và kết quả đã có trong repo.

## Kết luận

**Chưa thể xác nhận cả bốn dev đã đáp ứng đủ và đúng yêu cầu.** Dev 1 có nền tảng hàng đợi và lý thuyết khá đầy đủ. Dev 2 có hai hiện thực mạng khác nhau, chưa tích hợp thống nhất với BkiTevSim. Dev 3 có collector và đối chiếu lý thuyết, nhưng còn vấn đề về cửa sổ đo và sai số ở tải cao. Dev 4 có cấu hình, workload, script và CSV; tuy nhiên pipeline mặc định sinh kết quả từ `MockRunner`, không chạy mô phỏng mạng. Vì vậy các kết luận G2–G4 trong báo cáo hiện chưa có bằng chứng mô phỏng hợp lệ.

| Dev | Đánh giá | Nhận xét chính |
|---|---|---|
| Dev 1 – Queue engine / sáu mô hình | **Phần lớn đã có; kiểm thử chưa đủ** | Có `QueueStation`, runner sáu mô hình, kiểm tra ổn định và adapter BkiTevSim. Test chuyên biệt cho queue không nạp được do thiếu `pytest`. |
| Dev 2 – Mạng / hai chế độ | **Một phần** | Có mạng SimPy với blocking/non-blocking và kiểm tra request; nhưng runner mạng dùng SimPy, trong khi harness khác dùng BkiTevSim. Chưa thống nhất đơn vị thời gian và ngữ nghĩa capacity `K`; chưa có hai sơ đồ bắt buộc. |
| Dev 3 – Metrics / theory / verification | **Một phần, có giá trị** | Có tám metrics, sáu mô hình lý thuyết, Jackson và kết quả verification. Cần xử lý nhất quán biên warm-up và điều tra sai số lớn ở rho cao. |
| Dev 4 – Workloads / experiments / docs | **Artifacts có, bằng chứng G2–G4 chưa đạt** | Có configs, workload generators, batch runner, bảng phân tích và CSV. Batch runner mặc định gọi mock; chưa thấy biểu đồ xuất ra. |

## Kết quả chạy test

Đã chạy với Python 3.12.10 (gọi interpreter bằng đường dẫn tuyệt đối vì `py` không có trong `PATH`):

```text
& 'C:\Users\BuiThanhQui\AppData\Local\Programs\Python\Python312\python.exe' -m unittest discover -s tests -p "test_*.py" -v
Ran 24 tests
FAILED (errors=3)
```

**21 test chạy và pass.** Ba module `test_adapter`, `test_network`, `test_queues` lỗi ngay khi import vì môi trường không có `pytest`; test trong các module đó chưa được thực thi. Môi trường cũng thiếu `simpy` và `cairo`; riêng `websim/web_server.py` import `simpy`, nên test mạng vẫn chưa chạy được sau khi có `pytest`. Repo không có `requirements.txt`, `pyproject.toml` hay hướng dẫn cài dependency thực thi. Vì vậy chưa chạy được kiểm thử end-to-end và workflow `make all-dev4` chưa được xác minh.

Các test pass bao gồm workload distributions/RNG, metrics, công thức lý thuyết, Jackson traffic equations và một số kiểm tra Little’s Law/conservation. Đây chưa thay thế được test queue/adapter/network bị lỗi import.

## Phát hiện cần xử lý

### P0 — Kết quả G2–G4 hiện là kết quả mock

`experiments/run_experiments.py:47–55` đặt `MockRunner.run` làm runner mặc định. `experiments/mock_runner.py:79–80, 150–171` tạo jitter quanh các công thức, dùng fallback xấp xỉ hàng đợi và ước lượng `R95` bằng một hệ số nhân với thời gian trung bình; không lấy percentile từ request thực trong DES. Workload generator có test riêng nhưng không được batch runner dùng để lấy mẫu; CV được đưa vào các hệ số xấp xỉ. Dù `docs/experiments.md:38–40` gọi baseline là “empirical/experimental”, các số liệu hiện có không phải kết quả mô phỏng của mạng Dev 2.

Có thêm dấu hiệu sai số công thức: cấu hình `K=∞` cho `W=102.414 ms` trong `results/param_sweeps/sweep_K_inf/summary.csv`, còn Phase 1 và kết quả Jackson trong `results/verification/verification_summary.md` cho khoảng `86.2 ms`. Với `K=None`, mock để `probs2` rỗng rồi đi vào nhánh “Saturated fallback” ở `mock_runner.py:150–157`, dù tải vẫn ổn định. Điều này giải thích sai khác và làm kết luận ở `docs/experiments.md:71` về `K=∞` không đáng tin.

**Đề xuất:** nối `ExperimentBatchRunner` với một runner mạng DES duy nhất; đánh dấu rõ backend/runner trong mọi summary; chạy lại baseline, toàn bộ G2–G4 và chỉ dùng các kết quả mới cho bảng, kết luận và biểu đồ. Giữ `MockRunner` chỉ cho kiểm tra pipeline và gắn nhãn mock.

### P0 — Hai mạng khác nhau, chưa có tích hợp thống nhất

`websim/web_server.py:3, 25–29` dùng SimPy, một RNG chung và đơn vị millisecond. `phase2.txt` yêu cầu mạng dùng Event/LogicalProcess hoặc BkSysCoLogicalProcess và quy ước thời gian trong code là giây (`D2.5`, hợp đồng tích hợp). Trong khi đó, `experiments/verification.py:84–152` dựng mạng Q1–Q2–Q3 trên BkiTevSim và QueueStation, nhưng đây là harness non-blocking riêng; chế độ blocking có trong nhánh SimPy chứ không nằm trong harness verification.

Hai đường chạy còn khác ngữ nghĩa `K`: SimPy giữ `q2_occupancy` từ lúc nhận vào Q2 cho đến khi request thoát (`web_server.py:79–86`), kể cả lúc request đang ở DB. Harness BkiTevSim giải phóng chỗ Q2 khi service xong và chuyển request sang Q3 (`experiments/verification.py:141–151`). Hợp đồng Phase 2 cho phép reservation hoặc hold, nhưng yêu cầu giải thích occupancy; hiện chưa có tài liệu chốt một chính sách duy nhất. Kết quả của hai đường chạy không thể coi là cùng một mô hình.

**Đề xuất:** chọn một hiện thực mạng làm nguồn chuẩn, tích hợp cả hai chế độ vào đó, dùng QueueStation/BkiTevSim theo yêu cầu Phase 2, chốt semantics `K` và kiểm tra cùng trace/counts qua integration tests.

### P1 — Metrics mạng và biên cửa sổ đo cần sửa/định nghĩa

`websim/network_runner.py:53–69` tính tỷ lệ 503 bằng `rejected / total_exited`, không phải rejected trên tổng request đến như Phase 1 định nghĩa. Mẫu latency chỉ gồm request hoàn tất HTTP 200 nên bỏ response 503. Runner này cũng chưa áp dụng warm-up.

Trong `websim/metrics.py:274, 306, 343–372, 416`, arrivals được đếm theo thời điểm arrival event, rejects theo thời điểm reject event, còn exits/response theo thời điểm hoàn tất. Request đến trước warm-up nhưng hoàn tất trong cửa sổ vẫn vào mẫu response; request còn chạy cuối cửa sổ thì không vào mẫu completion. Các đại lượng vì vậy dùng những cohort khác nhau. Phase 2 yêu cầu quy tắc biên nhất quán; hiện trạng có thể làm sai lệch `W`, `P_block` và flow balance ở cửa sổ hữu hạn.

Verification hiện lưu sai số đáng kể ở tải cao: bảng `results/verification/verification_summary.md` ghi M/M/1 tại rho `0.95` lệch `W` **26.83%**, M/M/c tại rho `0.95` lệch **10.77%**. Cần tăng thời gian đo/số seed hoặc ghi rõ các điểm chưa hội tụ trước khi dùng làm bằng chứng kiểm chứng.

**Đề xuất:** xác định cohort/censoring policy cho request đầu/cuối cửa sổ; định nghĩa `P_block` theo arrivals trong cửa sổ; báo CI và ngưỡng sai số cho từng mô hình; tăng replications/run length ở rho cao.

### P1 — Deliverables và khả năng chạy lại còn thiếu

- Không có architecture diagram/class diagram trong `docs` (Phase 2 `D2.7` và checklist submission yêu cầu).
- Không tìm thấy PNG/PDF/SVG trong `results`; script tạo plot có nhưng sản phẩm đồ thị chưa có.
- Không tìm thấy `Spe-Ass-final-SPE-L01.zip` hoặc Phase 1 PDF trong repo.
- `README.md:56–60` chứa liên kết `file:///mnt/...` và tham chiếu `.specify` không có trong inventory hiện tại.
- Makefile có khai báo `.PHONY: install` nhưng không có target cài dependency; test dùng `unittest` trong khi ba module import trực tiếp `pytest`.

**Đề xuất:** thêm dependency manifest và lệnh cài đặt; làm README dùng link tương đối và lệnh chạy đúng trên môi trường sạch; bổ sung hai sơ đồ, biểu đồ kết quả; sau khi chạy lại experiments, đóng gói đúng tên yêu cầu.

## Trình tự khắc phục đề nghị

1. Thống nhất một network runner DES, semantics capacity `K`, đơn vị giây và backend; bổ sung dependency setup để test chạy được.
2. Kết nối pipeline Dev 4 vào runner đó; chạy lại G1–G4 và rà lại các kết luận/tables trước khi giữ.
3. Chốt cửa sổ đo và denominator của metrics; tăng độ tin cậy ở tải cao.
4. Hoàn thiện sơ đồ, plots, README/manual và archive bàn giao.

**Kết luận nghiệm thu:** chưa nên coi các kết luận G2, G3, G4 hiện tại là đã được xác minh bằng mô phỏng. Mã queue/theory và một phần metric có nền tảng tốt, nhưng cần hoàn tất tích hợp và chạy lại bằng một DES thống nhất trước khi kết luận cả bốn workstream đạt yêu cầu.
