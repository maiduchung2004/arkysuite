# Auto Arena

Auto Arena hỗ trợ chế độ **NPC** (NPC Challenge) và **Người chơi** (Opponents) trên Steam / STOVE và BlueStacks 5. Công cụ đã thử với BlueStacks 5, chưa chạy thật trên Steam / STOVE. Chọn chế độ trong Auto Arena, mở tab tương ứng trong Epic Seven, đặt giới hạn rồi bấm **Bắt đầu**. Trên BlueStacks, độ phân giải nằm ngang nào từ 960 × 540 trở lên cũng dùng được; 1920 × 1080 hoặc 1280 × 720 vẫn là lựa chọn tốt.

- **NPC:** chạy ở tab NPC Challenge (luôn đánh ô thứ 3) và tự bật Auto khi vào trận.
- **Người chơi:** chọn ngẫu nhiên trong các ô còn hợp lệ thuộc các ô đã chọn (đánh số 1 đến 3, từ trên xuống dưới), bỏ qua đối thủ đã thua, tự làm mới khi thắng, hỗ trợ tuỳ chọn lọc tướng đối thủ (Chọn hoặc Né tối đa 4 tướng theo số trận khớp và Giữ chuỗi thắng), và dùng Refresh miễn phí hoặc tuỳ chọn Refresh Gold / thời gian hồi.

Để trống số trận hoặc số phút nếu không muốn giới hạn. **Dừng sau khi thua (trận)** chỉ tính các trận thua liên tiếp trong chế độ Người chơi. Để trống để bỏ giới hạn này.

Bật **Đánh nhanh** để dùng các lượt Đánh nhanh có sẵn trước. Khi hết lượt, công cụ chuyển sang đánh thường cho đến khi đủ **Số trận** hoặc gặp điều kiện dừng khác. **Mua cờ** mặc định tắt. Mỗi gói 5 cờ giá 100 Friendship Points khi game còn cho mua (1 lần mỗi ngày), sau đó giá 30 Skystone. **Cờ tối đa** tính cả hai loại và mặc định là 5. Số Skystone cao nhất có thể tốn hiện bên trái ô nhập và cập nhật khi gõ. Khi rời ô hoặc bấm **Bắt đầu**, số cờ được làm tròn xuống bội số của 5 (nhập 12 thành 10 cờ, tối đa 60 Skystone). Nhập 0 để không mua. **Bật mua và để trống giới hạn có thể tiêu hết Skystone.**

Bấm **Esc** hoặc **Dừng** để dừng lượt chạy. Xem kết quả trong tab Nhật ký và Lịch sử. Trong *Lịch sử*, chọn một dòng để bấm **Báo lỗi**, hoặc xoá các dòng bằng **Xoá** (phím Delete hoặc chuột phải), **Xoá tất cả** (hỏi trước) và **Hoàn tác** (Ctrl+Z). Log và ảnh chụp vẫn được giữ lại; xoá tắt khi tool đang chạy. **Mở thư mục dữ liệu** mở thư mục của tool.

Để chạy từ mã nguồn, mở `run.bat` trong thư mục tool. Chạy `python tests/run_tests.py` trong môi trường Python của tool để kiểm thử. Chỉ lưu ảnh calib trên máy.

[English](../README.md)
