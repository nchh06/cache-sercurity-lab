# Kiểm thử chức năng challenge gốc

Hai lượt kiểm thử tại mốc 14:17:45 ngày 01/12/2026 theo giờ Việt Nam dùng project `cache-it-to-win-it` và commit gốc `3379d4a7b36680764a34e7dc817cc3c94c244764`. Docker CLI và Engine cùng dùng phiên bản 29.10.1, còn Compose dùng 5.8.1. Khi kiểm tra, web, MariaDB và Redis đều đang chạy.

Mỗi lượt dùng hai phiên mới, A và B. Phiên A mở lại trang chủ rồi truy cập liên kết chơi hai lần. Sau đó, phiên B mở liên kết của tài khoản B. Cả hai phiên dùng liên kết do trang chủ tạo. Bản ghi lưu mã HTTP, trạng thái cache và số lần thắng còn thiếu.

| Ca | Kỳ vọng | Kết quả | Trạng thái |
|---|---|---|---|
| F01 · Tạo tài khoản | Hai phiên mới nhận hai tài khoản khác nhau. Mở lại trang chủ trong phiên A vẫn nhận diện đúng tài khoản A. | Các lần đọc trang chủ trả HTTP 200. Hai tài khoản khác nhau và phiên A giữ nguyên tài khoản khi mở lại trang. | Đạt |
| F02 · Lượt chơi hợp lệ | Lần đầu của A báo thắng, còn 99 lần thắng và lưu phản hồi. Mở lại ngay dùng phản hồi đã lưu. | Cả hai lần trả HTTP 200 và báo còn 99 lần thắng. `X-Cached` lần lượt là `MISS` và `HIT`. | Đạt |
| F03 · Đầu vào thiếu hoặc sai định dạng | Ứng dụng trả mã lỗi HTTP kèm thông báo về đầu vào, đồng thời giữ nguyên bộ đếm. | A trả HTTP 400. B trả HTTP 200 kèm thông báo lỗi. Bộ đếm giữ nguyên ở 4 trong cả hai ca. | **Không đạt** · F03-B trả HTTP 200. |
| F04 · Hai tài khoản độc lập | Sau thao tác của A, lượt đầu của B vẫn được xử lý riêng và hiển thị còn 99 lần thắng. | B nhận HTTP 200 và `X-Cached: MISS`. Kết quả của B giống lượt đầu hợp lệ của một tài khoản mới. | Đạt |

[Đầu ra của hai lượt](observations.jsonl) · [Luồng xử lý đối chiếu từ mã nguồn](../../docs/challenge-architecture.md)

Ở hai lượt này, F02 và F04 chỉ ghi phản hồi HTTP. Bản ghi MariaDB và TTL còn lại của mục Redis chưa được đo trực tiếp.

## Quan sát trực tiếp Redis trong lượt hợp lệ

Một lượt kiểm tra riêng trên challenge gốc đọc bộ đếm từ cùng tiến trình Redis trước và sau hai yêu cầu. Lần mở đầu trả HTTP 200 với `X-Cached: MISS`, đồng thời `keyspace_misses` tăng từ 1 lên 2. Khi mở lại trong cùng phiên, ứng dụng trả HTTP 200 với `X-Cached: HIT` và `keyspace_hits` tăng từ 0 lên 1. Cả hai phản hồi hiển thị còn 99 lần thắng. [Ba mốc đo Redis](redis-observations.txt)

## Đối chiếu F03 trên bản gốc

| Ca | HTTP | Nội dung phản hồi | Header `X-Cached` | Bộ đếm MariaDB | Trạng thái | Ảnh HTTP |
|---|---|---|---|---|---|---|
| Request hợp lệ | 200 | Báo thắng, còn 96 lần thắng | `MISS` | Chưa có ảnh trước yêu cầu. Lần đọc sau yêu cầu và trước A ghi nhận 4. | Ca đối chiếu | [Header](../challenge-smoke-test/f03-baseline-headers.png) · [Phản hồi](../challenge-smoke-test/f03-baseline-response.png) |
| F03-A · Thiếu UUID | 400 | `UUID parameter is required` | `HIT` | 4 → 4 | **Đạt** về HTTP và bộ đếm. Header cần phân tích riêng. | [Header](../challenge-smoke-test/f03-a-headers.png) · [Phản hồi](../challenge-smoke-test/f03-a-response.png) |
| F03-B · UUID sai định dạng | 200 | `Invalid account ID` | `MISS` | 4 → 4, dùng lần đọc sau A làm mốc trước B | **Không đạt** về mã HTTP. | [Header](../challenge-smoke-test/f03-b-headers.png) · [Phản hồi](../challenge-smoke-test/f03-b-response.png) |

Ảnh MariaDB ghi nhận bộ đếm bằng 4 ở cả ba mốc. [Trước A](f03-db-before.png) · [Sau A](f03-db-after-a.png) · [Sau B](f03-db-after-b.png)

Redis đã được khởi động lại lúc 15:18:36 ngày 01/12/2026, sau yêu cầu đối chiếu và trước hai ca lỗi. Ảnh ghi lại giá trị `HIT` và `MISS` trong header ứng dụng gửi. Cần dữ liệu Redis của từng yêu cầu để xác định thao tác đọc hoặc ghi thực tế. [Bản ghi F03](f03-original.txt)

### Nhận định từ mã và bằng chứng

Ở F03-A, `add_cache_header()` gắn `HIT` khi `g.cache_hit` chưa được đặt. Nhánh mặc định này giải thích được giá trị header trong ảnh. Chưa có trace để xác nhận ứng dụng đã lưu phản hồi lỗi vào Redis hay lấy phản hồi đó từ Redis. [Hook phản hồi ở commit gốc](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L132-L141)

Ở F03-B, client chỉ đọc mã HTTP có thể coi phản hồi 200 là thành công dù nội dung báo lỗi. Cả hai ca giữ bộ đếm tài khoản thử ở 4. Bằng chứng hiện có chỉ theo dõi tài khoản này và chưa xác nhận tác động bảo mật khác.

[Phân tích lỗi kiểm tra đầu vào và đối chiếu với bản vá](../../docs/account-input-analysis.md)

[Bản vá kiểm tra đầu vào](../../patched/account-input-validation.patch) đã đạt 8 kiểm thử trên Flask test client với dữ liệu giả. [Log hồi quy bản vá](f03-patched.txt)
