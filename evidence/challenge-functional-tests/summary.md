# Kiểm thử chức năng challenge gốc

Hai lượt chạy ngày 01/12/2026 lúc 14:17:45 theo giờ Việt Nam. Project `cache-it-to-win-it` dùng mã gốc commit `3379d4a7b36680764a34e7dc817cc3c94c244764`. Docker CLI và Engine là 29.10.1, Compose là 5.8.1. Tại thời điểm kiểm tra, cả web, MariaDB và Redis đều đang chạy.

Mỗi lượt mở hai phiên mới, gọi là A và B. Trong phiên A, mở lại trang chủ, chọn liên kết kiểm tra lượt chơi rồi mở lại liên kết đó. Sau đó chọn liên kết của B trong phiên B. Bài kiểm tra dùng liên kết do giao diện trả về và ghi mã HTTP, trạng thái cache cùng số lần thắng còn lại.

| Ca | Kỳ vọng | Kết quả | Trạng thái |
|---|---|---|---|
| F01 · Tạo tài khoản | Hai phiên mới nhận hai tài khoản khác nhau. Mở lại trang chủ trong phiên A vẫn nhận diện đúng tài khoản A. | Các lần đọc trang chủ trả HTTP 200. Hai tài khoản khác nhau và phiên A giữ nguyên tài khoản khi mở lại trang. | Đạt |
| F02 · Lượt chơi hợp lệ | Lần đầu của A báo thắng, còn 99 lần thắng và lưu phản hồi. Mở lại ngay dùng phản hồi đã lưu. | Cả hai lần trả HTTP 200 và báo còn 99 lần thắng. `X-Cached` lần lượt là `MISS` và `HIT`. | Đạt |
| F03 · Đầu vào thiếu hoặc sai định dạng | Ứng dụng trả mã lỗi HTTP, thông báo lỗi đầu vào và giữ nguyên bộ đếm. | A trả HTTP 400. B trả HTTP 200 kèm thông báo lỗi. Bộ đếm giữ nguyên ở 4 trong cả hai ca. | **Không đạt** · F03-B trả HTTP 200. |
| F04 · Hai tài khoản độc lập | Sau thao tác của A, lượt đầu của B vẫn được xử lý riêng và hiển thị còn 99 lần thắng. | B nhận HTTP 200 và `X-Cached: MISS`. Kết quả của B giống lượt đầu hợp lệ của một tài khoản mới. | Đạt |

[Đầu ra của hai lượt](observations.jsonl) · [Luồng xử lý đối chiếu từ mã nguồn](../../docs/challenge-architecture.md)

Kết quả F02 và F04 dựa trên phản hồi HTTP. Chưa quan sát trực tiếp bản ghi MariaDB hoặc thời gian sống còn lại của mục Redis.

## Quan sát trực tiếp Redis trong lượt hợp lệ

Ở một lượt kiểm tra riêng trên challenge gốc, lần mở đầu tiên trả HTTP 200 và `X-Cached: MISS`. Số `keyspace_misses` trong Redis tăng từ 1 lên 2. Khi mở lại trong cùng phiên, HTTP 200 đi cùng `X-Cached: HIT` và `keyspace_hits` tăng từ 0 lên 1. Cả hai phản hồi đều hiển thị còn 99 lần thắng. Số liệu được đọc từ cùng tiến trình Redis trước và sau hai yêu cầu. [Ba mốc đo Redis](redis-observations.txt)

## Đối chiếu F03 trên bản gốc

| Ca | HTTP | Nội dung phản hồi | Header `X-Cached` | Bộ đếm MariaDB | Trạng thái | Ảnh HTTP |
|---|---|---|---|---|---|---|
| Request hợp lệ | 200 | Báo thắng, còn 96 lần thắng | `MISS` | Trước chưa có ảnh. Mốc đọc sau request và trước A là 4. | Ca đối chiếu | [Header](../challenge-smoke-test/f03-baseline-headers.png) · [Phản hồi](../challenge-smoke-test/f03-baseline-response.png) |
| F03-A · Thiếu UUID | 400 | `UUID parameter is required` | `HIT` | 4 → 4 | **Đạt** về HTTP và bộ đếm. Header cần phân tích riêng. | [Header](../challenge-smoke-test/f03-a-headers.png) · [Phản hồi](../challenge-smoke-test/f03-a-response.png) |
| F03-B · UUID sai định dạng | 200 | `Invalid account ID` | `MISS` | 4 → 4, dùng lần đọc sau A làm mốc trước B | **Không đạt** về mã HTTP. | [Header](../challenge-smoke-test/f03-b-headers.png) · [Phản hồi](../challenge-smoke-test/f03-b-response.png) |

Ảnh MariaDB ghi nhận bộ đếm bằng 4 ở cả ba mốc. [Trước A](f03-db-before.png) · [Sau A](f03-db-after-a.png) · [Sau B](f03-db-after-b.png)

Redis đã được khởi động lại lúc 15:18:36 ngày 01/12/2026, sau request đối chiếu và trước hai ca lỗi. Các giá trị `HIT` và `MISS` là header do ứng dụng gửi. Ảnh hiện có không xác nhận thao tác đọc hoặc ghi Redis của từng request. [Bản ghi F03](f03-original.txt)

### Nhận định từ mã và bằng chứng

- Với A, hook phản hồi của bản gốc có nhánh mặc định gắn `HIT` khi thiếu dấu hiệu theo dõi xử lý. Đây là một cách giải thích phù hợp với ảnh. Chưa có trace để kết luận phản hồi lỗi đã được lưu hoặc phục vụ từ Redis. [Hook phản hồi ở commit gốc](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L132-L141)
- Với B, nội dung báo lỗi đi cùng HTTP 200. Client chỉ đọc status có thể phân loại kết quả này là thành công. Cả hai ca lỗi giữ bộ đếm quan sát được ở 4. Bằng chứng hiện có chưa cho thấy thay đổi ngoài tài khoản thử hoặc tác động bảo mật khác.

[Phân tích Phase 5 và đối chiếu với bản vá](../../docs/account-input-analysis.md)

[Bản vá kiểm tra đầu vào](../../patched/account-input-validation.patch) đã đạt 8 kiểm thử trên Flask test client với dữ liệu giả. [Log hồi quy bản vá](f03-patched.txt)
