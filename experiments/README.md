# Đánh giá thực nghiệm bản gốc và bản vá

Phép đối chiếu đo hành vi của cùng một lượt chơi trên bản gốc và bản vá giới hạn lượt chơi 7 ngày. Các ca kiểm tra đầu vào, thời gian chờ và lỗi dịch vụ chạy trên bản vá. Để đối chiếu với lỗi đã ghi nhận trên bản gốc, dùng kết quả lịch sử và nêu rõ điều kiện khác nhau. [Mã bản vá](../patched/backend-mitigation.patch) · [F03 trên bản gốc](../evidence/challenge-functional-tests/summary.md#đối-chiếu-f03-trên-bản-gốc) · [Kết quả kiểm chứng thời gian chờ trên bản gốc](../evidence/challenge-solution/summary.md)


## Cách đo và tiêu chí

- **Luồng chức năng.** F01 kiểm tra hai phiên mới và việc nhận lại tài khoản ở trang chủ. F02 kiểm tra lần chơi đầu và lần mở lại. F04 đọc bộ đếm của tài khoản B trước và sau khi A chơi. Ca trả thưởng tạo tài khoản thử, khởi tạo bộ đếm ở 99 rồi gửi một yêu cầu hợp lệ. Báo cáo chỉ lưu việc nội dung có khớp phần thưởng giả hay không.
- **Hồi quy trên bản vá.** F03 kiểm tra UUID thiếu, sai định dạng hoặc không ở dạng chuẩn. Bài kiểm thử dùng Flask test client kiểm tra thêm việc từ chối trước khi truy cập cache hoặc database. Ca thời gian chờ đặt `last_win_at` lùi 7 ngày trên một tài khoản thử. Ca đồng thời gửi sáu yêu cầu hợp lệ trên một tài khoản mới và đọc bộ đếm bằng MariaDB.
- **Độ tin cậy.** Ca TTL đọc `PTTL` của khóa do lượt thử tạo, rút TTL của riêng khóa đó xuống 100 ms rồi xác nhận khóa đã hết hạn trước lần đọc lại. Hai ca phục hồi dừng lần lượt Redis và MariaDB trong project bản vá. Sau mỗi lần, script khởi động lại dịch vụ, chờ healthcheck rồi gửi yêu cầu hợp lệ và đọc bộ đếm.
- **Hiệu năng.** Mỗi bản có 3 lượt khởi động và 60 mẫu cho mỗi trạng thái cache. Mỗi mẫu dùng tài khoản mới. Hai yêu cầu lần lượt đo lần chơi đầu (`MISS`) và đọc lại ngay (`HIT`). Script đo từ lúc gọi HTTP tới lúc đọc xong phản hồi, bỏ thời gian tạo tài khoản và truy vấn quan sát. Các yêu cầu chạy tuần tự. Thứ tự bản gốc và bản vá đổi sau mỗi vòng để giảm ảnh hưởng của trình tự đo.
- **Thống kê.** Tỷ lệ lỗi tính từ mọi yêu cầu đo đã gửi. Thời gian trung bình, median và P95 chỉ dùng các phản hồi HTTP 200. P95 dùng phương pháp nearest rank với tối thiểu 50 mẫu thành công. Tỷ lệ HIT/MISS dựa trên header `X-Cached`. Một phản hồi lỗi có thể khiến lần đo `warm` cùng vòng thiếu điều kiện, vì vậy cần kiểm tra số mẫu thực tế bên cạnh tỷ lệ lỗi.

Script tái sử dụng `HttpSession` và hai kịch bản `cache-reuse`, `input-rejection` của Cache Security Tester. Việc đọc MariaDB và Redis nằm ở mã thực nghiệm của challenge. `results.json` lưu cấu hình, điều kiện ban đầu, kết quả từng ca và số liệu gộp. `requests.csv` lưu từng mẫu HTTP. `cases.csv` lưu phiên bản, tầng đo, thời điểm, kỳ vọng và quan sát. Các trường kỳ vọng và quan sát chứa JSON. Script giữ trạng thái `NOT_EVALUATED` của CLI trong dữ liệu nguồn. Khi tổng hợp, ca thiếu điều kiện được tính vào `SKIP`. Lỗi kết nối hoặc lỗi chuẩn bị fixture được tính vào `ERROR`.

## Kết quả đối chiếu

Lượt đo chạy từ 18:42:27 đến 18:42:57 ngày 02/12/2026 theo giờ Việt Nam. Hai lab dùng Docker Engine 29.10.1, Compose 5.8.1 và cùng ba image. Docker báo 20 CPU và 16.462.315.520 byte RAM cho host. Báo cáo ghi 19 kết quả `PASS`, 0 `FAIL`, 0 `SKIP` và 0 `ERROR`. Cả hai lab bắt đầu với 0 tài khoản và 0 khóa Redis. Bộ pytest chạy riêng đạt 90 ca và bỏ qua một module của CLI cũ. [Báo cáo JSON](../evidence/backend-comparison/results.json) · [Bảng ca CSV](../evidence/backend-comparison/cases.csv) · [Log Docker](../evidence/backend-comparison/docker-run.txt) · [Log pytest](../evidence/backend-comparison/pytest.txt)

### Tính đúng đắn và độ tin cậy

| Nội dung | Bản gốc | Bản vá |
|---|---|---|
| F01, F02, F04 và phần thưởng | Cùng điều kiện và cùng tầng đo. Hai phiên nhận tài khoản riêng, F02 đi qua 0 → 1 → 1, tài khoản B chỉ tăng khi đến lượt mình. Ca phần thưởng thử ghi 99 → 100. | Cùng kết quả với bản gốc. |
| F03 | Bằng chứng lịch sử. Thiếu UUID trả 400, sai định dạng trả 200 kèm thông báo lỗi. Bộ đếm quan sát giữ ở 4. | Thiếu UUID, sai định dạng và UUID không chuẩn đều trả 400, phản hồi không có `X-Cached` và bộ đếm giữ ở 0. |
| Thời gian chờ và cập nhật đồng thời | Bằng chứng lịch sử cho thấy có nhiều lượt thắng trong thời gian chờ hiển thị. | Với dữ liệu thử ở mốc chờ, bộ đếm đi qua 1 → 2 → 2. Sáu yêu cầu gửi cùng đợt trên một tài khoản mới đều trả 200 và bộ đếm chỉ tăng 0 → 1. |
| TTL và lỗi dịch vụ | Chưa có phép đo tương đương cho ngắt, phục hồi dịch vụ. | `PTTL` ban đầu là 299.830 ms. Sau khi khóa hết hạn trong ca thử, HTTP vẫn trả 200 với `MISS` và bộ đếm giữ ở 1. Khi Redis dừng và hoạt động lại, HTTP vẫn trả 200, header đổi từ `HIT` sang `BYPASS` rồi `MISS`. Khi MariaDB dừng, HTTP trả 503 dù Redis còn phản hồi cũ. Sau khi MariaDB hoạt động lại, HTTP trả 200 và bộ đếm vẫn ở 1. |

Trên bản vá, `record_play()` dùng cùng câu `UPDATE` để kiểm tra `last_win_at` và ghi lượt thắng. Redis hết hạn hoặc gián đoạn có thể làm ứng dụng tạo lại HTML nhưng số lần thắng vẫn theo giá trị MariaDB. Ca ngắt MariaDB cho thấy `check()` trả lỗi khi không đọc được trạng thái, kể cả khi Redis còn bản HTML. Bằng chứng lịch sử của F03 và thời gian chờ dùng điều kiện khác lượt hiện tại. Phần đối chiếu hai kết quả này chỉ mô tả hành vi quan sát, không dùng để tính chênh lệch định lượng. [Phân tích bản vá](../docs/account-input-analysis.md#nguyên-nhân-và-cách-thực-thi-thời-gian-chờ-7-ngày) · [Bằng chứng F03 trên bản gốc](../evidence/challenge-functional-tests/summary.md#đối-chiếu-f03-trên-bản-gốc) · [Bằng chứng thời gian chờ trên bản gốc](../evidence/challenge-solution/summary.md)

### Độ trễ HTTP

| Backend | Trạng thái | Mẫu | Trung bình (ms) | Median (ms) | P95 (ms) | Lỗi | HIT / MISS |
|---|---|---:|---:|---:|---:|---:|---:|
| Bản gốc | Lượt đầu | 60 | 3,638 | 3,703 | 4,372 | 0% | 0 / 60 |
| Bản vá | Lượt đầu | 60 | 3,190 | 3,210 | 3,658 | 0% | 0 / 60 |
| Bản gốc | Đọc lại | 60 | 1,087 | 1,122 | 1,335 | 0% | 60 / 0 |
| Bản vá | Đọc lại | 60 | 1,912 | 1,951 | 2,463 | 0% | 60 / 0 |

Ở lần đọc lại, median của bản vá tăng **0,829 ms**, tương đương **73,9%** trong lần đo này. Bản gốc có thể trả HTML trực tiếp từ Redis, còn bản vá kiểm tra MariaDB trước khi lấy HTML. Thiết kế đó giữ quy tắc 7 ngày ngay cả khi Redis lỗi, với chi phí thêm một giao dịch ở đường đọc lại. Ở lượt đầu, median giảm **0,493 ms**. Bản gốc gọi `run_query()` riêng cho `UPDATE` và `SELECT`, còn bản vá dùng cùng kết nối và cùng giao dịch. Đây là một giải thích có thể kiểm tra, vì phép đo hiện tại chỉ ghi độ trễ HTTP và chưa đo thời gian riêng của các câu SQL. [240 mẫu HTTP](../evidence/backend-comparison/requests.csv)

Các số đo đại diện cho yêu cầu tuần tự trên một host, với hai lab chạy cùng lúc và mỗi nhóm có 60 mẫu. Kết quả P95 mô tả nhóm mẫu này. Cần thêm lần đo trên host khác hoặc tải có mức đồng thời xác định để đánh giá mức biến thiên và khả năng chịu tải. Ca TTL dùng khóa hết hạn sớm có chủ đích. Ca phục hồi quan sát một lần gián đoạn của mỗi dịch vụ. Kết quả xác nhận các tình huống đã thử và vẫn để ngỏ hành vi ở tải, cấu hình hoặc cách gián đoạn khác.
