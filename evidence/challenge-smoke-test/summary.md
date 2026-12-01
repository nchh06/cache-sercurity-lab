# Kết quả kiểm tra challenge gốc

Hai lượt dùng commit `3379d4a7b36680764a34e7dc817cc3c94c244764`, cùng manifest gốc và cấu hình cục bộ `compose.local.yaml`. Cả hai lượt mở trang chủ tại `http://127.0.0.1:5000` và chọn liên kết kiểm tra kết quả trò chơi.

| Nội dung | Lượt 1 | Lượt 2 |
|---|---|---|
| Compose project | `cache-it-to-win-it` | `cache-it-to-win-it-run02` |
| Tạo container và volume MariaDB | 30/11/2026 lúc 20:59:52 | 30/11/2026 lúc 21:16:33 |
| Ghi nhận trạng thái dịch vụ | 30/11/2026 lúc 21:03:17 | 30/11/2026 lúc 21:17:04 |
| Giờ được phép chơi tiếp | 07/12/2026 lúc 21:00:53 | 07/12/2026 lúc 21:18:43 |
| Bằng chứng | [Log dịch vụ](run-01-services.txt) · [Ảnh kết quả](run-01-ui.png) | [Log dịch vụ](run-02-services.txt) · [Ảnh kết quả](run-02-ui.png) |

Mỗi project có volume MariaDB riêng, được tạo cùng lúc với các container. Cả hai lượt đều có web, MariaDB và Redis đang chạy, MariaDB báo `healthy` và web chỉ mở cổng trên loopback.

**Kết quả nghiệm thu.** Cả hai lượt đều báo thắng và hiển thị còn 99 lần thắng.

## Phiên bản môi trường đã đối chiếu

Metadata Docker khớp mốc tạo container của hai lượt trong bảng trên. Cả hai lượt dùng cùng image cho từng dịch vụ và cùng giá trị flag giả đã khai báo trong cấu hình cục bộ.

| Dịch vụ | Image ID của hai lượt |
|---|---|
| Web | `sha256:a41011ae9250e1d1c311688fbea080c1f3e419b37b62dc1ae189f65d7137f2dd` |
| MariaDB | `sha256:b7738e01f283ab4d79d96777a587bb8dc2ad057554a11231e7c8d363a5892e6d` |
| Redis | `sha256:56a1737794e36c3ebe8a4544a8ab421af3ab1a6488fb2238aec228c404933fed` |

Metadata gói trong cả hai container web ghi Flask 3.1.3, Flask-Caching 2.5.1, Gunicorn 27.0.1, MariaDB Connector 1.1.15 và Redis client 8.2.0. Các ID trên xác định image đã dùng trong hai lượt. Manifest gốc dùng thẻ `latest` cho MariaDB và Redis, nên lần build khác có thể lấy image mới.
