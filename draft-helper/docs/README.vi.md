# Trợ lý draft World Arena (Epic Seven)

[English](../README.md) | **Tiếng Việt**

Tool nhìn cửa sổ game, đọc pre-ban, từng lượt pick và thẻ bị ban sau draft, rồi gợi ý pick và ban. Tool chỉ chụp ảnh cửa sổ: không bấm thay người chơi, không đọc bộ nhớ hay gói tin của game.

> Chưa thử trên một trận World Arena thật ở máy này: server Foundry mở World Arena từ 10/12/2026. Tới giờ mới kiểm chứng bằng video trận thật.
> Chưa đọc được điều khoản của STOVE về chương trình bên thứ ba, nên không bảo đảm việc dùng tool được cho phép.

## Dùng hằng ngày

Chạy `run.bat`. Lần đầu nó tự cài môi trường Python và tải ảnh tướng. Giao diện toàn bộ bằng tiếng Anh.

![Tab Draft](screenshot-draft.png)

Game cần để tiếng Anh, cửa sổ tỉ lệ 16:9 trở lên và không thu nhỏ xuống thanh tác vụ. Cửa sổ tool nằm trên game vẫn không ảnh hưởng tới việc đọc.

### Tab Draft

- **Khi có trận:** bàn draft tự chạy theo game. Viền sáng là thẻ của lượt đang đi. Bảng dưới đổi theo tình huống: gợi ý pre-ban, gợi ý pick khi tới lượt mình, tướng đối thủ có thể pick khi tới lượt họ, gợi ý ban khi đủ 10 tướng.
- **Đọc sai hoặc thiếu:** bấm vào thẻ hoặc pre-ban để chọn lại. Máy đọc không ghi đè ô đã sửa. `Clear` trong cửa sổ chọn tướng trả ô đó lại cho máy đọc. Bấm `You pick first` để đổi bên pick trước.
- **Khi không có trận:** tự điền bàn để thử. Bấm thẳng vào một gợi ý để đặt tướng đó vào lượt kế tiếp. `Clear` ở góc bàn để xoá hết.
- **Lượt chọn hai tướng:** dưới 4 gợi ý đơn có thêm 3 cặp nên lấy cùng lượt. Nếu lượt đó có thẻ 3 (thẻ không bị ban được), tool đặt tướng hay bị ban hơn vào thẻ 3 và ghi rõ dưới tên. Khi tự điền bàn, bấm vào một cặp sẽ đặt cả hai tướng.

  ![Gợi ý cặp](screenshot-pairs.png)
- **Âm báo:** kêu khi tới lượt mình pick và khi tới lúc ban. Nút chuông để bật / tắt.
- Các nút góc trên bên phải: âm báo, ghim cửa sổ trên game, thu gọn chỉ còn bảng gợi ý, đổi nền sáng / tối.

### Thẻ chi tiết của một tướng

![Thẻ chi tiết](screenshot-hero.png)

Bấm chuột phải vào một tướng ở bất cứ đâu (bàn draft, gợi ý, My heroes, My record). Khi đang trong trận thật, bấm chuột trái vào gợi ý cũng mở thẻ này. Thẻ gồm: tỉ lệ được pick, thắng, bị ban; hay được pick ở số thứ tự nào; set đồ và artifact người chơi hạng cao dùng trong 30 ngày gần nhất; tướng đi cùng hợp, tướng nó khắc chế và tướng khắc chế nó.

- `Win` ở ba danh sách bên phải là ảnh hưởng riêng của cặp tướng đó sau khi trừ sức mạnh từng tướng và trình độ người chơi; `Win rate` là tỉ lệ thắng thô. Hai số có thể lệch nhau.
- Tỉ lệ thắng của set đồ và artifact là số thô. Chênh vài điểm có thể do người chơi, không phải do đồ.

| Cột | Nghĩa |
|---|---|
| `Picked` / `Banned` | Phần người chơi hạng cao chọn / ban tướng này ở đúng thế này (ước tính của mô hình) |
| `Win` | Thay đổi khả năng thắng, tính bằng điểm phần trăm, so với lựa chọn trung bình ở thế này |
| `Ban risk` | Tỉ lệ tướng này bị ban sau draft khi nằm ở thẻ ban được (mọi thẻ trừ thẻ 3) |
| `Matches` | Số trận có tướng này trong dữ liệu; ít trận thì ít tin |
| Dòng thứ hai | Tỉ lệ thắng thô khi đi cùng (`with`) / gặp (`vs`) tướng kia, và số trận |

### Tab My heroes

Bấm vào những tướng mình có; tool chỉ gợi ý các tướng đó cho lượt của mình. `Tick all` và `Untick all` chỉ áp dụng cho các tướng đang hiện theo ô tìm. Chưa chọn tướng nào thì tool gợi ý mọi tướng.

### Tab My record

![Tab My record](screenshot-record.png)

Nhập tên người chơi, mã số tài khoản, hoặc dán địa chỉ trang lịch sử đấu của mình, chọn server rồi bấm `Load`. Tool hiện tỉ lệ thắng chung, khi pick trước, khi pick sau; từng tướng của mình; và những tướng mình khó thắng nhất.

- Trang chính thức chỉ giữ 100 trận gần nhất. Mỗi lần mở tab, tool tải trận mới và cộng dồn vào `data/my_matches.db`, nên mở đều thì không mất trận.
- Tên được tra trong danh sách người chơi tải về máy; tool chỉ gửi đi mã số tài khoản. Server Foundry chưa có danh sách này trước khi World Arena mở, nên khi đó phải dùng mã số.
- Tỉ lệ thắng của một tướng chỉ tính những trận nó ra sân, không tính trận nó bị ban. Màu xanh / đỏ chỉ hiện khi chênh lệch lớn hơn mức thường gặp do may rủi; với vài chục trận thì phần lớn chưa nói được gì.

### Tab Data

Cập nhật gồm ba việc: tải ảnh tướng mới, lấy 100 trận gần nhất của từng người chơi, rồi học lại. Vẫn chơi bình thường được trong lúc chạy.

- **Tự cập nhật (mặc định tắt):** bật công tắc trong tab này thì khi mở tool mà lần cập nhật trước đã quá 3 ngày, sau một phút nó tự chạy nền (tab đổi tên thành `Data (updating)`). Không bật cũng được: mỗi bản phát hành kèm dữ liệu mới. Trang chính thức chỉ giữ 100 trận mỗi người, nên để càng lâu càng mất nhiều trận: cách 3 ngày thì 20 % số người bị mất bớt trận, 7 ngày là 42 %, 14 ngày là 74 % (đo ngày 03/12/2026 trên 1 547 người).
- **Cập nhật ngay:** bấm `Update data`, ví dụ sau một bản cập nhật game.
- **Bị ngắt giữa chừng** (bấm `Stop` hoặc đóng tool): lần sau làm tiếp phần còn lại, trong vòng 7 ngày.
- **Số người:** mặc định 1 000 người, khoảng 40 phút. Nhiều hơn chỉ hơn chút ít: học từ 500, 1 000 và 2 088 người thì pick thật nằm trong 5 gợi ý ở 53,9 %, 55,0 % và 55,8 % số lượt (chấm trên trận 26–28/11).
- Dữ liệu mới chỉ được đưa vào dùng khi không có trận đang draft. Tướng mới chưa có ảnh thì tool để trống thẻ đó, không đoán bừa.

`Open recorded drafts` mở thư mục các trận đã ghi: mỗi trận có `draft.json` và ảnh chụp tại mỗi thay đổi.

### Kiểm tra tool có đọc đúng không

```
.venv\Scripts\python.exe verify.py --no <mã số tài khoản> --world world_steam
```

Lệnh này đối chiếu các trận đã lưu với lịch sử đấu chính thức (chỉ giữ 100 trận gần nhất) và ghi rõ ô nào đã sửa tay. Mã số nằm trong địa chỉ trang lịch sử đấu của mình trên epic7.onstove.com/gg.

### Chạy không cần giao diện

`python watch.py` in diễn biến và gợi ý ra console. `python advisor.py --second --opp "Bunny Girl Mafia Yufine" --prebans "Lisette, Notos, Zio, Harsetti"` in gợi ý cho một thế draft. `python stove.py` rồi `python train.py` làm việc của nút `Update data`.

## Kết quả kiểm chứng

### Đọc màn hình

Tám video của cùng một người chơi, 1280×720, game tiếng Anh, đối chiếu với lịch sử đấu chính thức. Một video (4 trận) dùng để phát triển và đọc đúng hết. Bảy video còn lại chỉ dùng để kiểm tra:

| Mục | Đúng |
|---|---|
| Tướng và số thứ tự pick | 280/280 |
| Pre-ban | 112/112 |
| Thẻ bị ban sau draft | 56/56 |
| Bên pick trước | 28/28 |

Giới hạn: 81 tướng khác nhau đã xuất hiện. Với toàn bộ 466 ảnh tướng và skin, mới có phép thử dán ảnh lên thẻ giả (phân biệt đúng hết). Đánh giá này chạy trước khi sửa lỗi ghi nhầm trận rỗng lúc cửa sổ chọn pre-ban; chấm lại cả 8 video sau khi sửa cho cùng kết quả.

### Gợi ý

Học trên 119 751 trận trước 29/11/2026, chấm trên 30 288 trận từ 29/11 đến 02/12/2026. Tham số được chọn trên các trận 26–28/11. Hệ số xếp thứ tự gợi ý (điểm thắng nặng gấp 3 cho pick, gấp 6 cho ban) cũng chọn trên các ngày đó, nhưng sau khi tập kiểm tra đã được chấm một lần.

| Việc | Tool | Mốc so |
|---|---|---|
| Tướng người chơi hạng cao thực sự pick nằm trong 5 gợi ý, trung bình 10 lượt | 59,9 % | 44,9 % tướng phổ biến nhất ở lượt đó; 45,2 % lọc trận trùng đúng thế draft |
| Như trên, riêng lượt 5–10 | 44,5–54,0 % | 25,5–32,5 %; 25,5–36,0 % |
| Hai tướng thực sự pick trong một lượt hai pick nằm trong 3 cặp gợi ý (lượt 2/3, 4/5, 6/7, 8/9) | 16,8 % | 12,5 % ghép từ các gợi ý từng tướng |
| Đoán đúng thẻ bị ban của bên pick trước | 59,4 % | 46,1 % tướng hay bị ban nhất; 43,3 % luôn chọn thẻ 4 |
| Đoán đúng thẻ bị ban của bên pick sau | 61,4 % | 45,4 %; 56,8 % luôn chọn thẻ 5 |
| Đoán bên thắng từ 10 tướng (trước ban) | 62,4 % | 57,7 % chỉ xét từng tướng riêng |
| Đoán bên thắng từ 8 tướng còn lại (sau ban) | 64,4 % | 58,1 % chỉ xét từng tướng riêng |

Khi người chơi pick đúng gợi ý số 1, họ thắng 53,9 % số trận; khi pick ngoài 5 gợi ý, 46,7 %. Khi ban đúng gợi ý số 1 là 53,9 %, khi ban thẻ khác là 44,9 %. Đây là tương quan trong trận của người khác: người giỏi vừa pick hợp lý vừa đánh giỏi, nên **không có nghĩa làm theo gợi ý sẽ tăng thắng đúng chừng đó**.

Cột `Win` so với kết quả thật trên tập kiểm tra (293 300 lượt pick, đo trước đợt thu thập cuối): các mức +2 đến +10 thực tế được khoảng 55–95 % con số hiện ra, thấp nhất ở ba lượt đầu. Từ +10 trở lên bị nói quá khoảng một phần ba (hiện trung bình +12, thực tế khoảng +8). Với cặp tướng, số hiện ra gần đúng tới khoảng +12, cao hơn thì nói quá (hiện +17, thực tế khoảng +14). Với ban cuối, số gần đúng tới khoảng +7, cao hơn thì nói quá gần một nửa (hiện +12,5, thực tế khoảng +7).

Giới hạn khác:
- Dữ liệu đến từ các server ngoài Foundry, gồm 100 người đầu mỗi server và đối thủ họ hay gặp. Meta Foundry có thể khác, nhất là thời gian đầu khi ít người có đủ tướng.
- Gợi ý không biết trang bị, tốc độ, artifact của mình và của đối thủ. Thẻ chi tiết chỉ cho biết người khác thường dùng gì.
- Khi draft lệch xa các trận thường gặp, hãy nhìn cột `Matches` trước khi tin.

## Cách hoạt động

| File | Việc |
|---|---|
| [gamewin.py](../gamewin.py) | Tìm và chụp cửa sổ game |
| [vision.py](../vision.py) | Nhận ra lượt, 10 thẻ và 4 pre-ban trong một ảnh |
| [tracker.py](../tracker.py) | Ghép các lần đọc thành một trận, suy ra số thứ tự pick |
| [app.py](../app.py) | Cửa sổ chính, luồng đọc màn hình, cập nhật dữ liệu |
| [widgets.py](../widgets.py), [ui_style.py](../../shared/ui_style.py) | Bàn draft, bảng gợi ý, thẻ chi tiết, bảng và lưới tướng; bộ kiểu chung với các tool Epic Seven khác |
| [watch.py](../watch.py) | Theo dõi cửa sổ game hoặc video, lưu trận; chạy riêng được ở console |
| [stove.py](../stove.py) | Thu thập trận (kèm artifact, set đồ, thanh lượt đầu trận) từ lịch sử đấu chính thức vào `data/matches.db` |
| [train.py](../train.py) | Học từ trận đã thu thập; `--evaluate` chấm lại bảng trên |
| [advisor.py](../advisor.py) | Tính gợi ý và chọn nội dung cần hiện cho từng tình huống |
| [record.py](../record.py) | Thành tích của mình từ lịch sử đấu chính thức |
| [verify.py](../verify.py) | Đối chiếu trận đã đọc với lịch sử chính thức |
| [art.py](../art.py) | Tải tên và ảnh tướng, artifact, set đồ |
| [hub_link.py](../../shared/hub_link.py) | Cho phép tool hiện trong cửa sổ chung Arkysuite |

Gợi ý pick xếp theo hai thứ: tỉ lệ người chơi hạng cao chọn tướng đó khi biết đồng đội, đối thủ và 4 pre-ban; và ảnh hưởng của tướng, cặp đồng đội, cặp khắc chế tới khả năng thắng. Từ lượt 5 trở đi hầu như không còn trận cũ nào trùng đúng thế draft, nên tool cộng ảnh hưởng của từng tướng và từng cặp thay vì lọc trận giống hệt.

Nguồn dữ liệu:

- Chính thức (trang lịch sử đấu của STOVE): trận, đồ, tên tướng, tên và hình artifact, set đồ. Không lưu tên người chơi khác.
- **Không chính thức, giữ lại vì nhận diện tốt hơn:** ảnh tướng, lấy từ kho cộng đồng `CeciliaBot/E7Assets-Temp` (không ghi giấy phép, nên ảnh không nằm trong git). Trang chính thức chỉ có ảnh tròn của tướng, không có ảnh dọc trên thẻ pick và không có skin. Đo thử nếu chỉ dùng ảnh tròn chính thức, tính theo tần suất tướng được dùng: pre-ban vẫn đọc được 98,6 %, thẻ pick 89,9 % với hình mặc định, và không đọc được thẻ mang skin.

Chạy test: `.venv\Scripts\python.exe tests\run_tests.py` (khoảng 100 giây, cần đã tải ảnh tướng và có `data/model.npz`).
