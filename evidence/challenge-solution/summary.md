# Kết quả giải challenge gốc

Chạy chương trình tự viết trên challenge `cache-it-to-win-it` của LA CTF 2025 trong Docker cục bộ. Ứng dụng trả về thông báo chiến thắng và flag thử nghiệm. Bản mã nguồn dùng để đối chiếu ở commit `3379d4a7b36680764a34e7dc817cc3c94c244764`.

| Bằng chứng | Thời điểm sửa tệp (giờ Việt Nam) | Quan sát |
|---|---|---|
| [Kết quả challenge](challenge-solution-result.png) | 21:42:24 ngày 01/12/2026 | Xuất hiện thông báo chiến thắng và flag thử nghiệm. |
| [Bộ đếm MariaDB](database-win-count.png) | 21:46:22 ngày 01/12/2026 | MariaDB trả về giá trị `104` cho tài khoản thử được truy vấn. |
| [Trạng thái cache trong lượt kiểm chứng](cache-miss-verification.png) | 22:23:34 ngày 01/12/2026 |Phản hồi `HIT` cuối ảnh trả lại cùng nội dung chiến thắng. |

## Phân tích kết quả

Thời gian chờ 7 ngày dựa vào việc dùng lại phản hồi trong Redis. Khi ứng dụng xử lý lượt chơi, thao tác tăng bộ đếm trong MariaDB không kiểm tra thời điểm thắng gần nhất. [Luồng xử lý trong mã nguồn](../../docs/challenge-architecture.md#trình-tự-một-lượt-chơi-hợp-lệ)

Trong log của lượt kiểm chứng, các phản hồi `MISS` đưa số lần thắng còn thiếu từ 99 xuống 1. Hai mốc cho phép chơi tiếp tương ứng cách nhau khoảng 394 ms. Mỗi mốc bằng thời điểm tạo phản hồi cộng 7 ngày, nên chênh lệch này cho thấy nhiều lần thắng được ghi nhận trong thời gian chờ. Chẳng hạn, phản hồi `MISS` báo còn 87 lần thắng. Phản hồi `HIT` liền sau giữ nguyên cả số lần thắng còn thiếu và mốc cho phép chơi tiếp. Phản hồi `MISS` kế tiếp báo còn 86 lần. [Ảnh phần cuối của lượt kiểm chứng](cache-miss-verification.png)

Kết quả phù hợp với mã nguồn. Khi ứng dụng tạo phản hồi mới, bộ đếm có thể tăng trong thời gian chờ. Khi ứng dụng dùng lại phản hồi đã lưu, nội dung giữ nguyên. `HIT` và `MISS` là giá trị từ header `X-Cached`. Log xác nhận hành vi ở mức ứng dụng, còn thao tác nội bộ của Redis chưa được quan sát trong lượt này.
