# Tự refresh Secret Shop cho Epic Seven (Steam / STOVE hoặc giả lập Android, PC)

[English](../README.md) | **Tiếng Việt**

Tự refresh **Secret Shop** trong *Epic Seven* (bản Steam / STOVE trên PC, hoặc bản Android trong [giả lập](#giả-lập)) và mua **Covenant Bookmarks**, **Mystic Medals**,
**Friendship Points** trong giới hạn bạn đặt. Tool chạy ngầm: chuột và bàn phím vẫn dùng bình thường, cửa sổ khác có thể che game.
Tool là một phần của [Arkysuite](../../docs/README.vi.md#cài-đặt), có đầy đủ **tiếng Việt** và tiếng Anh. Trên điện thoại, dùng
ứng dụng Android hoặc iPhone: xem [Cài đặt](../../docs/README.vi.md#cài-đặt).

> **Tự chịu rủi ro khi sử dụng.** Tự động hoá game có thể vi phạm Điều khoản dịch vụ của game và khiến tài khoản bị khoá.
> Xem [tuyên bố miễn trách nhiệm](../../docs/README.vi.md#tuyên-bố-miễn-trách-nhiệm).

## Tính năng

- Mua Covenant Bookmarks (184,000 vàng), Mystic Medals (280,000 vàng), Friendship Points (18,000 vàng), có giới hạn số lần
  refresh và số lần mua từng món.
- Đối chiếu mỗi lần mua và refresh với số vàng, Skystone thực sự bị trừ (xem [Kiểm tra an toàn](#kiểm-tra-an-toàn)).
- Khoảng 4 giây mỗi lần refresh với Steam / STOVE (cửa sổ 1280×720), khoảng 5 giây với BlueStacks 5.
- Theo dõi trực tiếp, lịch sử, tạm dừng và chạy tiếp, phím tắt dừng (mặc định **Ctrl+Alt+End**), nền sáng / tối.
- Tab [Kế hoạch triệu hồi](#kế-hoạch-triệu-hồi): ước tính số lần refresh, Skystone và vàng cho một mục tiêu triệu hồi. Tab này
  không bấm gì.

## Cách dùng

Game phải để tiếng Anh và chạy ở chế độ cửa sổ. Dùng giả lập thì xem mục [Giả lập](#giả-lập) trước.

1. Trong game, mở **Secret Shop** và đóng hết popup.
2. Chọn *Secret Shop* trong Arkysuite, rồi chọn **Steam / STOVE** hoặc **Giả lập** ở đầu mục *Game*. Mục này phải báo *Đã tìm thấy*
   (Steam / STOVE) hoặc tên giả lập kèm độ phân giải màn hình.
3. Bấm **Quét thử**: tool không bấm gì, chỉ cuộn danh sách và hiện số vàng / Skystone, các món nó đọc được. Kiểm tra lại các số.
4. Tích các món cần mua, đặt giới hạn, bấm **Bắt đầu**. Nếu cần, tool tự đổi cửa sổ game về 16:9 trước (mặc định 1280 × 720).
5. **Dừng** (hoặc phím tắt) dừng sau thao tác đang làm. **Tạm dừng** để bạn dùng game; quay lại shop rồi bấm **Chạy tiếp**.

Nếu bạn rê chuột qua game, tool chờ; chuột di chuyển liên tục 10 giây thì tool dừng hẳn, để không bấm nhầm vào thứ bạn vừa mở.

## Giả lập

Secret Shop, Auto Repeat Battle và Artena's Idle Forge cũng chạy được với bản Android của game trong giả lập trên PC: BlueStacks 5,
MuMu Player 12, LDPlayer 9 hoặc MEmu. Các bước giống nhau cho cả ba tool. Cả ba đã được thử với BlueStacks 5; các giả lập
khác dùng chung mã nhưng chưa được thử ở bản này. Tool nói chuyện với giả lập qua
ADB (Android Debug Bridge), nên cửa sổ khác có thể che giả lập.

1. Bật ADB trong giả lập:

   | Giả lập | Bật ở đâu |
   |---|---|
   | BlueStacks 5 | Trong tool bấm **Bật ADB giúp tôi**, đóng BlueStacks khi được nhắc rồi mở lại. Bật tay: Settings → Advanced → bật **Android Debug Bridge (ADB)** → Save changes |
   | LDPlayer 9 | Settings → Other settings → ADB debugging → **Open local connection** |
   | MuMu Player 12, MEmu | Thường đã bật sẵn |

2. Trong cài đặt giả lập, chọn một độ phân giải nằm ngang. Tỉ lệ nằm ngang nào cũng chạy được; **1920 × 1080** hoặc
   **1280 × 720** vẫn là lựa chọn tốt. Với MuMu Player 12, tắt thêm *Keep running in the background* (Settings → Other; giao diện tiếng Việt: *Tiếp tục chạy nền*, thẻ *Khác*), nếu không tool
   không thấy được game.
3. Mở game (tiếng Anh) ở màn của tool (Secret Shop, bàn cần đánh với Auto Repeat Battle, hoặc màn sự kiện Artena's Idle Forge),
   rồi chọn **Giả lập** trong tool. Mục *Game* hiện tên giả lập và độ phân giải màn hình.

Nếu tool không tìm thấy giả lập (ví dụ BlueStacks dùng Hyper-V, hoặc để mạng kiểu bridge), nhập địa chỉ ADB mà giả lập hiện ra vào
*Nâng cao → Địa chỉ ADB* (ví dụ `127.0.0.1:5555`). **Chọn giả lập** trong khung *Game* chọn một máy cụ thể (hoặc **Tự động**);
tool ghi nhớ máy đó và nhắc bạn mở lại hoặc chọn máy khác khi máy mất kết nối. Google Play Games trên PC không có ADB nên tool
không dùng được.

**Tốc độ:** LDPlayer 9 và MuMu Player 12 được đọc màn hình thẳng từ giả lập, MEmu từ cửa sổ của nó, các giả lập khác qua ảnh chụp
ADB (chậm hơn). Tool bấm và vuốt qua MaaTouch, một chương trình nhỏ tool chép vào giả lập. Khi bấm **Bắt đầu**, nhật ký ghi tool
dùng những cách nào; cách nhanh hỏng giữa chừng thì tool tự chuyển sang cách chậm hơn và ghi vào nhật ký.

**MEmu:** ảnh chụp qua ADB của MEmu thường trắng trơn, nên tool đọc cửa sổ MEmu. Cửa sổ có thể bị che, nhưng phần hình game phải
rộng ít nhất 720 px (cả cửa sổ rộng hơn một chút vì có thanh công cụ) và không được thu nhỏ. Nếu bị thu nhỏ, tool tự mở lại ở
phía sau khi bật *Nâng cao → Tự mở lại game khi bị thu nhỏ* (hiện ra khi kết nối với MEmu). Mỗi lần chỉ mở một máy MEmu: từ hai
máy trở lên thì tool không phân biệt được cửa sổ nên không đọc được game.

## Kế hoạch triệu hồi

Nhập số Covenant Bookmarks, Mystic Medals, Skystone, vàng đang có và số bookmark, medal muốn có. Cạnh mỗi ô *Muốn có*, tab hiện số
lượt (mỗi lượt 5 bookmark hoặc 50 medal); ô vàng nhận thêm K / M / B, ví dụ 25M. Mục tiêu có sẵn:
**Chắc chắn ra tướng giới hạn (121 lượt)** = 605 bookmark, **Chắc chắn ra tướng Mystic (201 lượt)** = 10,050 medal,
**10 lượt Covenant** = 50 bookmark, **10 lượt Mystic** = 500 medal. Kế hoạch cho biết:

- số lần refresh cần, và bao nhiêu lần là đủ trong 9/10 trường hợp;
- số Skystone cho chừng ấy lần (3 Skystone mỗi lần), và Skystone đang có đủ trong bao nhiêu phần trăm trường hợp;
- số vàng để mua và có đủ không, tính cả Friendship Points ước tính (18,000 vàng mỗi lần) nếu món này được tích;
- cảnh báo khi mục tiêu cần một món chưa được tích ở mục *Vật phẩm cần mua*, vì tool chỉ mua các món đã chọn.

**Tỉ lệ:** theo bảng tỉ lệ Secret Shop Lv.13 trong game. Mỗi lần refresh bày 6 món khác nhau, nên một món hiện ra thường hơn tỉ lệ
của nó trong bảng: Covenant Bookmarks (0.66%) ở 4.28% số lần refresh (khoảng 70 Skystone mỗi lần mua), Mystic Medals (0.17%) ở
1.12% (khoảng 268 Skystone mỗi lần mua), Friendship Points (19.18%) ở 72.5%. Lịch sử của bạn không làm đổi các tỉ lệ này.

## Cài đặt trong tool

| Mục | Ý nghĩa |
|---|---|
| Steam / STOVE hoặc Giả lập | Game đang chạy ở đâu; tool nhớ lựa chọn (lần đầu chọn cái tool tìm thấy) |
| Các nút góc trên bên phải | Âm báo khi xong (tiếng khác khi gặp lỗi; một tiếng ngắn kèm nháy biểu tượng trên taskbar khi cửa sổ game cần bạn sửa); ghim game lên trên cùng; thanh theo dõi nhỏ (khi đang chạy); nền sáng / tối; Arkysuite trên GitHub, *Báo lỗi hoặc góp ý* (nút con bọ có menu), *Ủng hộ Arkysuite* (chuyển khoản bằng mã QR hoặc GitHub Sponsors) |
| Mua tối đa (cạnh từng món) | Số lần mua mỗi món trong một lần chạy; tool dừng khi mọi món đã tích đều đủ |
| Refresh tối đa | 1 lần refresh = 3 Skystone (tổng hiện bên trái ô) |
| Dừng sau (phút) | Giới hạn thời gian chạy, không tính lúc tạm dừng; popup mua hoặc refresh chưa xác nhận thì tool bấm huỷ, không tốn gì. Để trống hoặc 0 = tắt |
| Ô để trống (*vô hạn*) | Không giới hạn. Chưa đặt giới hạn refresh thì tool hỏi lại trước khi chạy |
| Thanh theo dõi nhỏ khi chạy | Một thanh nhỏ luôn nằm trên cùng thay cho cửa sổ |
| *Nâng cao:* Cỡ cửa sổ game | Chỉ với Steam / STOVE, không có cài đặt: **Bắt đầu** và **Quét thử** tự đổi cỡ cửa sổ game khi không đúng 16:9 hoặc hẹp hơn 960 px (hẹp hơn thì đổi thành 960 x 540) |
| *Nâng cao:* Tự mở lại game khi thu nhỏ hoặc bị che | Với Steam / STOVE và MEmu. Mở lại game thu nhỏ ở phía sau và đưa cửa sổ Steam / STOVE bị che lên không chiếm focus nếu ảnh chụp bị đứng; mỗi lần ghi một dòng vào nhật ký |
| *Nâng cao:* Địa chỉ ADB | Chỉ với giả lập. Để trống: tool tự tìm giả lập |
| *Tuỳ chọn:* Nhịp / vị trí bấm ngẫu nhiên | Chờ 80–260 ms trước mỗi lần bấm / bấm vào một điểm ngẫu nhiên gần tâm nút. Mặc định tắt. **Không** bảo vệ tài khoản của bạn |
| *Nâng cao:* Phím tắt dừng | Bấm vào ô rồi nhấn Ctrl hoặc Alt kèm một phím, hoặc F1–F24 / Scroll Lock đứng riêng |

## Kiểm tra an toàn

- Món trong popup mua phải đúng món cần mua; sai thì tool bấm huỷ và dừng.
- Sau khi mua, món phải hiện là đã bán; sau khi refresh, danh sách phải đổi. Tool cũng kiểm tra vàng giảm bằng giá món và
  Skystone giảm 3. Nếu không đọc được số, hoặc số khác, tool không dừng mà chạy tiếp với số tự tính, ghi vào log và mời gửi
  báo lỗi khi kết thúc.
- Nút bấm mà game không phản hồi thì tool bấm lại: tối đa 3 lần, cách nhau 2.5 giây. **Confirm** chỉ được bấm lại khi ảnh mới vẫn thấy
  đúng popup đó và số vàng / Skystone chưa đổi. Nếu game bị lag mà nhận cả hai lần bấm thì vẫn có thể tốn hai lần.
- Bấm **Dừng** khi popup refresh đang mở thì tool bấm *Cancel*, không tốn Skystone.
- Ngay trước khi bấm **Confirm**, và sau khi chờ chuột của bạn, tool kiểm tra lại màn hình rồi mới bấm.
- Game mất kết nối thì tool chạm vào thông báo để game kết nối lại.
- Có cửa sổ che shop hoặc màn hình khác mở ra thì tool không bấm: chờ shop trở lại (tối đa 60 giây)
  rồi quét lại danh sách. Shop không trở lại thì tool dừng và lưu ảnh.

## Xử lý lỗi

| Thông báo | Cách xử lý |
|---|---|
| Không thấy màn hình Secret Shop | Mở Secret Shop, đóng hết popup, để game tiếng Anh rồi bấm **Bắt đầu** lại |
| Đang mở nhiều cửa sổ Epic Seven | Đóng bớt cửa sổ game |
| BlueStacks đang tắt ADB | Bấm **Bật ADB giúp tôi** ở mục *Game*, đóng BlueStacks, mở lại vào Secret Shop rồi bấm **Tìm lại** |
| Chưa kết nối được qua ADB / Giả lập đang chặn lệnh ADB | Bật ADB trong giả lập (xem [Giả lập](#giả-lập)) rồi bấm **Tìm lại** |
| Epic Seven chưa mở trong giả lập | Mở game ở Secret Shop rồi bấm **Bắt đầu** lại |
| Màn hình giả lập đang là R × C | Chọn một độ phân giải nằm ngang trong cài đặt giả lập, ví dụ 1920 × 1080 |
| Không cuộn được danh sách / Chuột thật di chuyển trên cửa sổ game liên tục | Không để chuột trên game khi tool chạy, rồi bắt đầu lại |
| Game mất kết nối với server | Tool chờ tối đa 60 giây để game kết nối lại rồi chạy tiếp từ chỗ đang làm. Nếu tool dừng, xem lại shop rồi bắt đầu lại |
| Đã bấm Confirm nhưng popup không đóng | Có thể đã mua / refresh được hoặc chưa: xem lại shop, số vàng và Skystone rồi bắt đầu lại |
| Màn hình game đã đổi ngay trước khi bấm | Quay lại Secret Shop rồi bắt đầu lại |
| Cần quyền admin / Windows chặn tool bấm vào game | Game đang chạy bằng quyền admin: chọn **Yes** để mở lại tool bằng quyền admin |
| Không đọc được hoặc đọc sai số vàng / Skystone | Tool vẫn chạy tiếp với số tự tính. Khi chạy xong, hãy bấm **Báo lỗi** trong hộp hỏi |
| Cửa sổ game quá nhỏ / đang thu nhỏ / tràn ra ngoài màn hình | Kéo rộng ít nhất 720 px, mở lại hoặc kéo vào trong màn hình (**Bắt đầu**: tool chờ tới khi thấy cửa sổ; **Quét thử**: dừng ngay). Với MEmu, phần hình game trong cửa sổ phải rộng ít nhất 720 px, nên kéo cửa sổ rộng hơn một chút |
| Game đang ở chế độ toàn màn hình | Chuyển game sang chế độ cửa sổ |

**Báo lỗi:** dùng nút con bọ ở góc trên bên phải ([SUPPORT.vi.md](../../docs/SUPPORT.vi.md)). Secret Shop gửi kèm cỡ cửa sổ game
hoặc màn hình giả lập, cách tool chụp màn hình và bấm, lý do dừng của lần chạy gần nhất; file báo lỗi thêm phần tự kiểm tra, cài
đặt, lịch sử, log của ba lần chạy gần nhất và của lần gần nhất bị lỗi. Số serial của điện thoại thật nối qua ADB được thay bằng `<device>`. Tool luôn lưu
ảnh quanh mỗi lần mua và refresh, cùng ngay trước lỗi, vào `logs/diag/` (5 lần chạy tốt và 5 lần lỗi gần nhất). Ô *Kèm ảnh chụp game* được tích
sẵn nên báo lỗi có kèm ảnh game quanh lúc tool dừng. Ảnh có thể hiện tên trong game của bạn và của người chơi khác: không muốn gửi
ảnh thì bỏ tích.

**Xoá lần chạy:** ở tab *Lịch sử*, chọn các lần chạy (Ctrl+bấm, Shift+bấm hoặc Ctrl+A; bảng hiện 200 lần mới nhất) rồi bấm **Xoá**,
phím Delete hoặc chuột phải → **Xoá** (**Xoá N lần chạy** khi chọn nhiều); số tổng được tính lại. **Xoá tất cả** hỏi lại trước.
**Hoàn tác** (hoặc Ctrl+Z) lấy lại cho tới khi bạn chọn lần chạy khác, chạy tool lần nữa hay đóng tool. Nút **Xoá** và
**Xoá tất cả** tắt khi tool đang chạy; đóng `history.csv` trong Excel trước.

Mọi thứ tool lưu (cài đặt, lịch sử, log, ảnh, file báo lỗi) nằm ở `%LOCALAPPDATA%\Arkysuite\secret-shop` (nút **Mở thư mục dữ liệu** ở
tab *Lịch sử*). Đến bản 1.3.0 dữ liệu nằm ở `%LOCALAPPDATA%\E7SecretShop`; bản mới hơn tự chuyển sang ở lần mở đầu tiên.

## Cho nhà phát triển

Cần Python 3.12 trên Windows. `run.bat` tạo `.venv` và mở tool; `.venv\Scripts\python.exe tests\run_tests.py` chạy test không cần game;
`app.py --selftest` ghi `selftest.txt` mà không bấm gì. Bản tải về được dựng từ thư mục gốc
([Chạy từ mã nguồn](../../docs/README.vi.md#chạy-từ-mã-nguồn)).

Với Steam / STOVE, tool chụp cửa sổ game bằng `PrintWindow` (vẫn chụp được khi bị che) và gửi thông điệp chuột thẳng vào cửa sổ (chuột thật
không di chuyển). Trong giả lập, `shared/adb_game.py` nói chuyện qua socket của adb server. Ảnh màn hình lấy từ DLL của giả lập nếu có
(`ldopengl` của LDPlayer, `nemu_ipc` của MuMu), từ cửa sổ vẽ của MEmu, hoặc bằng `screencap` (`shared/emu_capture.py`); bấm qua
[MaaTouch](../../shared/maatouch/README.md#tiếng-việt) đi kèm (`shared/maatouch.py`) hoặc `input`. Tool phân biệt các máy theo chương
trình đang nghe ở cổng ADB của từng máy. Màn hình và vật phẩm được nhận ra bằng so khớp ảnh mẫu.

Các file: `app.py` (giao diện Tkinter), `shop.py` (lõi: chụp, bấm, nhận diện, giới hạn), `ocr.py` (vàng / Skystone, đọc bằng hai
bộ đọc chữ số phải khớp nhau), `i18n.py` (chữ trên giao diện), `planner.py` (Kế hoạch triệu hồi, có chữ riêng), `build_assets.py`
(ảnh mẫu trong `assets/` dựng từ ảnh chụp trong `calib/`), `check_vision.py` và `tests/` (kiểm tra không cần game trên `calib/`).
**Khi giao diện game thay đổi:** đặt ảnh chụp shop mới vào `calib/`, chỉnh toạ độ cắt trong `build_assets.py` nếu cần, chạy nó,
rồi chạy `check_vision.py` và các test.

## Giấy phép

GPLv3, xem [LICENSE](../../LICENSE). MaaTouch đi kèm (dùng để bấm trong giả lập) theo giấy phép Apache License 2.0: xem
[shared/maatouch](../../shared/maatouch/README.md#tiếng-việt).
