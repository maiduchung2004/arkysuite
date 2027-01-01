# Auto Labyrinth cho Epic Seven

[English](../README.md) | **Tiếng Việt**

Tự đi Labyrinth (mê cung) của *Epic Seven* trên **Steam / STOVE** hoặc **giả lập Android** trên PC (qua ADB; đã thử với
BlueStacks 5): bật Auto, đi qua từng ngã rẽ theo một tuyến cố định hoặc khám phá cả bản đồ tới 100%, đánh các trận bằng
Auto và ra bằng Clear Portal. Tool bấm ngầm: cửa sổ khác có thể che game. Tool là một phần của
[Arkysuite](../../docs/README.vi.md#cài-đặt), giao diện có đầy đủ **tiếng Việt** và tiếng Anh. Trên điện thoại, dùng
[ứng dụng Android](../../docs/README.vi.md#cài-đặt) hoặc [ứng dụng iPhone](../../docs/IPHONE.vi.md).

**Đang phát triển:** bản đầu chỉ làm **Tirel Castle in Chaos, Khu 1 (Hall of Silence)**. Các mê cung và khu khác chưa
được hỗ trợ.

> **Tự chịu rủi ro khi sử dụng.** Tự động hoá game có thể vi phạm Điều khoản dịch vụ của game và khiến tài khoản bị khoá.
> Xem [tuyên bố miễn trách nhiệm](../../docs/README.vi.md#tuyên-bố-miễn-trách-nhiệm).

## Cách dùng

1. Ở mục **Game**, chọn **Steam / STOVE** hoặc **Giả lập** (giả lập: bật ADB và đặt độ phân giải nằm ngang bất kỳ; 1920 × 1080
   hoặc 1280 × 720 vẫn là lựa chọn tốt; xem [hướng dẫn giả lập](../../secret-shop/docs/README.vi.md#gi%E1%BA%A3-l%E1%BA%ADp)). Game phải để tiếng Anh.
2. Trong game, mở **Tirel Castle in Chaos**, chọn **Khu 1 (Hall of Silence)** và để game ở màn chọn Khu có nút
   **Select Team**, hoặc ở màn xếp đội có nút **Start**.
3. Ở mục **Khám phá**, chọn **Tuyến định sẵn** (đi cho xong Khu) hoặc **Khám phá 100%** (đi hết mọi ô trên bản đồ).
4. Bấm **Bắt đầu**. Tool đọc tên mê cung và tên khu trước; nếu không phải Tirel Castle in Chaos, Khu 1 thì tool dừng và
   không bấm gì. Sau đó tool bấm **Select Team** và **Start**. Nếu hiện popup **Auto Assign**, hãy tự xếp đội:
   tool đang chờ.
5. Tool chạy tới khi đã ra khỏi Khu 1 (**Khám phá 100%**: tới khi khám phá xong bản đồ), hoặc khi bấm **Dừng** hoặc **F10**.

**Tạm dừng** dừng ở ngã rẽ kế tiếp. Muốn chạy tiếp, đưa game về một ngã rẽ trong mê cung rồi bấm **Chạy tiếp**. Nếu game
bị thu nhỏ, tool chờ tới khi bạn mở lại, hoặc tự mở lại game nếu bật *Tự mở lại game khi bị thu nhỏ*. Tab *Lịch sử* liệt kê mọi lần chạy; chọn một dòng để xem lý do dừng hoặc bấm **Báo lỗi**. Có thể xoá bằng **Xoá** (phím Delete hoặc chuột phải), **Xoá tất cả** (hỏi trước) và **Hoàn tác** (Ctrl+Z). Xoá tắt khi tool đang chạy và vẫn giữ log cùng ảnh chụp. **Mở thư mục dữ liệu** mở thư mục của tool.

| Bước | Tool làm gì |
|---|---|
| Đi đường | Bật Auto để game tự đi. **Tuyến định sẵn:** ở mỗi ngã rẽ, tool đi theo hướng kế tiếp của tuyến. Ngã rẽ không khớp tuyến thì tool dừng |
| Khám phá | **Khám phá 100%:** mở bản đồ lớn, kéo để xem hết, rồi đi tới các ô chưa khám phá gần nhất. Dùng Waypoint (tốn 3 Morale) khi như vậy gần hơn. Xong khi Explore Rate đủ 100%. Tool cũng dừng khi không còn chỗ nào tới được |
| Aither | **Tuyến định sẵn:** bấm bong bóng "…" để nói chuyện với Aither (tối đa 3 lần rồi đi tiếp) |
| Trận đánh | Luôn để Auto. Trận lâu hơn **Một trận tối đa (phút)** thì tool dừng. Cảnh truyện: **Skip** rồi **Confirm**. Hướng dẫn: **Skip Tutorial** |
| Cắm trại | Khi bật **Cắm trại một lần khi Morale ≤** (mặc định −10), cắm trại một lần khi Morale bằng hoặc thấp hơn số này. Chỉ chọn chủ đề tăng Morale cả 3 nhân vật (3 mũi tên lên) |
| Hết tuyến | Bấm **Clear Portal**, rồi **Stop Exploring**, **CLEAR** và **Confirm**. Xong khi game về màn chọn Khu |
| Thua trận | Thua lần đầu và nút **Retry** ghi **Free**: bấm **Retry**, rồi dịch chuyển về Waypoint cổng đầu và ra bằng **Clear Portal** (Khu 1 chưa xong). Nếu **Retry** không miễn phí, hoặc thua lần thứ hai, tool không bao giờ bấm **Retry** mà bấm **Leave**. **Khám phá 100%** ra bằng Waypoint gần chỗ còn lại nhất, vào lại rồi đi tiếp, không giới hạn số lần vào. Tool dừng sau 3 lần vào liên tiếp không thêm ô mới |

| Cài đặt | Nghĩa |
|---|---|
| Một trận tối đa (phút) | Trận lâu hơn số phút này thì tool dừng (mặc định 10) |
| Cắm trại một lần khi Morale ≤ | Cắm trại một lần khi Morale bằng hoặc thấp hơn số này (mặc định bật, −10) |
| Thanh theo dõi nhỏ khi chạy | Một thanh nhỏ thay cho cửa sổ trong lúc chạy |
| *Nâng cao:* Địa chỉ ADB *(Giả lập)* | Địa chỉ ADB tự nhập (ví dụ `127.0.0.1:5555`); để trống = tool tự dò |
| *Nâng cao:* Tự mở lại game khi thu nhỏ hoặc bị che | Mở lại game thu nhỏ ở chế độ nền và đưa cửa sổ Steam / STOVE bị che lên không chiếm focus nếu ảnh chụp bị đứng, và ghi vào nhật ký. Mặc định tắt: tool chờ bạn mở lại |
| Cỡ cửa sổ game *(Steam / STOVE)* | Không có cài đặt: **Bắt đầu** tự đổi cỡ cửa sổ game khi cửa sổ không đúng 16:9 hoặc quá nhỏ |
| *Tuỳ chọn:* Nhịp / Vị trí click ngẫu nhiên | Nghỉ một chút trước mỗi lần bấm / bấm vào một điểm ngẫu nhiên trong nút. Cách này **không** bảo vệ tài khoản |

## An toàn

- Tool chỉ bấm khi nhận ra đúng màn hình trên ảnh chụp ngay trước mỗi cú bấm. Gặp popup lạ hoặc màn hình lạ thì tool
  không bấm gì, chờ tối đa 60 giây cho nó đi qua. Hết giờ thì tool dừng
  và lưu các ảnh màn hình gần nhất vào `logs\diag\`.
- Game không nhận cú bấm thì sau 2,5 giây tool bấm lại đúng nút đó, tổng cộng tối đa 3 cú, và chỉ khi nút vẫn còn trên màn
  hình.
- Tool kiểm tên mê cung và tên khu trước cú bấm đầu tiên. Tool chỉ bấm lại **Start** khi game không nhận cú bấm: vẫn
  đúng tên, đúng đội và màn hình chưa tối đi.
- Tool chỉ bấm **Retry** khi nút ghi **Free**, và dùng Retry miễn phí tối đa một lần mỗi lần vào. Tool không bao giờ trả tiền cho **Retry**.
- Game mất kết nối thì tool chạm vào thông báo để kết nối lại, và dừng nếu game không kết nối lại được.
- Tool chờ khi bạn đang di chuột trên cửa sổ game hoặc giả lập, và dừng nếu chuột cứ di chuyển mãi, để không bấm nhầm.

## Cho nhà phát triển

`python tests/run_tests.py` kiểm tra phần nhận diện trên ảnh chụp game (không công khai; thiếu thì bỏ qua), tuyến đi và
giao diện. `python build_assets.py` cắt các ảnh mẫu trong `assets/` từ các ảnh chụp đó. `python laby.py --record` lưu
ảnh màn hình trong lúc bạn tự chơi (chỉ chụp, không bấm).
