## Lượt thực nghiệm 1

Các mốc trong bản tổng hợp dùng giờ Việt Nam (UTC+07:00).

Commit challenge: 3379d4a7b36680764a34e7dc817cc3c94c244764

Compose project: cache-it-to-win-it

Địa chỉ: http://127.0.0.1:5000

Thao tác hợp lệ: Truy cập trang chủ và nhấn liên kết kiểm tra kết quả trò chơi.

Kết quả mong đợi: Ứng dụng hiển thị thông tin tài khoản và trả về kết quả của lượt chơi.

Kết quả thực tế:

- Trang chủ hiển thị mã định danh tài khoản dạng UUID.
- Ứng dụng thông báo lượt chơi thành công và còn 99 lần thắng.
- Thời điểm ứng dụng cho phép thực hiện lượt tiếp theo là **07/12/2026 lúc 21:00:53.240121 (giờ Việt Nam)**, quy đổi từ mốc UTC hiển thị trong ảnh.

Bằng chứng:

- [Ảnh kết quả lượt chơi](run-01-ui.png)
- [Trạng thái dịch vụ và phiên bản](run-01-services.txt)

Ngày giờ ghi nhận trạng thái dịch vụ: 30/11/2026 lúc 21:03:17, theo `run-01-services.txt`.

Căn cứ xác nhận môi trường sạch: ba container của project và volume MariaDB gắn vào container `db` đều được tạo lúc 20:59:52 cùng ngày. Docker xác nhận project dùng manifest gốc và tệp cấu hình cục bộ `compose.local.yaml`.

Trạng thái dịch vụ khi thu bằng chứng: `web`, `db` và `redis` đều đang chạy, `db` báo `healthy`. Cổng web chỉ được công bố ở địa chỉ loopback của host.

Lượt thực nghiệm thứ hai: Chưa thực hiện.
