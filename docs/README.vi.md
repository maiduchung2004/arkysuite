# Arkysuite - Bộ tool Epic Seven cho PC, Android & iPhone

[English](../README.md) | **Tiếng Việt**

<img src="logo.png" width="96" align="right" alt="Logo Arkysuite">

Bộ tool *Epic Seven* miễn phí, mã nguồn mở trong một ứng dụng (tiếng Việt & tiếng Anh).  
**Trang web:** <https://maiduchung2004.github.io/arkysuite/> · **Tải về:** [GitHub Releases](https://github.com/maiduchung2004/arkysuite/releases/latest)

> **Tự chịu rủi ro khi sử dụng.** Các tool tự động sẽ bấm trong game thay bạn, có thể vi phạm Điều khoản dịch vụ của game và khiến tài khoản bị khoá. Arkysuite là dự án không chính thức do người chơi làm, không liên quan tới Smilegate hay Super Creative. Xem [tuyên bố miễn trách nhiệm](#tuyên-bố-miễn-trách-nhiệm).

## Các tool

| Tool | Chức năng | PC | Android | iPhone |
|---|---|:---:|:---:|:---:|
| [Secret Shop](../secret-shop/docs/README.vi.md) | Tự refresh Secret Shop, mua Covenant Bookmarks / Mystic Medals / Friendship Points theo giới hạn và tính kế hoạch triệu hồi. | ✓ | ✓ | ✓ |
| [Auto Repeat Battle](../auto-repeat-battle/docs/README.vi.md) | Đánh lặp một bàn hoặc tự chạy Cốt truyện, có giới hạn Leif và thời gian. | ✓ | ✓ | ✓ |
| [Draft Helper](../draft-helper/docs/README.vi.md) | Đọc lượt draft World Arena (RTA) và gợi ý pre-ban, pick, ban cuối *(chỉ đọc màn hình, không tự bấm)*. | ✓ | ✓ | — |
| [Gear Check](../gear-check/docs/README.vi.md) | Chấm điểm trang bị, săn Speed, xem thử Đá đổi / Reforge và đọc trang bị trực tiếp từ game *(chỉ đọc)*. | ✓ | — | — |
| [Artena's Idle Forge](../idle-forge/docs/README.vi.md) | Tự bán đồ, mua nâng cấp, bấm FEVER, Challenge và nhận thưởng Mission / Request *(cần nâng cấp Auto Forging)*. | ✓ | ✓ | ✓ |
| [Auto Arena](../auto-arena/docs/README.vi.md) | Tự chạy chế độ NPC và Người chơi, hỗ trợ lọc tướng đối thủ, đánh nhanh và làm mới *(đã thử với BlueStacks 5, chưa chạy thật trên Steam / STOVE)*. | ✓ | — | — |
| [Auto Labyrinth](../auto-labyrinth/docs/README.vi.md) *(đang phát triển)* | Tự đi Tirel Castle in Chaos, Khu 1 theo tuyến cố định *(chưa chạy thật trên Android và iPhone: hãy theo dõi lượt chạy đầu)*. | ✓ | ✓ | ✓ |

- **Ngôn ngữ game:** Game cần để tiếng Anh (English) khi dùng tính năng đọc màn hình (nhập tay trong Gear Check dùng được mọi ngôn ngữ).
- **PC:** Windows 10/11, dùng bản Steam / STOVE (chế độ cửa sổ) hoặc BlueStacks 5 ([hướng dẫn giả lập](../secret-shop/docs/README.vi.md#giả-lập)).
- **Điện thoại:** Android 8.0+ hoặc iOS 18+ (iPhone cần máy tính Windows để cài).

## Cài đặt

- **Windows:** Tải và chạy `Arkysuite-Setup.exe` tại [GitHub Releases](https://github.com/maiduchung2004/arkysuite/releases/latest) (không cần quyền admin). Nếu Windows hiện *"Windows protected your PC"*, chọn **More info → Run anyway** (app chưa có chữ ký số; có thể đối chiếu mã SHA-256 trên trang Releases hoặc xem [SECURITY.md](../SECURITY.md)). Để cập nhật, bấm số phiên bản dưới Arky → **Kiểm tra bản cập nhật**.
- **Android:** Tải và cài `Arkysuite.apk` tại [GitHub Releases](https://github.com/maiduchung2004/arkysuite/releases/latest). Cấp quyền **Trợ năng** và **Hiển thị trên ứng dụng khác**, bấm **Mở bảng nổi**, cho phép chia sẻ màn hình, rồi vào game bấm **Bắt đầu** *(Draft Helper tự theo dõi mà không cần quyền Trợ năng)*.
- **iPhone:** Cài `Arkysuite.ipa` từ máy tính Windows bằng Apple ID miễn phí. Bạn cần lại máy tính mỗi 7 ngày (cài lại) và sau mỗi lần iPhone khởi động lại (làm lại bước 4). Xem [hướng dẫn cài trên iPhone](IPHONE.vi.md).

### Đã chặn ứng dụng để bảo vệ thiết bị của bạn

Google Play Protect chặn mọi app dùng dịch vụ Trợ năng cài từ ngoài Play Store (không có nút *Vẫn cài đặt*). Chỉ tải `Arkysuite.apk` từ GitHub Releases, rồi chọn một trong hai cách:

- **Trên điện thoại:** **Cửa hàng Play** → ảnh hồ sơ → **Play Protect** → **Cài đặt** (bánh răng) → tắt **Quét ứng dụng bằng Play Protect**, cài `Arkysuite.apk`, rồi bật lại ngay *(không bao giờ tắt Play Protect khi đang gọi điện)*.
- **Từ máy tính:** Bật gỡ lỗi USB rồi chạy `adb install -r Arkysuite.apk`.
- **Android 13+ bị mờ công tắc Trợ năng:** **Thông tin ứng dụng** → `⋮` (góc trên phải) → **Cho phép cài đặt bị hạn chế**. Nếu báo **Trợ năng chưa kết nối**, vào **Cài đặt → Trợ năng → Arkysuite** tắt đi bật lại và kiểm tra giới hạn pin.

## Quyền riêng tư & mạng

- **Lưu cục bộ:** Không tài khoản, không quảng cáo. Arkysuite không đọc bộ nhớ, file hay lưu lượng mạng của game. Cài đặt và log chỉ lưu trên máy bạn (`%LOCALAPPDATA%\Arkysuite` trên PC).
- **Thống kê & báo lỗi tự động (tuỳ chọn):** Luôn tắt cho tới khi bạn bấm đồng ý một lần, có thể tắt bất cứ lúc nào và không bao giờ kèm tài khoản, ảnh chụp hay log.
- **Cập nhật & thông báo:** Kiểm tra bản mới và đọc thông báo ngắn từ tác giả (tắt bằng công tắc **Báo tin mới**).
- **Draft Helper:** Tải ảnh tướng/vật phẩm và dữ liệu trận chính thức từ STOVE và GitHub khi sử dụng.
- **Báo lỗi & ủng hộ:** Báo lỗi, góp ý và mã VietQR chỉ gửi đi khi bạn bấm **Gửi** hoặc **Tạo mã QR** (xem [SUPPORT.vi.md](SUPPORT.vi.md)).

## Chạy từ mã nguồn

Cần Python 3.12 trên Windows:

1. Chạy `run.bat` một lần trong từng thư mục tool (`secret-shop`, `auto-repeat-battle`, `draft-helper`, `gear-check`, `idle-forge`, `auto-labyrinth`, `auto-arena`).
2. Chạy `run.bat` ở thư mục chính.

Dựng bộ cài bằng `build_exe.bat` (cần [Inno Setup 6](https://jrsoftware.org/isdl.php)). Chạy kiểm thử bằng `python tests\run_tests.py`.

## Báo lỗi & góp ý

Bấm nút **hình con bọ** ở góc trên phải của tool để gửi báo lỗi hoặc góp ý trực tiếp tới tác giả. Chi tiết và kênh GitHub công khai: [SUPPORT.vi.md](SUPPORT.vi.md). Vấn đề bảo mật: [SECURITY.md](../SECURITY.md).

## Tuyên bố miễn trách nhiệm

- Dự án không chính thức do người chơi làm, **không liên quan, không được bảo trợ hay hỗ trợ** bởi Smilegate, Super Creative, STOVE hay Steam. *Epic Seven* cùng mọi hình ảnh, tên gọi liên quan thuộc về chủ sở hữu.
- Tool tự động có thể vi phạm Điều khoản dịch vụ của game và khiến tài khoản bị **khoá tạm thời hoặc vĩnh viễn**. Bạn tự quyết định và tự chịu rủi ro khi sử dụng.
- Phần mềm được cung cấp **"nguyên trạng"**, không kèm bất kỳ bảo đảm nào. Tác giả không chịu trách nhiệm cho mọi mất mát, kể cả việc bị khoá tài khoản hay mất tài nguyên trong game.

## Giấy phép

GPLv3 - xem [LICENSE](../LICENSE) (áp dụng cho mã nguồn, không áp dụng cho tài nguyên của game). MaaTouch đi kèm theo giấy phép Apache License 2.0 - xem [shared/maatouch](../shared/maatouch/README.md#tiếng-việt).
