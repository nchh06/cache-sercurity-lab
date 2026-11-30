# Kiến trúc Cache It to Win It!

Tài liệu theo dõi một lượt chơi hợp lệ trên mã nguồn LA CTF 2025 tại commit `3379d4a7b36680764a34e7dc817cc3c94c244764`. Luồng bên trong được đối chiếu với mã nguồn. Trạng thái container và kết quả hiển thị được đối chiếu với hai lượt chạy độc lập. [Bằng chứng kiểm tra môi trường](../evidence/challenge-smoke-test/summary.md)

## Thành phần

```mermaid
flowchart LR
    Browser["Trình duyệt"] -->|HTTP| Web["web · Gunicorn và Flask"]
    Web -->|"Đọc hoặc lưu phản hồi tạm"| Cache["redis · Redis"]
    Web -->|"Đọc hoặc cập nhật số lần thắng"| Database["db · MariaDB"]
```

| Thành phần | Vai trò | Đọc | Ghi |
|---|---|---|---|
| Gunicorn và Flask | Gunicorn nạp ứng dụng Flask qua `app:app`. Flask xử lý trang chủ và yêu cầu kiểm tra lượt chơi. | HTTP request và thông tin tài khoản. | HTTP response, gồm trang HTML hoặc cookie khi thiết lập tài khoản. |
| MariaDB | Giữ trạng thái tài khoản trong bảng `users`. | Bản ghi tài khoản và số lần thắng. | Bản ghi tài khoản mới và số lần thắng đã cập nhật. |
| Redis | Giữ tạm phản hồi của thao tác kiểm tra thông qua Flask-Caching. | Phản hồi còn hiệu lực nếu đã có trong cache. | Phản hồi được lưu với thời gian sống 7 ngày. |

[Lệnh khởi động Gunicorn](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/Dockerfile#L7) · [Dịch vụ Compose](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/docker-compose.yaml) · [Bảng users](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/init.sql) · [Cấu hình RedisCache](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L8-L14)

## Trình tự một lượt chơi hợp lệ

```mermaid
sequenceDiagram
    participant B as Trình duyệt
    participant W as Gunicorn và Flask
    participant R as Redis
    participant D as MariaDB
    B->>W: Mở trang chủ trong phiên mới
    W->>D: Tạo tài khoản với 0 lần thắng
    W-->>B: Gửi cookie và hiển thị liên kết kiểm tra
    B->>W: Chọn liên kết kiểm tra
    W->>R: Tra phản hồi còn hiệu lực
    alt Chưa có phản hồi trong cache
        R-->>W: Cache miss
        W->>D: Cập nhật và đọc số lần thắng
        D-->>W: Trả trạng thái đã ghi
        W->>R: Lưu phản hồi với thời hạn 7 ngày
        W-->>B: Hiển thị kết quả lượt chơi
    else Có phản hồi còn hiệu lực
        R-->>W: Cache hit
        W-->>B: Trả nội dung kết quả đã lưu
    end
```

1. **Trang chủ.** `index()` tạo UUID và bản ghi với 0 lần thắng khi trình duyệt mở trang trong phiên mới. Phản hồi đặt cookie và hiển thị liên kết kiểm tra cho tài khoản vừa tạo. Khi trình duyệt quay lại với cookie của tài khoản đã biết, hàm tra lại bản ghi. [`index()` trong app.py](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L56-L86)
2. **Cache miss.** Flask-Caching chạy `check()`. Với một tài khoản hợp lệ, hàm cập nhật bộ đếm rồi đọc số lần thắng để tạo phản hồi. `run_query()` thực thi câu lệnh qua MariaDB và commit mỗi lần gọi. [Bộ đếm và phản hồi trong app.py](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L108-L127) · [`run_query()` trong app.py](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L31-L53)
3. **Cache hit và thời hạn.** Flask-Caching có thể trả nội dung đã lưu khi mục cache còn hiệu lực. Nhánh này bỏ qua thân hàm `check()`, nên lượt đọc phản hồi từ cache không cập nhật bộ đếm. Khi mục cache hết hạn, bản ghi MariaDB vẫn tồn tại. [Decorator lưu phản hồi](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L108-L110)
4. **Phản hồi.** Hook `add_cache_header()` gắn header `X-Cached` theo trạng thái theo dõi của ứng dụng. Giá trị hiển thị “được chơi tiếp” được dựng trong handler. Trong mã, chuỗi thời điểm này được tính khi tạo nội dung phản hồi. [Nội dung và hook phản hồi](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L126-L141)

## Đối chiếu với hai lượt chạy

| Nhận định | Kiểm chứng |
|---|---|
| Web, MariaDB và Redis được khởi động cùng project. | Hai log Compose ghi đủ ba dịch vụ. MariaDB báo `healthy`. |
| Thao tác hợp lệ ở phiên mới hiển thị kết quả thắng và còn 99 lần thắng. | Hai ảnh kết quả cùng hiển thị nội dung này. Mã nguồn giải thích kết quả bằng bộ đếm ban đầu và một lần cập nhật. |
| Redis giữ phản hồi; MariaDB giữ số lần thắng. | Xác nhận từ mã và cấu hình. Hai lượt chạy hiện có ghi nhận kết quả giao diện, chưa đo lệnh Redis hoặc truy vấn MariaDB. |
| Header `X-Cached` và TTL thực tế của một mục trong Redis. | Mã nguồn xác định hành vi dự kiến. Bằng chứng hiện có chưa ghi header hoặc TTL còn lại tại thời điểm quan sát. |

[Kết quả, ảnh và log của hai lượt](../evidence/challenge-smoke-test/summary.md)
