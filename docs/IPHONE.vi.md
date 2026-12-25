# Cài Arkysuite trên iPhone

[English](../IPHONE.md) | **Tiếng Việt**

Ứng dụng iPhone có [Secret Shop](../secret-shop/docs/README.vi.md), [Auto Repeat Battle](../auto-repeat-battle/docs/README.vi.md),
[Artena's Idle Forge](../idle-forge/docs/README.vi.md) và [Auto Labyrinth](../auto-labyrinth/docs/README.vi.md) (đang phát triển). Bạn cài
app từ máy tính Windows.

## 1. Cảnh báo rủi ro

- **Tài khoản game có thể bị khoá tạm thời hoặc vĩnh viễn.** Tự động hoá Epic Seven có thể vi phạm điều khoản của game. Không có cách
  nào bảo đảm an toàn, bạn tự chịu rủi ro.
- Arkysuite do người chơi tự làm, không phải của Smilegate và không được Smilegate cho phép.
- Bạn phải bật **Chế độ nhà phát triển**, làm iPhone kém bảo mật hơn. Không dùng nữa thì tắt đi (mục 7).
- Bạn phải nhập Apple ID vào Sideloadly, một phần mềm của bên thứ ba. Nếu ngại, hãy dùng Apple ID phụ.

Không chấp nhận các rủi ro trên thì đừng cài.

## 2. Cần có

- iPhone chạy iOS 18 trở lên. Không hỗ trợ iPad.
- Máy tính Windows 10 hoặc 11, có Internet, và cáp USB truyền được dữ liệu.
- Một Apple ID miễn phí.
- Epic Seven để tiếng Anh, đã đăng nhập.

App chạy trên iPhone, không cần nối máy tính. Nhưng bạn sẽ cần lại máy tính **mỗi 7 ngày** và **mỗi lần iPhone khởi động lại**
(mục 5).

## 3. Cài đặt

Làm đúng thứ tự.

### Bước 1. Chuẩn bị máy tính (chỉ làm một lần)

1. Tải `Arkysuite.ipa` ở [trang phát hành](https://github.com/maiduchung2004/arkysuite/releases/latest), trong mục **Assets**. Không
   giải nén.
2. Cài [iTunes](https://www.apple.com/itunes/download/win64), rồi cài iCloud bằng đường dẫn trên
   [trang Sideloadly](https://sideloadly.io/). Dùng bản tải từ web, không dùng bản Microsoft Store.
3. Cài [Sideloadly](https://sideloadly.io/).
4. Cài [Python](https://www.python.org/downloads/windows/). Sau đó mở **PowerShell** từ menu Start, dán dòng này rồi nhấn Enter:

```powershell
py -m pip install -U pymobiledevice3
```

### Bước 2. Cài app

1. Mở khoá iPhone, cắm cáp vào máy tính, chọn **Tin cậy** trên iPhone.
2. Mở Sideloadly, chọn iPhone của bạn, kéo tệp `Arkysuite.ipa` vào.
3. Nhập Apple ID, bấm **Start**. Nhập mật khẩu và mã xác minh nếu được hỏi.
4. Đợi Sideloadly báo xong. Chưa mở app vội.

Không tích **Remove App Extensions** trong Sideloadly: tích vào thì tool không chạy được.

### Bước 3. Cho phép app chạy

1. Trên iPhone, vào **Cài đặt > Cài đặt chung > Quản lý VPN & Thiết bị**, chạm vào Apple ID của bạn, chọn **Tin cậy**.
2. Vào **Cài đặt > Quyền riêng tư & Bảo mật > Chế độ nhà phát triển**, bật lên và cho iPhone khởi động lại.
3. Mở khoá iPhone, xác nhận bật, nhập mật mã.

### Bước 4. Nạp gói nhà phát triển

Đây là gói của Apple mà tool cần để đọc màn hình và bấm. Mở khoá iPhone, cắm cáp, rồi chạy trong PowerShell:

```powershell
py -m pymobiledevice3 mounter auto-mount
```

Không báo lỗi là xong. Rút cáp được rồi.

## 4. Chạy thử

1. Mở Epic Seven, vào màn hình **Secret Shop**.
2. Mở **Arkysuite**, chọn món cần mua, đặt **Refresh tối đa** là `1`. Để trống là không giới hạn.
3. Bấm **Bắt đầu**. App tự chuyển sang game. Nếu iPhone hỏi mật mã thì nhập vào.

Tool refresh 1 lần rồi quay về Arkysuite và hiện kết quả là đã cài đúng.

Muốn dùng tool khác: chạm **☰** ở góc trên bên trái, chọn tool, mở sẵn màn hình của tool đó trong game, rồi bấm **Bắt đầu**.

**Muốn dừng:** vuốt về màn hình chính, hoặc giữ cùng lúc hai nút âm lượng.

**Khi chạy lâu:** vào **Cài đặt > Màn hình & Độ sáng > Tự động khóa**, chọn **Không bao giờ**, vì máy khoá thì lượt chạy dừng. Tắt
**Chế độ nguồn điện thấp**: khi bật chế độ này chỉ Secret Shop chạy được. Auto Labyrinth dừng sau 30 phút.

## 5. Khi nào cần lại máy tính

| Khi nào | Làm gì |
|---|---|
| Mỗi 7 ngày | Làm lại **bước 2** với cùng Apple ID |
| iPhone vừa khởi động lại | Làm lại **bước 4** |
| Có bản mới | Tải tệp mới, làm lại **bước 2** |

Tắt hẳn Arkysuite trước khi cài lại. Đừng xoá app cũ: xoá là mất cài đặt và lịch sử.

## 6. Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| Sideloadly không thấy iPhone | Mở khoá iPhone, chọn **Tin cậy**, đổi cáp hoặc cổng USB, khởi động lại máy tính |
| Lỗi có chữ Anisette | Chọn **Local Anisette** trong **Advanced Options** của Sideloadly |
| Cài đứng ở 83% | Tắt hẳn Arkysuite trên iPhone rồi cài lại |
| Báo quá số app | Apple ID miễn phí chỉ cho 3 app tự cài: xoá bớt một app |
| Báo hết App ID | Đợi vài ngày: Apple chỉ cho tạo 10 mã trong 7 ngày |
| Báo nhà phát triển chưa được tin cậy | Làm lại ý 1 của bước 3, iPhone phải có Internet |
| Không thấy **Chế độ nhà phát triển** | Cắm cáp, chạy `py -m pymobiledevice3 amfi reveal-developer-mode`, rồi mở lại Cài đặt |
| App không mở được sau vài ngày | Đã quá 7 ngày: làm lại **bước 2** |
| Báo **Không nạp được XCTest (chưa nạp DDI?)** | iPhone đã khởi động lại: làm lại **bước 4**, rồi vuốt tắt Arkysuite và mở lại |
| Bấm **Bắt đầu** mà tool không chạy | Để game tiếng Anh và mở sẵn màn hình mà tool cần, ví dụ **Secret Shop** |
| Game tự tắt giữa lượt chạy | Mở lại game, vào lại màn hình mà tool cần, rồi bấm **Bắt đầu** trong Arkysuite |

Gặp lỗi khác? Xem [Lỗi và góp ý](SUPPORT.vi.md).

## 7. Gỡ cài đặt

1. Xoá Arkysuite như app thường.
2. Tắt **Chế độ nhà phát triển**, rồi khởi động lại iPhone.
