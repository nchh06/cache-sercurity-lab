# Kết quả giải challenge gốc

Sinh viên báo cáo đã chạy chương trình tự viết trên LA CTF 2025 `cache-it-to-win-it` trong Docker cục bộ. Ảnh kết quả hiển thị thông báo chiến thắng và flag thử nghiệm. Checkout upstream tại thời điểm đối chiếu khớp commit `3379d4a7b36680764a34e7dc817cc3c94c244764`.

| Bằng chứng | Thời điểm sửa tệp (giờ Việt Nam) | Quan sát |
|---|---|---|
| [Kết quả challenge](challenge-solution-result.png) | 21:42:24 ngày 01/12/2026 | Các phản hồi hiển thị số lần thắng còn thiếu giảm từ 7 xuống 1, sau đó xuất hiện thông báo chiến thắng và flag thử nghiệm. |
| [Bộ đếm MariaDB](database-win-count.png) | 21:46:22 ngày 01/12/2026 | MariaDB trả về giá trị `104` cho tài khoản thử được truy vấn. |

Ảnh kết quả xác nhận challenge đã được giải trong lab. Ảnh MariaDB là một lần đọc riêng. Chưa có đối chiếu cho thấy tài khoản trong ảnh MariaDB là tài khoản của lượt giải. Hai ảnh ghi nhận kết quả quan sát được. Cơ chế lỗ hổng cần căn cứ thực nghiệm bổ sung để nghiệm thu Phase 5.
