# Tự refresh Secret Shop cho Epic Seven (Steam hoặc giả lập Android, PC)

[English](../README.md) | **Tiếng Việt**

Tự refresh **Secret Shop** trong *Epic Seven* (bản Steam trên PC, hoặc bản Android trong [giả lập](#giả-lập)) và mua **Covenant Bookmarks**, **Mystic Medals**,
**Friendship Points** trong giới hạn bạn đặt. Tool chạy ngầm: chuột và bàn phím vẫn dùng bình thường, cửa sổ khác có thể che game.

> **Tự chịu rủi ro khi sử dụng.** Tự động hoá game có thể vi phạm Điều khoản dịch vụ của game và khiến tài khoản bị khoá.
> Xem [tuyên bố miễn trách nhiệm](../../docs/README.vi.md#tuyên-bố-miễn-trách-nhiệm).

Tool là một phần của [Arkysuite](../../docs/README.vi.md#cài-đặt), giao diện có đầy đủ **tiếng Việt** và tiếng Anh.

![Ảnh giao diện](screenshot-vi.png)

## Tính năng

- Mua Covenant Bookmarks (184,000 vàng), Mystic Medals (280,000 vàng), Friendship Points (18,000 vàng).
- Giới hạn số lần refresh / Skystone và số lần mua từng món.
- Đối chiếu mỗi lần mua và refresh với số vàng, Skystone thực sự bị trừ; có gì bất thường là dừng và lưu ảnh màn hình.
- Khoảng 4 giây mỗi lần refresh (cửa sổ game 1280×720).
- Theo dõi trực tiếp, lịch sử mọi lần chạy, tạm dừng và chạy tiếp, phím tắt dừng (mặc định **Ctrl+Alt+End**).
- Giao diện tiếng Việt / English, nền Sáng / Tối.

## Cách dùng

Game phải để tiếng Anh và chạy ở chế độ cửa sổ. Dùng giả lập thì xem mục [Giả lập](#giả-lập) trước.

1. Trong game, mở **Secret Shop** và đóng hết popup.
2. Chọn *Secret Shop* trong Arkysuite, rồi chọn **Steam** hoặc **Giả lập** ở đầu mục *Game*. Mục này phải báo *Đã tìm thấy*
   (Steam) hoặc tên giả lập kèm độ phân giải màn hình.
3. Bấm **Quét thử**: tool không bấm gì, chỉ cuộn danh sách và hiện số vàng / Skystone, các món nó đọc được. Kiểm tra lại các số.
4. Tích các món cần mua, đặt giới hạn, bấm **Bắt đầu**. Nếu cần, tool tự đổi cửa sổ game về 16:9 trước (mặc định 1280 × 720).
5. **Dừng** (hoặc phím tắt) dừng sau thao tác đang làm. **Tạm dừng** để bạn dùng game; quay lại shop rồi bấm **Chạy tiếp**.

Nếu bạn rê chuột qua game, tool chờ; chuột di chuyển liên tục 10 giây thì tool dừng hẳn, để không bấm nhầm vào thứ bạn vừa mở.

## Giả lập

Secret Shop cũng chạy được với bản Android của game trong giả lập trên PC: BlueStacks 5, MuMu Player 12, LDPlayer 9,
NoxPlayer hoặc MEmu. Tool nói chuyện với giả lập qua ADB (Android Debug Bridge), giống công cụ của chính các giả lập, nên cửa
sổ giả lập có thể bị cửa sổ khác che.

1. Bật ADB trong giả lập:

   | Giả lập | Bật ở đâu |
   |---|---|
   | BlueStacks 5 | Trong tool bấm **Bật ADB giúp tôi**, đóng BlueStacks khi được nhắc rồi mở lại. Bật tay: Settings → Advanced → bật **Android Debug Bridge (ADB)** → Save changes |
   | LDPlayer 9 | Settings → Other settings → ADB debugging → **Open local connection** |
   | MuMu Player 12, NoxPlayer, MEmu | Thường đã bật sẵn |

2. Trong cài đặt giả lập, chọn độ phân giải 16:9 nằm ngang: **1280 × 720** hoặc **1920 × 1080**. Với MuMu Player 12, tắt thêm
   *Keep running in the background* (Settings → Other; giao diện tiếng Việt: *Tiếp tục chạy nền*, thẻ *Khác*), nếu không tool
   không thấy được game.
3. Mở game (tiếng Anh) ở Secret Shop, rồi chọn **Giả lập** trong tool. Mục *Game* hiện tên giả lập và độ phân giải màn hình.

Nếu tool không tìm thấy giả lập (ví dụ BlueStacks dùng Hyper-V, hoặc giả lập để mạng kiểu bridge), nhập địa chỉ ADB mà giả lập
hiện ra vào *Nâng cao → Địa chỉ ADB* (ví dụ `127.0.0.1:5555`). Mở nhiều giả lập cùng lúc thì chọn một máy trong danh sách
dưới dòng trạng thái. Google Play Games trên PC không có ADB nên tool không dùng được.

**Tốc độ:** tool dùng cách nhanh nhất mà tool biết cho từng giả lập. Với LDPlayer 9 và MuMu Player 12, tool có thể đọc màn hình
thẳng từ giả lập; với các giả lập khác, tool chụp màn hình qua ADB nên chậm hơn. Tool bấm và vuốt qua MaaTouch, một chương trình
nhỏ tool chép vào giả lập. Khi bấm **Bắt đầu**, nhật ký ghi tool đang dùng những cách nào. Cách nhanh hỏng giữa chừng thì tool tự
chuyển sang cách chậm hơn và ghi một dòng vào nhật ký.

## Cài đặt trong tool

| Mục | Ý nghĩa |
|---|---|
| Steam / Giả lập | Game đang chạy ở đâu. Tool nhớ lựa chọn của bạn; lần đầu tool chọn cái nó tìm thấy |
| Các nút góc trên bên phải | Âm báo khi xong (tiếng khác khi gặp lỗi); ghim game lên trên cùng (tắt hoặc đóng tool thì cửa sổ game về lại như trước); hiện thanh theo dõi nhỏ (khi đang chạy); nền sáng / tối; tách riêng bên phải: Arkysuite trên GitHub và *Ủng hộ Arkysuite* (sắp có) |
| Mua tối đa (cạnh từng món) | Số lần mua mỗi món trong một lần chạy; tool dừng khi mọi món đã tích đều đủ |
| Refresh tối đa | 1 lần refresh = 3 Skystone; tổng Skystone hiện ngay bên cạnh |
| Ô để trống (*vô hạn*) | Không giới hạn. Chưa đặt giới hạn refresh thì tool hỏi lại trước khi chạy |
| Thanh theo dõi nhỏ khi chạy | Một thanh nhỏ luôn nằm trên cùng thay cho cửa sổ trong lúc chạy |
| *Nâng cao:* Kích thước + Áp dụng | Chỉ với Steam. Kích thước cửa sổ game (16:9). **Bắt đầu** và **Quét thử** cũng tự đổi khi cửa sổ không đúng 16:9 hoặc hẹp hơn 960 px |
| *Nâng cao:* Tự mở lại game khi bị thu nhỏ | Chỉ với Steam. Mở lại game ở phía sau, không chiếm focus, và ghi một dòng vào nhật ký mỗi lần mở lại |
| *Nâng cao:* Địa chỉ ADB | Chỉ với giả lập. Để trống: tool tự tìm giả lập |
| *Nâng cao:* Nhịp / vị trí click ngẫu nhiên | Chờ 0.1–0.2 giây trước mỗi click / bấm vào một điểm ngẫu nhiên trong nút. Mặc định tắt. **Không** bảo vệ tài khoản của bạn |
| *Nâng cao:* Lưu ảnh chẩn đoán | Lưu ảnh quanh mỗi lần mua và refresh vào `logs/diag/` để báo lỗi. Mặc định tắt |
| *Nâng cao:* Phím tắt dừng | Bấm vào ô rồi nhấn tổ hợp phím: Ctrl hoặc Alt kèm một phím, hoặc F1–F24 / Scroll Lock đứng riêng |

## Kiểm tra an toàn

- Trước khi xác nhận mua, món trong popup phải đúng món cần mua; sai thì tool bấm huỷ và dừng.
- Sau khi mua, vàng phải giảm đúng bằng giá. Sau khi refresh, Skystone phải giảm đúng 3 và danh sách phải đổi.
  Nút **Confirm** của refresh chỉ được bấm một lần, nên server chậm cũng không gây refresh hai lần.
- Sau khi chờ chuột của bạn, tool kiểm tra lại màn hình rồi mới bấm.
- Game mất kết nối thì tool chạm vào thông báo để game kết nối lại. Gặp màn hình lạ khác thì dừng và lưu ảnh.

## Xử lý lỗi

| Thông báo | Cách xử lý |
|---|---|
| Không thấy màn hình Secret Shop | Mở Secret Shop, đóng hết popup, để game tiếng Anh rồi bấm **Bắt đầu** lại |
| Đang mở nhiều cửa sổ Epic Seven | Đóng bớt cửa sổ game |
| BlueStacks đang tắt ADB | Bấm **Bật ADB giúp tôi** ở mục *Game*, đóng BlueStacks, mở lại vào Secret Shop rồi bấm **Tìm lại** |
| Chưa kết nối được qua ADB / Giả lập đang chặn lệnh ADB | Bật ADB trong giả lập (xem [Giả lập](#giả-lập)) rồi bấm **Tìm lại** |
| Epic Seven chưa mở trong giả lập | Mở game ở Secret Shop rồi bấm **Bắt đầu** lại |
| Màn hình giả lập đang là R × C | Chọn 1280 × 720 hoặc 1920 × 1080 (16:9, nằm ngang) trong cài đặt giả lập |
| Không cuộn được danh sách / Chuột thật di chuyển trên cửa sổ game liên tục | Không để chuột trên game khi tool chạy, rồi bắt đầu lại |
| Game mất kết nối với server | Tool chờ tối đa 60 giây để game kết nối lại và không bao giờ bấm lại Refresh / Buy. Nếu tool dừng, xem lại shop rồi bắt đầu lại |
| Màn hình game đã đổi trong lúc chờ chuột thật | Quay lại Secret Shop rồi bắt đầu lại |
| Cần quyền admin / Windows chặn tool gửi click vào game | Game đang chạy bằng quyền admin: chọn **Yes** để mở lại tool bằng quyền admin |
| Không đọc được số vàng / Skystone | Chọn cỡ từ 1280 × 720 trở lên rồi bấm **Áp dụng** |
| Cửa sổ game quá nhỏ / đang thu nhỏ / tràn ra ngoài màn hình | Kéo rộng ít nhất 720 px, mở lại hoặc kéo vào trong màn hình (tool chờ tối đa 5 phút) |
| Game đang ở chế độ toàn màn hình | Chuyển game sang chế độ cửa sổ |

**Báo lỗi:** bấm **Đóng gói báo lỗi** (tab *Lịch sử*) và gửi kèm file zip tool mở ra. Muốn báo lỗi rõ hơn, bật *Lưu ảnh chẩn đoán*
rồi cho lỗi xảy ra lại trước.

Mọi thứ tool lưu (cài đặt, lịch sử, log, ảnh, file báo lỗi) nằm ở `%LOCALAPPDATA%\E7SecretShop` (nút **Mở thư mục dữ liệu** ở tab
*Lịch sử*).

## Cho nhà phát triển

Cần Python 3.12 trên Windows. `run.bat` tạo `.venv` và mở tool; `.venv\Scripts\python.exe tests\run_tests.py` chạy test không cần game;
`app.py --selftest` ghi `selftest.txt` mà không bấm gì. Bản tải về được dựng từ thư mục gốc (xem README chính).

Với Steam, tool chụp game bằng `PrintWindow` (vẫn chụp được khi bị che) và gửi thông điệp chuột thẳng vào cửa sổ game (chuột thật không
di chuyển). Trong giả lập, `shared/adb_game.py` chụp màn hình và bấm qua socket của adb server; tool chỉ chạy adb.exe của giả lập để tìm
máy, xem game đã mở chưa, hoặc khi server không trả lời. Ảnh màn hình lấy từ DLL của chính giả lập (`ldopengl` của LDPlayer, `nemu_ipc`
của MuMu, xem `shared/emu_capture.py`) nếu giả lập có DLL đó và ảnh của DLL khớp với ảnh `screencap`, không thì lấy bằng `screencap`.
Bấm và vuốt qua [MaaTouch](../../shared/maatouch/README.md#tiếng-việt) đi kèm (`shared/maatouch.py`), không được thì bằng `input`. Tool
phân biệt các máy theo chương trình đang nghe ở cổng ADB của từng máy, nên vẫn tìm đúng giả lập khi BlueStacks và LDPlayer cùng dùng cổng
5555. Dù chạy ở đâu, tool cũng nhận ra màn hình, vật phẩm bằng so khớp ảnh mẫu.

| File | Việc |
|---|---|
| `app.py` | Giao diện (Tkinter) |
| `e7bot.py` | Lõi: chụp, bấm, nhận diện, vòng lặp chính, giới hạn |
| `ocr.py` | Đọc vàng / Skystone bằng hai bộ đọc chữ số độc lập; chỉ tin số khi cả hai khớp nhau |
| `i18n.py` | Chữ trên giao diện bằng tiếng Anh và tiếng Việt |
| `build_assets.py` | Dựng ảnh mẫu trong `assets/` từ ảnh chụp trong `calib/` |
| `check_vision.py`, `tests/` | Kiểm tra không cần game trên ảnh chụp trong `calib/` |

**Khi giao diện game thay đổi:** đặt ảnh chụp shop mới vào `calib/`, chỉnh toạ độ cắt trong `build_assets.py` nếu cần, chạy nó, rồi chạy
`check_vision.py` và các test.

## Giấy phép

MIT, xem [LICENSE](../../LICENSE). MaaTouch đi kèm (dùng để bấm trong giả lập) theo giấy phép Apache License 2.0: xem
[shared/maatouch](../../shared/maatouch/README.md#tiếng-việt).
