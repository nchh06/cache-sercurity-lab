# Phân tích kiểm tra đầu vào và header cache

Phân tích dựa trên F03 ở commit upstream `3379d4a7b36680764a34e7dc817cc3c94c244764`. Kỳ vọng là ứng dụng trả mã lỗi HTTP cho đầu vào không hợp lệ và giữ nguyên số lần thắng của tài khoản thử. [Bảng kết quả và ảnh theo từng ca](../evidence/challenge-functional-tests/summary.md#đối-chiếu-f03-trên-bản-gốc)

## Kết quả và căn cứ

| Ca | Quan sát trực tiếp | Điều xác nhận được từ mã |
|---|---|---|
| F03-A · Thiếu UUID | HTTP 400, nội dung báo thiếu UUID, header `X-Cached: HIT`. Số đọc MariaDB giữ ở 4. | Nhánh từ chối trong hàm xử lý trả 400 trước khi đặt dấu hiệu theo dõi xử lý. Hook phản hồi gắn `HIT` theo mặc định khi thiếu dấu hiệu đó. |
| F03-B · UUID sai định dạng | HTTP 200, nội dung `Invalid account ID`, header `X-Cached: MISS`. Số đọc MariaDB giữ ở 4. | Nhánh báo tài khoản không hợp lệ trả chuỗi mà không chỉ định mã lỗi. Một phép thử độc lập với Flask test client xác nhận trả chuỗi theo cách này cho HTTP 200. |

[Nhánh trả lỗi thiếu đầu vào](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L110-L113) · [Nhánh báo tài khoản không hợp lệ](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L121-L122) · [Hook gắn header](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L132-L141)

## Điều kiện và giới hạn

Request hợp lệ dùng để đối chiếu trả HTTP 200, hiện còn 96 lần thắng và có header `MISS`. Mốc đọc MariaDB sau request này và trước A là 4. Chưa có số đọc trước request hợp lệ để đo mức thay đổi của riêng request đó. Redis được khởi động lại lúc 15:18:36 ngày 01/12/2026 theo giờ Việt Nam, sau request đối chiếu và trước A, B. Do thời điểm chạy khác nhau, tài liệu không giả định Redis có cùng trạng thái ban đầu ở cả ba ca. [Bản ghi runtime](../evidence/challenge-functional-tests/f03-original.txt)

Nhánh mặc định trong hook phù hợp với header `HIT` quan sát ở A. Header chỉ thể hiện giá trị ứng dụng gửi. Qua ảnh hiện có, chưa xác nhận Redis đã đọc, ghi hay phục vụ chính phản hồi đó. Số đọc MariaDB cho thấy bộ đếm của tài khoản được theo dõi giữ nguyên tại ba mốc. Dữ liệu này không mô tả các thao tác bên trong cache hoặc trạng thái của tài khoản khác.

## Tác động và đối chiếu bản vá

- **Mã HTTP.** Ca B gửi tín hiệu thành công ở mức HTTP trong khi nội dung báo lỗi. Client hoặc số liệu giám sát chỉ dựa vào mã HTTP có thể phân loại sai.
- **Header cache.** Header mặc định ở ca A có thể làm sai thống kê cache hit nếu hệ thống giám sát dùng nó như bằng chứng trực tiếp. Ca này không cho thấy bộ đếm tăng.
- **Quy tắc phòng thủ.** Bản vá từ chối đầu vào lỗi bằng HTTP 400 trước khi xử lý lượt chơi và bỏ header cache của phản hồi bị từ chối. Yêu cầu hợp lệ vẫn phải được xử lý và cập nhật bộ đếm đúng.

[Bản vá kiểm tra đầu vào](../patched/account-input-validation.patch) · [Bộ kiểm thử hồi quy](../tests/regression/test_account_input.py)

Ngày 01/12/2026 lúc 15:51:27, chạy lại bộ kiểm thử bằng `.venv/bin/python -B -m pytest -p no:cacheprovider -q`. **8 ca đạt**. Các ca lỗi trả HTTP 400, giữ nguyên bộ đếm và không gọi lớp cache hoặc lớp dữ liệu. Kết quả này dùng Flask test client với cache trong bộ nhớ và SQLite. E-08-01 còn phần kiểm thử tích hợp với Redis và MariaDB thực. [Log hồi quy](../evidence/challenge-functional-tests/f03-patched.txt)
