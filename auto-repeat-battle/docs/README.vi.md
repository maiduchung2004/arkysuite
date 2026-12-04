# Auto Repeat Battle

[English](../README.md) | **Tiếng Việt**

Đánh lặp một bàn trong Epic Seven (bản Steam) cho các nhiệm vụ Specialty Change, ví dụ "Eliminate 350 Wild Plants".
Tool chụp màn hình và click ngầm vào cửa sổ game: cửa sổ game có thể bị che, chuột thật vẫn dùng được.

## Cách dùng
1. Mở bàn cần đánh: màn thông tin bàn (nút **Ready** xanh), màn xếp đội (nút **Start**, bật **AUTO**) hoặc màn
   **Try again** sau một trận. Từ màn thông tin bàn, tool tự bấm Ready → chờ tải supporter → Select Team.
2. Chạy `run.bat`. Lần đầu tool tự tạo `.venv`, cần mạng.
3. Nhập số trận. Nếu muốn, tick **Hết Energy thì mua bằng Leif** và đặt số Leif tối đa (0 = không giới hạn).
   Ô **Dừng sau (phút)** (để trống = không giới hạn): hết giờ thì tool đánh xong trận đang dở rồi dừng, không bấm Start nữa.
4. Bấm **Bắt đầu**. Dừng bằng nút **Dừng** hoặc phím **F8**. Nút **Tạm dừng** (⏸ trên thanh theo dõi): tool đánh
   xong trận đang dở rồi dừng ở màn giữa hai trận; có thể dùng game, đưa game về lại màn bàn đánh rồi bấm **Chạy tiếp**.
   Thời gian tạm dừng không tính vào thời gian chạy và giới hạn phút.
   Cửa sổ game bị thu nhỏ giữa chừng: tool chờ (trạng thái **Chờ: game đang thu nhỏ**), mở lại game thì tự chạy tiếp.
   Không được thu nhỏ game thì cứ để cửa sổ khác che lên: tool chụp và bấm ngầm.

Giao diện song ngữ: mặc định **English**, chọn **Tiếng Việt** ở ô trên cùng bên phải. Nút ☾/☀ đổi nền Sáng/Tối.
Mỗi lần chạy có file log `logs\run_<ngày>_<giờ>.log`; tab **Lịch sử** liệt kê các lần chạy (`logs\history.csv`).

- **Cửa sổ game**: chọn 1 trong 5 cỡ (960×540 … 1920×1080) rồi bấm **Áp dụng**. Khi bấm Bắt đầu, nếu cửa sổ game
  không đúng 16:9 hoặc hẹp hơn 960, tool tự đổi về cỡ đang chọn. **Ghim game lên trên cùng**: tắt công tắc hoặc đóng
  tool thì cửa sổ game về lại như trước.
- **Tuỳ chọn**: nhịp click ngẫu nhiên (nghỉ 0.1-0.2 giây trước mỗi click), vị trí click ngẫu nhiên (lệch tối đa
  ±40 / ±10 điểm ảnh trong nút), âm báo khi xong, thu nhỏ thành thanh theo dõi khi chạy (nút ⤢ để mở lại).
- Chỉ mở được một cửa sổ tool; tool nhớ vị trí cửa sổ và mọi cài đặt.

Vòng lặp mỗi trận: Start → đánh (AUTO) → CLEAR (chạm) → MVP (Confirm) → Try again → Select Supporter (Select Team) → Ready.
Tool dừng khi đủ số trận, ngay trên màn Try again.

## An toàn
- Tool chỉ bấm khi nhận ra đúng màn hình. Màn hình lạ đứng yên quá 30 giây (thua trận, popup lạ) thì tool dừng
  và lưu ảnh vào `logs\`. Một trận lâu hơn thời gian đặt cũng làm tool dừng. Mỗi lần dừng vì lỗi, tool lưu thêm
  khoảng 15 giây ảnh màn hình ngay trước lỗi (mỗi 0.5 giây) vào `logs\diag\run_<ngày>_<giờ>\` (giữ 5 lần gần nhất).
- Thua trận: màn thua cũng có nút Try again, nên trận nào kết thúc ở Try again mà tool không thấy màn CLEAR thì tool
  coi là thua và dừng hẳn (không bấm Try again), lưu ảnh vào `logs\`.
- Game mất kết nối (dải xanh "There was a connection error..."): tool chạm vào dải để game kết nối lại rồi chạy
  tiếp; quá 2 phút vẫn không kết nối lại được thì dừng.
- Popup mua Energy (**Insufficient Energy** khi bấm Start lúc thiếu Energy, **Purchase Energy** khi bấm dấu +):
  tool chỉ bấm Buy khi icon Leif nằm ô trái, icon Skystone nằm ô phải, ô Leif đang được
  chọn và ô Skystone không. Tool kiểm tra lại ngay trước khi bấm Buy. Sai bố cục (ví dụ hết Leif) thì tool bấm Cancel
  và dừng. Tool **không bao giờ** mua bằng Skystone.
- Chuột thật đang di chuyển trên cửa sổ game thì tool chờ, để không bấm nhầm.

## Ghi hình
Nút **Ghi hình (chỉ chụp)** lưu ảnh màn hình và chỗ người dùng bấm vào `calib\record_*\`. Ở chế độ này tool không gửi
thao tác nào vào game. Dùng để lấy ảnh mẫu cho màn chưa biết, rồi chạy `python build_assets.py`.

## Kiểm tra (không đụng game)
- `python rbsc.py --selftest`: nhận diện màn hình trên ảnh hiệu chỉnh và bản ghi 25/11.
- `python tests/test_loop.py`: vòng lặp chạy trên cửa sổ game giả.
