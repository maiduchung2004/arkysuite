# Artena's Idle Forge cho Epic Seven

[English](../README.md) | **Tiếng Việt**

Tự chơi sự kiện cùng tên của *Epic Seven* trên **Steam** hoặc **giả lập Android** trên PC (BlueStacks, MuMu, LDPlayer, NoxPlayer,
MEmu qua ADB): bán hết kho khi kho đầy
(hoặc khi kho có đủ số món bạn đặt), mua nâng cấp, bật **FEVER**, đánh **Challenge** khi đủ điều kiện và nhận thưởng Mission, Request.
Tool bấm ngầm: cửa sổ khác có thể che game, chuột của bạn vẫn dùng bình thường.

Trên điện thoại, dùng ứng dụng Android: xem [Cài đặt](../../docs/README.vi.md#cài-đặt).

> **Tự chịu rủi ro khi sử dụng.** Tự động hoá game có thể vi phạm Điều khoản dịch vụ của game và khiến tài khoản bị khoá.
> Xem [tuyên bố miễn trách nhiệm](../../docs/README.vi.md#tuyên-bố-miễn-trách-nhiệm).

Tool là một phần của [Arkysuite](../../docs/README.vi.md#cài-đặt), giao diện có đầy đủ **tiếng Việt** và tiếng Anh.

![Ảnh giao diện](screenshot-vi.png)

## Cách dùng

Trước khi bắt đầu, cần có nâng cấp **Auto Forging** trong sự kiện: tool không bấm **Strike** và 3 kỹ năng bên phải.

1. Chọn **Steam** hoặc **Giả lập** ở mục **Game** (với giả lập, bật ADB và đặt độ phân giải 16:9 nằm ngang; xem
   [hướng dẫn giả lập](../../secret-shop/docs/README.vi.md#gi%E1%BA%A3-l%E1%BA%ADp)), rồi mở màn sự kiện
   **Artena's Idle Forge** trong game.
2. Ở mục **Việc cần làm**, chọn **Máy chủ** trước (mặc định Global): tool dùng nó để biết lúc Request bắt đầu lại mỗi
   ngày. Sau đó bật những việc muốn tool làm (mặc định bật hết).
   Tuỳ chọn: ô **Bán khi kho có (món)**, nằm dưới các công tắc việc cần làm, bán ngay khi kho có đủ số món đó (mặc định 30;
   để trống = chỉ bán khi kho đầy; chỉ dùng được khi bật **Bán đồ**).
3. Tuỳ chọn: **Kiểm tra mỗi (giây)** (mặc định 5) và **Dừng sau (phút)** (để trống = không giới hạn).
4. Bấm **Bắt đầu**. Tool làm việc tới khi bấm **Dừng** hoặc **F9**.

**Dừng** để tool làm nốt bước đang làm (ví dụ lượt mua đang dở, hoặc đóng bảng vừa mở) rồi mới dừng; lúc đó nút đổi thành
**Dừng ngay (F9)**: bấm lần nữa để dừng ngay. **Tạm dừng** cũng chờ xong bước đang làm; bấm **Chạy tiếp** để chạy lại. Nếu
game bị thu nhỏ, tool chờ tới khi bạn mở lại và gọi bạn một lần (nút trên thanh tác vụ nháy, kèm một âm ngắn nếu đang bật
âm báo), hoặc tự mở lại nếu bật *Tự mở lại game khi bị thu nhỏ*. Khi lần chạy tự kết thúc, tool phát âm báo và nháy nút
trên thanh tác vụ; khi bạn tự bấm dừng thì tool im lặng. Thanh tiến độ chỉ hiện khi có đặt **Dừng sau (phút)**. Tab
*Lịch sử* liệt kê mọi lần chạy.

| Việc | Tool làm gì |
|---|---|
| Bán đồ | Khi ô kho ở góc dưới bên phải hiện **Full**, tool mở Storage, bấm **Sell All** rồi đóng popup. Nếu game bỏ qua cú bấm vào ô kho hoặc nút **Sell All** (màn hình không đổi gì), tool bấm lại (xem mục *An toàn*) |
| Bán khi kho có (món) | Bán cả khi số đồ trên ô kho (ví dụ *100/380*) đạt số này (mặc định 30). Để trống hoặc 0: chỉ bán khi kho đầy. Lúc số bay lên che dòng số, tool không đọc được và chỉ xem lại sau |
| Mua nâng cấp | Khi nút **Upgrade** có mũi tên cam, tool mở bảng, mua thẻ đầu tiên có mũi tên cam, chờ danh sách đứng yên rồi lặp lại tới khi không thẻ nào còn mũi tên; sau đó đóng bảng |
| Challenge | Khi 4 chấm dưới **Challenge** đều xanh và đã mua hết nâng cấp (nút **Upgrade** hết mũi tên cam, hoặc đã tắt **Mua nâng cấp**), tool mở popup và chỉ bấm **Challenge** nếu nút đang sáng; nếu không, tool đóng popup và xem lại sau. Trong lúc đánh Challenge tool không bấm gì. Thắng thì bấm **Confirm**; thua thì bấm **Back** (không bao giờ bấm **Retry**) và đánh lại sau 1 phút, khi đã mua hết nâng cấp |
| FEVER | Bấm vòng **FEVER** khi hiện 100% và Artena còn ít nhất khoảng 1/4 thể lực (game bỏ qua FEVER lúc Artena mệt) |
| Nhận Mission | Khi thẻ Mission ở góc trên bên phải sáng viền (nhiệm vụ đã xong), tool bấm thẻ một lần để nhận thưởng |
| Request | Khi nút **Request** có chấm cam (đã xong một Request ở tab *Daily Delivery*), tool mở popup và bấm một lần vào thẻ đã xong đầu tiên bên trái: game trao thưởng của mọi Request đã xong cùng lúc. Sau đó tool đóng popup. Thẻ đã nhận có dấu *Complete* xanh và chuyển về cuối danh sách. Khi còn thẻ chưa xong, mỗi lần nút có chấm cam lại thì tool nhận tiếp (hai lần xem cách nhau ít nhất 5 phút). Khi mọi thẻ đều có dấu *Complete* thì đã nhận hết Request trong ngày: tool không mở Request nữa tới giờ reset hằng ngày của **Máy chủ** đã chọn, kể cả khi mở lại tool. Không có gì để nhận thì 5 phút sau tool xem lại. Nếu nút vẫn có chấm mà vẫn không có gì để nhận thì mỗi lần tool chờ lâu hơn (10, 20, rồi 30 phút). Tool không bao giờ mở tab *Special Delivery*, và không nhận gì nếu popup đang ở tab đó |

Tool cũng đóng các popup *Forge Level Up*, *Crafting Info*, *Storage* và *Request* bằng *Tap to close.*

| Cài đặt | Nghĩa |
|---|---|
| Các nút góc trên bên phải | Âm báo khi xong; ghim game lên trên cùng (tắt hoặc đóng tool thì cửa sổ game về lại như trước); hiện thanh theo dõi nhỏ (khi đang chạy); nền sáng / tối; tách riêng bên phải: Arkysuite trên GitHub, *Báo lỗi hoặc góp ý* (một nút con bọ có menu) và *Ủng hộ Arkysuite* (sắp có) |
| Thanh theo dõi nhỏ khi chạy | Một thanh nhỏ thay cho cửa sổ trong lúc chạy |
| *Nâng cao:* Cỡ game + Đổi *(Steam)* | Cỡ cửa sổ game (16:9). **Bắt đầu** tự đổi cỡ khi cửa sổ không đúng 16:9 hoặc hẹp hơn 960 px |
| *Nâng cao:* Địa chỉ ADB *(Giả lập)* | Địa chỉ ADB tự nhập (ví dụ `127.0.0.1:5555`); để trống để tool tự dò |
| *Nâng cao:* Tự mở lại game khi bị thu nhỏ | Mở lại game ở chế độ nền, không chiếm focus. Mặc định tắt: tool chờ tới khi bạn mở lại game |
| *Nâng cao:* Nhịp / vị trí click ngẫu nhiên | Nghỉ một chút trước mỗi click / bấm vào một điểm ngẫu nhiên trong nút. Cách này **không** bảo vệ tài khoản |

## An toàn

- Tool chỉ bấm khi nhận ra đúng màn hình. Nếu game bỏ qua một cú bấm (không có gì đổi), tool bấm lại, nhưng chỉ khi màn
  hình vẫn y nguyên như trước cú bấm đầu; mỗi bước tối đa 5 cú bấm, sau đó tool dừng. Không bao giờ bấm **Retry**.
- Tool không bao giờ bấm **Exchange** (tiêu Gold coin), mũi tên quay lại, nút **?**, **Retry**, các vòng kỹ năng hay
  **Strike** / **Auto Forging**; thẻ Mission chỉ được bấm để nhận thưởng, nút **Request** chỉ được bấm để nhận thưởng các
  Request đã xong (không bao giờ bấm tab *Special Delivery*). Mọi cú bấm đều được kiểm với các vùng này trước.
- Gặp popup lạ, màn hình lạ, cảnh báo của game hoặc mất kết nối thì tool dừng sau vài giây, không bấm gì, và lưu các ảnh màn hình
  gần nhất vào `logs\diag\`.
- Trên Steam, tool chờ khi bạn đang di chuột trên game (trên giả lập tool bấm qua ADB nên chuột không ảnh hưởng).

## Cho nhà phát triển

`python tests/run_tests.py` kiểm tra phần nhận diện trên ảnh chụp game (`calib/`, không công khai; thiếu thì bỏ qua), chạy
vòng lặp trên cửa sổ game giả và kiểm tra giao diện. `python build_assets.py` cắt các ảnh mẫu trong `assets/` từ `calib/`.
