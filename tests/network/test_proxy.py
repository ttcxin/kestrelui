"""Exercise HTTP proxy requests and CONNECT through a loopback relay."""

import select
import socket
from socketserver import StreamRequestHandler, ThreadingTCPServer
from threading import Thread

import pytest

from kestrelui.QtCore import QUrl
from kestrelui.QtNetwork import QNetworkProxy, QNetworkRequest, QSslCertificate


class _Relay(StreamRequestHandler):
    def handle(self):
        self.request.settimeout(3)
        line = self.rfile.readline(4096).strip()
        if not line:
            return
        headers = {}
        while header := self.rfile.readline(4096).strip():
            key, _, value = header.partition(b":")
            headers[key.lower()] = value.lstrip()
        self.server.requests.append((line, headers))
        if self.server.authenticate and headers.get(b"proxy-authorization") != b"Basic dXNlcjpwYXNz":
            self.wfile.write(b'HTTP/1.1 407 Proxy Authentication Required\r\n'
                             b'Proxy-Authenticate: Basic realm="Proxy fixture"\r\n'
                             b'Content-Length: 0\r\nConnection: close\r\n\r\n')
            return
        if line.startswith(b"CONNECT "):
            assert line.split()[1] == f"127.0.0.1:{self.server.destination}".encode()
            with socket.create_connection(("127.0.0.1", self.server.destination), timeout=3) as upstream:
                self.wfile.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
                self._tunnel(upstream)
        else:
            self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\nConnection: close\r\n\r\nproxy")

    def _tunnel(self, upstream):
        peers = {self.request: upstream, upstream: self.request}
        try:
            while True:
                pending, _, _ = select.select(list(peers), [], [], 3)
                if not pending:
                    break
                for source in pending:
                    data = source.recv(65536)
                    if not data:
                        return
                    peers[source].sendall(data)
        except OSError:
            pass


class _ProxyServer(ThreadingTCPServer):
    daemon_threads = True


@pytest.fixture
def local_proxy():
    with _ProxyServer(("127.0.0.1", 0), _Relay) as server:
        server.requests = []
        server.authenticate = False
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.005}, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize("authentication", ["none", "preset", "challenge", "decline"])
def test_http_proxy_target_and_basic_auth(manager, http, local_proxy, wait, authentication):
    local_proxy.authenticate = authentication != "none"
    proxy = QNetworkProxy(QNetworkProxy.HttpProxy, "127.0.0.1", local_proxy.server_address[1])
    proxy.setRawHeader(b"X-Proxy-Fixture", b"on")
    if authentication == "preset":
        proxy.setUser("user")
        proxy.setPassword("pass")
    manager.setProxy(proxy)
    realms = []

    def authenticate(proxy, authenticator):
        realms.append(authenticator.realm())
        if authentication == "challenge":
            authenticator.setUser("user")
            authenticator.setPassword("pass")

    manager.proxyAuthenticationRequired.connect(authenticate)
    reply = manager.get(QNetworkRequest(QUrl(http.url + "/proxy?q=1")))
    wait(reply.isFinished, reply.finished)
    line, headers = local_proxy.requests[-1]
    assert line == f"GET {http.url}/proxy?q=1 HTTP/1.1".encode()
    assert headers[b"x-proxy-fixture"] == b"on"
    assert realms == (["Proxy fixture"] if authentication in ("challenge", "decline") else [])
    assert bool(headers.get(b"proxy-authorization")) == (authentication in ("preset", "challenge"))
    if authentication == "decline":
        assert reply.error() == reply.ProxyAuthenticationRequiredError
    else:
        assert reply.error() == reply.NoError and reply.readAll() == b"proxy"
    assert not http.paths


@pytest.mark.parametrize("verification", ["configured", "ignore"])
def test_https_via_connect(manager, https, local_proxy, wait, verification):
    from pathlib import Path

    local_proxy.destination = https.server_port
    proxy = QNetworkProxy(QNetworkProxy.HttpProxy, "127.0.0.1", local_proxy.server_address[1])
    manager.setProxy(proxy)
    request = QNetworkRequest(QUrl(https.url + "/echo"))
    if verification == "configured":
        certificate = QSslCertificate(Path(__file__).with_name("test-only-cert.pem").read_bytes())
        configuration = request.sslConfiguration()
        configuration.setCaCertificates([certificate])
        request.setSslConfiguration(configuration)
    reply = manager.get(request)
    if verification == "ignore":
        reply.sslErrors.connect(lambda _: reply.ignoreSslErrors())
    wait(reply.isFinished, reply.finished)
    assert reply.error() == reply.NoError, reply.errorString()
    assert reply.readAll() == b"echo"
    assert reply.attribute(request.ConnectionEncryptedAttribute)
    assert len(local_proxy.requests) == (2 if verification == "ignore" else 1)
