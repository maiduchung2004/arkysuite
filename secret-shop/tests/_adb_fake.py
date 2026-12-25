"""Fake adb server on 127.0.0.1 (random port); runs no adb.exe. handler(service, conn) calls okay or fail, sends
data, and returning closes the stream. Set adb_game.ADB_PORT = srv.port and restore it after the test."""
import socket
import threading


def read_request(conn):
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
        """handler runs in each connection's own thread, after OKAY was sent for host:transport."""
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
