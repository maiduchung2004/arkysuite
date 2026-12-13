# Arkysuite: bộ tool Epic Seven cho PC

[English](../README.md) | **Tiếng Việt**

<img src="logo.png" width="96" align="right" alt="Logo Arkysuite">

Năm tool *Epic Seven* (Epic 7, E7) miễn phí, mã nguồn mở cho Windows trong một cửa sổ: **tự refresh Secret Shop**,
**tự đánh lặp một bàn / chạy cốt truyện (auto repeat battle)**, **trợ lý draft RTA (World Arena)**, **chấm điểm trang bị** và
**Artena's Idle Forge** tự chơi sự kiện cùng tên — kèm **ứng dụng Android** cho Secret Shop và Artena's Idle Forge. Giao diện có đầy đủ **tiếng Việt** và tiếng Anh.

**Trang web:** <https://maiduchung2004.github.io/arkysuite/>

> **Tự chịu rủi ro khi sử dụng.** Secret Shop, Auto Repeat Battle và Artena's Idle Forge tự bấm trong game thay bạn. Việc này có thể vi phạm Điều khoản
> dịch vụ của game và khiến tài khoản bị khoá. Draft Helper chỉ đọc màn hình, nhưng cũng chưa ai xác nhận là được phép. Arkysuite là dự
> án không chính thức do người chơi làm, không liên quan tới Smilegate hay Super Creative. Xem
> [tuyên bố miễn trách nhiệm](#tuyên-bố-miễn-trách-nhiệm).

| Tool | Làm gì | Bấm thay bạn? |
|---|---|---|
| [Secret Shop](../secret-shop/docs/README.vi.md) | Refresh Secret Shop và mua Covenant Bookmarks, Mystic Medals, Friendship Points trong giới hạn bạn đặt. Tính số lần refresh cần cho mục tiêu triệu hồi | Có |
| [Auto Repeat Battle](../auto-repeat-battle/docs/README.vi.md) | Đánh lặp một bàn hoặc tự chạy qua các bàn Cốt truyện, có giới hạn Leif và thời gian | Có |
| [Draft Helper](../draft-helper/docs/README.vi.md) | Đọc lượt draft World Arena, gợi ý pre-ban, pick, ban cuối và cho biết ai đi trước | Không |
| [Gear Check](../gear-check/docs/README.vi.md) | Hiện điểm trang bị (Equipment Score), điểm sau khi reforge và khả năng đạt điểm mục tiêu nếu cường hoá tiếp | Không |
| [Artena's Idle Forge](../idle-forge/docs/README.vi.md) | Tự chơi sự kiện cùng tên khi game vẫn mở: bán hết khi kho đầy (hoặc khi kho có đủ số món bạn đặt), mua nâng cấp, bấm FEVER khi đủ 100%, bấm Challenge khi đủ 4 điều kiện và đã mua hết nâng cấp, nhận thưởng Mission, Request. Cần có nâng cấp Auto Forging. Bản Steam hoặc giả lập Android, hoặc trên điện thoại với ứng dụng Android | Có |

![Secret Shop](../secret-shop/docs/screenshot-vi.png)
![Draft Helper](../draft-helper/docs/screenshot-draft-vi.png)

## Cài đặt

Cần Windows 10 (bản 2004 trở lên) hoặc Windows 11, và *Epic Seven* bản PC để tiếng **English**, chạy ở **chế độ cửa sổ**
(đã thử với bản Steam). Secret Shop, Auto Repeat Battle và Artena's Idle Forge chạy được cả bản Android của game trong giả lập (BlueStacks, MuMu, LDPlayer, NoxPlayer,
MEmu): xem [Giả lập](../secret-shop/docs/README.vi.md#giả-lập).

1. Tải `Arkysuite-Setup.exe` ở trang [GitHub Releases](https://github.com/maiduchung2004/arkysuite/releases/latest).
2. Chạy file đó. Nó cài Arkysuite cho riêng tài khoản Windows của bạn (không cần quyền admin) và thêm vào menu Start.
3. Mở Arkysuite rồi chọn một tool ở bên trái.

**Bản Android (Secret Shop, Artena's Idle Forge):** Tải `Arkysuite.apk` ở trang [GitHub Releases](https://github.com/maiduchung2004/arkysuite/releases/latest) (cần Android 8.0 trở lên). Mở ứng dụng và bấm **☰** ở góc trên bên trái (hoặc tên tool) để mở danh sách tool rồi chọn tool. Cấp quyền **Trợ năng** và **Hiển thị trên ứng dụng khác**, bấm **Mở bảng nổi** và cho phép chia sẻ màn hình, rồi mở Secret Shop hoặc màn sự kiện trong game và bấm **Bắt đầu** trên bảng nổi.

> Google Play Protect báo *"Đã chặn ứng dụng để bảo vệ thiết bị của bạn"*? Xem [Đã chặn ứng dụng để bảo vệ thiết bị của bạn](#đã-chặn-ứng-dụng-để-bảo-vệ-thiết-bị-của-bạn).

Chương trình không có chữ ký số: nếu Windows hiện *"Windows protected your PC"*, bấm **More info → Run anyway**. Một số phần mềm diệt
virus cảnh báo các tool bấm vào cửa sổ khác; bạn có thể [tự dựng](#chạy-từ-mã-nguồn) thay vì tải. Để kiểm tra file tải về, so
`(Get-FileHash Arkysuite-Setup.exe).Hash` với mã SHA-256 hiện cạnh file đó trên trang Releases (chữ hoa hay chữ thường đều được).

Để kiểm tra bản cập nhật, bấm số phiên bản dưới Arky rồi chọn **Kiểm tra bản cập nhật**. Bộ cài thay thế phiên bản đang dùng và giữ
nguyên cài đặt của bạn.

**Gỡ cài đặt:** *Settings → Apps → Installed apps → Arkysuite → Uninstall*. Cài đặt của bạn vẫn còn trong các thư mục dữ liệu ghi ở
dưới; muốn thì xoá luôn.

### Đã chặn ứng dụng để bảo vệ thiết bị của bạn

Thông báo này do Google Play Protect hiện, không phải do ứng dụng bị lỗi. Play Protect chặn mọi ứng dụng dùng dịch vụ **Trợ năng**
khi cài từ trình duyệt, ứng dụng nhắn tin hoặc trình quản lý file. Arkysuite cần Trợ năng để bấm thay bạn, nên thông báo không có
nút *Vẫn cài đặt*. Chỉ tải `Arkysuite.apk` ở trang GitHub Releases, rồi làm theo một trong hai cách:

- **Trên điện thoại:** mở **Cửa hàng Play** → ảnh hồ sơ → **Play Protect** → **Cài đặt** (bánh răng), tắt **Quét ứng dụng bằng
  Play Protect** (không tắt được khi đang gọi điện). Cài `Arkysuite.apk`, rồi bật lại **Quét ứng dụng bằng Play Protect** ngay.
- **Từ máy tính:** bật gỡ lỗi USB trên điện thoại, cắm vào máy tính và chạy `adb install -r Arkysuite.apk`.

Từ Android 13 trở lên, nếu công tắc Trợ năng của Arkysuite bị mờ, mở **Thông tin ứng dụng** → dấu ba chấm (góc trên phải) →
**Cho phép cài đặt bị hạn chế**. Ứng dụng cũng hướng dẫn các bước này.

Nếu ai đó đang gọi điện cho bạn mà bảo tắt Play Protect thì đó là lừa đảo: hãy cúp máy.

## Nên biết

- Arkysuite có tiếng Anh và tiếng Việt, lúc đầu theo ngôn ngữ của Windows. Đổi bằng cách bấm vào số phiên bản dưới Arky rồi chọn
  *Ngôn ngữ*; mọi tool đổi theo.
- Lần đầu mở Secret Shop, Auto Repeat Battle hoặc Artena's Idle Forge, bạn phải đồng ý một cảnh báo (*Tôi đã hiểu*) thì tool mới mở.
- Mỗi lúc chỉ chạy được một tool tự bấm.
- Lần đầu mở Draft Helper, nó tải khoảng 42 MB ảnh (một hai phút; nếu đóng giữa chừng, lần mở sau tải tiếp).
- Nếu game chạy bằng quyền admin, Secret Shop tự mở lại bằng quyền admin trong cửa sổ riêng.
- Draft Helper đã đọc đúng mọi pick và ban trong 28 trận được ghi lại, nhưng chưa được thử trong trận đang diễn ra.
- Bấm số phiên bản dưới Arky để mở **Danh sách việc cần làm** (chọn máy chủ và bật nhắc để Windows báo một lần mỗi kỳ reset cho các việc chưa tích trong hai giờ cuối) hoặc bật **Đóng xuống khay hệ thống**. Lời nhắc chạy khi Arkysuite đang mở, kể cả khi cửa sổ đã ẩn xuống khay. Khi đang ở khay, Windows báo khi một tool chạy xong hoặc dừng vì lỗi; bấm vào thông báo để mở tool đó.

## Dữ liệu của bạn và mạng

Không tài khoản, không gửi số liệu sử dụng, không quảng cáo. Arkysuite không đọc bộ nhớ, file hay lưu lượng mạng của game.
Dữ liệu của bạn nằm ở `%LOCALAPPDATA%\Arkysuite`, gồm cài đặt, log và các lượt draft đã ghi. Secret Shop dùng thư mục con `secret-shop`.
Khi mở lần đầu, Secret Shop có thể chuyển dữ liệu từ `%LOCALAPPDATA%\E7SecretShop`, thư mục đã dùng đến bản `1.3.0`.

Arkysuite hỏi `api.github.com` tối đa một lần mỗi ngày xem có bản mới không (bấm vào số phiên bản dưới Arky để tắt), và khi bạn
bấm *Kiểm tra bản cập nhật*. Ngoài ra chỉ Draft Helper dùng internet; nút *Báo lỗi* và *Góp ý* chỉ mở trình duyệt của bạn:

| Khi nào | Kết nối tới |
|---|---|
| Lần mở đầu tiên, *Cập nhật dữ liệu* | `static-pubcomm.onstove.com` (danh sách tướng và vật phẩm chính thức, ảnh vật phẩm), `raw.githubusercontent.com` / `api.github.com` (ảnh tướng từ [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp)) |
| *Cập nhật dữ liệu*, tự cập nhật | `e7api.onstove.com` (lịch sử trận chính thức, mỗi lần một yêu cầu) |
| *Thành tích* | `static-pubcomm.onstove.com` (tên người chơi, nếu bạn nhập tên), `e7api.onstove.com` (lịch sử trận của bạn) |
| *Báo lỗi*, *Góp ý* | Arkysuite mở trình duyệt tới `github.com` hoặc trang báo lỗi (`maiduchung2004.github.io`), nơi dẫn đến form gửi riêng trên `tally.so`. Đường dẫn mở trong trình duyệt chứa thông tin kỹ thuật hiện trong cửa sổ. Bạn bấm nút gửi trên trang để đăng báo cáo |

Tự cập nhật **mặc định bật** trong Draft Helper; mỗi bản phát hành cũng đã kèm dữ liệu trận mới.

Ứng dụng Android chỉ dùng internet để hỏi `api.github.com` xem có bản mới không (tắt **Báo khi có bản mới** trong menu của
ứng dụng để thôi tự kiểm tra), và khi bạn bấm *Kiểm tra bản cập nhật*. Nút báo lỗi của ứng dụng không tự gửi gì: **Gửi email**
mở ứng dụng email, còn **Mở trang báo lỗi GitHub** mở trình duyệt (xem [Lỗi và góp ý](#lỗi-và-góp-ý)). Chưa có gì được gửi
cho tới khi bạn tự gửi email hoặc gửi issue.

## Chạy từ mã nguồn

Cần Python 3.12 trên Windows.

1. Chạy `run.bat` một lần trong `secret-shop`, `auto-repeat-battle`, `draft-helper`, `gear-check` và `idle-forge` (mỗi tool tự tạo môi trường Python riêng).
2. Trong Draft Helper, mở *Dữ liệu* và bấm **Cập nhật dữ liệu** (khoảng 40 phút): dữ liệu trận không có trong repository.
3. Chạy `run.bat` trong thư mục chính.

`build_exe.bat` dựng `dist\Arkysuite-Setup.exe` và mã SHA-256. Script cần [Inno Setup 6](https://jrsoftware.org/isdl.php) và đọc `VERSION`
từ [`shared/hub_link.py`](../shared/hub_link.py). Khi phát hành, dùng cùng số phiên bản và thêm tiền tố `v` cho tag. Sau bước 1 và 2,
`python tests\run_tests.py` kiểm tra cửa sổ chung mà không mở game.

| Đường dẫn | Nội dung |
|---|---|
| `hub.py` | Cửa sổ chung (chỉ dùng thư viện có sẵn của Python) |
| `shared/` | Mã các tool dùng chung: nối với cửa sổ chung, giao diện, cách ghi số, phím tắt dừng, kết nối giả lập (ADB, chụp màn hình, MaaTouch), nút GitHub và Ủng hộ, cửa sổ Báo lỗi / Góp ý |
| `secret-shop/`, `auto-repeat-battle/`, `draft-helper/`, `gear-check/`, `idle-forge/` | Năm tool bản PC, mỗi tool một tiến trình riêng |
| `android/` | Ứng dụng Android cho Secret Shop và Artena's Idle Forge (`:core` Kotlin/JVM + `:app`) |
| `docs/` | Trang web, logo và ảnh |
| `Arkysuite.spec`, `build_exe.bat` | Dựng bản `.exe` |
| `tests/` | Test của cửa sổ chung |

Chú thích trong mã viết bằng tiếng Việt. Ảnh chụp game dùng cho test nhận dạng (`calib/`) không được công bố vì có tên người chơi khác,
nên phần lớn test của Secret Shop và bài tự kiểm tra của Auto Repeat Battle không chạy được từ bản mới tải về.

## Lỗi và góp ý

Mỗi tool có nút **hình con bọ** ở góc trên bên phải, bấm vào mở menu **Báo lỗi…** và **Góp ý…**. Khi một
tool dừng vì lỗi, cửa sổ Arkysuite còn có nút **Báo lỗi này** cạnh nút **Bắt
đầu**. Cả hai đều mở một cửa sổ nhỏ trước, từ đó mới mở trình duyệt. Trong cửa sổ *Báo lỗi*, bấm **Xem** để xem phần thông tin kỹ thuật
Arkysuite gửi kèm: phiên bản, Windows và tool đang làm gì, trong đó tên người dùng Windows, tên máy và thư mục đã được thay bằng `<…>`. Cửa sổ
này còn tạo được file gồm log và cài đặt để gửi kèm; ảnh chụp game chỉ được thêm khi bạn tích chọn, vì ảnh có thể hiện tên người
chơi. Sau đó bạn chọn một cách gửi và trình duyệt sẽ mở ra:

- **Tiếp tục trên GitHub**: một issue công khai, thông tin kỹ thuật đã điền sẵn. Cần tài khoản GitHub (miễn phí).
- **Gửi riêng**: một form chỉ người làm Arkysuite đọc được. Không cần tài khoản. Trình duyệt mở form với thông tin kỹ thuật đã
  điền sẵn.

Arkysuite không tự gửi gì cả. Chưa có gì được đăng cho tới khi bạn bấm nút gửi; thông tin kỹ thuật hiện trong cửa sổ nằm trong đường
dẫn trình duyệt mở (bỏ tích *Gửi kèm thông tin kỹ thuật* nếu không muốn gửi kèm). Arkysuite còn chép thông tin này, kèm các dòng
log cuối, vào clipboard để bạn dán bằng Ctrl+V nếu ô trong form còn trống. Không có tài khoản GitHub hoặc dùng bản cũ hơn?
Hãy bắt đầu từ [trang báo lỗi](https://maiduchung2004.github.io/arkysuite/report/). Ghi rõ tool, phiên bản, cỡ cửa sổ game
và điều bạn mong đợi. Nếu bản Secret Shop đang dùng có nút **Đóng gói báo lỗi** trong tab *Lịch sử*, dùng nút đó để tạo file gửi kèm.
Nếu gặp vấn đề bảo mật, xem [SECURITY.md](../SECURITY.md).

Trong **ứng dụng Android**, nút báo lỗi trên thanh trên cùng có hai cách gửi:

- **Gửi email**: ứng dụng email mở thư gửi tới `arkysuite@gmail.com`, đã điền sẵn phiên bản ứng dụng, tool, đời máy và phiên
  bản Android, kèm gói chẩn đoán của lần chạy gần nhất (nhật ký và vài ảnh màn hình game, có thể hiện tên người chơi). Chỉ nhà
  phát triển xem được.
- **Mở trang báo lỗi GitHub**: ứng dụng lưu gói chẩn đoán vào máy trước (thư mục *Downloads*), rồi trình duyệt mở form issue
  công khai, đã điền sẵn tool, phiên bản và thiết bị. Đính kèm file đó vào issue.

## Tuyên bố miễn trách nhiệm

- Dự án không chính thức do người chơi làm, **không liên quan, không được bảo trợ hay hỗ trợ** bởi Smilegate, Super Creative, STOVE hay
  Steam. *Epic Seven*, các nhân vật (kể cả Arky) cùng mọi tên gọi và hình ảnh liên quan thuộc về chủ sở hữu. Logo là hình tự vẽ.
- Tool tự động có thể vi phạm Điều khoản dịch vụ của game; nhà phát hành có thể **khoá tạm thời hoặc vĩnh viễn** tài khoản dùng chúng.
  Không cài đặt nào ngăn được điều đó. **Việc có dùng hay không và chấp nhận rủi ro đó là quyết định của riêng bạn.**
- Phần mềm được cung cấp **"nguyên trạng", không kèm bất kỳ bảo đảm nào**. Tác giả không chịu trách nhiệm cho bất kỳ mất mát nào, kể cả
  việc tài khoản bị khoá và mất Skystone, vàng, vật phẩm hay tài nguyên khác trong game.
- Game có thể thay đổi bất cứ lúc nào khiến một tool chạy sai. Hãy theo dõi những lần chạy đầu, đặt giới hạn, và dừng ngay khi thấy bất
  thường.
- Bạn tự chịu trách nhiệm tuân thủ điều khoản của game và pháp luật nơi bạn sống.

## Giấy phép

GPLv3, xem [LICENSE](../LICENSE). Giấy phép áp dụng cho mã nguồn, không áp dụng cho tên gọi và hình ảnh của game. MaaTouch đi kèm
(dùng để bấm trong giả lập) theo giấy phép Apache License 2.0: xem [shared/maatouch](../shared/maatouch/README.md#tiếng-việt).
