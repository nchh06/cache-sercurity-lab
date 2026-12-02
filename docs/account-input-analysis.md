# Phân tích kiểm tra đầu vào và header cache

Ca F03 trên commit upstream `3379d4a7b36680764a34e7dc817cc3c94c244764` kiểm tra hai kỳ vọng. Ứng dụng phải trả mã lỗi HTTP khi đầu vào thiếu hoặc sai định dạng, đồng thời giữ nguyên số lần thắng của tài khoản thử. [Bảng kết quả và ảnh theo từng ca](../evidence/challenge-functional-tests/summary.md#đối-chiếu-f03-trên-bản-gốc)

## Kết quả và căn cứ

**F03-A · Thiếu UUID.** Ứng dụng trả HTTP 400, báo thiếu UUID và gửi header `X-Cached: HIT`. Bộ đếm trong MariaDB giữ ở 4. Trong mã, `check()` trả 400 trước khi đặt `g.cache_hit`. Khi biến này chưa có, `add_cache_header()` gắn `HIT` theo nhánh mặc định. Ảnh ghi lại giá trị header do ứng dụng gửi. Cần trace ở Redis để biết phản hồi lỗi có được đọc, ghi hoặc phục vụ từ cache hay không. [Nhánh trả lỗi thiếu đầu vào](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L110-L113) · [Hook gắn header](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L132-L141)

**F03-B · UUID sai định dạng.** Ứng dụng trả HTTP 200 với nội dung `Invalid account ID`, header `X-Cached: MISS` và bộ đếm vẫn là 4. `check()` trả chuỗi báo lỗi mà không chỉ định mã HTTP. Phép thử riêng với Flask test client xác nhận Flask trả HTTP 200 trong trường hợp này. [Nhánh báo tài khoản không hợp lệ](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py#L121-L122)

## Điều kiện và giới hạn

Yêu cầu hợp lệ dùng để đối chiếu trả HTTP 200, hiển thị còn 96 lần thắng và có header `MISS`. Lần đọc MariaDB sau yêu cầu này và trước F03-A ghi nhận bộ đếm bằng 4. Dữ liệu hiện có thiếu số đọc trước yêu cầu hợp lệ nên chưa thể tính mức thay đổi của riêng yêu cầu đó. Redis được khởi động lại lúc 15:18:36 ngày 01/12/2026, sau yêu cầu đối chiếu và trước F03-A, F03-B. Vì vậy, ba ca có thể bắt đầu với trạng thái cache khác nhau. [Bản ghi runtime](../evidence/challenge-functional-tests/f03-original.txt)

Ba mốc đọc MariaDB xác nhận bộ đếm của tài khoản được theo dõi giữ nguyên. Các mốc này chỉ phản ánh dữ liệu đã đọc của tài khoản thử. Việc xác minh thao tác bên trong Redis hoặc trạng thái tài khoản khác cần bằng chứng riêng.

## Tác động và đối chiếu bản vá

Trong F03-B, client chỉ đọc mã HTTP có thể ghi nhận nhầm một yêu cầu lỗi là thành công. Trong F03-A, công cụ giám sát có thể đếm nhầm một lần cache hit nếu dùng trực tiếp header để thống kê. Bộ đếm của tài khoản thử không tăng trong ca này.

Bản vá kiểm tra đầu vào trả HTTP 400 trước khi xử lý lượt chơi và bỏ header cache khỏi phản hồi lỗi. Với yêu cầu hợp lệ, ứng dụng vẫn phải xử lý lượt và cập nhật bộ đếm theo quy tắc. [Bản vá kiểm tra đầu vào](../patched/account-input-validation.patch) · [Bộ kiểm thử hồi quy](../tests/regression/test_account_input.py)

Ngày 01/12/2026 lúc 15:51:27, lệnh `.venv/bin/python -B -m pytest -p no:cacheprovider -q` chạy đạt **8 ca**. Các ca lỗi trả HTTP 400, giữ nguyên bộ đếm và không gọi cache hoặc lớp truy cập dữ liệu. Lượt chạy dùng Flask test client, cache trong bộ nhớ và SQLite. Kiểm thử tích hợp với Redis và MariaDB thật thuộc E-08-01. [Log hồi quy](../evidence/challenge-functional-tests/f03-patched.txt)

<a name="nguyên-nhân-và-phương-án-xử-lý-ở-phase-7"></a>

## Nguyên nhân và cách thực thi thời gian chờ 7 ngày

Một lượt thắng phải mở ra thời gian chờ 7 ngày trước lần tăng bộ đếm tiếp theo. Log và ảnh của lượt kiểm chứng trên challenge gốc lại ghi nhận số lần thắng còn thiếu giảm liên tiếp ngay trong khoảng chờ mà ứng dụng hiển thị. F03 còn ghi nhận mã HTTP sai kỳ vọng và header `X-Cached` dễ gây hiểu nhầm. [Kết quả kiểm chứng thời gian chờ trên bản gốc](../evidence/challenge-solution/summary.md) · [Bằng chứng F03](../evidence/challenge-functional-tests/f03-original.txt)

Trong bản gốc, `make_cache_key()` gọi `normalize_uuid()` để tạo khóa Redis từ tham số `uuid`. MariaDB tra tài khoản bằng cách so khớp `users.id` với `user_uuid`. Redis và MariaDB vì vậy áp dụng hai cách nhận diện khác nhau. Khi cache miss, `check()` gọi `run_query()` để tăng `users.value` rồi gọi lại hàm này để đọc kết quả. Hai câu `UPDATE` và `SELECT` chạy riêng. Schema gốc có bộ đếm cho từng tài khoản nhưng thiếu thời điểm lần thắng gần nhất để câu lệnh cập nhật kiểm tra thời gian chờ. [Mã gốc ở commit đã chốt](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/app.py) · [Schema gốc](https://github.com/uclaacm/lactf-archive/blob/3379d4a7b36680764a34e7dc817cc3c94c244764/2025/web/cache-it-to-win-it/init.sql)

Mã nguồn còn cho thấy các rủi ro cần kiểm chứng riêng. Nếu nhiều yêu cầu cùng đi đến `UPDATE`, mỗi yêu cầu có thể tăng bộ đếm và câu `SELECT` của một yêu cầu có thể đọc kết quả do yêu cầu khác vừa ghi. Ứng dụng gốc thiếu nhánh dự phòng riêng khi Redis lỗi. Một phản hồi vẫn còn trong Redis cũng có thể che khuất lỗi MariaDB. Phép thử cập nhật đồng thời chạy trên bản vá. Các ca ngắt và khôi phục dịch vụ thật đã chạy trên bản vá trong đợt đánh giá thực nghiệm. [Kết quả thử gián đoạn dịch vụ](../experiments/README.md#tính-đúng-đắn-và-độ-tin-cậy)

| Phương án | Hiệu quả bảo mật | Độ phức tạp và thay đổi kiến trúc | Hiệu năng và mở rộng | Bảo trì và rủi ro còn lại |
|---|---|---|---|---|
| Xác thực và chuẩn hóa UUID | Từ chối UUID sai định dạng hoặc lặp tham số ngay ở lớp HTTP. | Thấp. Cookie và tham số dùng chung hàm kiểm tra. | Giảm truy cập Redis và MariaDB khi đầu vào lỗi. | Dễ kiểm thử điều kiện đầu vào. Nếu giữ luồng gốc, thời gian chờ vẫn phụ thuộc vòng đời cache. |
| Thống nhất định danh giữa Redis và MariaDB | Dùng cùng UUID chuẩn để truy vấn và tạo khóa cache. Mỗi trạng thái của tài khoản có khóa riêng. | Thấp đến vừa. Cần đổi cách tạo khóa và chuẩn hóa đầu vào truy vấn. | Khóa phải phân biệt được từng tài khoản và từng trạng thái của tài khoản đó. | Tập trung quy tắc định danh. Nếu cache vẫn quyết định lượt chơi, việc khóa hết hạn, bị xóa hoặc Redis gặp lỗi vẫn có thể ảnh hưởng thời gian chờ. |
| Giao quy tắc 7 ngày cho MariaDB | Điều kiện trong `UPDATE` giữ đúng số lượt khi Redis gián đoạn. Khóa dòng InnoDB xử lý các yêu cầu cùng cập nhật một tài khoản. | Vừa. Cần thêm mốc thời gian và gộp thao tác ghi, đọc vào một giao dịch. | Mỗi lượt hợp lệ cần MariaDB. Các yêu cầu cùng tài khoản có thể phải chờ khóa, còn tài khoản khác dùng dòng riêng. | MariaDB thực thi quy tắc tại một nơi. Dữ liệu cũ cần kế hoạch migration. Ứng dụng cần trả lỗi khi MariaDB gián đoạn. |

Bản vá kết hợp cả ba phương án vì mỗi phương án xử lý một phần của vấn đề. `canonical_id()` nhận đúng biểu diễn UUIDv4 viết thường, có dấu gạch nối. `check()` yêu cầu tham số `uuid` xuất hiện đúng một lần. Truy vấn và khóa Redis dùng cùng UUID đã kiểm tra. Trong `record_play()`, câu `UPDATE` chỉ tăng `value` và ghi `last_win_at` theo đồng hồ UTC của MariaDB nếu tài khoản chưa thắng lần nào hoặc lần thắng trước đã cách ít nhất 7 ngày. Câu `SELECT` đọc kết quả trên cùng kết nối trước khi commit. Điều kiện nằm ngay trong câu lệnh ghi giúp giảm nguy cơ hai yêu cầu cùng được tính trong một khoảng chờ. [Bản vá](../patched/backend-mitigation.patch) · [Luồng xử lý sau khi vá](challenge-architecture.md#luồng-xử-lý-sau-khi-vá)

Bản vá giữ cách truy cập bằng UUID và đường dẫn GET hiện có. Một cơ chế xác thực mới hoặc phương thức riêng cho thao tác ghi cần được đánh giá về khả năng tương thích. Trong lần đo trên hai lab độc lập, lượt đọc lại có độ trễ cao hơn trên bản vá. Mỗi lượt hợp lệ qua MariaDB trước khi đọc Redis. Các ca thử xác nhận bộ đếm giữ đúng khi Redis gián đoạn hoặc MariaDB hoạt động trở lại. [Phân tích thực nghiệm](../experiments/README.md#kết-quả-đối-chiếu) · [Kết quả kiểm thử bản vá](../evidence/challenge-functional-tests/phase7-patched-docker.json)
