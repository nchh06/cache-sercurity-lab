# Kiến trúc Cache It to Win It!

Luồng xử lý một lượt chơi hợp lệ được mô tả theo mã nguồn LA CTF 2025 tại commit `3379d4a7b36680764a34e7dc817cc3c94c244764`. Log và ảnh từ hai lượt chạy độc lập ghi lại trạng thái container và kết quả trên giao diện. [Bằng chứng kiểm tra môi trường](../evidence/challenge-smoke-test/summary.md)

## Thành phần

```mermaid
flowchart LR
    Browser["Trình duyệt"] -->|HTTP| Web["web · Gunicorn và Flask"]
    Web -->|"Đọc hoặc lưu phản hồi tạm"| Cache["redis · Redis"]
    Web -->|"Đọc hoặc cập nhật số lần thắng"| Database["db · MariaDB"]
```

Gunicorn nạp ứng dụng Flask từ `app:app`. Flask nhận yêu cầu HTTP, đọc thông tin tài khoản và xử lý trang chủ hoặc lượt chơi. Phản hồi có thể chứa trang HTML và cookie ở bước thiết lập tài khoản.

MariaDB giữ bảng `users`. Flask tra hoặc tạo tài khoản trong bảng này và cập nhật `users.value` khi ghi nhận một lượt thắng. Flask-Caching tra phản hồi đã lưu trong Redis và đặt TTL 7 ngày khi ghi phản hồi vào cache.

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

1. **Trang chủ.** `index()` tạo UUID và bản ghi với 0 lần thắng khi trình duyệt mở trang trong phiên mới. Phản hồi đặt cookie `id` và hiển thị liên kết kiểm tra. Khi trình duyệt gửi lại cookie của tài khoản đã biết, `index()` tra bản ghi tương ứng. [`index()` trong app.py](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L56-L86)
2. **Cache miss.** Flask-Caching chạy `check()`. Với tài khoản hợp lệ, `check()` cập nhật `users.value` rồi đọc lại giá trị để tạo phản hồi. `run_query()` thực thi và commit từng câu lệnh trên MariaDB. [Bộ đếm và phản hồi trong app.py](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L108-L127) · [`run_query()` trong app.py](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L31-L53)
3. **Cache hit và thời hạn.** Khi Redis có phản hồi còn hiệu lực, Flask-Caching có thể trả nội dung đó mà không chạy thân hàm `check()`. Bộ đếm giữ nguyên ở lần đọc này. Bản ghi trong MariaDB vẫn tồn tại sau khi mục cache hết hạn. [Decorator lưu phản hồi](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L108-L110)
4. **Phản hồi.** `add_cache_header()` dựa vào `g.cache_hit` để gắn header `X-Cached`. `check()` tính thời điểm hiển thị ở dòng “được chơi tiếp” khi dựng nội dung phản hồi. [Nội dung và hook phản hồi](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L126-L141)

## Đối chiếu với hai lượt chạy

Ở một phiên mới, lượt chơi hợp lệ đầu tiên dự kiến báo thắng và còn 99 lần thắng. Hai ảnh giao diện đều ghi nhận kết quả này. Hai log Compose cũng ghi đủ ba dịch vụ web, MariaDB và Redis trong từng project, với MariaDB ở trạng thái `healthy`. [Kết quả, ảnh và log của hai lượt](../evidence/challenge-smoke-test/summary.md)

Mã nguồn giải thích kết quả trên giao diện bằng giá trị ban đầu của `users.value` và một lần cập nhật. Mã và cấu hình cũng cho biết Redis giữ phản hồi và MariaDB giữ số lần thắng. Hai lượt chạy này chưa ghi câu lệnh Redis, truy vấn MariaDB, header `X-Cached` hoặc TTL còn lại tại thời điểm quan sát.

## Luồng xử lý sau khi vá

```mermaid
flowchart TD
    HTTP["HTTP · GET /check"] --> Validate["Kiểm tra đúng một UUIDv4 chuẩn"]
    Validate -->|Đầu vào sai| Bad["HTTP 400"]
    Validate -->|Đầu vào hợp lệ| DB["MariaDB · UPDATE có điều kiện và SELECT trong một giao dịch"]
    DB -->|Lỗi database| Unavailable["HTTP 503"]
    DB -->|Tài khoản chưa tồn tại| Unknown["HTTP 404"]
    DB -->|Đủ số lần thắng| Reward["HTTP 200 · Phần thưởng"]
    DB -->|Trạng thái lượt chơi| Redis["Redis · Tra hoặc lưu HTML theo UUID, số đếm và mốc thắng"]
    Redis -->|Có phản hồi| Hit["HTTP 200 · HIT"]
    Redis -->|Chưa có phản hồi| Miss["HTTP 200 · MISS"]
    Redis -->|Lỗi Redis| Bypass["HTTP 200 · BYPASS"]
```

1. `index()` tạo tài khoản mới hoặc tra tài khoản theo cookie `id`. Hai phiên mới có UUID riêng. `HEAD /check` trả 405 trước khi đọc dữ liệu.
2. `record_play()` kiểm tra điều kiện 7 ngày ngay trong `UPDATE`. Khi một yêu cầu vừa ghi lượt thắng, yêu cầu khác trên cùng dòng có thể phải chờ khóa hoặc gặp điều kiện tính từ `last_win_at` mới. `SELECT` đọc `value` và `last_win_at` trong cùng giao dịch trước khi commit. Nếu MariaDB báo lỗi, ứng dụng trả 503.
3. `result_response()` chọn phản hồi dựa vào `value` và `last_win_at`. Redis giữ HTML của trạng thái đó trong 300 giây. Nếu mục cache hết hạn hoặc Redis gặp lỗi, hàm dựng lại phản hồi từ kết quả truy vấn. Nhánh trả thưởng bỏ qua Redis và đặt `Cache-Control: no-store`.
Lab bản vá chạy trong Compose project riêng, với mạng, volume và cổng loopback riêng. Compose gắn `app.py` và `init.sql` ở chế độ chỉ đọc. Schema của volume mới dùng InnoDB và lưu thời điểm thắng gần nhất theo UTC trong `last_win_at`.

Sau giao dịch MariaDB, ứng dụng gắn `X-Cached` với giá trị `HIT` hoặc `MISS` để cho biết HTML có được lấy từ Redis hay không. Khi cần xác định lượt thắng có tăng, đối chiếu giá trị `users.value` trước và sau trong bản ghi Docker. [Hướng dẫn dựng lab và chạy kiểm thử](../experiments/README.md) · [Kết quả kiểm thử bản vá trên Docker](../evidence/challenge-functional-tests/phase7-patched-docker.json)
