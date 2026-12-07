"""adb server giả cho test: nghe ở 127.0.0.1:<cổng ngẫu nhiên>, nói đúng giao thức của adb server (4 chữ số hex độ dài +
nội dung; OKAY / FAIL) nhưng không chạy adb.exe và không chạm giả lập thật. Trả lời host:transport:<serial>, rồi chuyển
dịch vụ ('exec:screencap', 'exec:input tap 1 2', 'sync:'...) cho hàm xử lý của test.

    def handler(service, conn):
        okay(conn)                      # hoặc fail(conn, 'lý do')
        conn.sendall(dữ liệu)           # đóng luồng (hàm trả về) = lệnh trong máy đã chạy xong

    with FakeAdbServer(handler) as srv:
        adb_game.ADB_PORT = srv.port    # nhớ trả lại cổng cũ sau test
        ...
    srv.requests                        # mọi yêu cầu đã nhận, theo thứ tự (cả host:transport:...)
"""
import socket
import threading


def read_request(conn):
    """Một yêu cầu gửi cho adb server: 4 chữ số hex độ dài rồi nội dung."""
    head = _exactly(conn, 4)
    return _exactly(conn, int(head, 16)).decode('utf-8')


def _exactly(conn, n):
    buf = b''
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            raise OSError('closed')
        buf += chunk
    return buf


def okay(conn):
    conn.sendall(b'OKAY')


def fail(conn, message):
    data = message.encode('utf-8')
    conn.sendall(b'FAIL' + b'%04x' % len(data) + data)


class FakeAdbServer:
    def __init__(self, handler, serials=('emulator-5554',)):
        """handler(service, conn): gọi trong luồng riêng của mỗi kết nối, sau khi đã trả OKAY cho host:transport.
        Hàm xử lý tự trả OKAY / FAIL cho dịch vụ rồi gửi dữ liệu; kết nối đóng khi hàm trả về."""
        self.handler, self.serials = handler, set(serials)
        self.requests = []
        self.sock = socket.socket()
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(16)
        self.port = self.sock.getsockname()[1]
        self.thread = threading.Thread(target=self._serve, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass

    def _serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._one, args=(conn,), daemon=True).start()

    def _one(self, conn):
        try:
            req = read_request(conn)
            self.requests.append(req)
            if not req.startswith('host:transport:'):
                fail(conn, 'unsupported request')
                return
            serial = req[len('host:transport:'):]
            if serial not in self.serials:
                fail(conn, f"device '{serial}' not found")
                return
            okay(conn)
            service = read_request(conn)
            self.requests.append(service)
            self.handler(service, conn)
        except OSError:
            pass
        finally:
            conn.close()
