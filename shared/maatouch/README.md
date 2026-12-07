# MaaTouch (bundled program)

**English** | [Tiếng Việt](#tiếng-việt)

`maatouch` in this folder is [MaaTouch](https://github.com/MaaAssistantArknights/MaaTouch) by the MaaAssistantArknights team, an
Android implementation of the [minitouch](https://github.com/DeviceFarmer/minitouch#usage) input protocol. Arkysuite uses it to
tap and swipe in Android emulators. A tap is a few bytes on a stream that stays open, so Arkysuite does not start a new `input`
command in the emulator for every tap.

| | |
|---|---|
| Release | [v1.1.0](https://github.com/MaaAssistantArknights/MaaTouch/releases/tag/v1.1.0), published 9 March 2024 (still the latest release on 7 December 2026) |
| Download URL | <https://github.com/MaaAssistantArknights/MaaTouch/releases/download/v1.1.0/maatouch> |
| SHA-256 | `4ea8590cd0349ce900f39ab16ef3751dad2356286b465b4293f80f9858c995d0` (13,775 bytes) |
| What the file is | The release asset, unchanged: the app's release build (an unsigned APK, which is a zip file holding `classes.dex`) |
| Entry class | `com.shxyke.MaaTouch.App` (source: `app/src/main/java/com/shxyke/MaaTouch/App.java` at tag v1.1.0) |
| Licence | Apache License 2.0: [LICENSE](LICENSE) is the repository's licence file, unchanged. The repository has no NOTICE file. |

The Arkysuite program also places a copy of the licence next to `Arkysuite.exe` as `licenses-maatouch.txt`.

## How Arkysuite starts it

`shared/maatouch.py` does this when `shared/adb_game.py` reaches the emulator through the adb server:

1. Pushes `maatouch` to `/data/local/tmp/arkysuite-maatouch` through the adb server's `sync:` service, or with `adb push` if that
   fails. This file name belongs to Arkysuite, so it never replaces another tool's copy of MaaTouch.
2. Opens one long-lived `exec:` stream that runs
   `echo pid $$; export CLASSPATH=/data/local/tmp/arkysuite-maatouch; exec app_process / com.shxyke.MaaTouch.App`.
   The shell prints its process ID, and `exec` keeps that ID for MaaTouch.
3. Reads the header lines `^ <contacts> <width> <height> <pressure>` and `$ 255`. MaaTouch 1.1.0 always prints `$ 255`, which is
   not its process ID, so Arkysuite uses the ID from the shell. The width and height (screen pixels in the current orientation)
   must equal the screenshot size. If they do not, Arkysuite stops MaaTouch.
4. Taps with `d 0 <x> <y> 255` and `c`, waits 30 ms, then sends `u 0` and `c`. Swipes send a move about every 10 ms, also
   with pressure 255. MaaTouch divides the pressure by 255 as a whole number, so the game receives pressure 1, as from a finger.
5. To stop, closes the stream (MaaTouch exits when its input ends). Only if the stream was still alive at that moment does it
   then send `tr '\0' ' ' </proc/<process ID>/cmdline | grep -q com.shxyke.MaaTouch && kill <process ID>`, which stops the
   process only if it is still MaaTouch. A stream that had already ended means MaaTouch has exited, and its process ID may now
   belong to another program, so nothing is sent.

If MaaTouch cannot start, Arkysuite taps and swipes with the `input` command instead.

**Updating:** download the new release asset, check that it is a zip file holding `classes.dex` and that the entry class is
unchanged in the source, replace `maatouch` and `LICENSE` (add `NOTICE` if the repository has one), and update this file.

## Tiếng Việt

`maatouch` trong thư mục này là [MaaTouch](https://github.com/MaaAssistantArknights/MaaTouch) của nhóm MaaAssistantArknights,
một bản cài đặt giao thức nhập [minitouch](https://github.com/DeviceFarmer/minitouch#usage) chạy trong Android. Arkysuite dùng
nó để bấm và vuốt trong giả lập Android: mỗi lần bấm chỉ là vài byte trên một luồng mở sẵn, không phải chạy một lệnh `input`
mới trong giả lập cho mỗi lần bấm.

- **Bản phát hành:** [v1.1.0](https://github.com/MaaAssistantArknights/MaaTouch/releases/tag/v1.1.0), ngày 9/3/2024 (vẫn là
  bản mới nhất vào ngày 7/12/2026).
- **Địa chỉ tải:** <https://github.com/MaaAssistantArknights/MaaTouch/releases/download/v1.1.0/maatouch>
- **SHA-256:** `4ea8590cd0349ce900f39ab16ef3751dad2356286b465b4293f80f9858c995d0` (13.775 byte).
- **File là gì:** file đính kèm của bản phát hành, giữ nguyên: bản build release của ứng dụng (APK chưa ký, tức một file zip
  chứa `classes.dex`).
- **Lớp khởi chạy:** `com.shxyke.MaaTouch.App` (mã nguồn: `app/src/main/java/com/shxyke/MaaTouch/App.java` ở tag v1.1.0).
- **Giấy phép:** Apache License 2.0. [LICENSE](LICENSE) là file giấy phép của kho mã, giữ nguyên. Kho mã không có file NOTICE.
  Bản Arkysuite còn đặt một bản giấy phép cạnh `Arkysuite.exe`, tên `licenses-maatouch.txt`.

**Arkysuite khởi động nó thế nào** (`shared/maatouch.py`, khi `shared/adb_game.py` nói chuyện được với adb server):

1. Đẩy `maatouch` vào `/data/local/tmp/arkysuite-maatouch` qua dịch vụ `sync:` của adb server, không được thì dùng `adb push`.
   Tên file này là của riêng Arkysuite, nên không bao giờ ghi đè bản MaaTouch của tool khác.
2. Mở một luồng `exec:` dùng suốt, chạy
   `echo pid $$; export CLASSPATH=/data/local/tmp/arkysuite-maatouch; exec app_process / com.shxyke.MaaTouch.App`.
   Shell in mã tiến trình của nó, và `exec` giữ nguyên mã đó cho MaaTouch.
3. Đọc các dòng đầu `^ <số ngón> <rộng> <cao> <lực>` và `$ 255`. MaaTouch 1.1.0 luôn in `$ 255`, đó không phải mã tiến trình
   của nó, nên Arkysuite dùng mã do shell in ra. Rộng và cao (điểm ảnh màn hình theo chiều xoay hiện tại) phải đúng bằng cỡ ảnh
   chụp màn hình, không thì Arkysuite dừng MaaTouch.
4. Bấm bằng `d 0 <x> <y> 255` và `c`, chờ 30 ms, rồi gửi `u 0` và `c`. Khi vuốt, cứ khoảng 10 ms gửi một lệnh di, cũng
   với lực 255. MaaTouch chia lực cho 255 lấy phần nguyên, nên game nhận lực 1, như ngón tay thật.
5. Khi dừng: đóng luồng (MaaTouch tự thoát khi hết dữ liệu vào). Chỉ khi lúc đó luồng vẫn còn sống mới gửi thêm
   `tr '\0' ' ' </proc/<mã tiến trình>/cmdline | grep -q com.shxyke.MaaTouch && kill <mã tiến trình>`, lệnh này chỉ dừng
   tiến trình nếu nó vẫn là MaaTouch. Luồng đã đóng từ trước tức là MaaTouch đã thoát, mã tiến trình có thể đã thuộc chương
   trình khác, nên không gửi gì.

Nếu MaaTouch không chạy được, Arkysuite bấm và vuốt bằng lệnh `input`.

**Cập nhật:** tải file đính kèm của bản phát hành mới, kiểm tra đó là file zip chứa `classes.dex` và lớp khởi chạy trong mã
nguồn không đổi, thay `maatouch` và `LICENSE` (thêm `NOTICE` nếu kho mã có), rồi sửa file này.
