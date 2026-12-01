# Kiểm thử chức năng challenge gốc

Hai lượt chạy ngày 01/12/2026 lúc 14:17:45 theo giờ Việt Nam. Project `cache-it-to-win-it` dùng mã gốc commit `3379d4a7b36680764a34e7dc817cc3c94c244764`. Docker CLI và Engine là 29.10.1, Compose là 5.8.1. Tại thời điểm kiểm tra, cả web, MariaDB và Redis đều đang chạy.

Mỗi lượt mở hai phiên mới, gọi là A và B. Trong phiên A, mở lại trang chủ, chọn liên kết kiểm tra lượt chơi rồi mở lại liên kết đó. Sau đó chọn liên kết của B trong phiên B. Bài kiểm tra dùng liên kết do giao diện trả về và ghi mã HTTP, trạng thái cache cùng số lần thắng còn lại.

| Ca | Kỳ vọng | Kết quả | Trạng thái |
|---|---|---|---|
| F01 · Tạo tài khoản | Hai phiên mới nhận hai tài khoản khác nhau. Mở lại trang chủ trong phiên A vẫn nhận diện đúng tài khoản A. | Các lần đọc trang chủ trả HTTP 200. Hai tài khoản khác nhau và phiên A giữ nguyên tài khoản khi mở lại trang. | Đạt |
| F02 · Lượt chơi hợp lệ | Lần đầu của A báo thắng, còn 99 lần thắng và lưu phản hồi. Mở lại ngay dùng phản hồi đã lưu. | Cả hai lần trả HTTP 200 và báo còn 99 lần thắng. `X-Cached` lần lượt là `MISS` và `HIT`. | Đạt |
| F03 · Đầu vào thiếu hoặc sai định dạng | Ứng dụng trả lỗi rõ ràng và giữ nguyên trạng thái tài khoản. | Rà soát commit gốc xác nhận hàm xử lý có nhánh trả HTTP 400 khi thiếu giá trị. Trong hàm chưa có bước kiểm tra rõ định dạng mã tài khoản. | Đã rà soát mã, chưa xác nhận qua HTTP |
| F04 · Hai tài khoản độc lập | Sau thao tác của A, lượt đầu của B vẫn được xử lý riêng và hiển thị còn 99 lần thắng. | B nhận HTTP 200 và `X-Cached: MISS`. Kết quả của B giống lượt đầu hợp lệ của một tài khoản mới. | Đạt |

[Đầu ra của hai lượt](observations.jsonl) · [Luồng xử lý đối chiếu từ mã nguồn](../../docs/challenge-architecture.md)

Kết quả F02 và F04 dựa trên phản hồi HTTP. Chưa quan sát trực tiếp bản ghi MariaDB hoặc thời gian sống còn lại của mục Redis.

Với F03, HTTP 400 là mã được khai báo trong hàm xử lý. Chưa đo mã HTTP thực tế hoặc đối chiếu bộ đếm trước và sau ca này.

[Bản vá kiểm tra đầu vào](../../patched/README.md) đã đạt 8 kiểm thử trên Flask test client với dữ liệu giả. [Log hồi quy bản vá](f03-patched.txt)
