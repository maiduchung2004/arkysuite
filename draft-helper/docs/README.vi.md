# Draft Helper: gợi ý draft RTA cho Epic Seven

[English](../README.md) | **Tiếng Việt**

Theo dõi lượt draft World Arena trong cửa sổ *Epic Seven* (pre-ban, các lượt pick, ban cuối) và gợi ý nên pick và ban gì.
Tool chỉ chụp ảnh cửa sổ: không bấm gì, không đọc bộ nhớ hay lưu lượng mạng của game.

> Mới thử trên các trận đã ghi lại, chưa thử trong trận World Arena đang diễn ra. Chưa ai xác nhận nhà phát hành cho phép các tool
> như thế này. Xem [tuyên bố miễn trách nhiệm](../../docs/README.vi.md#tuyên-bố-miễn-trách-nhiệm).

Tool là một phần của [Arkysuite](../../docs/README.vi.md#cài-đặt), giao diện có đầy đủ **tiếng Việt** và tiếng Anh.

![Tab Draft](screenshot-draft-vi.png)

## Cách dùng

Game phải để tiếng Anh, cửa sổ tỉ lệ 16:9 trở lên và không bị thu nhỏ. Cửa sổ khác có thể che game.

**Tab Draft**

- **Khi có trận**, bàn draft chạy theo game; viền sáng đánh dấu lượt đang đi. Danh sách bên phải đổi theo tình huống:
  pre-ban, lượt pick của bạn, tướng đối thủ có thể pick, ban cuối.
- **Đọc sai hoặc thiếu tướng:** bấm vào thẻ và chọn đúng tướng; tool giữ chỗ bạn đã sửa. *Xoá* trả thẻ lại cho tool.
- **Khi không có trận**, tự điền bàn; bấm vào một gợi ý để đặt tướng đó vào lượt kế tiếp.
- **Lượt chọn hai tướng** còn hiện ba cặp hợp nhau dưới bàn draft. Nếu lượt đó có thẻ thứ ba (thẻ không bị ban được), tướng hay bị ban hơn
  được đặt vào đó.

| Cột | Nghĩa |
|---|---|
| Pick / Ban | Ước tính tỉ lệ người chơi giỏi sẽ pick / ban tướng này ở thế này |
| Thắng | Thay đổi khả năng thắng, tính bằng điểm phần trăm, so với một lựa chọn trung bình ở thế này |
| Rủi ro ban | Tướng này bị ban thường xuyên đến đâu khi nằm ở thẻ ban được |
| Số trận | Số trận có tướng này trong dữ liệu; ít trận thì số liệu kém tin cậy |

**Bấm chuột phải vào một tướng** để xem tỉ lệ thắng, thứ tự pick thường gặp, set đồ và artifact (30 ngày gần nhất), đồng đội hợp và
tướng khắc chế.

![Thẻ chi tiết của tướng](screenshot-hero-vi.png)

**Tab Tướng của tôi:** tích những tướng bạn có; tool chỉ gợi ý các tướng đó cho lượt của bạn.

**Tab Thành tích:** nhập tên người chơi, mã số tài khoản hoặc địa chỉ trang lịch sử đấu chính thức của bạn để xem tỉ lệ thắng theo từng
tướng và những tướng bạn khó thắng. Trang chính thức chỉ giữ 100 trận; tool thêm trận mới mỗi lần bạn mở tab.

**Tab Dữ liệu:** mỗi bản phát hành đã kèm dữ liệu trận. **Cập nhật dữ liệu** thu thập các trận mới hơn (khoảng 40 phút cho 1.000 người chơi; bạn
vẫn chơi được, và lần cập nhật bị ngắt sẽ chạy tiếp sau; số người chơi nằm trong mục *Nâng cao*). Tự cập nhật mặc định tắt.

## Tool tốt đến đâu?

**Đọc màn hình:** trên bảy video không dùng khi làm tool (28 trận, 1280×720, 81 tướng khác nhau), đối chiếu với lịch sử đấu chính thức,
tool đọc đúng cả 280 tướng và số thứ tự pick, 112 pre-ban, 56 ban cuối và 28 bên pick trước.

**Gợi ý:** học từ 119.751 trận trước ngày 29/11/2026, chấm trên 30.288 trận sau đó:

| | Draft Helper | Quy tắc đơn giản |
|---|---|---|
| Tướng một người chơi giỏi thực sự pick nằm trong 5 gợi ý | 59,9 % | 44,9 % (các tướng phổ biến nhất) |
| Đoán đúng thẻ bị ban (bên pick trước / bên pick sau) | 59,4 % / 61,4 % | 46,1 % / 56,8 % |
| Đoán đúng bên thắng từ 10 tướng | 62,4 % | 57,7 % (xét từng tướng riêng) |

Người chơi pick đúng gợi ý số 1 thắng 53,9 % số trận đó, và 46,7 % khi không pick tướng nào trong năm gợi ý. Đó là tương quan (người chơi
giỏi cũng đánh giỏi hơn), nên làm theo gợi ý sẽ **không** tăng tỉ lệ thắng của bạn nhiều đến thế.

Giới hạn:

- Dữ liệu lấy từ 100 người chơi đầu mỗi server trừ Foundry và các đối thủ họ hay gặp. Các hạng khác và Foundry có thể khác.
- Tool không biết trang bị, tốc độ hay artifact của bạn và của đối thủ.
- Các giá trị *Win* rất lớn bị nói quá khoảng một phần ba.

## Cho nhà phát triển

| File | Việc |
|---|---|
| `gamewin.py`, `vision.py`, `tracker.py` | Chụp cửa sổ, đọc một ảnh, ghép các lần đọc thành một lượt draft |
| `app.py`, `widgets.py` | Cửa sổ, bàn draft, danh sách, cập nhật dữ liệu |
| `stove.py`, `train.py`, `advisor.py` | Thu thập trận, học từ đó (`train.py --evaluate` chạy lại phép thử ở trên), tính gợi ý |
| `art.py`, `record.py` | Tên và ảnh; thành tích của bạn |
| `watch.py`, `verify.py` | Chạy trong console; đối chiếu các lượt draft đã ghi với lịch sử chính thức |

Ảnh tướng lấy từ dự án cộng đồng [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp), vì trang chính thức không có ảnh
skin và ảnh thẻ pick. Dự án đó không ghi giấy phép, nên ảnh được tải về khi dùng lần đầu và không nằm trong repository này. Tên của người
chơi khác không được lưu.

Test: `.venv\Scripts\python.exe tests\run_tests.py` (khoảng 100 giây; cần ảnh đã tải về và `data/model.npz`).
