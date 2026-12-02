# Cache Security Lab

Đồ án Web Security dựa trên challenge **Cache It to Win It!** của LA CTF 2025. Repo nghiên cứu cách Flask, Redis và MariaDB phối hợp để xử lý lượt chơi.

Bản gốc dựa vào phản hồi lưu trong Redis để duy trì thời gian chờ 7 ngày giữa các lượt thắng. Bản vá đưa việc kiểm tra thời gian chờ và cập nhật bộ đếm vào cùng một giao dịch MariaDB. Redis tiếp tục lưu phản hồi tạm.

## Cấu trúc repo

- [`docs/`](docs/) trình bày [kiến trúc ứng dụng](docs/challenge-architecture.md) và [nguyên nhân cùng các phương án khắc phục](docs/account-input-analysis.md).
- [`patched/`](patched/) chứa [bản vá backend](patched/backend-mitigation.patch) và cấu hình Docker Compose.
- [`tools/cache_security_tester/`](tools/cache_security_tester/) chứa CLI kiểm tra hành vi cache và xác thực đầu vào.
- [`tests/`](tests/) chứa kiểm thử công cụ và kiểm thử hồi quy cho bản vá.
- [`experiments/`](experiments/) chứa script chạy phép so sánh và [báo cáo thực nghiệm](experiments/README.md).
- [`evidence/`](evidence/) lưu ảnh, log và dữ liệu đo để đối chiếu kết quả.

## Kết quả chính

- Hai Docker lab độc lập cho 19 kết quả đạt và 240 mẫu HTTP trong lượt đánh giá cuối.
- Trên bản vá, sáu yêu cầu hợp lệ gửi cùng đợt cho một tài khoản mới chỉ làm bộ đếm tăng một lần.
- Khi Redis hết hạn hoặc ngừng chạy trong ca thử, bộ đếm vẫn giữ nguyên.
- Ở lần đọc lại, median tăng từ 1,122 ms trên bản gốc lên 1,951 ms trên bản vá. [Dữ liệu đo](evidence/backend-comparison/requests.csv)

## Chạy kiểm thử

Cài các gói kiểm thử vào môi trường ảo Python. Các ca tạo bản vá cần checkout upstream tại `~/ctf-upstream/lactf-archive` hoặc đường dẫn được đặt qua `CTF_UPSTREAM_REPO`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r patched/requirements-test.txt
.venv/bin/python -B -m pytest -p no:cacheprovider -q -rs
```

Lượt chạy pytest đã lưu ghi nhận 90 ca đạt và bỏ qua một module của CLI cũ. [Log pytest](evidence/backend-comparison/pytest.txt)

Để xem các tùy chọn chạy phép so sánh trên Docker, dùng `.venv/bin/python -B -m experiments.compare_backends --help`. [Phương pháp và kết quả thực nghiệm](experiments/README.md)
