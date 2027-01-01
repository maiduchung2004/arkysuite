# Gear Check: món đồ Epic Seven này có đáng cường hoá tiếp?

[English](../README.md) | **Tiếng Việt**

Nhập chỉ số của một món trang bị *Epic Seven* để xem điểm game hiện cho món đó (*Equipment Score*), điểm sau khi reforge và, nếu
dưới +15, có nên cường hoá tiếp không. Bạn cũng có thể đọc trang bị từ Steam / STOVE và BlueStacks 5 (Enhance Equipment, Substat Modification, Bulk Enhancement 4×4 và Túi đồ).
Là một phần của [Arkysuite](../../docs/README.vi.md#cài-đặt) (ra mắt ở bản 1.4.0), có tiếng Việt và tiếng Anh.

## Cách dùng

Trong game Steam / STOVE hoặc BlueStacks tiếng Anh (chọn **Steam / STOVE** ↔ **BlueStacks** ở góc trên bên phải), mở **Túi đồ** (Inventory), chọn một món rồi bấm **Đọc từ game**.
Bạn cũng có thể chuyển giữa **1 trang bị** và **Bulk Enhancement** ở góc trên bên trái (khi đọc thấy màn còn lại, tool tự chuyển chế độ).
**Bulk Enhancement (4×4)** cho chọn các cấp được phép đọc (**85**, **88**), hiện dòng tóm tắt và tô nổi ô tốt nhất (★ ở ô ưu tiên #1, nền nổi cho ô Nên đập/Rất tốt và Săn Speed), nút **Ô tốt nhất** để chọn nhanh, xem chi tiết bộ trang bị, số roll thật, điểm, giả lập và Săn Speed cho từng ô, rồi bấm **Mở sang 1 trang bị** để đưa ô hợp lệ đang chọn sang chế độ **1 trang bị**. Bộ đọc **Bulk Enhancement (4×4)** và **Enhance Equipment** đã hoạt động (`bulk.npz`, `enhance.npz`, đã kiểm trên dải 1280 × 720 đến 2520 × 1080 với 0 ô sai; một số ô bị nén/phóng nhỏ có thể bị bỏ qua an toàn). Túi đồ đọc cấp 85, 88 và 90; Bulk Enhancement và Enhance Equipment chỉ nhận cấp 85 và 88 (các cấp khác trong Bulk hiện trạng thái đã lọc), và cả 3 bộ đọc đều nhận đủ 24 icon bộ chính thức.
**Tự đọc** (khi đổi màn hình hoặc đổi món) mặc định tắt. Khi bạn sửa dữ liệu, tool ngừng tự đọc.
Gear Check so hai ảnh cách nhau khoảng 150 ms, không bấm, đổi cỡ cửa sổ game hay lưu ảnh.
Trên Steam / STOVE, dùng cửa sổ 16:9 từ 960 × 540 cho Túi đồ, Enhance Equipment và Substat Modification (từ 1280 × 720 cho Bulk Enhancement). Trên BlueStacks, độ phân giải nằm ngang nào từ các cỡ đó trở lên cũng dùng được; 1920 × 1080 hoặc 1280 × 720 vẫn là lựa chọn tốt. Trên BlueStacks, hãy dùng Enhance Equipment hoặc Substat Modification: Túi đồ ở đó chưa đọc được mọi món. Ở Substat Modification, tool tự tích **Mod** cho chỉ số phụ đã đổi. Tool đã đọc được đồ Rare, Heroic và Epic, đủ 24 icon bộ chính thức và cấp 85, 88, 90 (cấp 85 và 88 cho Bulk Enhancement và Enhance Equipment).
Nếu chưa xác minh được, tool giữ nguyên số cũ. Khi đó bạn hãy nhập tay.
Với mức cường hoá lẻ, tool kiểm tra đúng mức trong game rồi hiện mốc roll liền dưới.

1. Ở thẻ **Trang bị**, chọn cấp trang bị (85, 88 hoặc 90), độ hiếm, mức cường hoá, ô trang bị và bộ (tuỳ chọn), rồi chỉ số
   chính; tool hiện giá trị chỉ số chính (và tự điền cho Vũ khí, Mũ và Áo). Ô cường hoá chỉ có +0, +3, +6, +9, +12 và +15, các mốc
   mà chỉ số phụ thay đổi. Món đồ ở giữa hai mốc (ví dụ +10) thì chọn mốc ngay dưới (+9): số roll và lời khuyên vẫn như vậy, nhưng
   tool hiện chỉ số chính của +9, nên Điểm trang bị có thể thấp hơn số game hiện tới 4 điểm.
2. Chọn từng chỉ số phụ và nhập giá trị như game hiện (không gõ dấu %). *Số roll* cho biết mỗi chỉ số phụ đã được roll mấy lần.
   Tích *Mod* vào dòng đã đổi bằng Đá đổi chỉ số để bước kiểm tra số roll dùng khoảng giá trị của đá.
3. Cột bên phải cập nhật ngay khi bạn gõ:
   - Ba ô số lớn: **Điểm trang bị** (đúng số game hiện, kèm *Reforge* với đồ cấp 85 +15), **Dự đoán +15** / **Điểm cuối**
     (kèm khoảng 80% kết quả), và **Đạt {mục tiêu}** / **Đánh giá** (*Nên cường hoá tiếp*, *Tuỳ bạn*, *Nên dừng*, hoặc *Rất tốt* / *Tốt* / *Yếu*).
   - Thẻ **Đánh giá nhanh**: *Vừa nhảy* (khi đập từng mốc), vai trò hợp nhất kèm số dòng hợp (`X/4`), tối đa 3 lưu ý ngắn cho
     newbie, cảnh báo đáng thử đập Speed, và gợi ý Đá đổi cao cấp ở +15 (khi tăng từ +4 điểm trở lên).
   - Thẻ **Chất lượng dòng phụ**: số roll (`×n`), thanh kéo Min → Max và mức (`Min/Thấp/TB/Cao/Max`) của từng dòng.
   - Mục **Chi tiết & Mod Gem** (mặc định thu gọn): điểm Fribbels, hiệu suất roll %, điểm vai trò, dòng Săn Speed đầy đủ,
     ghi chú giả lập và phần **Xem thử Mod Gem** (khoảng Thường/Cao cấp, khoảng Điểm mới và cảnh báo lỗ điểm khi dòng đã nhảy ≥ 2 lần).

Thẻ **Mục tiêu** ngay dưới **Trang bị** gồm **Điểm mục tiêu** (mặc định 85, kèm 3 nút chọn nhanh **Đầu 78**, **Giữa 85**, **Cuối 92**),
công tắc **Săn Speed** (mặc định bật, dùng chung với Bulk 4×4) cùng mốc **Speed** (mặc định 17, nút nhanh **15 / 17 / 20**),
và chú thích màu căn đều 3 cột (`≥50% Nên đập` · `20–49% Tuỳ bạn` · `<20% Nên dừng`).
Hai ô **Ô trang bị** và **Bộ** hiển thị icon ngay trong ô chọn và trong dropdown (dropdown **Bộ** chia 2 cột theo đúng thứ tự trong game, không có ô tích).
Khi bật **Săn Speed**, đồ Heroic cấp 85/88 có ≥2 Speed luôn khuyên đập lên +3 (cần trúng 4/4; không có Speed hoặc trượt 1 lần là khuyên dừng),
còn đồ Epic có ≥2 Speed khuyên đập lên +6 (cần ≥4/5 lần trúng; nếu trượt nhưng điểm trang bị vẫn cao thì vẫn giữ Nên đập). Roll Speed thấp (TB ≤ 2.5/roll) sẽ cảnh báo vàng, và đồ không đủ Speed tối đa so với mốc sẽ khuyên dừng.

Bấm nút **ⓘ** cạnh tiêu đề **Trang bị**, **Mục tiêu** hoặc **Đánh giá nhanh** để xem tóm tắt quy tắc và công thức tính.

Nút icon chổi ở góc trên phải thẻ **Trang bị** xoá ô trang bị, bộ, chỉ số chính, các chỉ số phụ, dấu Mod và mức cường hoá, giữ nguyên cấp, độ hiếm và các mục tiêu. Tool
nhớ món đồ gần nhất và các mục tiêu của bạn.

Viền đỏ đánh dấu ô nhập sai: chỉ số bị trùng, nhiều chỉ số phụ hơn độ hiếm và mức cường hoá cho phép, hoặc giá trị không thể có ở
món đồ đó. Dòng dưới các chỉ số phụ cho biết cần kiểm tra gì, ví dụ *Speed 40 không khớp với trang bị Epic cấp 85 ở +15; hãy
kiểm tra lại.* Khi chưa sửa, thẻ **Đánh giá nhanh** hiện *Kiểm tra lại các chỉ số trước.* thay cho khả năng, lời khuyên và đánh giá (giá
trị không khớp thì thẻ vẫn hiện các điểm). Cách sửa:

- Kiểm tra mức cường hoá trước: *Xoá* đưa nó về +0.
- Khi các giá trị khớp với một mức cường hoá khác, viền đỏ nằm ở ô *Cường hoá*. Khi chúng không khớp với mức cường hoá nào, viền
  đỏ nằm ở các giá trị.

Nút hình con bọ ở góc trên bên phải, *Báo lỗi hoặc góp ý*, mở một menu có *Báo lỗi…* và *Góp ý…*: chúng mở một cửa sổ nhỏ để bạn viết rồi bấm
**Gửi** (đi thẳng tới tác giả, không công khai), hoặc dùng liên kết để báo công khai trên GitHub. *Báo lỗi* cho bạn xem thông tin kỹ
thuật nó thêm vào (phiên bản, Windows, điểm mục tiêu, độ hiếm, cấp, mức cường hoá của món đồ và lỗi gần nhất) và có thể tạo file
gửi kèm gồm cài đặt (cả chỉ số của món đồ) và log lỗi. Chưa có gì được gửi cho tới khi bạn bấm **Gửi**. Xem [Lỗi và góp ý](../../docs/SUPPORT.vi.md).

## Cách tính điểm

Game không công bố cách tính *Equipment Score*. Công thức này ra đúng điểm của game ở cả 208 món đồ trong ảnh chụp game (cấp 85,
88 và 90, từ +0 tới +15, đủ mọi chỉ số chính): giá trị từng chỉ số nhân với hệ số của nó, cộng lại, rồi bỏ phần lẻ.

| Chỉ số phụ | Hệ số |
|---|---|
| Attack %, Defense %, Health %, Effectiveness, Effect Resistance | 1 |
| Speed | 2 |
| Critical Hit Chance | 1,6 |
| Critical Hit Damage | 1,1424 |
| Attack (cố định) | 2/21 |
| Defense (cố định) | 0,134 |
| Health (cố định) | 0,02 |

| Chỉ số chính | Hệ số |
|---|---|
| Attack %, Defense %, Health %, Effectiveness, Effect Resistance | 0,4 |
| Critical Hit Chance | 26/60 (khoảng 0,433) |
| Critical Hit Damage | 26/70 (khoảng 0,371) |
| Defense | 26/310 (khoảng 0,084) |
| Attack | 0,0498 |
| Health | 0,00928 |
| Speed | 0,586 |

Chỉ số chính được tính đủ cả phần lẻ, còn game làm tròn chỉ số chính dạng % và bỏ phần lẻ của Speed và chỉ số chính cố định
(Attack % 33,6 hiện là 34, Speed 17,6 hiện là 17).

Dòng *Gear score của Fribbels* là gear score của [Fribbels Epic 7 Optimizer](https://github.com/fribbels/Fribbels-Epic-7-Optimizer):
chỉ tính chỉ số phụ, cùng hệ số trừ chỉ số cố định (Attack 3,46/39, Defense 4,99/31, Health 3,09/174).

## Phần giả lập và giới hạn

Món đồ được roll ở +3, +6, +9, +12 và +15. Chỉ số phụ còn thiếu đến ở những lần roll cuối: đồ Heroic có chỉ số phụ thứ 4 ở +12,
đồ Rare có chỉ số thứ 3 ở +9 và thứ 4 ở +12, đồ Good có chỉ số thứ 2, 3 và 4 ở +6, +9 và +12, đồ Normal có thêm một chỉ số ở mỗi
mốc +3, +6, +9 và +12. Chỉ số phụ mới không bao giờ trùng chỉ số chính hay chỉ số phụ đã có; các lần roll còn lại nâng một chỉ số
phụ đã có, khả năng như nhau. Tool giả lập các lần roll còn lại 5.000 lần với giá trị roll và khả năng ra từng giá trị theo cấp và
độ hiếm của món đồ, rồi cộng phần reforge với đồ cấp 85.

- **Nên cường hoá tiếp**: khả năng từ 50% trở lên. **Tuỳ bạn**: 20 tới 49%. **Nên dừng**: dưới 20%. Lời khuyên dựa trên đúng số
  phần trăm (số nguyên) mà cửa sổ hiện.
- "Thường được" là kết quả ở giữa; khoảng "từ … tới" chứa 8 trên 10 kết quả.
- Lời khuyên là xác suất, không phải lời hứa. Tool không tính chi phí cường hoá và không biết tướng của bạn cần chỉ số nào.
- Giá trị roll và khả năng ra từng giá trị chỉ lấy từ phần giả lập trang bị của Fribbels optimizer. Nguồn này không có số cho đồ
  Good và Normal, nên tool dùng số của đồ Rare cho chúng, như Fribbels. Lúc đồ Good có chỉ số phụ thứ 2 thì chưa chắc chắn (một nguồn khác ghi là +3).
- Khi chọn ô trang bị, phần giả lập chặn các chỉ số phụ mà ô đó không thể ra (Defense / Defense % trên Vũ khí, Attack / Attack %
  trên Áo). Khi chưa chọn ô, mọi chỉ số khác chỉ số chính đều có thể ra.
- Khi tích *Mod*, bước kiểm tra số roll chấp nhận khoảng giá trị của Đá đổi thấp–cao cấp cho dòng đó; gợi ý đổi dòng ở +15 chỉ xét
  dòng lạc/cố định có 1–2 roll khi tăng ít nhất +4 điểm vai trò.
- Đồ cấp 90 là đồ đã reforge ở +15, nên không có phần giả lập.

## Cho nhà phát triển

`score.py` chứa công thức, giá trị roll, phần giả lập và lời khuyên (không có mã giao diện); `app.py` và `i18n.py` là cửa sổ và chữ
hiển thị; `tests/fixtures/game_scores.json` là 208 món đồ trong game mà test dùng để kiểm tra công thức. Test:
`.venv\Scripts\python.exe tests\run_tests.py` (vài giây).
