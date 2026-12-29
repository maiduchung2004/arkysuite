# Auto Arena

Auto Arena đang phát triển. Đợt PC này hỗ trợ chế độ **NPC** (NPC Challenge) và **Người chơi** (Opponents) trên Steam / STOVE và BlueStacks 5. Chọn chế độ trong Auto Arena, mở tab tương ứng trong Epic Seven, đặt giới hạn rồi bấm **Bắt đầu**.

- **NPC:** chạy ở tab NPC Challenge (luôn đánh ô thứ 3) và tự bật Auto khi vào trận.
- **Người chơi:** chọn ngẫu nhiên trong các ô còn hợp lệ thuộc các ô đã chọn (đánh số 1 đến 3, từ trên xuống dưới), bỏ qua đối thủ đã thua, tự làm mới khi thắng và chỉ bấm Refresh khi đã xác minh miễn phí.

Để trống số trận hoặc số phút nếu không muốn giới hạn. **Dừng sau khi thua (trận)** chỉ tính các trận thua liên tiếp trong chế độ Người chơi. Để trống để bỏ giới hạn này.

Bật **Đánh nhanh** để dùng các lượt Đánh nhanh có sẵn trước. Khi hết lượt, công cụ chuyển sang đánh thường cho đến khi đủ **Số trận** hoặc gặp điều kiện dừng khác. Mua cờ bằng Skystone mặc định tắt. Mỗi gói 5 cờ giá 30 Skystone. **Cờ tối đa** mặc định là 5. Chi phí bên trái ô nhập cập nhật khi gõ. Khi rời ô hoặc bấm **Bắt đầu**, số cờ được làm tròn xuống bội số của 5 (nhập 12 thành 10 cờ, giá 60 Skystone). Nhập 0 để không mua. **Bật mua và để trống giới hạn có thể tiêu hết Skystone.**

Bấm **Esc** hoặc **Dừng** để dừng lượt chạy. Xem kết quả trong tab Nhật ký và Lịch sử.

Để chạy từ mã nguồn, mở `run.bat` trong thư mục tool. Chạy `python tests/run_tests.py` trong môi trường Python của tool để kiểm thử. Chỉ lưu ảnh calib trên máy.

[English](../README.md)
