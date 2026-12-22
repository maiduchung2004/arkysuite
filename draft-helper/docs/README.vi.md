# Draft Helper: gợi ý draft RTA cho Epic Seven

[English](../README.md) | **Tiếng Việt**

Theo dõi lượt draft World Arena trong cửa sổ *Epic Seven* (pre-ban, các lượt pick, ban cuối) và gợi ý nên pick và ban gì.
Tool chỉ chụp ảnh cửa sổ: không bấm gì, không đọc bộ nhớ hay lưu lượng mạng của game. Tool là một phần của
[Arkysuite](../../docs/README.vi.md#cài-đặt), giao diện có đầy đủ **tiếng Việt** và tiếng Anh.

> Đã thử trên các trận đã ghi lại và trong trận World Arena thật. Chưa ai xác nhận nhà phát hành cho phép các tool
> như thế này. Xem [tuyên bố miễn trách nhiệm](../../docs/README.vi.md#tuyên-bố-miễn-trách-nhiệm).

## Cách dùng

Đặt game sang tiếng Anh. Chọn **Steam** hoặc **Giả lập** ở đầu Draft Helper.
- **Steam:** Giữ cửa sổ game ở tỉ lệ 16:9 trở lên và tránh thu nhỏ. Cửa sổ khác có thể che game.
- **Giả lập:** Mở Epic Seven trong BlueStacks và bật Android Debug Bridge (ADB) trong cài đặt BlueStacks.
  Dùng màn hình ngang. Đợt kiểm thử ảnh đầu tiên gồm hai tỉ lệ 16:9 và 20:9.

**Tab Draft**

- **Khi có trận**, bàn draft chạy theo game (viền sáng đánh dấu lượt đang đi), danh sách bên phải gợi ý pre-ban, lượt pick của bạn,
  tướng đối thủ có thể pick hoặc ban cuối.
- Phần gợi ý ghi tên tướng chưa có số liệu. Nếu bạn tắt tự cập nhật và dữ liệu đã quá 7 ngày,
  tool nhắc bạn cập nhật ở tab **Dữ liệu**.
- **Đọc sai hoặc thiếu tướng:** bấm vào thẻ và chọn đúng tướng; tool giữ chỗ bạn đã sửa. *Xoá* trả thẻ lại cho tool.
- **Khi không có trận**, tự điền bàn; bấm vào một gợi ý để đặt tướng đó vào lượt kế tiếp.
- **Lượt chọn hai tướng** còn hiện ba cặp hợp nhau dưới bàn draft. Nếu lượt đó có thẻ thứ ba (thẻ không bị ban được), tướng hay
  bị ban hơn được đặt vào đó.
- **Hạng bạn, Hạng đ.thủ và Warfare** (luật riêng của một số trận từ Champion trở lên) chỉ làm đổi gợi ý pick. Không biết thì để
  *Không chọn* / *Không có luật*.
- **Khả năng thắng** ở đầu bàn draft chỉ tính theo các tướng trên bàn, không tính trình độ người chơi, trang bị hay tốc độ.
- **"98% đi trước"** trên thẻ đối thủ: tỉ lệ tướng đó đi trước trong các trận thật 30 ngày gần nhất (có tính kỹ năng và artifact
  làm đầy thanh lượt lúc vào trận).

| Cột | Nghĩa |
|---|---|
| Pick / Ban | Ước tính tỉ lệ người chơi giỏi sẽ pick / ban tướng này ở đây |
| Thắng | Thay đổi khả năng thắng, tính bằng điểm phần trăm, so với một lựa chọn trung bình |
| Rủi ro ban | Tỉ lệ tướng này bị ban khi nằm ở thẻ ban được |
| Số trận | Số trận có tướng này trong dữ liệu; ít trận thì kém tin cậy |

**Bấm chuột phải vào một tướng** để xem tỉ lệ thắng, thứ tự pick thường gặp, set đồ và artifact (30 ngày gần nhất), đồng đội hợp và
tướng khắc chế.

**Các tab khác**

- **Tướng của tôi:** tích những tướng bạn có; tool chỉ gợi ý các tướng đó cho lượt của bạn. Các nút hệ và class dưới ô tìm lọc danh
  sách ở tab này và ở cửa sổ mở ra khi bấm vào một thẻ.
- **Tốc độ:** nhập tốc độ của bạn và tối đa năm tốc độ đối thủ để xem khả năng bạn đi trước và tốc độ để chắc chắn đi trước. Lúc vào
  trận, thanh lượt được cộng thêm ngẫu nhiên tới 5%; không tính kỹ năng, artifact hay trang bị độc quyền cộng thanh lượt lúc vào
  trận. Bên phải, so xem tướng nào trong hai tướng vào trận với thanh lượt cao hơn trong các trận thật 30 ngày gần nhất.
- **Thành tích:** nhập tên người chơi, mã số tài khoản hoặc địa chỉ trang lịch sử đấu chính thức để xem tỉ lệ thắng theo từng tướng
  và những tướng bạn khó thắng. Tool thêm trận mới mỗi lần bạn mở tab (trang chính thức chỉ giữ 100 trận).
- **Dữ liệu:** mỗi bản phát hành đã kèm dữ liệu trận. **Cập nhật dữ liệu** thu thập các trận mới hơn (khoảng 40 phút cho 1.000 người
  chơi; bạn vẫn chơi được, lần cập nhật bị ngắt sẽ chạy tiếp sau, số người chơi nằm trong mục *Nâng cao*). Tự cập nhật mặc định bật
  và chạy khi lần cập nhật trước đã quá 3 ngày.

**Nút hình con bọ** (góc trên bên phải, ẩn khi cửa sổ chỉ hiện gợi ý): **Báo lỗi…** hoặc **Góp ý…**, xem
[SUPPORT.vi.md](../../docs/SUPPORT.vi.md). Tên và mã số tài khoản của bạn không bao giờ được gửi kèm; ảnh lượt draft đã lưu (có tên
của cả hai người chơi) chỉ được thêm vào file báo lỗi khi bạn tích chọn (ưu tiên các khung chính của tối đa 5 trận gần nhất, tự thu gọn cho vừa dung lượng).

## Tool tốt đến đâu?

**Đọc màn hình:** trong 28 trận từ bảy video không dùng khi làm tool (1280×720, 81 tướng khác nhau), cả 280 tướng và số thứ tự pick,
112 pre-ban, 56 ban cuối và 28 bên pick trước đều khớp lịch sử đấu chính thức.

**Gợi ý:** học từ 119.751 trận trước ngày 29/11/2026, chấm trên 30.288 trận sau đó:

| | Draft Helper | Quy tắc đơn giản |
|---|---|---|
| Tướng một người chơi giỏi thực sự pick nằm trong 5 gợi ý | 59,9 % | 44,9 % (các tướng phổ biến nhất) |
| Đoán đúng thẻ bị ban (bên pick trước / bên pick sau) | 59,4 % / 61,4 % | 46,1 % / 56,8 % |
| Đoán đúng bên thắng từ 10 tướng | 62,4 % | 57,7 % (xét từng tướng riêng) |

Người chơi pick đúng gợi ý số 1 thắng 53,9 % số trận đó (46,7 % khi không pick tướng nào trong năm gợi ý), nhưng người chơi giỏi
cũng đánh giỏi hơn, nên làm theo gợi ý sẽ **không** tăng tỉ lệ thắng của bạn nhiều đến thế.

Giới hạn: dữ liệu lấy từ 100 người chơi đầu mỗi server trừ Foundry và các đối thủ họ hay gặp (các hạng khác và Foundry có thể
khác); tool không biết trang bị, tốc độ hay artifact của bạn và của đối thủ; các giá trị *Thắng* rất lớn bị nói quá khoảng một phần ba.

## Cho nhà phát triển

| File | Việc |
|---|---|
| `gamewin.py`, `vision.py`, `tracker.py` | Chụp cửa sổ, đọc một ảnh, ghép các lần đọc thành một lượt draft |
| `app.py`, `widgets.py`, `i18n.py` | Cửa sổ, bàn draft, danh sách, cập nhật dữ liệu; chữ giao diện tiếng Anh và tiếng Việt |
| `stove.py`, `train.py`, `advisor.py` | Thu thập trận; học từ đó và ghi `data/model.npz`, `data/gear.json`, `data/speed.json` (`train.py --evaluate` chạy lại phép thử ở trên); tính gợi ý |
| `speed.py`, `art.py`, `record.py` | Tab Tốc độ; tên và ảnh; thành tích của bạn |
| `watch.py`, `verify.py` | Chạy trong console; đối chiếu các lượt draft đã ghi với lịch sử chính thức |

Ảnh tướng lấy từ [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp), dự án không ghi giấy phép, nên ảnh được
tải về khi dùng lần đầu và không nằm trong repository này (biểu tượng hệ và class của dự án đó nằm trong `assets/icons`, xem
`SOURCE.md`). Tên của người chơi khác không được lưu.

Test: `.venv\Scripts\python.exe tests\run_tests.py` (khoảng 100 giây; cần ảnh đã tải về và `data/model.npz`).
