# Tự refresh Secret Shop cho Epic Seven (Steam hoặc giả lập Android, PC)

[English](../README.md) | **Tiếng Việt**

Tự refresh **Secret Shop** trong *Epic Seven* (bản Steam trên PC, hoặc bản Android trong [giả lập](#giả-lập)) và mua **Covenant Bookmarks**, **Mystic Medals**,
**Friendship Points** trong giới hạn bạn đặt. Tool chạy ngầm: chuột và bàn phím vẫn dùng bình thường, cửa sổ khác có thể che game.

Trên điện thoại, dùng ứng dụng Android: xem [Cài đặt](../../docs/README.vi.md#cài-đặt).

> **Tự chịu rủi ro khi sử dụng.** Tự động hoá game có thể vi phạm Điều khoản dịch vụ của game và khiến tài khoản bị khoá.
> Xem [tuyên bố miễn trách nhiệm](../../docs/README.vi.md#tuyên-bố-miễn-trách-nhiệm).

Tool là một phần của [Arkysuite](../../docs/README.vi.md#cài-đặt), giao diện có đầy đủ **tiếng Việt** và tiếng Anh.

![Ảnh giao diện](screenshot-vi.png)

## Tính năng

- Mua Covenant Bookmarks (184,000 vàng), Mystic Medals (280,000 vàng), Friendship Points (18,000 vàng).
- Giới hạn số lần refresh / Skystone và số lần mua từng món.
- Đối chiếu mỗi lần mua và refresh với số vàng, Skystone thực sự bị trừ; có gì bất thường là dừng và lưu ảnh màn hình.
- Khoảng 4 giây mỗi lần refresh với Steam (cửa sổ game 1280×720); với giả lập, khoảng 5 đến 6 giây ở LDPlayer 9, MuMu Player
  và MEmu, khoảng 11 giây ở BlueStacks.
- Theo dõi trực tiếp, lịch sử mọi lần chạy, tạm dừng và chạy tiếp, phím tắt dừng (mặc định **Ctrl+Alt+End**).
- Tab **Kế hoạch triệu hồi** (ra mắt ở bản 1.4.0): ước tính một mục tiêu triệu hồi cần khoảng bao nhiêu lần refresh, bao nhiêu Skystone
  và bao nhiêu vàng. Tab này chỉ tính toán, không bấm gì; xem [Kế hoạch triệu hồi](#kế-hoạch-triệu-hồi).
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

Secret Shop, Auto Repeat Battle và Artena's Idle Forge cũng chạy được với bản Android của game trong giả lập trên PC:
BlueStacks 5, MuMu Player 12, LDPlayer 9, NoxPlayer hoặc MEmu. Các bước dưới đây giống nhau cho cả ba tool.
Tool nói chuyện với giả lập qua ADB (Android Debug Bridge), giống công cụ của chính các giả lập, nên cửa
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
3. Mở game (tiếng Anh) ở màn của tool bạn dùng (Secret Shop, bàn cần đánh với Auto Repeat Battle, hoặc màn sự kiện
   Artena's Idle Forge), rồi chọn **Giả lập** trong tool. Mục *Game* hiện tên giả lập và độ phân giải màn hình.

Nếu tool không tìm thấy giả lập (ví dụ BlueStacks dùng Hyper-V, hoặc giả lập để mạng kiểu bridge), nhập địa chỉ ADB mà giả lập
hiện ra vào *Nâng cao → Địa chỉ ADB* (ví dụ `127.0.0.1:5555`). Dùng mục **Chọn giả lập** trong khung *Game* để chọn một máy
cụ thể, hoặc để **Tự động**. Tool ghi nhớ máy đã chọn. Khi máy đó mất kết nối, hãy mở lại máy hoặc chọn máy khác.
Google Play Games trên PC không có ADB nên tool không dùng được.

**Tốc độ:** tool dùng cách nhanh nhất mà tool biết cho từng giả lập. Với LDPlayer 9 và MuMu Player 12, tool có thể đọc màn hình
thẳng từ giả lập, với MEmu thì đọc từ cửa sổ giả lập; với các giả lập khác, tool chụp màn hình qua ADB nên chậm hơn. Tool bấm và
vuốt qua MaaTouch, một chương trình nhỏ tool chép vào giả lập. Khi bấm **Bắt đầu**, nhật ký ghi tool đang dùng những cách nào. Cách
nhanh hỏng giữa chừng thì tool tự chuyển sang cách chậm hơn và ghi một dòng vào nhật ký.

**MEmu** (ra mắt ở bản 1.4.0): ảnh chụp qua ADB của MEmu thường ra trắng trơn, nên tool đọc game từ cửa sổ MEmu. Cửa sổ có thể bị
che, nhưng phần hình game trong cửa sổ phải rộng ít nhất 720 px (cả cửa sổ rộng hơn một chút vì có thanh công cụ của MEmu) và cửa
sổ không được thu nhỏ. Nếu cửa sổ bị thu nhỏ, tool tự mở lại ở phía sau khi bật *Nâng cao → Tự mở lại game khi bị thu nhỏ* (công
tắc này hiện ra khi kết nối với MEmu). Mỗi lần chỉ mở một máy MEmu: mở từ hai máy trở lên thì tool không phân biệt được cửa sổ nên
không đọc được game.

## Kế hoạch triệu hồi

Tab **Kế hoạch triệu hồi** (ra mắt ở bản 1.4.0) ước tính một mục tiêu triệu hồi cần khoảng bao nhiêu lần refresh. Nhập số Covenant
Bookmarks, Mystic Medals, Skystone, vàng đang có và số bookmark, medal muốn có. Cạnh mỗi ô *Muốn có*, tab hiện số đó bằng bao
nhiêu lượt (mỗi lượt 5 bookmark hoặc 50 medal). Ô vàng nhận thêm K / M / B, ví dụ 25M. Các mục tiêu có sẵn điền **Chắc chắn ra
tướng giới hạn (121 lượt)**, tức 605 bookmark (banner giới hạn chắc chắn ra tướng muộn nhất ở lượt thứ 121), và **Chắc chắn ra
tướng Mystic (201 lượt)**, tức 10,050 medal; **10 lượt Covenant** và **10 lượt Mystic** điền 50 bookmark và 500 medal.

Kế hoạch cho biết:

- cần khoảng bao nhiêu lần refresh, và bao nhiêu lần là đủ trong 9/10 trường hợp;
- số Skystone cho chừng ấy lần refresh (3 Skystone mỗi lần), và Skystone đang có đủ trong bao nhiêu phần trăm trường hợp;
- số vàng để mua, và có đủ vàng không. Khi Friendship Points được tích ở mục *Vật phẩm cần mua*, số vàng tính cả số lần mua
  Friendship Points ước tính trong chừng ấy lần refresh (18,000 vàng mỗi lần);
- cảnh báo khi mục tiêu cần một món chưa được tích ở mục *Vật phẩm cần mua*, vì tool chỉ mua các món đã chọn.

**Tỉ lệ:** tab dùng bảng tỉ lệ Secret Shop Lv.13 mà game công bố. Bảng cho mỗi món một tỉ lệ: Friendship Points 19.18%,
Covenant Bookmarks 0.66%, Mystic Medals 0.17%, mỗi tướng trong 150 tướng 0.2%, còn lại là trang bị. Mỗi lần refresh shop bày
6 món khác nhau, bốc lần lượt theo các tỉ lệ đó, nên khả năng một lần refresh có một món cao hơn tỉ lệ của món đó trong bảng:
Covenant Bookmarks hiện ra ở 4.28% số lần refresh (khoảng 70 Skystone cho mỗi lần mua), Mystic Medals ở 1.12% (khoảng 268
Skystone cho mỗi lần mua) và Friendship Points ở 72.5%. Dòng cuối của kế hoạch ghi tỉ lệ và nguồn của nó: "Tỉ lệ: Covenant
4.28%, Mystic 1.12% mỗi lần refresh, theo bảng tỉ lệ Secret Shop Lv.13 trong game". Lịch sử của bạn không làm đổi các tỉ lệ này.

## Cài đặt trong tool

| Mục | Ý nghĩa |
|---|---|
| Steam / Giả lập | Game đang chạy ở đâu. Tool nhớ lựa chọn của bạn; lần đầu tool chọn cái nó tìm thấy |
| Các nút góc trên bên phải | Âm báo khi xong (tiếng khác khi gặp lỗi; một tiếng ngắn kèm nháy biểu tượng trên taskbar khi tool đang chờ bạn sửa cửa sổ game); ghim game lên trên cùng (tắt hoặc đóng tool thì cửa sổ game về lại như trước); hiện thanh theo dõi nhỏ (khi đang chạy); nền sáng / tối; tách riêng bên phải: Arkysuite trên GitHub, *Báo lỗi hoặc góp ý* (một nút con bọ có menu) và *Ủng hộ Arkysuite* (sắp có) |
| Mua tối đa (cạnh từng món) | Số lần mua mỗi món trong một lần chạy; tool dừng khi mọi món đã tích đều đủ |
| Refresh tối đa | 1 lần refresh = 3 Skystone; tổng Skystone hiện ngay bên cạnh |
| Ô để trống (*vô hạn*) | Không giới hạn. Chưa đặt giới hạn refresh thì tool hỏi lại trước khi chạy |
| Thanh theo dõi nhỏ khi chạy | Một thanh nhỏ luôn nằm trên cùng thay cho cửa sổ trong lúc chạy |
| *Nâng cao:* Cỡ game + Đổi | Chỉ với Steam. Kích thước cửa sổ game (16:9). **Bắt đầu** và **Quét thử** cũng tự đổi khi cửa sổ không đúng 16:9 hoặc hẹp hơn 960 px |
| *Nâng cao:* Tự mở lại game khi bị thu nhỏ | Với Steam, và MEmu (đọc từ cửa sổ). Mở lại game ở phía sau, không chiếm focus, và ghi một dòng vào nhật ký mỗi lần mở lại |
| *Nâng cao:* Địa chỉ ADB | Chỉ với giả lập. Để trống: tool tự tìm giả lập |
| *Nâng cao:* Nhịp / vị trí click ngẫu nhiên | Chờ 0.1–0.2 giây trước mỗi click / bấm vào một điểm ngẫu nhiên trong nút. Mặc định tắt. **Không** bảo vệ tài khoản của bạn |
| *Nâng cao:* Phím tắt dừng | Bấm vào ô rồi nhấn tổ hợp phím: Ctrl hoặc Alt kèm một phím, hoặc F1–F24 / Scroll Lock đứng riêng |

## Kiểm tra an toàn

- Trước khi xác nhận mua, món trong popup phải đúng món cần mua; sai thì tool bấm huỷ và dừng.
- Sau khi mua, vàng phải giảm đúng bằng giá. Sau khi refresh, Skystone phải giảm đúng 3 và danh sách phải đổi.
  Nút **Confirm** của refresh chỉ được bấm một lần, nên server chậm cũng không gây refresh hai lần.
- Bấm **Dừng** khi popup refresh đang mở thì tool bấm *Cancel*, không tốn Skystone (ra mắt ở bản 1.4.0).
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
| Không đọc được số vàng / Skystone | Chọn cỡ từ 1280 × 720 trở lên rồi bấm **Đổi** |
| Cửa sổ game quá nhỏ / đang thu nhỏ / tràn ra ngoài màn hình | Kéo rộng ít nhất 720 px, mở lại hoặc kéo vào trong màn hình (**Bắt đầu**: tool chờ tối đa 5 phút; **Quét thử**: dừng ngay). Với MEmu, phần hình game trong cửa sổ phải rộng ít nhất 720 px, nên kéo cửa sổ rộng hơn một chút |
| Game đang ở chế độ toàn màn hình | Chuyển game sang chế độ cửa sổ |

**Báo lỗi** và **Góp ý** (ra mắt ở bản 1.4.0): nút hình con bọ ở góc trên bên phải mở menu gồm *Báo lỗi…* và *Góp ý…*. Mỗi mục mở một cửa sổ nhỏ; bấm **Xem** ở đó để xem trước phần thông tin kỹ thuật Arkysuite gửi kèm: cỡ cửa sổ game hoặc màn hình giả lập, cách tool
chụp màn hình và bấm, lý do dừng của lần chạy gần nhất. **Tạo file** tạo một file zip để đính kèm vào form: phần tự kiểm tra mới, cài
đặt, lịch sử và log của năm lần chạy gần nhất. Ảnh chụp game chỉ được thêm khi bạn tích chọn, vì ảnh có thể hiện tên trong game của
bạn. Sau đó chọn **Tiếp tục trên GitHub** (công khai, cần tài khoản GitHub miễn phí) hoặc **Gửi riêng** (không cần tài khoản):
trình duyệt mở form. Chưa có gì được đăng cho tới khi bạn bấm nút gửi; thông tin kỹ thuật hiện trong cửa sổ nằm trong đường dẫn trình
duyệt mở. Số serial của điện thoại thật nối qua ADB được
thay bằng `<device>`. Xem [Lỗi và góp ý](../../docs/README.vi.md#lỗi-và-góp-ý). Tool luôn lưu ảnh quanh mỗi lần mua và refresh, cùng vài
giây ngay trước lỗi, vào `logs/diag/` (5 lần chạy gần nhất); tích *Kèm ảnh chụp game* để thêm các ảnh mới nhất vào file báo lỗi.

**Xoá lần chạy khỏi lịch sử** (ra mắt ở bản 1.4.0): ở tab *Lịch sử*, chọn một hoặc nhiều lần chạy (Ctrl+bấm hoặc Shift+bấm, Ctrl+A để
chọn mọi lần chạy trong bảng, tức 200 lần mới nhất) rồi bấm **Xoá**, phím Delete, hoặc bấm chuột phải và chọn **Xoá**
(**Xoá N lần chạy** khi chọn nhiều). Các lần chạy mất ngay, số tổng được tính
lại. **Xoá tất cả** hỏi lại trước. Muốn lấy lại, bấm **Hoàn tác** cạnh dòng "Đã xoá … lần chạy" (hoặc Ctrl+Z) trước khi
chọn lần chạy khác, chạy tool lần nữa hay đóng tool. Nút **Xoá** và **Xoá tất cả** tắt khi tool đang chạy. Nếu `history.csv`
đang mở trong Excel, hãy đóng nó trước.

Mọi thứ tool lưu (cài đặt, lịch sử, log, ảnh, file báo lỗi) nằm ở `%LOCALAPPDATA%\Arkysuite\secret-shop` (nút **Mở thư mục dữ liệu** ở
tab *Lịch sử*). Đến bản 1.3.0 dữ liệu nằm ở `%LOCALAPPDATA%\E7SecretShop`; lần mở đầu tiên của bản mới hơn tự chuyển
sang và ghi lại trong log.

## Cho nhà phát triển

Cần Python 3.12 trên Windows. `run.bat` tạo `.venv` và mở tool; `.venv\Scripts\python.exe tests\run_tests.py` chạy test không cần game;
`app.py --selftest` ghi `selftest.txt` mà không bấm gì. Bản tải về được dựng từ thư mục gốc (xem README chính).

Với Steam, tool chụp game bằng `PrintWindow` (vẫn chụp được khi bị che) và gửi thông điệp chuột thẳng vào cửa sổ game (chuột thật không
di chuyển). Trong giả lập, `shared/adb_game.py` chụp màn hình và bấm qua socket của adb server; tool chỉ chạy adb.exe của giả lập để tìm
máy, xem game đã mở chưa, hoặc khi server không trả lời. Ảnh màn hình lấy từ DLL của chính giả lập (`ldopengl` của LDPlayer, `nemu_ipc`
của MuMu, xem `shared/emu_capture.py`) nếu giả lập có DLL đó và ảnh của DLL khớp với ảnh `screencap`, không thì lấy bằng `screencap`.
MEmu cho ảnh `screencap` gần như toàn trắng nên được đọc từ cửa sổ vẽ của nó bằng `PrintWindow` (`WindowCapture` trong
`shared/emu_capture.py`).
Bấm và vuốt qua [MaaTouch](../../shared/maatouch/README.md#tiếng-việt) đi kèm (`shared/maatouch.py`), không được thì bằng `input`. Tool
phân biệt các máy theo chương trình đang nghe ở cổng ADB của từng máy, nên vẫn tìm đúng giả lập khi BlueStacks và LDPlayer cùng dùng cổng
5555. Dù chạy ở đâu, tool cũng nhận ra màn hình, vật phẩm bằng so khớp ảnh mẫu.

| File | Việc |
|---|---|
| `app.py` | Giao diện (Tkinter) |
| `e7bot.py` | Lõi: chụp, bấm, nhận diện, vòng lặp chính, giới hạn |
| `ocr.py` | Đọc vàng / Skystone bằng hai bộ đọc chữ số độc lập; chỉ tin số khi cả hai khớp nhau |
| `i18n.py` | Chữ trên giao diện bằng tiếng Anh và tiếng Việt (trừ tab Kế hoạch triệu hồi) |
| `planner.py` | Tab Kế hoạch triệu hồi: tỉ lệ theo bảng Secret Shop Lv.13 của game, ước tính số lần refresh / Skystone / vàng (có chữ tiếng Anh và tiếng Việt riêng) |
| `build_assets.py` | Dựng ảnh mẫu trong `assets/` từ ảnh chụp trong `calib/` |
| `check_vision.py`, `tests/` | Kiểm tra không cần game trên ảnh chụp trong `calib/` |

**Khi giao diện game thay đổi:** đặt ảnh chụp shop mới vào `calib/`, chỉnh toạ độ cắt trong `build_assets.py` nếu cần, chạy nó, rồi chạy
`check_vision.py` và các test.

## Giấy phép

GPLv3, xem [LICENSE](../../LICENSE). MaaTouch đi kèm (dùng để bấm trong giả lập) theo giấy phép Apache License 2.0: xem
[shared/maatouch](../../shared/maatouch/README.md#tiếng-việt).
