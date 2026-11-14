# E7 Secret Shop Refresh (Steam)

[English](README.md) | **Tiếng Việt**

Tool nhỏ cho Windows: tự refresh **Secret Shop** trong *Epic Seven* (bản Steam trên PC) và mua giúp
**Covenant Bookmarks**, **Mystic Medals**, **Friendship Points** trong giới hạn Skystone và vàng do bạn đặt.

> **Tự chịu rủi ro khi sử dụng.** Tự động hoá game có thể vi phạm Điều khoản dịch vụ của game và có thể khiến tài khoản
> bị khoá tạm thời hoặc vĩnh viễn. Dự án này không liên quan tới Smilegate hay Super Creative.
> Hãy đọc [tuyên bố miễn trách nhiệm](#tuyên-bố-miễn-trách-nhiệm) trước khi dùng.

![Ảnh giao diện](docs/screenshot-vi.png)

## Tính năng

- Chạy ngầm: không chiếm chuột, bàn phím; cửa sổ game có thể bị cửa sổ khác che.
  Lỡ rê chuột qua cửa sổ game khi tool đang chạy thì tool tạm dừng tới khi chuột đứng yên hoặc rời khỏi game.
- Mua Covenant Bookmarks (184,000 vàng), Mystic Medals (280,000 vàng), Friendship Points (18,000 vàng).
- Giới hạn: Skystone / vàng tối đa được tiêu, mức Skystone / vàng luôn giữ lại, số lần mua tối đa của từng món,
  số lần refresh tối đa, thời gian chạy tối đa.
- Kiểm tra từng bước: vật phẩm trong popup mua, số vàng và Skystone thực sự bị trừ, danh sách thực sự đã đổi.
  Có gì bất thường là dừng và lưu ảnh màn hình.
- Tự đưa cửa sổ game về tỉ lệ 16:9 (1280×720, 1600×900 hoặc 1920×1080) khi bắt đầu chạy.
- Theo dõi trực tiếp: số món đã mua, Skystone đã tiêu, số lần refresh, thời gian còn lại ước tính; lịch sử mọi lần chạy.
- Tuỳ chọn thu nhỏ thành thanh theo dõi khi chạy, ghim cửa sổ game lên trên cùng, âm báo khi chạy xong.
- Khoảng 4 giây cho mỗi lần refresh (đo với cửa sổ game 1280×720).
- Giao diện tiếng Việt / English, màu nền Sáng / Tối. Dừng bất cứ lúc nào bằng phím tắt (mặc định **Ctrl+Alt+S**, đổi được).

## Yêu cầu

- Windows 10 (bản 2004 trở lên) hoặc Windows 11.
- *Epic Seven* bản **Steam**, ngôn ngữ trong game là **English**, chạy ở **chế độ cửa sổ**.
- OCR tiếng Anh của Windows (đa số máy đã có sẵn). Nếu thiếu, tool vẫn chạy nhưng không đọc được số vàng / Skystone;
  lúc mở tool sẽ báo cách cài (xem [Xử lý lỗi](#xử-lý-lỗi)).

## Cài đặt

1. Tải `E7SecretShop-<phiên bản>.zip` ở trang **Releases**.
2. Giải nén vào một thư mục bình thường (ví dụ `Documents\E7SecretShop`).
3. Chạy `E7SecretShop.exe`.

Chương trình không có chữ ký số nên Windows SmartScreen có thể báo *"Windows protected your PC"*:
bấm **More info → Run anyway**. Một số phần mềm diệt virus cảnh nhầm các tool gửi click vào cửa sổ khác;
bạn có thể xem mã nguồn trong repo này và tự đóng gói (xem [Chạy từ mã nguồn](#chạy-từ-mã-nguồn)).

**Cập nhật:** giải nén bản mới vào đâu cũng được (có thể xoá thư mục cũ). Cài đặt và lịch sử nằm ở
`%LOCALAPPDATA%\E7SecretShop`, không nằm trong thư mục chương trình. Bản trước lưu chúng cạnh chương trình; lần đầu
mở bản này tool tự chép sang.

## Bắt đầu nhanh

1. Mở game, vào **Secret Shop**, đóng hết popup.
2. Mở `E7SecretShop.exe`. Mục **Cửa sổ game** phải báo *Đã tìm thấy*.
3. Bấm **Quét thử (không click)**. Tool chỉ cuộn danh sách rồi báo số vàng / Skystone đọc được và các món mục tiêu
   nhìn thấy. Kiểm tra xem số có đúng không.
4. Tích các món cần mua, đặt giới hạn, bấm **Bắt đầu**. Cửa sổ game chưa đúng tỉ lệ 16:9 (hoặc quá nhỏ) thì tool tự
   đổi về kích thước đã chọn (mặc định 1280 × 720) trước. Cài đặt được lưu khi bấm Bắt đầu.
5. Dừng bằng nút **Dừng** hoặc phím tắt dừng. Tool làm xong thao tác đang dở rồi mới dừng.

Trong lúc tool chạy bạn vẫn dùng máy bình thường. Nếu rê chuột qua cửa sổ game, tool chờ tới khi chuột đứng yên 1 giây
hoặc rời khỏi game; rê liên tục 10 giây thì tool dừng hẳn để không bấm nhầm vào thứ bạn vừa mở.

## Cài đặt trong tool

| Mục | Ý nghĩa |
|---|---|
| Kích thước + Áp dụng | Kích thước cửa sổ game (16:9). **Áp dụng** đổi ngay; **Bắt đầu** / **Quét thử** tự đổi nếu cửa sổ game không đúng 16:9 hoặc hẹp hơn 966 px. Màn hình nhỏ thì dùng cỡ 16:9 lớn nhất vừa màn hình. |
| Ghim game lên trên cùng | Giữ cửa sổ game nằm trên các cửa sổ khác. Bỏ tích (hoặc đóng tool) thì trả về như trước. |
| Tự mở lại cửa sổ game khi bị thu nhỏ | Game bị thu nhỏ thì tool tự mở lại phía sau, không chiếm focus. |
| Vật phẩm cần mua | Các món tool sẽ mua khi thấy còn hàng. |
| Refresh tối đa / Skystone tối đa được tiêu | Hai cách đặt cùng một giới hạn (mỗi lần refresh tốn 3 Skystone). Điền một ô thì ô kia bị khoá và hiện con số tương ứng; xoá trống thì cả hai mở lại. |
| Mua Covenant / Mystic / Friendship tối đa | Số lần mua mỗi món trong một lần chạy. Tool dừng khi mọi món đã chọn đều đủ số lần. |
| Chạy tối đa | Dừng sau ngần ấy phút. |
| Vàng tối đa được tiêu | Tổng số vàng được tiêu trong một lần chạy. Ô vàng nhận `K`, `M`, `B` (`500K`, `1.5M`) và được hiện ở dạng rút gọn đó. |
| Giữ lại ít nhất (Skystone / Vàng) | Không bao giờ tiêu xuống dưới mức này. Cần tool đọc được số. |
| Ô để trống | Không giới hạn. Có thể nhập dấu phân cách hàng nghìn (`1,000,000`). Nút **?** giải thích từng ô. |
| Nhịp click ngẫu nhiên (khuyên dùng) | Nghỉ ngẫu nhiên 0.1–0.3 giây trước mỗi click và giữ chuột lâu / nhanh khác nhau. Mặc định tắt; mỗi lần refresh chậm hơn một chút. |
| Vị trí click ngẫu nhiên (khuyên dùng) | Bấm lệch vài điểm ảnh so với tâm nút, luôn nằm trong nút. Mặc định tắt. Nút **i** cạnh mục *Tuỳ chọn* giải thích hai tuỳ chọn click ngẫu nhiên. |
| Phát âm báo khi chạy xong | Âm thanh của Windows khi lần chạy kết thúc (âm khác khi dừng vì lỗi). |
| Thu nhỏ thành thanh theo dõi khi chạy | Thay cửa sổ chính bằng một thanh nhỏ luôn nằm trên cùng (số món đã mua, Skystone, thời gian còn lại, nút Dừng). Nút mở rộng hiện lại cửa sổ chính. |
| Phím tắt dừng | Bấm vào ô rồi nhấn tổ hợp phím mới (Esc để huỷ). Cần có Ctrl hoặc Alt, hoặc là F1–F24 / Scroll Lock đứng một mình. |
| ☾ / ☀, ngôn ngữ | Màu nền Sáng hoặc Tối; Tiếng Việt hoặc English. |

Hai tuỳ chọn click ngẫu nhiên chỉ làm các lần bấm bớt đều đặn. Chúng **không** làm tool khó bị phát hiện và không bảo
vệ tài khoản của bạn (xem [tuyên bố miễn trách nhiệm](#tuyên-bố-miễn-trách-nhiệm)).

Tool sẽ hỏi lại nếu chưa đặt giới hạn Skystone, số lần refresh hoặc thời gian.

## Cách hoạt động

Tool chụp cửa sổ game bằng `PrintWindow` (vẫn chụp được khi bị che) và gửi thông điệp chuột thẳng vào cửa sổ game
(chuột thật không di chuyển). Màn hình shop, popup và vật phẩm được nhận diện bằng so khớp ảnh mẫu; số vàng / Skystone
được đọc bằng hai bộ đọc độc lập (mẫu chữ số và OCR của Windows), chỉ tin khi cả hai cho cùng một số.

Các bước kiểm tra an toàn:

- Trước khi xác nhận mua, icon trong popup phải đúng là vật phẩm cần mua; sai thì bấm Cancel và dừng.
- Sau mỗi lần mua: vàng phải giảm đúng bằng giá và nút Buy phải chuyển sang đã bán.
- Sau mỗi lần refresh: Skystone phải giảm đúng 3 và danh sách phải đổi. Nút **Confirm** của refresh chỉ được bấm
  một lần, nên server chậm cũng không gây refresh hai lần.
- Nếu đã phải chờ chuột thật, tool kiểm tra lại màn hình ngay trước khi bấm; popup đã bị đóng hoặc màn hình khác đã
  mở trong lúc chờ thì dừng chứ không bấm.
- Gặp màn hình lạ (mất mạng, popup lỗi…) thì dừng và lưu ảnh vào `logs/`.

## Xử lý lỗi

| Thông báo | Cách xử lý |
|---|---|
| Không thấy màn hình Secret Shop | Mở Secret Shop, đóng hết popup, kiểm tra ngôn ngữ trong game là English. |
| Không cuộn được danh sách | Không để chuột thật trên cửa sổ game khi tool chạy, rồi bấm Bắt đầu lại. |
| Chuột thật di chuyển trên cửa sổ game liên tục … dừng | Đưa chuột ra khỏi game (hoặc để yên) khi tool đang chạy. |
| Màn hình game đã đổi trong lúc chờ chuột thật | Bạn đã mở / đóng thứ gì đó trong game lúc tool tạm dừng. Quay lại Secret Shop rồi bấm Bắt đầu lại. |
| Cần quyền admin / Windows chặn tool gửi click vào game | Game đang chạy bằng quyền admin nên tool cũng cần: chọn **Yes** để mở lại tool bằng quyền admin, hoặc bấm chuột phải vào `E7SecretShop.exe` → **Run as administrator**. |
| Không đọc được số vàng / Skystone | Chọn kích thước cửa sổ từ 1280 × 720 trở lên rồi bấm Áp dụng. |
| Máy chưa có OCR của Windows | Settings → Time & language → Language & region → Add a language → English (United States); hoặc mở PowerShell bằng quyền administrator và chạy `Add-WindowsCapability -Online -Name "Language.OCR~~~en-US~0.0.1.0"`, rồi mở lại tool. |
| Cửa sổ game quá nhỏ / đang thu nhỏ / tràn ra ngoài màn hình | Kéo rộng ít nhất 720 px, mở lại cửa sổ, hoặc kéo hẳn vào trong màn hình. Tool chờ tối đa 5 phút. |
| Game đang ở chế độ toàn màn hình | Chuyển game sang chế độ cửa sổ để tool đổi được kích thước. |

**Tự kiểm tra:** chạy `E7SecretShop.exe --selftest`. Tool ghi `selftest.txt` vào `%LOCALAPPDATA%\E7SecretShop`:
phiên bản, ảnh mẫu và OCR của Windows có tải được không, game có cần quyền admin không, và (nếu game đang mở Secret Shop)
số vàng / Skystone đọc được. Chế độ này không bấm gì.

**Báo lỗi:** bấm **Mở thư mục dữ liệu** (tab Lịch sử) rồi gửi kèm `selftest.txt`, file `logs/run_*.log` mới nhất và
ảnh tool đã lưu trong `logs/` (nếu có).

## File dữ liệu

Mọi thứ tool ghi ra nằm ở `%LOCALAPPDATA%\E7SecretShop` (dán đường dẫn này vào thanh địa chỉ của File Explorer, hoặc
bấm **Mở thư mục dữ liệu** ở tab Lịch sử):

| File | Nội dung |
|---|---|
| `settings.json` | Cài đặt của bạn, được lưu khi bấm Bắt đầu và khi đóng tool. |
| `logs/history.csv` | Mỗi lần chạy một dòng: số lần refresh, Skystone / vàng đã tiêu, món đã mua, lý do dừng (hiện ở tab Lịch sử). |
| `logs/run_*.log` | Log chi tiết của từng lần chạy. |
| `logs/*.png` | Ảnh màn hình lưu lại khi tool dừng vì màn hình lạ. |
| `selftest.txt` | Kết quả của `--selftest`. |

## Chạy từ mã nguồn

Cần Python 3.12 trên Windows.

```bat
run.bat                                     :: lần đầu tự tạo .venv và cài requirements.txt
.venv\Scripts\python.exe tests\run_tests.py :: kiểm tra offline (không đụng tới game)
build_exe.bat                               :: đóng gói ra dist\E7SecretShop-<phiên bản>.zip
```

| File | Vai trò |
|---|---|
| `app.py` | Giao diện (Tkinter). |
| `e7bot.py` | Engine: chụp màn hình, click, nhận diện, vòng lặp, giới hạn. |
| `ocr.py` | Đọc số vàng / Skystone (mẫu chữ số + OCR của Windows). |
| `i18n.py` | Toàn bộ chữ của giao diện bằng tiếng Anh và tiếng Việt. |
| `build_assets.py` | Tạo ảnh mẫu trong `assets/` từ ảnh chụp trong `calib/`, và icon giao diện trong `assets/ui/` từ `calib/ui_icons/` (`build_assets.py ui` chỉ làm lại icon). |
| `check_vision.py`, `tests/` | Kiểm tra offline trên ảnh chụp trong `calib/`. |

**Khi game đổi giao diện** (nền shop mới, icon mới): chụp ảnh shop mới vào `calib/`, sửa toạ độ cắt ảnh trong
`build_assets.py` nếu cần, chạy `build_assets.py`, rồi chạy `check_vision.py` và `tests\run_tests.py`.

## Tuyên bố miễn trách nhiệm

- Đây là tool không chính thức do người chơi tự làm, **không liên quan, không được bảo trợ hay hỗ trợ** bởi Smilegate,
  Super Creative hay Steam. *Epic Seven* cùng mọi tên gọi và hình ảnh liên quan thuộc về chủ sở hữu tương ứng.
- Dùng tool tự động có thể vi phạm **Điều khoản dịch vụ** của game. Nhà phát hành có thể **khoá tạm thời hoặc vĩnh viễn**
  tài khoản dùng các tool như vậy. **Việc có dùng tool hay không và chấp nhận rủi ro đó là quyết định của riêng bạn.**
- Phần mềm được cung cấp **"nguyên trạng", không kèm bất kỳ bảo đảm nào**. Tác giả **không chịu trách nhiệm** cho bất kỳ
  mất mát hay thiệt hại nào, bao gồm việc tài khoản bị khoá, mất Skystone, vàng, vật phẩm hay tài nguyên khác trong game,
  hoặc bất kỳ hậu quả nào khác do việc sử dụng hay không sử dụng được tool.
- Game có thể thay đổi bất cứ lúc nào khiến tool hoạt động sai. Hãy theo dõi những lần chạy đầu, luôn đặt giới hạn số
  được tiêu, và dừng tool ngay khi thấy bất thường.
- Bạn tự chịu trách nhiệm tuân thủ điều khoản của game và pháp luật nơi bạn sống.

## Giấy phép

MIT — xem [LICENSE](LICENSE).
