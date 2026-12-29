# Draft Helper: gợi ý draft RTA cho Epic Seven

[English](../README.md) | **Tiếng Việt**

Theo dõi lượt draft World Arena trong cửa sổ *Epic Seven* (pre-ban, các lượt pick, ban cuối) và gợi ý nên pick và ban gì.
Tool chỉ chụp ảnh cửa sổ: không bấm gì, không đọc bộ nhớ hay lưu lượng mạng của game. Tool là một phần của
[Arkysuite](../../docs/README.vi.md#cài-đặt), giao diện có đầy đủ **tiếng Việt** và tiếng Anh.

> Đã thử trên các trận đã ghi lại và dùng trong vài trận World Arena thật (xem [Tool tốt đến đâu?](#tool-tốt-đến-đâu)). Chưa ai
> xác nhận nhà phát hành cho phép các tool như thế này. Xem [tuyên bố miễn trách nhiệm](../../docs/README.vi.md#tuyên-bố-miễn-trách-nhiệm).

## Cách dùng

Đặt game sang tiếng Anh. Chọn **Steam / STOVE** hoặc **Giả lập** ở đầu Draft Helper.
- **Steam / STOVE:** Giữ cửa sổ game ở tỉ lệ 16:9 trở lên và tránh thu nhỏ. Cửa sổ khác có thể che game.
- **Giả lập:** Mở Epic Seven trong BlueStacks và bật Android Debug Bridge (ADB) trong cài đặt BlueStacks.
  Dùng màn hình ngang. Đã thử bằng ảnh 16:9 và ảnh quay một trận thật ở 20:9 (2400x1080).
- **Điện thoại Android:** Dùng [ứng dụng Android](../../docs/README.vi.md#cài-đặt). Tool gợi ý pick và ban trên bảng nổi; tab *Tốc độ* và
  *Thành tích* chỉ có trên PC.

**Tab Draft**

- **Khi có trận**, bàn draft chạy theo game (viền sáng đánh dấu lượt đang đi), danh sách bên phải đổi theo từng bước:
  - **Pre-ban:** các tướng người chơi giỏi hay pre-ban nhất, hiện ngay khi tool thấy màn VS hoặc cửa sổ *Select Pre-Ban Hero*.
  - **Tới lượt bạn:** tối đa năm tướng, tướng nên chọn nhất nằm trong khối lớn, mỗi tướng kèm lý do mạnh nhất nếu có. Bấm chuột phải vào
    tướng để xem đủ lý do.
  - **Lượt đối thủ:** các tướng người chơi giỏi sẽ pick ở vị trí của họ và mức đáng ngại của từng tướng, kèm tối đa ba tướng của bạn để
    đáp trả. Phần đáp trả là ước tính người chơi giỏi hay pick gì tiếp theo, không hứa là bạn sẽ dễ thắng hơn.
  - **Ban cuối:** khả năng thắng ước tính của bạn sau mỗi lựa chọn ban, kèm một lý do ngắn nếu có.
  - **Chuẩn bị vào trận** (sau ban cuối): bốn tướng còn lại của đối thủ, từng tướng thường đi trước hay sau tướng của bạn, bộ trang bị và
    artifact hay dùng. Phần này cần biết cả hai tướng bị ban: nếu có tướng chưa đọc được, bấm vào tướng đó trong danh sách.
- **Đồng hồ và âm báo:** phần gợi ý hiện thời gian còn lại của mỗi lượt. Số này có thể lệch một giây so với game, và không hiện khi tool
  không thấy lúc lượt bắt đầu, như ở pick đầu tiên. Tool phát tiếng khi tới lượt bạn hoặc tới ban cuối, và thêm một tiếng khi còn 10 giây
  mà bạn chưa pick đủ (mỗi lượt một lần, chỉ khi đồng hồ đang hiện). Nút chuông tắt các tiếng này. Khi tới lượt bạn và tới ban cuối, nút
  của tool trên thanh tác vụ còn nháy nếu cửa sổ khác đang ở trước; nút chuông không tắt phần nháy.
- **Sau một lượt draft**, bạn chuyển được giữa **Trận vừa rồi** và **Pre-ban trận tới**. Nếu bạn không chọn, sau 3 phút tool tự sang
  **Pre-ban trận tới**. Có lượt draft mới thì tool hiện ngay.
- Phần gợi ý ghi tên tướng chưa có số liệu. Nếu bạn tắt tự cập nhật và dữ liệu đã quá 7 ngày,
  tool nhắc bạn cập nhật ở tab **Dữ liệu**.
- **Đọc sai hoặc thiếu tướng:** bấm vào thẻ và chọn đúng tướng (tướng đoán gần đúng nhất ở đầu); tool giữ chỗ bạn đã sửa.
  *Xoá* trả thẻ lại cho tool, *Không bị ban* bỏ dấu ban sai.
- **Bên pick trước:** bấm nút phía trên bàn draft để sửa. *Tự động (đọc từ game)* trả lại cho tool.
  Tool đọc từ nhãn *First Pick* trên màn VS hoặc trong cửa sổ chọn pre-ban. Nếu không thấy nhãn, hoặc các lượt đầu cho thấy khác, tool
  theo các lượt đó.
- **Khi không có trận**, tự điền bàn; bấm vào một gợi ý để đặt tướng đó vào lượt kế tiếp.
- **Lượt chọn hai tướng** còn hiện ba cặp hợp nhau dưới bàn draft. Nếu lượt đó có thẻ thứ ba (thẻ không bị ban được), tướng hay
  bị ban hơn được đặt vào đó. Sau thẻ thứ nhất của bạn, tool hiện tối đa ba tướng của bạn hợp nhất với tướng vừa pick.
- **Hạng bạn, Hạng đ.thủ và Warfare** (luật riêng của một số trận từ Champion trở lên) chỉ làm đổi gợi ý pick, không
  làm đổi khả năng thắng hay ban cuối. Không biết thì để *Không chọn*. Sau mỗi lượt draft, hạng đối thủ và luật Warfare tự về *Không chọn*;
  hạng của bạn giữ nguyên. Tool chỉ tự điền hạng đối thủ khi đọc chắc chắn. Hiện tool chỉ đọc được *Silver* (điền thành *Gold trở xuống*)
  và *Master*. Các hạng khác và luật Warfare bạn tự chọn; lựa chọn của bạn luôn được ưu tiên.
- **Khả năng thắng** ở đầu bàn draft chỉ tính theo các tướng trên bàn, không tính trình độ người chơi, trang bị hay tốc độ.
  Khi đã đủ mười tướng thì tính cả việc tướng nào dễ bị ban.
- **"98% đi trước"** trên thẻ đối thủ: tỉ lệ tướng đó đi trước trong các trận thật 30 ngày gần nhất (có tính kỹ năng và artifact
  làm đầy thanh lượt lúc vào trận).
- **Cửa sổ thu gọn:** nút *Chỉ hiện gợi ý* (góc trên bên phải) chỉ để lại gợi ý, các pre-ban, khả năng thắng và những thẻ chưa đọc
  được; bấm vào thẻ để sửa. **Tự thu gọn khi vào draft** (mặc định tắt) làm việc này ở mỗi lượt draft, xong thì về lại cửa sổ đầy đủ.
  Nếu bạn tự đổi cỡ trong lúc draft, tool giữ nguyên cỡ đó. Nút **Steam / STOVE** / **Giả lập** chỉ có ở cửa sổ đầy đủ. Cài đặt được lưu ngay
  sau mỗi lần đổi.
- **Hiệu ứng chuyển động** đều ngắn và không chạy khi *Animation effects* trong Settings của Windows đang tắt.

| Cột | Nghĩa |
|---|---|
| Pick / Ban | Ước tính tỉ lệ người chơi giỏi sẽ pick / ban tướng này ở đây |
| Thắng | Ở lượt của bạn: thay đổi khả năng thắng, tính bằng điểm phần trăm, so với một lựa chọn trung bình |
| Đáng ngại | Ở lượt đối thủ: tướng này giúp đối thủ dễ thắng hơn bao nhiêu so với lựa chọn trung bình của họ. *Cao*: từ 5 điểm phần trăm, *Vừa*: từ 1 tới 5, *Thấp*: dưới 1 |
| Khả năng thắng | Ở ban cuối: khả năng thắng ước tính của bạn nếu ban tướng này |
| Rủi ro ban | Tỉ lệ tướng này bị ban khi nằm ở thẻ ban được |
| *Ít trận* | Dữ liệu có 30 tới 99 trận với tướng này: nên tin các con số ít hơn |
| *Chưa đủ trận* | Dưới 30 trận: các con số được ẩn |

**Bấm chuột phải vào một tướng** để xem tỉ lệ thắng, thứ tự pick thường gặp, set đồ và artifact (30 ngày gần nhất), đồng đội hợp và
tướng khắc chế.

**Các tab khác** (**Ctrl+Tab** và **Ctrl+Shift+Tab** để chuyển tab)

- **Tướng của tôi:** tích những tướng bạn có; tool chỉ gợi ý các tướng đó cho lượt của bạn. Nút hình phễu cạnh ô tìm lọc danh sách theo Element, Class,
  Grade (sao ban đầu) ở tab này và ở cửa sổ mở ra khi bấm vào một thẻ. Khi đang tìm hoặc lọc, các nút tích chỉ đổi những tướng đang hiện. Draft xong,
  các tướng bạn đã pick được tự tích, trừ khi danh sách còn trống.
- **Tốc độ:** nhập tốc độ của bạn và tối đa năm tốc độ đối thủ để xem khả năng bạn đi trước và tốc độ để chắc chắn đi trước. Lúc vào
  trận, thanh lượt được cộng thêm ngẫu nhiên tới 5%; không tính kỹ năng, artifact hay trang bị độc quyền cộng thanh lượt lúc vào
  trận. Bên phải, so xem tướng nào trong hai tướng vào trận với thanh lượt cao hơn trong các trận thật 30 ngày gần nhất.
- **Thành tích:** nhập tên người chơi, mã số tài khoản hoặc địa chỉ trang lịch sử đấu chính thức để xem tỉ lệ thắng theo từng tướng
  và những tướng bạn khó thắng. Tool thêm trận mới mỗi lần bạn mở tab (trang chính thức chỉ giữ 100 trận).
  Trận mới có thể vài ngày sau mới có ở trang đó.
  **Tích các tướng đã dùng** thêm chúng vào *Tướng của tôi*. Khi đã tải thành tích, phần gợi ý còn hiện số trận bạn thắng với tướng nên
  chọn nhất và đánh dấu các pre-ban bạn hay thua.
- **Dữ liệu:** mỗi bản phát hành đã kèm dữ liệu trận. **Cập nhật dữ liệu** thu thập các trận mới hơn (khoảng 40 phút cho 1.000 người
  chơi; bạn vẫn chơi được, lần cập nhật bị ngắt sẽ chạy tiếp sau, số người chơi nằm trong mục *Nâng cao*). Tự cập nhật mặc định bật
  và chạy khi lần cập nhật trước đã quá 3 ngày; chạy xong không phát tiếng. **Mở các trận draft đã ghi** mở ảnh của tối đa 30 lượt draft gần
  nhất (tới 300 MB). Các ảnh này nằm trên máy bạn và có tên của cả hai người chơi.

**Nút hình con bọ** (góc trên bên phải, ẩn khi cửa sổ chỉ hiện gợi ý): **Báo lỗi…** hoặc **Góp ý…**, xem
[SUPPORT.vi.md](../../docs/SUPPORT.vi.md). Tên và mã số tài khoản của bạn không bao giờ được gửi kèm. Nếu bạn tích *Kèm ảnh lượt draft đã
lưu (đã che tên hai người chơi)*, tối đa 6 ảnh mới nhất được thêm vào, đã che tên. File cho báo lỗi công khai trên GitHub không bao giờ có
ảnh draft. Báo lỗi nào cũng có log các lần chạy mới nhất: giờ, các tướng đọc được trong từng lượt draft và tool đọc chắc tới đâu, không
bao giờ có tên người chơi.

**Ảnh tool đọc chưa chắc:** trong lúc draft, tool đánh dấu ảnh đã lưu ứng với chỗ đọc chưa chắc, chỗ bạn đã sửa hoặc luật Warfare bạn đã
chọn (tối đa 3 ảnh mỗi trận, giữ trên máy bạn). Khoảng sáu phút sau lượt draft, tab **Draft** có thể hiện một dòng hỏi
gửi các ảnh này. Dòng này không hiện trong lúc draft hay ở cửa sổ thu gọn. Nút *Không hỏi lại*, hoặc công tắc *Sau trận, hỏi gửi ảnh tool
đọc chưa chắc* ở tab **Dữ liệu**, tắt việc này.

**Trước khi gửi ảnh:** bạn xem từng ảnh đã che tên và bỏ được ảnh bất kỳ; chưa có gì được gửi cho tới khi bạn bấm **Gửi**. Báo lỗi có ảnh
không phải là ẩn danh: dù đã che tên, vẫn có thể tìm ra trận đấu nhờ các tướng. Bản trên máy chủ được xoá sau 90 ngày; ảnh hữu ích có thể
được giữ lại làm mẫu riêng. Đã gửi thì không rút lại được. Xem thêm: [SUPPORT.vi.md](../../docs/SUPPORT.vi.md#ảnh-của-draft-helper).

## Tool tốt đến đâu?

**Đọc màn hình:** trong 28 trận từ bảy video không dùng khi làm tool (1280×720, 81 tướng khác nhau), cả 280 tướng và số thứ tự pick,
112 pre-ban, 56 ban cuối và 28 bên pick trước đều khớp lịch sử đấu chính thức.
Trong vài trận thật, tool đọc đúng các lượt pick và ban cuối, nhưng có lần thiếu pre-ban và có lần chưa đúng bên pick trước. Các nguyên nhân
tìm được đã được sửa. Việc đọc màn VS, cửa sổ chọn pre-ban và hạng đối thủ mới được thử trên vài ảnh đã lưu.
Chưa có ảnh nào có nhãn *First Pick* ở bên đối thủ.

**Gợi ý:** học từ 119.751 trận trước ngày 29/11/2026, chấm trên 30.288 trận sau đó:

| | Draft Helper | Quy tắc đơn giản |
|---|---|---|
| Tướng một người chơi giỏi thực sự pick nằm trong 5 gợi ý | 59,9 % | 44,9 % (các tướng phổ biến nhất) |
| Đoán đúng thẻ bị ban (bên pick trước / bên pick sau) | 59,4 % / 61,4 % | 46,1 % / 56,8 % |
| Đoán đúng bên thắng từ 10 tướng | 62,4 % | 57,7 % (xét từng tướng riêng) |

Người chơi pick đúng gợi ý số 1 thắng 53,9 % số trận đó (46,7 % khi không pick tướng nào trong năm gợi ý), nhưng người chơi giỏi
cũng đánh giỏi hơn, nên làm theo gợi ý sẽ **không** tăng tỉ lệ thắng của bạn nhiều đến thế.

Giới hạn: dữ liệu lấy từ 100 người chơi đầu mỗi server trừ Foundry và các đối thủ họ hay gặp (các hạng khác và Foundry có thể
khác); tool không biết trang bị, tốc độ hay artifact của bạn và của đối thủ; các giá trị *Thắng* trên +10
thường cao hơn thực tế từ một phần ba tới một nửa.

## Cho nhà phát triển

| File | Việc |
|---|---|
| `gamewin.py`, `vision.py`, `tracker.py` | Chụp cửa sổ, đọc một ảnh, ghép các lần đọc thành một lượt draft |
| `screens.py`, `mask.py` | Đọc màn VS, cửa sổ chọn pre-ban và hạng đối thủ; che tên hai người chơi trước khi ảnh có thể được gửi |
| `doubts.py` | Ghi nhớ ảnh nào có chỗ đọc chưa chắc |
| `app.py`, `widgets.py`, `i18n.py` | Cửa sổ, bàn draft, danh sách, cập nhật dữ liệu; chữ giao diện tiếng Anh và tiếng Việt |
| `stove.py`, `train.py`, `advisor.py` | Thu thập trận; học từ đó và ghi `data/model.npz`, `data/gear.json`, `data/speed.json` (`train.py --evaluate` chạy lại phép thử ở trên); tính gợi ý |
| `speed.py`, `art.py`, `record.py` | Tab Tốc độ; tên và ảnh; thành tích của bạn |
| `watch.py`, `verify.py` | Chạy trong console; đối chiếu các lượt draft đã ghi với lịch sử chính thức |
| `phone_export.py` | Ghi mô hình, ảnh nhãn và dữ liệu test thành file cho app Android |
| `iphone_check.py` | Đọc một thư mục ảnh iPhone và cho biết bộ đọc draft thấy gì (đang làm) |

Ảnh tướng lấy từ [CeciliaBot/E7Assets-Temp](https://github.com/CeciliaBot/E7Assets-Temp), dự án không ghi giấy phép, nên ảnh được
tải về khi dùng lần đầu và không nằm trong repository này (biểu tượng hệ và class của dự án đó nằm trong `assets/icons`, xem
`SOURCE.md`). Tên của người chơi khác không được lưu trong dữ liệu trận. Nếu bạn nhập tên người chơi ở *Thành tích*, danh sách người
chơi chính thức của server đó, có tên, được giữ trên máy bạn.

Test: `.venv\Scripts\python.exe tests\run_tests.py` (vài phút; cần ảnh đã tải về và `data/model.npz`).
