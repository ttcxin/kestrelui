"""TCP, local sockets, UDP, and TLS over the event dispatcher."""

from pathlib import Path
import os
import socket
import sys

import pytest

from kestrelui.QtCore import QIODevice, delete
from kestrelui.QtNetwork import (
    QHostAddress, QLocalServer, QLocalSocket, QNetworkDatagram, QNetworkInterface,
    QSsl, QSslCertificate, QSslKey, QSslSocket, QTcpServer, QTcpSocket, QUdpSocket,
)
from kestrelui.test import QSignalSpy


CERT = Path(__file__).with_name("test-only-cert.pem")
KEY = Path(__file__).with_name("test-only-key.pem")


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost"])
@pytest.mark.parametrize("payload", [b"a", b"line\n", b"one\ntwo\n", b"\0a\xff", b"x" * 32769])
def test_tcp_echo(app, wait, host, payload):
    server = QTcpServer(app)
    address = QHostAddress("::1" if host == "::1" else "127.0.0.1")
    if not server.listen(address):
        pytest.skip("loopback address family not available")
    incoming = QSignalSpy(server.newConnection)
    client = QTcpSocket(app)
    connected = QSignalSpy(client.connected)
    written = QSignalSpy(client.bytesWritten)
    client.connectToHost(host, server.serverPort())
    assert client.waitForConnected(2000)
    assert server.waitForNewConnection(2000) == (True, False)
    peer = server.nextPendingConnection()
    assert client.openMode() == QIODevice.ReadWrite
    assert client.peerPort() == server.serverPort()
    assert peer.peerPort() == client.localPort()
    assert client.peerAddress().isLoopback() and peer.peerAddress().isLoopback()
    assert connected == [[]] and incoming == [[]]
    assert client.write(payload) == len(payload)
    assert client.bytesToWrite() == len(payload)
    assert client.waitForBytesWritten(2000)
    wait(lambda: peer.bytesAvailable() == len(payload), peer.readyRead)
    assert peer.peek(len(payload)) == payload
    assert peer.canReadLine() == (b"\n" in payload)
    if b"\n" in payload:
        first = payload.index(b"\n") + 1
        assert peer.readLine() == payload[:first]
        assert peer.readAll() == payload[first:]
    else:
        assert peer.readAll() == payload
    assert sum(row[0] for row in written) == len(payload)
    assert peer.write(payload) == len(payload)
    wait(lambda: client.bytesAvailable() == len(payload), client.readyRead)
    assert client.read(1) == payload[:1]
    assert client.readAll() == payload[1:]
    disconnected = QSignalSpy(client.disconnected)
    client.disconnectFromHost()
    wait(lambda: bool(disconnected), client.disconnected)
    assert client.state() == client.UnconnectedState
    assert client.socketDescriptor() == -1


@pytest.mark.parametrize("limit", [1, 2, 7, 512, 8192])
def test_tcp_read_buffer_rearms(app, wait, limit):
    server = QTcpServer(app)
    assert server.listen(QHostAddress.LocalHost)
    client = QTcpSocket(app)
    client.connectToHost(QHostAddress.LocalHost, server.serverPort())
    assert client.waitForConnected(2000)
    assert server.waitForNewConnection(2000)[0]
    peer = server.nextPendingConnection()
    payload = b"x" * (limit * 3 + 1)
    received = bytearray()

    def read():
        assert 0 < client.bytesAvailable() <= limit
        received.extend(client.readAll())

    client.readyRead.connect(read)
    client.setReadBufferSize(limit)
    peer.write(payload)
    wait(lambda: len(received) == len(payload), client.readyRead)
    assert received == payload


@pytest.mark.parametrize("timeout", [0, 5, 20])
def test_tcp_wait_timeout_does_not_close(app, timeout):
    server = QTcpServer(app)
    assert server.listen(QHostAddress.LocalHost)
    client = QTcpSocket(app)
    client.connectToHost(QHostAddress.LocalHost, server.serverPort())
    assert client.waitForConnected(2000)
    assert not client.waitForReadyRead(timeout)
    assert client.error() == client.SocketTimeoutError
    assert client.state() == client.ConnectedState


@pytest.mark.parametrize("use_name", [False, True])
def test_tcp_refused_error_order(app, wait, use_name):
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        client = QTcpSocket(app)
        events = []
        client.stateChanged.connect(lambda state: events.append(("state", state)))
        client.errorOccurred.connect(lambda error: events.append(("error", error)))
        legacy = QSignalSpy(client.error[client.SocketError])
        address = "127.0.0.1" if use_name else QHostAddress("127.0.0.1")
        client.connectToHost(address, reservation.getsockname()[1])
        wait(lambda: bool(legacy), client.errorOccurred)
        assert events[-2:] == [("state", client.UnconnectedState), ("error", client.ConnectionRefusedError)]
        assert legacy == [[client.ConnectionRefusedError]]


def test_tcp_remote_close_retains_payload(app, wait):
    server = QTcpServer(app)
    assert server.listen(QHostAddress.LocalHost)
    sender = QTcpSocket(app)
    sender.connectToHost(QHostAddress.LocalHost, server.serverPort())
    assert sender.waitForConnected(2000)
    assert server.waitForNewConnection(2000)[0]
    receiver = server.nextPendingConnection()
    events = []
    receiver.readyRead.connect(lambda: events.append("readyRead"))
    receiver.errorOccurred.connect(lambda code: events.append(code))
    receiver.readChannelFinished.connect(lambda: events.append("readChannelFinished"))
    receiver.disconnected.connect(lambda: events.append("disconnected"))
    payload = b"sent before disconnect"
    sender.write(payload)
    sender.disconnectFromHost()
    wait(lambda: receiver.state() == receiver.UnconnectedState, receiver.disconnected)
    assert events == ["readyRead", receiver.RemoteHostClosedError, "readChannelFinished", "disconnected"]
    assert receiver.readAll() == payload


def test_tcp_server_pause_pending_and_descriptor(app, wait):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        server = QTcpServer(app)
        assert server.setSocketDescriptor(listener.detach())
    server.pauseAccepting()
    server.setMaxPendingConnections(1)
    clients = [QTcpSocket(app), QTcpSocket(app)]
    for client in clients:
        client.connectToHost(QHostAddress.LocalHost, server.serverPort())
        assert client.waitForConnected(2000)
    assert server.waitForNewConnection(5) == (False, True)
    server.resumeAccepting()
    for _ in clients:
        assert server.waitForNewConnection(2000) == (True, False)
        assert server.nextPendingConnection().isValid()
    assert not server.hasPendingConnections()


posix = pytest.mark.skipif(os.name != "posix" or not hasattr(socket, "AF_UNIX"), reason="requires AF_UNIX")


@posix
@pytest.mark.parametrize("flags,mode", [
    (QLocalServer.UserAccessOption, 0o700), (QLocalServer.GroupAccessOption, 0o070),
    (QLocalServer.OtherAccessOption, 0o007), (QLocalServer.WorldAccessOption, 0o777),
    (QLocalServer.UserAccessOption | QLocalServer.GroupAccessOption, 0o770),
])
def test_local_echo_and_permissions(app, wait, tmp_path, flags, mode):
    path = str(tmp_path / "listener")
    if len(os.fsencode(path)) > 100:
        pytest.skip("temporary pathname too long for AF_UNIX")
    server = QLocalServer(app)
    server.setSocketOptions(flags)
    assert server.listen(path), server.errorString()
    assert os.stat(path).st_mode & 0o777 == mode
    assert server.serverName() == server.fullServerName() == path
    client = QLocalSocket(app)
    client.setServerName(path)
    client.connectToServer()
    if not flags & QLocalServer.UserAccessOption and os.geteuid() != 0:
        assert client.error() == client.SocketAccessError
        return
    assert client.waitForConnected(2000)
    assert server.waitForNewConnection(2000) == (True, False)
    peer = server.nextPendingConnection()
    client.write(b"unix\n")
    assert peer.waitForReadyRead(2000)
    assert peer.readLine() == b"unix\n"
    peer.write(b"local")
    assert client.waitForReadyRead(2000)
    assert client.readAll() == b"local"
    client.disconnectFromServer()
    wait(lambda: peer.state() == peer.UnconnectedState, peer.disconnected)
    server.close()
    assert not Path(path).exists()


@posix
def test_local_missing_server(app, wait, tmp_path):
    client = QLocalSocket(app)
    errors = QSignalSpy(client.errorOccurred)
    client.connectToServer(str(tmp_path / "missing"))
    assert len(errors) == 1
    assert client.error() == client.ServerNotFoundError
    assert not client.isValid()


@posix
def test_local_close_preserves_replaced_path(app, tmp_path):
    path = tmp_path / "test"
    server = QLocalServer(app)
    assert server.listen(str(path)), server.errorString()
    path.unlink()
    path.write_text("replacement")
    server.close()
    assert path.read_text() == "replacement"
    assert not QLocalServer.removeServer(str(path))


@pytest.mark.parametrize("address", ["127.0.0.1", "::1"])
@pytest.mark.parametrize("payload", [b"", b"udp", b"\0\xffdatagram", b"first\nsecond", b"x" * 24576])
def test_udp_datagrams(app, wait, address, payload):
    address = QHostAddress(address)
    server, client = QUdpSocket(app), QUdpSocket(app)
    if not server.bind(address):
        pytest.skip("loopback address family not available")
    incoming = QSignalSpy(server.readyRead)
    assert client.writeDatagram(payload, address, server.localPort()) == len(payload)
    wait(server.hasPendingDatagrams, server.readyRead)
    assert incoming and server.pendingDatagramSize() == len(payload)
    datagram = server.receiveDatagram()
    assert datagram.isValid()
    assert datagram.senderAddress() == address == datagram.destinationAddress()
    assert datagram.senderPort() == client.localPort()
    assert datagram.destinationPort() == server.localPort()
    assert bytes(datagram.data()) == payload
    reply = datagram.makeReply(b"reply")
    assert server.writeDatagram(reply) == 5
    wait(client.hasPendingDatagrams, client.readyRead)
    data, sender, port = client.readDatagram(3)
    assert (data, sender, port) == (b"rep", address, server.localPort())
    assert not client.hasPendingDatagrams()


@pytest.mark.parametrize("maximum", [0, 1, 7, 8, 20, -1])
def test_udp_truncation_preserves_next_datagram(app, wait, maximum):
    server, client = QUdpSocket(app), QUdpSocket(app)
    assert server.bind(QHostAddress.LocalHost)
    for payload in (b"abcdefgh", b"later"):
        assert client.writeDatagram(payload, QHostAddress.LocalHost, server.localPort()) == len(payload)
    wait(server.hasPendingDatagrams, server.readyRead)
    first = server.receiveDatagram(maximum)
    assert first.data() == (b"abcdefgh" if maximum < 0 else b"abcdefgh"[:maximum])
    wait(server.hasPendingDatagrams, server.readyRead)
    assert server.receiveDatagram().data() == b"later"
    assert server.pendingDatagramSize() == -1


@pytest.mark.skipif(sys.platform != "linux", reason="requires Linux loopback interface flags")
def test_udp_multicast_over_loopback(app, wait):
    interface = QNetworkInterface.interfaceFromName("lo")
    if not interface.isValid():
        pytest.skip("no loopback interface")
    group = QHostAddress("239.255.42.23")
    receiver, sender = QUdpSocket(app), QUdpSocket(app)
    assert receiver.bind(QHostAddress.AnyIPv4, 0, receiver.ShareAddress)
    assert receiver.joinMulticastGroup(group, interface)
    assert sender.bind(QHostAddress.LocalHost)
    sender.setMulticastInterface(interface)
    sender.setSocketOption(sender.MulticastLoopbackOption, 1)
    sender.setSocketOption(sender.MulticastTtlOption, 0)
    assert sender.writeDatagram(b"multicast", group, receiver.localPort()) == 9
    wait(receiver.hasPendingDatagrams, receiver.readyRead)
    packet = receiver.receiveDatagram()
    assert packet.data() == b"multicast"
    assert packet.destinationAddress() == group
    assert packet.interfaceIndex() == interface.index()
    assert receiver.leaveMulticastGroup(group, interface)


@pytest.mark.skipif(sys.platform != "linux", reason="requires a directed loopback broadcast")
def test_udp_directed_broadcast_stays_on_loopback(app, wait):
    receiver, sender = QUdpSocket(app), QUdpSocket(app)
    assert receiver.bind(QHostAddress.AnyIPv4, 0, receiver.ShareAddress)
    assert sender.bind(QHostAddress.LocalHost)
    target = QHostAddress("127.255.255.255")
    assert sender.writeDatagram(b"broadcast", target, receiver.localPort()) == 9
    wait(receiver.hasPendingDatagrams, receiver.readyRead)
    packet = receiver.receiveDatagram()
    assert packet.data() == b"broadcast"
    assert packet.destinationAddress() == target
    assert packet.senderAddress().isLoopback()


@pytest.mark.parametrize("protocol,automatic", [
    (QSsl.TlsV1_2, True), (QSsl.TlsV1_3, True), (QSsl.SecureProtocols, False),
])
def test_ssl_client_and_server_encryption(app, wait, protocol, automatic):
    certificate = QSslCertificate(CERT.read_bytes())
    key = QSslKey(KEY.read_bytes())

    class SecureServer(QTcpServer):
        def incomingConnection(self, descriptor):
            peer = QSslSocket(self)
            peer.setLocalCertificate(certificate)
            peer.setPrivateKey(key)
            peer.setProtocol(protocol)
            assert peer.setSocketDescriptor(descriptor)
            peer.startServerEncryption()
            self.addPendingConnection(peer)

    server = SecureServer(app)
    assert server.listen(QHostAddress.LocalHost)
    client = QSslSocket(app)
    client.setCaCertificates([certificate])
    client.setPeerVerifyName("localhost")
    client.setProtocol(protocol)
    if automatic:
        client.connectToHostEncrypted("127.0.0.1", server.serverPort())
    else:
        client.connectToHost("127.0.0.1", server.serverPort())
        assert client.waitForConnected(2000)
        client.startClientEncryption()
    assert client.waitForEncrypted(3000), client.errorString()
    peer = server.nextPendingConnection()
    assert peer.waitForEncrypted(3000), peer.errorString()
    assert client.mode() == client.SslClientMode and peer.mode() == peer.SslServerMode
    assert client.peerCertificate() == certificate
    assert not client.sessionCipher().isNull()
    if protocol != QSsl.SecureProtocols:
        assert client.sessionProtocol() == protocol
    assert client.write(b"encrypted\n") == 10
    assert peer.waitForReadyRead(2000)
    assert peer.readLine() == b"encrypted\n"
    assert peer.write(b"reply") == 5
    wait(lambda: client.bytesAvailable() == 5, client.readyRead)
    assert client.readAll() == b"reply"


def test_wildcard_binding_reports_any_protocol(app):
    server = QTcpServer(app)
    receiver = QUdpSocket(app)
    assert server.listen() and receiver.bind()
    if socket.has_ipv6:
        assert server.serverAddress() == QHostAddress.Any
        assert receiver.localAddress() == QHostAddress.Any
    assert receiver.openMode() == QIODevice.NotOpen


def test_connected_udp_supports_device_writes(app, wait):
    receiver, sender = QUdpSocket(app), QUdpSocket(app)
    assert receiver.bind(QHostAddress.LocalHost)
    sender.connectToHost(QHostAddress.LocalHost, receiver.localPort())
    assert sender.waitForConnected(1000)
    assert sender.openMode() == QIODevice.ReadWrite | QIODevice.Unbuffered
    assert sender.write(b"connected") == 9
    wait(receiver.hasPendingDatagrams, receiver.readyRead)
    assert receiver.waitForReadyRead(0)
    assert receiver.readAll() == b""
    assert receiver.receiveDatagram().data() == b"connected"
