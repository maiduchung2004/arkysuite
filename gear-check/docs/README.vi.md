# Gear Check: món đồ Epic Seven này có đáng cường hoá tiếp?

[English](../README.md) | **Tiếng Việt**

Nhập chỉ số của một món trang bị *Epic Seven*. Gear Check cho biết điểm mà game hiện cho món đó (*Equipment Score*), điểm sau khi
reforge, và nếu món đồ chưa tới +15 thì giả lập các lần cường hoá còn lại nhiều lần để cho biết bạn có nên cường hoá tiếp không.
Tool không đụng tới game: chỉ tính trên các con số bạn nhập.

Tool là một phần của [Arkysuite](../../docs/README.vi.md#cài-đặt) (ra mắt ở bản 1.4.0), giao diện có đầy đủ **tiếng Việt** và tiếng Anh.

## Cách dùng

1. Trong game, mở món trang bị. Ở thẻ **Trang bị**, chọn cấp trang bị (85, 88 hoặc 90), độ hiếm, mức cường hoá và chỉ số chính.
   Ô cường hoá chỉ có +0, +3, +6, +9, +12 và +15: chỉ số phụ chỉ đổi ở các mốc này. Món đồ ở giữa hai mốc (ví dụ +10) thì chọn
   mốc ngay dưới (+9): số roll và lời khuyên vẫn như vậy, nhưng chỉ số chính tăng ở mọi +1, nên tool hiện chỉ số chính của +9 và
   Điểm trang bị có thể thấp hơn số game hiện tới 4 điểm. Tool tự tính giá trị chỉ số chính theo cấp, chỉ số chính và mức cường
   hoá, rồi hiện cạnh ô chỉ số chính.
2. Chọn từng chỉ số phụ và nhập giá trị như game hiện (không gõ dấu %). Cột *Số roll* cho biết mỗi chỉ số phụ đã được roll mấy lần,
   suy ra từ giá trị của nó.
3. Thẻ **Điểm** cập nhật ngay khi bạn gõ:
   - **Điểm trang bị** hiện tại, đúng số game hiện với món đồ ở một mốc, và **Sau khi reforge** với đồ cấp 85 ở +15. Một dòng nhỏ hơn cho gear score
     của Fribbels (chỉ tính chỉ số phụ) để so.
   - Dưới +15, mục **Nếu cường hoá tiếp**: điểm thường gặp ở +15 (đồ cấp 85: sau khi reforge), khả năng đạt **Điểm mục tiêu**
     (mặc định 85) và lời khuyên: *Nên cường hoá tiếp*, *Tuỳ bạn* hoặc *Nên dừng*.
   - Ở +15: *Rất tốt*, *Tốt* hoặc *Yếu* so với mục tiêu.

*Xoá* xoá chỉ số chính, các chỉ số phụ và mức cường hoá, giữ nguyên cấp và độ hiếm. Tool nhớ món đồ gần nhất và điểm mục tiêu của bạn.

Ô nhập sai có viền đỏ: chỉ số phụ trùng chỉ số chính hoặc trùng chỉ số phụ khác, nhiều chỉ số phụ hơn độ hiếm và mức cường hoá cho
phép, hoặc giá trị không thể có ở món đồ có cấp, độ hiếm và mức cường hoá đó. Dòng dưới các chỉ số phụ cho biết cần kiểm tra gì, ví dụ
*Speed 40 không khớp với trang bị Epic cấp 85 ở +15; hãy kiểm tra lại.* Khi chưa sửa, thẻ **Điểm** hiện *Kiểm tra lại các chỉ số
trước.* thay cho khả năng, lời khuyên và đánh giá. Nếu lỗi là một giá trị không khớp, thẻ vẫn hiện các điểm. Hãy kiểm tra mức
cường hoá trước: đây là giá trị hay bị để sai nhất, vì *Xoá* đưa nó về +0. Khi các giá trị khớp với một mức cường hoá khác, viền
đỏ nằm ở ô *Cường hoá* chứ không ở các giá trị. Khi chúng không khớp với mức cường hoá nào, viền đỏ nằm ở các giá trị.

Nút hình con bọ ở góc trên bên phải, *Báo lỗi hoặc góp ý*, mở một menu có *Báo lỗi…* và *Góp ý…*: chúng mở một cửa sổ nhỏ, từ đó
mở trình duyệt tới form trên GitHub hoặc trang báo lỗi (gửi riêng, không cần tài khoản). *Báo lỗi* cho bạn xem phần thông tin kỹ
thuật Arkysuite thêm vào (phiên bản, Windows, điểm mục tiêu, độ hiếm, cấp, mức cường hoá của món đồ và lỗi gần nhất). Cửa sổ này
còn tạo được file để gửi kèm, gồm cài đặt (cả chỉ số của món đồ) và log lỗi. Chưa có gì được đăng cho tới khi bạn bấm nút gửi; thông
tin kỹ thuật hiện trong cửa sổ nằm trong đường dẫn trình duyệt mở.

## Cách tính điểm

Điểm là *Equipment Score* mà game hiện cho mỗi món đồ. Game không công bố cách tính. Công thức dưới đây được dò ra từ 208 món đồ
trong ảnh chụp game (cấp 85, 88 và 90, từ +0 tới +15, đủ mọi chỉ số chính) và ra đúng điểm của game ở từng món: giá trị từng
chỉ số nhân với một hệ số, cộng lại, rồi bỏ phần lẻ.

| Chỉ số phụ | Hệ số |
|---|---|
| Attack %, Defense %, Health %, Effectiveness, Effect Resistance | 1 |
| Speed | 2 |
| Critical Hit Chance | 1,6 |
| Critical Hit Damage | 8/7 (khoảng 1,14) |
| Attack (cố định) | 0,095 |
| Defense (cố định) | 2/15 (khoảng 0,133) |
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

Chỉ số chính được tính đủ cả phần lẻ, còn game hiện số nguyên: chỉ số % được làm tròn, Speed và chỉ số cố định bỏ phần lẻ (Speed
17,6 hiện là 17, Attack % 33,6 hiện là 34).

Dòng *Gear score của Fribbels* là gear score của [Fribbels Epic 7 Optimizer](https://github.com/fribbels/Fribbels-Epic-7-Optimizer):
chỉ tính chỉ số phụ, cùng hệ số trừ chỉ số cố định (Attack 3,46/39, Defense 4,99/31, Health 3,09/174).

## Phần giả lập và giới hạn

Món đồ được roll ở +3, +6, +9, +12 và +15. Món đồ có ít hơn 4 chỉ số phụ nhận các chỉ số còn thiếu ở những lần roll cuối: đồ Heroic
có chỉ số phụ thứ 4 ở +12, đồ Rare có chỉ số thứ 3 ở +9 và thứ 4 ở +12, đồ Good có chỉ số thứ 2, 3 và 4 ở +6, +9 và +12, đồ Normal
có thêm một chỉ số ở mỗi mốc +3, +6, +9 và +12. Chỉ số phụ mới không bao giờ trùng chỉ số chính hay chỉ số phụ đã có. Các lần roll
còn lại nâng một trong các chỉ số phụ đã có, khả năng như nhau. Tool giả lập các lần roll còn lại 5.000 lần, với các giá trị roll
theo cấp và độ hiếm của món đồ và khả năng ra từng giá trị, rồi cộng phần reforge với đồ cấp 85.

- **Nên cường hoá tiếp**: khả năng đạt mục tiêu từ 50% trở lên. **Tuỳ bạn**: 20 tới 49%. **Nên dừng**: dưới 20%. Lời khuyên dựa
  trên đúng số phần trăm (số nguyên) mà cửa sổ hiện.
- "Thường được" là kết quả ở giữa; khoảng "từ … tới" chứa 8 trên 10 kết quả.
- Lời khuyên là xác suất, không phải lời hứa. Tool không tính chi phí cường hoá và không biết tướng của bạn cần chỉ số nào: món đồ điểm
  thấp hơn vẫn có thể là món phù hợp.
- Các giá trị roll và khả năng ra từng giá trị chỉ lấy từ một nguồn: phần giả lập trang bị của Fribbels optimizer. Nguồn này không có
  số riêng cho đồ Good và Normal, nên tool dùng số của đồ Rare cho chúng, như Fribbels. Lúc đồ Good có chỉ số phụ thứ 2 thì chưa chắc
  chắn: một nguồn khác ghi là +3.
- Tool không biết món đồ là vũ khí, mũ, giáp hay loại nào khác, nên chỉ số phụ mới khi giả lập có thể là chỉ số mà loại đó không bao
  giờ có (ví dụ Attack trên giáp).
- Tool không tính tới chỉ số phụ đã được đổi bằng substat modification: với món đồ như vậy, số roll, điểm sau khi reforge và viền đỏ
  có thể sai.
- Đồ cấp 90 là đồ đã reforge ở +15, nên không có phần giả lập.

Đọc món đồ thẳng từ cửa sổ game: sẽ làm sau.

## Cho nhà phát triển

| File | Việc |
|---|---|
| `score.py` | Hệ số, giá trị chỉ số chính, giá trị roll và khả năng ra từng giá trị, số roll của từng chỉ số phụ, reforge, giả lập, lời khuyên (không có mã giao diện) |
| `app.py`, `i18n.py` | Cửa sổ và chữ hiển thị |
| `tests/fixtures/game_scores.json` | 208 món đồ trong game cùng điểm của chúng; test kiểm tra công thức với từng món |

Test: `.venv\Scripts\python.exe tests\run_tests.py` (vài giây).
