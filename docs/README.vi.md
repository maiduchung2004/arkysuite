# Arkysuite: bộ tool Epic Seven cho PC

[English](../README.md) | **Tiếng Việt**

<img src="logo.png" width="96" align="right" alt="Logo Arkysuite">

Ba tool *Epic Seven* (Epic 7, E7) miễn phí, mã nguồn mở cho Windows trong một cửa sổ: **tự refresh Secret Shop**,
**tự đánh lặp một bàn (auto repeat battle)** và **trợ lý draft RTA (World Arena)**. Giao diện có đầy đủ **tiếng Việt** và tiếng Anh.

**Trang web:** <https://maiduchung2004.github.io/arkysuite/>

> **Tự chịu rủi ro khi sử dụng.** Secret Shop và Auto Repeat Battle tự bấm trong game thay bạn. Việc này có thể vi phạm Điều khoản
> dịch vụ của game và khiến tài khoản bị khoá. Draft Helper chỉ đọc màn hình, nhưng cũng chưa ai xác nhận là được phép. Arkysuite là dự
> án không chính thức do người chơi làm, không liên quan tới Smilegate hay Super Creative. Xem
> [tuyên bố miễn trách nhiệm](#tuyên-bố-miễn-trách-nhiệm).

| Tool | Làm gì | Bấm thay bạn? |
|---|---|---|
| [Secret Shop](../secret-shop/docs/README.vi.md) | Refresh Secret Shop và mua Covenant Bookmarks, Mystic Medals, Friendship Points trong giới hạn bạn đặt | Có |
| [Auto Repeat Battle](../auto-repeat-battle/docs/README.vi.md) | Đánh lặp một bàn, ví dụ cho nhiệm vụ Specialty Change | Có |
| [Draft Helper](../draft-helper/docs/README.vi.md) | Đọc lượt draft World Arena và gợi ý pre-ban, pick, ban cuối | Không |

![Secret Shop](../secret-shop/docs/screenshot-vi.png)
![Draft Helper](../draft-helper/docs/screenshot-draft-vi.png)

## Cài đặt

Cần Windows 10 (bản 2004 trở lên) hoặc Windows 11, và *Epic Seven* bản PC để tiếng **English**, chạy ở **chế độ cửa sổ**
(đã thử với bản Steam). Secret Shop chạy được cả bản Android của game trong giả lập (BlueStacks, MuMu, LDPlayer, NoxPlayer,
MEmu): xem [Giả lập](../secret-shop/docs/README.vi.md#giả-lập).

1. Tải `Arkysuite-Setup.exe` ở trang **Releases**.
2. Chạy file đó. Nó cài Arkysuite cho riêng tài khoản Windows của bạn (không cần quyền admin) và thêm vào menu Start.
3. Mở Arkysuite rồi chọn một tool ở bên trái.

Chương trình không có chữ ký số: nếu Windows hiện *"Windows protected your PC"*, bấm **More info → Run anyway**. Một số phần mềm diệt
virus cảnh báo các tool bấm vào cửa sổ khác; bạn có thể [tự dựng](#chạy-từ-mã-nguồn) thay vì tải. Để kiểm tra file tải về, so
`(Get-FileHash Arkysuite-Setup.exe).Hash` với `Arkysuite-Setup.exe.sha256`.

**Cập nhật:** khi có bản mới, Arky (góc dưới bên trái) sẽ báo; muốn tự kiểm tra, bấm vào số phiên bản dưới Arky rồi chọn
*Kiểm tra bản cập nhật*. Chạy file `Arkysuite-Setup.exe` mới: nó thay bản cũ và giữ nguyên cài đặt của bạn.
**Gỡ cài đặt:** *Settings → Apps → Installed apps → Arkysuite → Uninstall*. Cài đặt của bạn vẫn còn trong các thư mục dữ liệu ghi ở
dưới; muốn thì xoá luôn.

## Nên biết

- Arkysuite có tiếng Anh và tiếng Việt, lúc đầu theo ngôn ngữ của Windows. Đổi bằng cách bấm vào số phiên bản dưới Arky rồi chọn
  *Ngôn ngữ*; mọi tool đổi theo.
- Lần đầu mở Secret Shop hoặc Auto Repeat Battle, bạn phải đồng ý một cảnh báo (*Tôi đã hiểu*) thì tool mới mở.
- Mỗi lúc chỉ chạy được một tool tự bấm.
- Lần đầu mở Draft Helper, nó tải khoảng 42 MB ảnh (một hai phút; nếu đóng giữa chừng, lần mở sau tải tiếp).
- Nếu game chạy bằng quyền admin, Secret Shop tự mở lại bằng quyền admin trong cửa sổ riêng.
- Draft Helper đã đọc đúng mọi pick và ban trong 28 trận được ghi lại, nhưng chưa được thử trong trận đang diễn ra.

## Dữ liệu của bạn và mạng

Không tài khoản, không gửi số liệu sử dụng, không quảng cáo. Arkysuite không đọc bộ nhớ, file hay lưu lượng mạng của game.
Dữ liệu của bạn nằm ở `%LOCALAPPDATA%\Arkysuite` (cài đặt, log, các lượt draft đã ghi) và `%LOCALAPPDATA%\E7SecretShop` (Secret Shop).

Arkysuite hỏi `api.github.com` tối đa một lần mỗi ngày xem có bản mới không (bấm vào số phiên bản dưới Arky để tắt), và khi bạn
bấm *Kiểm tra bản cập nhật*. Ngoài ra chỉ Draft Helper dùng internet:

| Khi nào | Kết nối tới |
|---|---|
| Lần mở đầu tiên, *Cập nhật dữ liệu* | `static-pubcomm.onstove.com` (danh sách tướng và vật phẩm chính thức, ảnh vật phẩm), `raw.githubusercontent.com` / `api.github.com` (ảnh tướng từ [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp)) |
| *Cập nhật dữ liệu*, tự cập nhật | `e7api.onstove.com` (lịch sử trận chính thức, mỗi lần một yêu cầu) |
| *Thành tích* | `static-pubcomm.onstove.com` (tên người chơi, nếu bạn nhập tên), `e7api.onstove.com` (lịch sử trận của bạn) |

Tự cập nhật **mặc định tắt**; mỗi bản phát hành đã kèm dữ liệu trận mới.

## Chạy từ mã nguồn

Cần Python 3.12 trên Windows.

1. Chạy `run.bat` một lần trong `secret-shop`, `auto-repeat-battle` và `draft-helper` (mỗi tool tự tạo môi trường Python riêng).
2. Trong Draft Helper, mở *Dữ liệu* và bấm **Cập nhật dữ liệu** (khoảng 40 phút): dữ liệu trận không có trong repository.
3. Chạy `run.bat` trong thư mục chính.

`build_exe.bat` dựng `dist\Arkysuite-Setup.exe` và mã SHA-256 của nó (cần [Inno Setup 6](https://jrsoftware.org/isdl.php)); trước mỗi lần phát hành, tăng `VERSION` trong `shared/hub_link.py`
và đặt tag là `v` + số đó. `python tests\run_tests.py` kiểm tra cửa sổ chung (sau bước 1 và 2;
không bao giờ đụng tới game).

| Đường dẫn | Nội dung |
|---|---|
| `hub.py` | Cửa sổ chung (chỉ dùng thư viện có sẵn của Python) |
| `shared/` | Mã các tool dùng chung: nối với cửa sổ chung, giao diện, phím tắt dừng, nút GitHub và Ủng hộ |
| `secret-shop/`, `auto-repeat-battle/`, `draft-helper/` | Ba tool, mỗi tool một tiến trình riêng |
| `docs/` | Trang web, logo và ảnh |
| `Arkysuite.spec`, `build_exe.bat` | Dựng bản `.exe` |
| `tests/` | Test của cửa sổ chung |

Chú thích trong mã viết bằng tiếng Việt. Ảnh chụp game dùng cho test nhận dạng (`calib/`) không được công bố vì có tên người chơi khác,
nên phần lớn test của Secret Shop và bài tự kiểm tra của Auto Repeat Battle không chạy được từ bản mới tải về.

## Lỗi và góp ý

Mở một issue, ghi rõ tool, phiên bản, cỡ cửa sổ game và điều bạn mong đợi. Với Secret Shop, đính kèm file tạo bởi
**Create bug report** (tab *History*). Ảnh chụp màn hình có thể lộ tên người chơi của bạn. Vấn đề bảo mật: [SECURITY.md](../SECURITY.md).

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

MIT, xem [LICENSE](../LICENSE). Giấy phép áp dụng cho mã nguồn, không áp dụng cho tên gọi và hình ảnh của game.
