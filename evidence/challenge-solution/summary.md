# Kết quả giải challenge gốc

Chương trình tự viết chạy trên challenge `cache-it-to-win-it` của LA CTF 2025 trong Docker cục bộ. Ứng dụng trả thông báo chiến thắng và flag thử nghiệm. Phần phân tích đối chiếu với mã nguồn tại commit `3379d4a7b36680764a34e7dc817cc3c94c244764`.

| Bằng chứng | Thời điểm sửa tệp (giờ Việt Nam) | Quan sát |
|---|---|---|
| [Kết quả challenge](challenge-solution-result.png) | 21:42:24 ngày 01/12/2026 | Xuất hiện thông báo chiến thắng và flag thử nghiệm. |
| [Bộ đếm MariaDB](database-win-count.png) | 21:46:22 ngày 01/12/2026 | MariaDB trả về giá trị `104` cho tài khoản thử được truy vấn. |
| [Trạng thái cache trong lượt kiểm chứng](cache-miss-verification.png) | 22:23:34 ngày 01/12/2026 | Phản hồi `HIT` cuối ảnh lặp lại nội dung chiến thắng. |

## Phân tích kết quả

Theo thời gian chờ hiển thị, số lần thắng chỉ được tăng sau 7 ngày. Trong log của lượt kiểm chứng, các phản hồi `MISS` lại ghi số lần thắng còn thiếu giảm từ 99 xuống 1. Hai mốc cho phép chơi tiếp tương ứng cách nhau khoảng 394 ms. Mỗi mốc bằng thời điểm tạo phản hồi cộng 7 ngày, nên chênh lệch này cho thấy ứng dụng ghi nhận nhiều lần thắng trong thời gian chờ. Có đoạn `MISS` báo còn 87 lần thắng, `HIT` kế tiếp giữ nguyên số lần thắng còn thiếu và mốc cho phép chơi tiếp, rồi `MISS` tiếp theo báo còn 86 lần. [Ảnh phần cuối của lượt kiểm chứng](cache-miss-verification.png)

Đọc mã nguồn cho thấy challenge dùng việc trả lại phản hồi trong Redis để duy trì thời gian chờ. Khi `check()` chạy, câu `UPDATE` tăng `users.value` trong MariaDB mà không kiểm tra thời điểm thắng gần nhất. Điều này giải thích vì sao bộ đếm có thể tăng nếu ứng dụng tạo phản hồi mới trong thời gian chờ. Khi ứng dụng trả lại nội dung đã lưu, nội dung phản hồi giữ nguyên. [Luồng xử lý trong mã nguồn](../../docs/challenge-architecture.md#trình-tự-một-lượt-chơi-hợp-lệ)

Các giá trị `HIT` và `MISS` đến từ header `X-Cached`. Log xác nhận hành vi qua phản hồi HTTP. Lượt này chưa quan sát thao tác bên trong Redis.
