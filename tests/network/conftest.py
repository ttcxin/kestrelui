"""Loopback fixtures for the QtNetwork integration tests."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from time import sleep
import gzip
import ssl
import sys
import zlib

import pytest

from kestrelui.QtCore import QCoreApplication, QEventLoop, QTimer, delete
from kestrelui.QtNetwork import QNetworkAccessManager


CERT = Path(__file__).with_name("test-only-cert.pem")
KEY = Path(__file__).with_name("test-only-key.pem")


@pytest.fixture
def app():
    application = QCoreApplication([])
    yield application
    application.sendPostedEvents()
    delete(application)


@pytest.fixture
def manager(app):
    manager = QNetworkAccessManager()
    yield manager
    delete(manager)
    app.processEvents()


@pytest.fixture
def wait():
    def wait_for(check, *signals, timeout=3000):
        if check():
            return
        loop, timer = QEventLoop(), QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)

        def changed(*_):
            if check():
                loop.quit()

        handles = [(sig, sig.connect(changed)) for sig in signals]
        timer.start(timeout)
        try:
            loop.exec()
        finally:
            timer.stop()
            for sig, handle in handles:
                sig.disconnect(handle)
        assert check(), "Loopback operation timed out"

    return wait_for


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def setup(self):
        super().setup()
        self.server.connections += 1

    def log_message(self, *args):
        pass

    def _response(self, status, data=b"", **headers):
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key.replace("_", "-"), value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_GET(self):
        self.server.paths.append(self.path)
        try:
            self._get()
        except (BrokenPipeError, ConnectionResetError, ssl.SSLEOFError):
            pass

    def _get(self):
        head, _, arg = self.path.partition("?")
        if head == "/chunked":
            data = b"alpha", b"beta", b"gamma"
            self.send_response(200)
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for chunk in data:
                self.wfile.write(f"{len(chunk):x};x=y\r\n".encode() + chunk + b"\r\n")
            self.wfile.write(b"0\r\nX-Test-Trailer: ignored\r\n\r\n")
        elif head in ("/gzip", "/deflate", "/raw-deflate", "/gzip-members"):
            data = b"KestrelUI" * int(arg)
            if head == "/gzip":
                encoded, coding = gzip.compress(data), "gzip"
            elif head == "/gzip-members":
                encoded, coding = gzip.compress(data[:7]) + gzip.compress(data[7:]), "gzip"
            else:
                encoded, coding = zlib.compress(data, wbits=-15 if head == "/raw-deflate" else 15), "deflate"
            self._response(200, encoded, Content_Encoding=coding)
        elif head == "/redirect":
            self._response(int(arg or "302"), Location="/echo")
        elif head == "/redirect-cross":
            self._response(302, Location=arg)
        elif head == "/loop":
            self._response(302, Location="/loop")
        elif head == "/cookie":
            self.send_response(200)
            self.send_header("Set-Cookie", "session=abc; Path=/; HttpOnly")
            self.send_header("Set-Cookie", "other=xyz; Path=/private")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif head.startswith("/cookie-check") or head == "/private/cookie-check":
            self._response(200, self.headers.get("Cookie", "").encode())
        elif head == "/auth":
            if self.headers.get("Authorization") == "Basic dXNlcjpwYXNz":
                self._response(200, b"authorized")
            else:
                self._response(401, b"credentials required", WWW_Authenticate='Basic realm="Fixture"')
        elif head == "/header-check":
            self._response(200, (self.headers.get("Authorization", "") + "|" +
                                 self.headers.get("Cookie", "")).encode())
        elif head == "/status":
            self._response(int(arg), b"fixture")
        elif head == "/close":
            self._response(200, b"closed", Connection="close")
            self.close_connection = True
        elif head == "/eof":
            self.send_response(200)
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(b"close framed")
            self.close_connection = True
        elif head == "/truncated":
            self.send_response(200)
            self.send_header("Content-Length", "30")
            self.end_headers()
            self.wfile.write(b"short")
            self.close_connection = True
        elif head == "/invalid-length":
            self.send_response(200)
            self.send_header("Content-Length", "invalid")
            self.end_headers()
            self.close_connection = True
        elif head in ("/slow", "/large"):
            self.server.started.set()
            if head == "/slow":
                if self.server.release.wait(2):
                    self._response(200, b"slow response")
            else:
                block = b"12345678" * 8192
                self.send_response(200)
                self.send_header("Content-Length", str(80 * len(block)))
                self.end_headers()
                for _ in range(80):
                    self.wfile.write(block)
                    sleep(0.004)
        elif head == "/cache":
            self._response(200, b"cached response", Cache_Control="public, max-age=300")
        else:
            self._response(200, b"echo", Content_Type="text/plain", X_Test="fixture")

    do_HEAD = do_GET

    def _upload(self):
        self.server.paths.append(self.path)
        data = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        try:
            if self.path.startswith("/redirect"):
                self._response(int(self.path.partition("?")[2] or "302"), Location="/echo")
            else:
                self._response(200, self.command.encode() + b":" + data,
                               X_Received_Content_Type=self.headers.get("Content-Type", ""))
        except (BrokenPipeError, ConnectionResetError, ssl.SSLEOFError):
            pass

    do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_PROPFIND = _upload


class _LocalHTTPServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        # Abort tests can close the connection before the fixture writes its headers.
        if not isinstance(sys.exception(), (BrokenPipeError, ConnectionResetError, ssl.SSLEOFError)):
            super().handle_error(request, client_address)


@contextmanager
def local_http(tls=False):
    with _LocalHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.connections = 0
        server.paths = []
        server.started, server.release = Event(), Event()
        if tls:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(CERT, KEY)
            server.socket = context.wrap_socket(server.socket, server_side=True)
        server.url = f'{"https" if tls else "http"}://127.0.0.1:{server.server_port}'
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.005}, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.release.set()
            server.shutdown()
            thread.join()


@pytest.fixture
def http():
    with local_http() as server:
        yield server


@pytest.fixture
def https():
    with local_http(tls=True) as server:
        yield server


@pytest.fixture
def other_http():
    with local_http() as server:
        yield server
