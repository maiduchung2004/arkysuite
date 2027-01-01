# Auto Repeat Battle cho Epic Seven

[English](../README.md) | **Tiếng Việt**

Đánh lặp một bàn *Epic Seven* hoặc tự động đi tiếp **Cốt truyện** qua từng bàn trên **Steam / STOVE** hoặc **giả lập Android**
(qua ADB; đã thử với BlueStacks 5), ví dụ cho nhiệm vụ Specialty Change hoặc đẩy chương Episode.
Tool bấm ngầm: cửa sổ khác có thể che game, chuột của bạn vẫn dùng bình thường.

> **Tự chịu rủi ro khi sử dụng.** Tự động hoá game có thể vi phạm Điều khoản dịch vụ của game và khiến tài khoản bị khoá.
> Xem [tuyên bố miễn trách nhiệm](../../docs/README.vi.md#tuyên-bố-miễn-trách-nhiệm).

Tool là một phần của [Arkysuite](../../docs/README.vi.md#cài-đặt), giao diện có đầy đủ **tiếng Việt** và tiếng Anh. Trên điện thoại, dùng ứng dụng Android hoặc iPhone: xem [Cài đặt](../../docs/README.vi.md#cài-đặt).

## Cách dùng

1. Chọn **Steam / STOVE** hoặc **Giả lập** ở mục **Game** (với giả lập, bật ADB và đặt độ phân giải nằm ngang bất kỳ; 1920 × 1080 hoặc
   1280 × 720 vẫn là lựa chọn tốt; xem [hướng dẫn giả lập](../../secret-shop/docs/README.vi.md#gi%E1%BA%A3-l%E1%BA%ADp)).
2. Chọn **Lặp một bàn** (đánh lại cùng một bàn) hoặc **Cốt truyện** (đánh xong tự chuyển sang bàn tiếp theo, tự bỏ qua cảnh truyện
   và đóng popup *Story Clear*). Cả hai chế độ đều tự bỏ qua cutscene toàn màn hình không có nút Skip bằng cách giữ màn hình.
   Trong Friendly Stage, tool nói chuyện với NPC trước rồi đi theo hướng màu đỏ.
3. Mở bàn cần đánh: màn thông tin bàn (nút **Ready**), màn xếp đội (nút **Start** / **Start Quest**) hoặc màn **Try again**. Nút **AUTO** trong trận phải được bật sẵn, hoặc bật *Luôn bật AUTO*.
4. Nhập số trận / số bàn (để trống = chạy vô hạn). Tuỳ chọn giới hạn: **Mua năng lượng bằng Leif** (kèm **Leif tối đa**: mặc định 1, để trống = vô hạn), **Dừng sau (phút)** và **Một trận tối đa (phút)** (để trống = không giới hạn). Số năng lượng bên trái ô **Leif tối đa** cập nhật khi nhập (80 năng lượng mỗi Leif) và ẩn khi để trống.
5. Bấm **Bắt đầu**. Dừng bằng **Dừng** hoặc **F8**.

**Tạm dừng** chờ trận đang đánh kết thúc; bạn dùng game, rồi quay lại bàn đó và bấm **Chạy tiếp**. Nếu game bị thu nhỏ, tool chờ
tới khi bạn mở lại và gọi bạn một lần (nút của tool trên thanh tác vụ nhấp nháy, kèm một tiếng báo nhẹ nếu đang bật âm
báo), hoặc tự mở lại game nếu bật *Tự mở lại game khi bị thu nhỏ*. Thanh tiến độ chỉ hiện khi có đặt số trận / số bàn hoặc
**Dừng sau (phút)**.
Tab *Lịch sử* liệt kê mọi lần chạy: chọn dòng để bấm **Báo lỗi**, hoặc xoá bằng **Xoá** (phím Delete hoặc chuột phải), **Xoá tất cả** (hỏi trước) và **Hoàn tác** (Ctrl+Z). Xoá tắt khi tool đang chạy và vẫn giữ log cùng ảnh chụp. **Mở thư mục dữ liệu** mở thư mục của tool.

| Cài đặt | Nghĩa |
|---|---|
| Các nút góc trên bên phải | Âm báo khi xong; ghim game lên trên cùng (tắt hoặc đóng tool thì cửa sổ game về lại như trước); hiện thanh theo dõi nhỏ (khi đang chạy); nền sáng / tối; rồi Arkysuite trên GitHub, *Báo lỗi hoặc góp ý* và *Ủng hộ Arkysuite* (chuyển khoản bằng mã QR hoặc GitHub Sponsors) |
| *Chế độ:* Luôn bật AUTO | Tự bật lại nút **AUTO** trong trận khi nút đang tắt. Mặc định tắt: **AUTO** trong trận phải được bật sẵn. Công tắc AUTO dưới Supporter ở màn xếp đội được giữ nguyên như bạn đặt |
| Thanh theo dõi nhỏ khi chạy | Một thanh nhỏ thay cho cửa sổ trong lúc chạy |
| *Nâng cao:* Cửa sổ game *(Steam / STOVE)* | Không có ô chọn cỡ: **Bắt đầu** tự đổi cỡ cửa sổ game khi không đúng 16:9 hoặc hẹp hơn 960 px (nhỏ nhất 960 × 540) |
| *Nâng cao:* Địa chỉ ADB *(Giả lập)* | Địa chỉ ADB tự nhập (ví dụ `127.0.0.1:5555`); để trống = tool tự dò |
| *Giới hạn:* Một trận tối đa (phút) | Trận nào lâu hơn thì tool dừng |
| *Nâng cao:* Tự mở lại game khi thu nhỏ hoặc bị che | Mở lại game thu nhỏ ở chế độ nền và đưa cửa sổ Steam / STOVE bị che lên không chiếm focus nếu ảnh chụp bị đứng, và ghi vào nhật ký. Mặc định tắt: tool chờ bạn mở lại |
| *Tuỳ chọn:* Nhịp / vị trí bấm ngẫu nhiên | Chờ thêm 150–450 ms trước mỗi lần bấm / bấm vào một điểm ngẫu nhiên gần tâm nút. Việc này **không** bảo vệ tài khoản của bạn |

Để báo lỗi hoặc góp ý, dùng nút hình con bọ ở góc trên bên phải. Báo lỗi cho bạn xem trước những gì được thêm vào (cỡ cửa sổ game,
cài đặt chạy, lý do lần chạy trước dừng lại) và có thể kèm log của ba lần chạy gần nhất; chưa có gì được gửi cho tới khi bạn bấm **Gửi**.
Chi tiết: [SUPPORT.vi.md](../../docs/SUPPORT.vi.md).

## An toàn

- Tool chỉ bấm trên màn hình nó nhận ra. Một ngoại lệ: gặp cảnh toàn màn hình đang chuyển động, tool chạm tối đa ba lần vào chỗ
  trống, vì sau đó game mới hiện cách bỏ qua cảnh. Màn hình lạ đứng yên (thua trận, popup mới) hoặc một trận lâu hơn thời gian bạn đặt sẽ làm tool
  dừng và lưu ảnh màn hình.
- Thua trận thì tool dừng và không bấm *Try again*.
- Tool **không bao giờ tiêu Skystone**: chỉ mua Energy khi Leif đang được chọn, kiểm tra lại ngay trước khi bấm, sai thì bấm huỷ và dừng.
- Game mất kết nối thì tool cứ 5 giây chạm vào thông báo một lần để game kết nối lại, quá một phút thì dừng.
- Khi bạn đang di chuột trên game, tool chờ.

## Cho nhà phát triển

`python arb.py --selftest` kiểm tra phần nhận diện trên ảnh chụp game (`calib/`, không công bố). `python tests/test_loop.py` chạy vòng
lặp trên một cửa sổ game giả; `python tests/test_stop_key.py` kiểm tra nút Dừng khi F8 bị chiếm. **Ghi hình** (chỉ có khi chạy với
`--dev` hoặc `ARKYSUITE_DEV=1`) lưu ảnh màn hình và các click của chính bạn vào `calib\record_*\` mà không bấm gì vào game; dùng nó
cho một màn hình mới, rồi chạy `build_assets.py`.
