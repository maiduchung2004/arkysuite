# Artena's Idle Forge cho Epic Seven

[English](../README.md) | **Tiếng Việt**

Tự chơi sự kiện cùng tên của *Epic Seven* trên **Steam / STOVE** hoặc **giả lập Android** trên PC (qua ADB; đã thử với
BlueStacks 5): bán hết kho, mua nâng cấp, bật **FEVER**, đánh **Challenge** và nhận thưởng Mission, Request. Tool bấm
ngầm: cửa sổ khác có thể che game, chuột của bạn vẫn dùng bình thường. Tool là một phần của
[Arkysuite](../../docs/README.vi.md#cài-đặt), giao diện có đầy đủ **tiếng Việt** và tiếng Anh. Trên điện thoại, dùng ứng dụng
Android hoặc iPhone.

> **Tự chịu rủi ro khi sử dụng.** Tự động hoá game có thể vi phạm Điều khoản dịch vụ của game và khiến tài khoản bị khoá.
> Xem [tuyên bố miễn trách nhiệm](../../docs/README.vi.md#tuyên-bố-miễn-trách-nhiệm).

## Cách dùng

1. Trong sự kiện, cần có nâng cấp **Auto Forging** trước: tool không bấm **Strike** và 3 kỹ năng bên phải.
2. Ở mục **Game**, chọn **Steam / STOVE** hoặc **Giả lập** (giả lập: bật ADB và đặt độ phân giải nằm ngang bất kỳ; 1920 × 1080
   hoặc 1280 × 720 vẫn là lựa chọn tốt; xem [hướng dẫn giả lập](../../secret-shop/docs/README.vi.md#gi%E1%BA%A3-l%E1%BA%ADp)), rồi mở màn sự kiện
   **Artena's Idle Forge**.
3. Ở mục **Việc cần làm**, chọn **Máy chủ** (mặc định Global; dùng để biết giờ reset Request mỗi ngày) và các việc muốn
   tool làm (mặc định bật hết).
4. Bấm **Bắt đầu**. Tool chạy tới khi bấm **Dừng** hoặc **F9**, hoặc khi hết **Dừng sau (phút)**.

**Dừng** và **Tạm dừng** đều làm nốt bước đang làm trước. Sau khi bấm **Dừng**, nút đổi thành **Dừng ngay (F9)**: bấm lần
nữa để dừng ngay. Bấm **Chạy tiếp** để chạy lại sau khi tạm dừng. Nếu game bị thu nhỏ, tool chờ tới khi bạn mở lại và gọi
bạn một lần (nút trên thanh tác vụ nháy, kèm một âm ngắn nếu đang bật âm báo), hoặc tự mở lại game nếu bật
*Tự mở lại game khi bị thu nhỏ*. Tab *Lịch sử* liệt kê mọi lần chạy: chọn dòng để bấm **Báo lỗi**, hoặc xoá bằng **Xoá** (phím Delete hoặc chuột phải), **Xoá tất cả** (hỏi trước) và **Hoàn tác** (Ctrl+Z). Xoá tắt khi tool đang chạy và vẫn giữ log cùng ảnh chụp. **Mở thư mục dữ liệu** mở thư mục của tool.

| Việc | Tool làm gì |
|---|---|
| Bán đồ | Bán hết (**Sell All**) khi ô kho ở góc dưới bên phải hiện **Full** |
| Bán khi kho có (món) | Bán cả khi số đồ trên ô kho (ví dụ *100/380*) đạt số này (số bay lên có thể che dòng số). Mặc định 30; để trống hoặc 0 = chỉ bán khi kho đầy; cần bật **Bán đồ** |
| Mua nâng cấp | Khi nút **Upgrade** có mũi tên cam hoặc huy hiệu chữ **N** cam, mua lần lượt mọi thẻ có mũi tên cam |
| Challenge | Khi 4 chấm dưới **Challenge** đều xanh, đã mua hết nâng cấp (hoặc đã tắt **Mua nâng cấp**) và nút đang sáng, tool đánh và không bấm gì tới khi có kết quả. Thắng: **Confirm**. Thua: **Back**, đủ tiền thì mua nốt nâng cấp, đánh lại sớm nhất sau 1 phút. Khi mọi thẻ đã *Upgrade Complete* hoặc *Unlocks at Lv. …*, thua thì bấm **Retry** (và **Confirm** nếu game hỏi lại); tắt **Mua nâng cấp** thì luôn bấm **Back**. Thua 10 lần liên tiếp thì dừng |
| FEVER | Bấm vòng **FEVER** khi hiện 100% và Artena còn ít nhất khoảng 1/4 thể lực (game bỏ qua FEVER lúc Artena mệt) |
| Nhận Mission | Bấm thẻ Mission ở góc trên bên phải một lần khi thẻ sáng viền (nhiệm vụ đã xong) |
| Request | Khi nút **Request** có chấm cam hoặc huy hiệu chữ **N** cam, bấm một lần vào thẻ *Daily Delivery* đã xong đầu tiên bên trái (nhận thưởng mọi Request đã xong cùng lúc). Không có gì để nhận thì 5 phút sau xem lại, rồi chờ lâu hơn (10, 20, rồi 30 phút) nếu nút vẫn có chấm. Khi mọi thẻ đều có dấu *Complete*, tool chờ tới giờ reset hằng ngày của **Máy chủ** đã chọn, kể cả khi mở lại tool. Không nhận gì khi popup đang ở tab *Special Delivery* |

Tool cũng đóng các popup *Forge Level Up*, *Crafting Info*, *Storage* và *Request*. Khi nhiều việc cùng đến lượt, thứ tự
là: bán đồ, FEVER, Mission, Request, nâng cấp, Challenge.

| Cài đặt | Nghĩa |
|---|---|
| Kiểm tra mỗi (giây) | Bao lâu tool xem game một lần (mặc định 5) |
| Dừng sau (phút) | Dừng sau khoảng thời gian này và hiện thanh tiến độ (để trống = không giới hạn) |
| Các nút góc trên bên phải | Âm báo khi xong; ghim game lên trên cùng; hiện thanh theo dõi nhỏ; nền sáng / tối; Arkysuite trên GitHub; *Báo lỗi hoặc góp ý*; *Ủng hộ Arkysuite* (chuyển khoản bằng mã QR hoặc GitHub Sponsors). Trợ giúp: [SUPPORT.vi.md](../../docs/SUPPORT.vi.md) |
| Thanh theo dõi nhỏ khi chạy | Một thanh nhỏ thay cho cửa sổ trong lúc chạy |
| *Cửa sổ game* *(Steam / STOVE)* | **Bắt đầu** tự đổi cỡ cửa sổ game khi không đúng 16:9 hoặc hẹp hơn 960 px (cửa sổ quá nhỏ thành 960 × 540) |
| *Nâng cao:* Địa chỉ ADB *(Giả lập)* | Địa chỉ ADB tự nhập (ví dụ `127.0.0.1:5555`); để trống = tool tự dò |
| *Nâng cao:* Tự mở lại game khi thu nhỏ hoặc bị che | Mở lại game thu nhỏ ở chế độ nền và đưa cửa sổ Steam / STOVE bị che lên không chiếm focus nếu ảnh chụp bị đứng. Mặc định tắt |
| *Tuỳ chọn:* Nhịp / vị trí bấm ngẫu nhiên | Nghỉ một chút trước mỗi lần bấm / bấm vào một điểm ngẫu nhiên trong nút. Cách này **không** bảo vệ tài khoản |

## An toàn

- Tool chỉ bấm khi nhận ra đúng màn hình. Nếu game không phản hồi một cú bấm trong 2,5 giây, tool chỉ bấm lại khi màn hình
  vẫn y nguyên; mỗi bước tối đa 3 cú bấm, sau đó tool dừng.
- Tool không bao giờ bấm **Exchange** (tiêu Gold coin), mũi tên quay lại, nút **?**, các vòng kỹ năng, **Strike** /
  **Auto Forging**, nút **Retry** trên màn đang đánh hay tab *Special Delivery*. Nút **Retry** của popup thua Challenge
  chỉ được bấm khi đã mua hết nâng cấp; thẻ Mission và nút **Request** chỉ được bấm để nhận thưởng. Mọi cú bấm đều
  được kiểm với các vùng này trước.
- Popup chỉ được đóng bằng dòng *Tap to close.* của nó. Gặp popup lạ khác, màn hình lạ hoặc cảnh báo của game, tool không bấm gì: tool đợi tối đa 60 giây để
  game trở lại, sau đó dừng và lưu các ảnh màn hình gần nhất vào `logs\diag\`.
- Khi game mất kết nối, tool bấm vào thông báo của game mỗi 5 giây, tối đa 60 giây, rồi chạy tiếp; nếu vẫn không có kết nối
  thì tool dừng.
- Trên Steam / STOVE, tool chờ khi bạn đang di chuột trên game (trên giả lập tool bấm qua ADB nên chuột không ảnh hưởng).

## Cho nhà phát triển

`python tests/run_tests.py` kiểm tra phần nhận diện trên ảnh chụp game (`calib/`, không công khai; thiếu thì bỏ qua),
vòng lặp trên cửa sổ game giả và giao diện. `python build_assets.py` cắt các ảnh mẫu trong `assets/` từ `calib/`.
