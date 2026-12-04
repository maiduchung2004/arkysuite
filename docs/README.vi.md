# Arkysuite

[English](../README.md) | **Tiếng Việt**

<img src="logo.png" width="96" align="right" alt="Logo Arkysuite">

Một cửa sổ chung cho các tool Epic Seven: danh sách tool bên trái, giao diện của tool đang chọn bên phải. Hiện có Secret Shop, Auto Repeat Battle và Draft Helper.

![Secret Shop trong cửa sổ chung](screenshot-shop.png)
![Auto Repeat Battle trong cửa sổ chung](screenshot-repeat.png)
![Draft Helper trong cửa sổ chung](screenshot-draft.png)

## Dùng hằng ngày

Mở `Arkysuite.lnk` (kéo ra Desktop hoặc ghim vào thanh tác vụ được) hoặc chạy `run.bat`. Mỗi tool phải được chạy riêng ít nhất một lần trước đó (`run.bat` trong thư mục của nó) để cài môi trường; sau đó vẫn chạy riêng được bằng file này, miễn là thư mục của nó còn nằm cạnh `shared`.

- Tool chỉ khởi động khi được chọn lần đầu, sau đó chạy tiếp khi chuyển sang tool khác. Dòng chữ nhỏ dưới tên là trạng thái của nó.
- Secret Shop và Auto Repeat Battle tự bấm vào game: lần đầu mở mỗi tool, cửa sổ chung cảnh báo tài khoản có thể bị khoá. Bấm `I understand` thì tool mới mở và lần sau không hỏi lại; `Cancel` thì quay về tool trước.
- Đổi nền sáng / tối ở một tool thì cả cửa sổ và các tool khác đổi theo.
- Secret Shop và Auto Repeat Battle không chạy cùng lúc được: một tool đang chạy thì nút Start của tool kia báo phải dừng nó trước.
- Ghim trên game đi theo từng tool: nút ghim của Draft Helper chỉ có tác dụng khi đang xem Draft Helper.
- Draft Helper thu gọn thì danh sách tool ẩn đi; bấm lại nút đó để hiện.
- Secret Shop hoặc Auto Repeat Battle hiện thanh theo dõi nhỏ thì cửa sổ chung ẩn đi; nút `⤢` trên thanh mở lại.
- Đóng cửa sổ chung thì mọi tool bên trong đóng theo. Secret Shop đang mua thì làm xong việc dở rồi mới đóng; Auto Repeat Battle đang chạy thì hỏi lại.
- Cài đặt và dữ liệu của từng tool dùng chung với khi chạy riêng. Một tool không mở được ở hai nơi cùng lúc.

## Cách hoạt động

| File / thư mục | Việc |
|---|---|
| [secret-shop/](../secret-shop/), [auto-repeat-battle/](../auto-repeat-battle/), [draft-helper/](../draft-helper/) | Ba tool: mã nguồn, dữ liệu, test và môi trường Python của từng tool |
| [hub.py](../hub.py) | Cửa sổ chung: danh sách tool, cỡ, ghim, màu, đóng. Chỉ dùng thư viện có sẵn của Python |
| [shared/hub_link.py](../shared/hub_link.py) | Nối mỗi tool với cửa sổ chung: vẽ vào khung của nó, báo trạng thái, đóng theo |
| [shared/ui_style.py](../shared/ui_style.py) | Bảng màu, nút, khung bo góc và vài hàm giao diện mà cả ba tool dùng |
| [shared/hotkey.py](../shared/hotkey.py) | Phím tắt dừng: nhờ Windows báo đúng một tổ hợp phím, không đọc các phím khác |
| [Arkysuite.spec](../Arkysuite.spec), [build_exe.bat](../build_exe.bat) | Dựng bản .exe gồm cả ba tool: `dist\Arkysuite.zip` và mã SHA-256 của nó |
| [assets/logo.svg](../assets/logo.svg), [make_logo.py](../make_logo.py) | Logo (Arky, vòng cổ mang ba viên ngọc là ba tool) và lệnh dựng file biểu tượng từ nó |
| [make_icons.py](../make_icons.py) | Vẽ biểu tượng Draft Helper và Auto Repeat Battle |

Mỗi tool vẫn là một tiến trình riêng với môi trường Python riêng. Một tool bị lỗi thì các tool khác và cửa sổ chung vẫn chạy; lỗi được ghi vào `logs/<tool>.log`.

Thêm một tool: đặt thư mục của nó vào đây, cho `app.py` thêm `shared` vào `sys.path` và nhận `--embed <khung> <màu>` như các tool hiện có, rồi thêm một dòng vào `TOOLS` trong `hub.py`.

Bản .exe chạy chính các file `.py` của từng tool, mỗi tool vẫn một tiến trình. Nó để cài đặt, log và dữ liệu ở `%LOCALAPPDATA%\Arkysuite` (riêng Secret Shop ở `%LOCALAPPDATA%\E7SecretShop`, dùng chung với bản chạy bằng Python), không ghi vào thư mục chương trình. Lần đầu mở Draft Helper, nó tải khoảng 42 MB ảnh.

Giới hạn: khi game chạy bằng quyền admin, Secret Shop phải tự mở lại bằng quyền admin, và lúc đó nó mở ở cửa sổ riêng.

Chạy test: `python tests\run_tests.py` (khoảng 65 giây). Test dùng ba tool thật với dữ liệu tạm, không đụng tới game. Với bản vừa tải về, trước đó phải chạy `run.bat` một lần trong từng tool; test của Draft Helper còn cần ảnh tướng và dữ liệu trận (tab *Data*, nút **Update data**, khoảng 40 phút).
