# Lab minh họa thời gian sống của cache (TTL)

Bài thực hành độc lập dùng một bản ghi giả có số lượt bằng 3. Tiến trình web đọc bản ghi từ SQLite trong bộ nhớ và lưu số lượt vào Redis trong 3 giây. Docker Compose tạo mạng nội bộ và các dịch vụ giao tiếp trong mạng đó. Bài kiểm tra gọi HTTP từ container cùng mạng.

## Chạy kiểm tra

Cần Docker Engine và Docker Compose. Lần build đầu cần tải thư viện Redis cho Python. Từ thư mục gốc của repo, dùng tên Compose project riêng cho lần chạy:

```sh
docker compose -f lab/cache-ttl-demo/compose.yaml -p cache-ttl-demo-a config --quiet
docker compose -f lab/cache-ttl-demo/compose.yaml -p cache-ttl-demo-a build web
docker compose -f lab/cache-ttl-demo/compose.yaml -p cache-ttl-demo-a up -d --wait --wait-timeout 40
docker compose -f lab/cache-ttl-demo/compose.yaml -p cache-ttl-demo-a ps
docker compose -f lab/cache-ttl-demo/compose.yaml -p cache-ttl-demo-a run --rm --no-deps verify
docker compose -f lab/cache-ttl-demo/compose.yaml -p cache-ttl-demo-a down
```

Chạy kiểm tra ngay sau khi khởi động môi trường sạch. Đầu ra mong đợi:

```text
First read: {'count': 3, 'source': 'database'}
Cache hit: {'count': 3, 'source': 'cache'}
After TTL: {'count': 3, 'source': 'database'}
```

Để kiểm tra lần hai, dùng một tên project mới, chẳng hạn `cache-ttl-demo-b`. Mỗi project có Redis riêng. SQLite tạo lại bản ghi mẫu mỗi khi tiến trình web mới khởi động. Nếu kiểm tra thất bại, xem `docker compose ... logs web cache` với cùng file và tên project trước khi chạy `down`.
