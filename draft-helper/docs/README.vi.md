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
- **Hạng bạn, Hạng đ.thủ và Warfare** phía trên bàn draft: người chơi mỗi hạng chọn tướng khác nhau, và có tướng được chọn nhiều hơn
  khi có luật Warfare (luật riêng của một số trận từ Champion trở lên); gợi ý pick đi theo lựa chọn ở đó. Chúng không làm đổi khả năng
  thắng và gợi ý ban cuối. Không
  biết thì để *Không chọn* / *Không có luật*.
- **Khả năng thắng** ở đầu bàn draft: khả năng thắng của bạn với các tướng đang có trên bàn, tính lại sau mỗi lượt pick. Chỉ tính theo
  tướng, không tính trình độ người chơi, trang bị hay tốc độ; khi đủ 10 tướng, nó đoán đúng bên thắng ở 62,4 % số trận (xem bên dưới).
- **"98% đi trước"** trên thẻ đối thủ: tỉ lệ tướng đó vào trận với thanh lượt đầy (đi trước) trong các trận thật 30 ngày gần nhất.
  Có tính cả kỹ năng và artifact làm đầy thanh lượt lúc vào trận.

| Cột | Nghĩa |
|---|---|
| Pick / Ban | Ước tính tỉ lệ người chơi giỏi sẽ pick / ban tướng này ở thế này |
| Thắng | Thay đổi khả năng thắng, tính bằng điểm phần trăm, so với một lựa chọn trung bình ở thế này |
| Rủi ro ban | Tướng này bị ban thường xuyên đến đâu khi nằm ở thẻ ban được |
| Số trận | Số trận có tướng này trong dữ liệu; ít trận thì số liệu kém tin cậy |

**Bấm chuột phải vào một tướng** để xem tỉ lệ thắng, thứ tự pick thường gặp, set đồ và artifact (30 ngày gần nhất), đồng đội hợp và
tướng khắc chế.

![Thẻ chi tiết của tướng](screenshot-hero-vi.png)

**Tab Tướng của tôi:** tích những tướng bạn có; tool chỉ gợi ý các tướng đó cho lượt của bạn. Các nút hệ và class dưới ô tìm chỉ hiện
tướng thuộc hệ và class đã chọn, ở tab này và ở cửa sổ mở ra khi bấm vào một thẻ.

**Tab Tốc độ** (ra mắt ở bản 1.4.0): nhập tốc độ của bạn và tối đa năm tốc độ đối thủ để xem khả năng bạn đi trước và tốc độ để chắc chắn
đi trước (lúc vào trận, thanh lượt được cộng thêm ngẫu nhiên tới 5%, nên tốc độ sát nhau thì ai cũng có thể đi trước; không tính kỹ
năng, artifact hay trang bị độc quyền cộng thanh lượt lúc vào trận). Bên phải, chọn hai tướng để xem trong các trận World Arena thật
của 30 ngày gần nhất, mỗi tướng vào trận với thanh lượt cao hơn tướng kia ở bao nhiêu phần trăm số trận và cao hơn khoảng bao nhiêu;
số liệu này đi kèm mỗi bản phát hành và được làm mới khi bấm **Cập nhật dữ liệu**.

**Tab Thành tích:** nhập tên người chơi, mã số tài khoản hoặc địa chỉ trang lịch sử đấu chính thức của bạn để xem tỉ lệ thắng theo từng
tướng và những tướng bạn khó thắng. Trang chính thức chỉ giữ 100 trận; tool thêm trận mới mỗi lần bạn mở tab.

**Tab Dữ liệu:** mỗi bản phát hành đã kèm dữ liệu trận. **Cập nhật dữ liệu** thu thập các trận mới hơn (khoảng 40 phút cho 1.000 người chơi; bạn
vẫn chơi được, và lần cập nhật bị ngắt sẽ chạy tiếp sau; số người chơi nằm trong mục *Nâng cao*). Tự cập nhật mặc định tắt.

**Báo lỗi** và **Góp ý** (ra mắt ở bản 1.4.0): nút hình con bọ ở góc trên bên phải mở một menu có **Báo lỗi** và **Góp ý**. Mỗi mục mở
một cửa sổ nhỏ, từ đó mở trình duyệt tới form trên GitHub hoặc trang báo lỗi (gửi riêng, không cần tài khoản). Nút này ẩn khi cửa sổ chỉ hiện gợi ý; xem
[Lỗi và góp ý](../../docs/README.vi.md#lỗi-và-góp-ý). Chưa có gì được đăng cho tới khi bạn bấm nút gửi; thông tin kỹ thuật hiện trong
cửa sổ nằm trong đường dẫn trình duyệt mở. Tên và mã số tài khoản của bạn không bao giờ được gửi kèm, còn ảnh lượt draft đã lưu (có tên
của cả hai người chơi) chỉ được thêm vào file báo lỗi khi bạn tích chọn.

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
| `app.py`, `widgets.py`, `i18n.py` | Cửa sổ, bàn draft, danh sách, cập nhật dữ liệu; chữ giao diện tiếng Anh và tiếng Việt |
| `stove.py`, `train.py`, `advisor.py` | Thu thập trận; học từ đó và ghi `data/model.npz`, `data/gear.json`, `data/speed.json` (`train.py --evaluate` chạy lại phép thử ở trên); tính gợi ý |
| `speed.py` | Tab Tốc độ: khả năng đi trước, và so hai tướng trong trận thật (`data/speed.json`) |
| `art.py`, `record.py` | Tên và ảnh; thành tích của bạn |
| `watch.py`, `verify.py` | Chạy trong console; đối chiếu các lượt draft đã ghi với lịch sử chính thức |

Ảnh tướng lấy từ dự án cộng đồng [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp), vì trang chính thức không có ảnh
skin và ảnh thẻ pick. Dự án đó không ghi giấy phép, nên ảnh được tải về khi dùng lần đầu và không nằm trong repository này. Biểu tượng hệ
và class của ô tìm tướng lấy từ cùng dự án và nằm trong `assets/icons` (xem `SOURCE.md` ở đó). Tên của người chơi khác không được lưu.

Test: `.venv\Scripts\python.exe tests\run_tests.py` (khoảng 100 giây; cần ảnh đã tải về và `data/model.npz`).
