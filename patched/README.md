# Bản vá kiểm tra mã tài khoản

`account-input-validation.patch` áp dụng cho `app.py` của challenge ở commit `3379d4a7b36680764a34e7dc817cc3c94c244764`. Bản vá kiểm tra mã tài khoản trước khi chạy luồng xử lý lượt chơi. Mã hợp lệ là một UUID v4 ở dạng chuẩn chữ thường, đúng dạng ứng dụng tạo khi đăng ký. Đầu vào thiếu, sai định dạng hoặc lặp giá trị trả HTTP 400 trước khi truy cập cache hay cơ sở dữ liệu.

Đặt kiểm tra tại hook của Flask giúp mọi yêu cầu đi qua cùng một điểm kiểm tra trước các thành phần xử lý lượt chơi. Phản hồi 400 bỏ header `X-Cached` vì yêu cầu đã bị từ chối trước bước tra cache.

## Chạy kiểm thử hồi quy

Cần Git, Python 3.12 và checkout `lactf-archive` cục bộ chứa commit đối chiếu. Từ thư mục gốc của repo đồ án, chạy:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r patched/requirements-test.txt
.venv/bin/python -B -m pytest -p no:cacheprovider -q tests/regression/test_account_input.py
```

Bộ test mặc định đọc upstream ở `~/ctf-upstream/lactf-archive`. Nếu checkout ở nơi khác, đặt `CTF_UPSTREAM_REPO` thành đường dẫn gốc của checkout khi chạy pytest.

Bộ test lấy đúng phiên bản `app.py` vào thư mục tạm, áp dụng bản vá rồi gọi Flask test client trong tiến trình pytest. Dữ liệu tài khoản nằm trong SQLite in-memory và phản hồi được kiểm tra với cache trong bộ nhớ. Các ca lỗi xác nhận HTTP 400, bộ đếm giữ nguyên và không truy cập cache hay cơ sở dữ liệu. Các ca hợp lệ xác nhận tạo tài khoản, tính độc lập giữa hai tài khoản và bộ đếm chỉ tăng một lần khi mở lại cùng kết quả.

Kết quả này kiểm chứng hồi quy ở mức ứng dụng với dữ liệu giả. Bằng chứng tích hợp với MariaDB và Redis thực thuộc Phase 8.
