# Auto Repeat Battle cho Epic Seven

[English](../README.md) | **Tiếng Việt**

Đánh lặp một bàn *Epic Seven* hoặc tự động đi tiếp **Cốt truyện** qua từng bàn trên **Steam** hoặc **giả lập Android**
(BlueStacks, LDPlayer, MuMu, MEmu qua ADB), ví dụ cho nhiệm vụ Specialty Change hoặc đẩy chương Episode.
Tool bấm ngầm: cửa sổ khác có thể che game, chuột của bạn vẫn dùng bình thường.

> **Tự chịu rủi ro khi sử dụng.** Tự động hoá game có thể vi phạm Điều khoản dịch vụ của game và khiến tài khoản bị khoá.
> Xem [tuyên bố miễn trách nhiệm](../../docs/README.vi.md#tuyên-bố-miễn-trách-nhiệm).

Tool là một phần của [Arkysuite](../../docs/README.vi.md#cài-đặt), giao diện có đầy đủ **tiếng Việt** và tiếng Anh.

## Cách dùng

1. Chọn **Steam** hoặc **Giả lập** ở mục **Game** (với giả lập, bật ADB và đặt độ phân giải 16:9 nằm ngang; xem
   [hướng dẫn giả lập](../../secret-shop/docs/README.vi.md#gi%E1%BA%A3-l%E1%BA%ADp)).
2. Chọn **Lặp một bàn** (đánh lại cùng một bàn) hoặc **Cốt truyện** (đánh xong tự chuyển sang bàn tiếp theo, tự bỏ qua cảnh truyện
   và đóng popup *Story Clear*).
3. Mở bàn cần đánh: màn thông tin bàn (nút **Ready**), màn xếp đội (nút **Start** / **Start Quest**, đã bật **AUTO**) hoặc màn **Try again**.
4. Nhập số trận / số bàn (để trống = chạy vô hạn). Tuỳ chọn giới hạn: **Dùng Leif** (kèm số Leif tối đa), **Dừng sau (phút)** và **Một trận tối đa (phút)** (để trống = không giới hạn).
5. Bấm **Bắt đầu**. Dừng bằng **Dừng** hoặc **F8**.

**Tạm dừng** chờ trận đang đánh kết thúc; bạn dùng game, rồi quay lại bàn đó và bấm **Chạy tiếp**. Nếu game bị thu nhỏ, tool chờ tới khi
bạn mở lại và gọi bạn một lần: nút của tool trên thanh tác vụ nhấp nháy, kèm một tiếng báo nhẹ nếu đang bật âm báo (hoặc tự mở lại
nếu bật *Tự mở lại game khi bị thu nhỏ*). Thanh tiến độ chỉ hiện khi có đặt số trận / số bàn hoặc **Dừng sau (phút)**.
Tab *Lịch sử* liệt kê mọi lần chạy.

| Cài đặt | Nghĩa |
|---|---|
| Các nút góc trên bên phải | Âm báo khi xong; ghim game lên trên cùng (tắt hoặc đóng tool thì cửa sổ game về lại như trước); hiện thanh theo dõi nhỏ (khi đang chạy); nền sáng / tối; tách riêng bên phải: Arkysuite trên GitHub, *Báo lỗi hoặc góp ý* và *Ủng hộ Arkysuite* (sắp có) |
| Thanh theo dõi nhỏ khi chạy | Một thanh nhỏ thay cho cửa sổ trong lúc chạy |
| *Nâng cao:* Cỡ game + Đổi *(Steam)* | Kích thước cửa sổ game (16:9). **Bắt đầu** tự đổi cỡ khi cửa sổ không đúng 16:9 hoặc hẹp hơn 960 px |
| *Nâng cao:* Địa chỉ ADB *(Giả lập)* | Địa chỉ ADB tự nhập (ví dụ `127.0.0.1:5555`); để trống để tool tự dò |
| *Giới hạn:* Một trận tối đa (phút) | Trận nào lâu hơn thì tool dừng |
| *Nâng cao:* Tự mở lại game khi bị thu nhỏ | Mở lại game ở chế độ nền, không chiếm focus, và ghi một dòng vào nhật ký mỗi lần. Mặc định tắt: tool chờ tới khi bạn mở game lại |
| *Nâng cao:* Nhịp / vị trí click ngẫu nhiên | Chờ 0.1–0.2 giây trước mỗi click / bấm vào một điểm ngẫu nhiên trong nút. Việc này **không** bảo vệ tài khoản của bạn |

Nút hình con bọ ở góc trên bên phải, *Báo lỗi hoặc góp ý* (ra mắt ở bản 1.4.0), mở menu: **Báo lỗi…** hoặc **Góp ý…**. Mỗi mục mở một
cửa sổ nhỏ, từ đó mở trình duyệt tới form trên GitHub hoặc [trang báo lỗi](https://maiduchung2004.github.io/arkysuite/report/) (gửi riêng, không cần tài
khoản). Báo lỗi có thêm thông tin kỹ thuật mà bạn được xem trước (cỡ cửa sổ game, cài đặt chạy, lý do lần chạy trước dừng lại) và có
thể kèm một file gồm log của ba lần chạy gần nhất. Chưa có gì được đăng cho tới khi bạn bấm nút gửi; thông tin kỹ thuật hiện trong
cửa sổ nằm trong đường dẫn trình duyệt mở.

## An toàn

- Tool chỉ bấm trên màn hình nó nhận ra. Màn hình lạ đứng yên (thua trận, popup mới) hoặc một trận lâu hơn thời gian bạn đặt sẽ làm tool
  dừng và lưu ảnh màn hình.
- Thua trận thì tool dừng và không bấm *Try again*.
- Tool **không bao giờ tiêu Skystone**: chỉ mua Energy khi Leif đang được chọn, kiểm tra lại ngay trước khi bấm, sai thì bấm huỷ và dừng.
- Game mất kết nối thì tool chạm vào thông báo để game kết nối lại, quá hai phút thì dừng.
- Khi bạn đang di chuột trên game, tool chờ.

## Cho nhà phát triển

`python rbsc.py --selftest` kiểm tra phần nhận diện trên ảnh chụp game (`calib/`, không công bố). `python tests/test_loop.py` chạy vòng
lặp trên một cửa sổ game giả; `python tests/test_stop_key.py` kiểm tra nút Dừng khi F8 bị chiếm. **Ghi hình** (chỉ hiện khi chạy tool với `--dev` hoặc `ARKYSUITE_DEV=1`) lưu ảnh màn hình và các click của chính bạn vào `calib\record_*\` mà không bấm gì vào game;
dùng nó cho một màn hình mới, rồi chạy `build_assets.py`.
