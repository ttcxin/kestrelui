"""Event-driven stream sockets and listening servers."""

from collections import deque
import errno
from enum import IntEnum, IntFlag
import os
import socket
from time import monotonic

from kestrelui.core._dispatch import _class_method, _signal

from ..core import QEventLoop, QIODevice, QObject, QSocketNotifier, QTimer, Signal
from ._work import _Work
from .address import QHostAddress, _Protocol


class _SocketError(IntEnum):
    ConnectionRefusedError = 0
    RemoteHostClosedError = 1
    HostNotFoundError = 2
    SocketAccessError = 3
    SocketResourceError = 4
    SocketTimeoutError = 5
    DatagramTooLargeError = 6
    NetworkError = 7
    AddressInUseError = 8
    SocketAddressNotAvailableError = 9
    UnsupportedSocketOperationError = 10
    UnfinishedSocketOperationError = 11
    ProxyAuthenticationRequiredError = 12
    SslHandshakeFailedError = 13
    ProxyConnectionRefusedError = 14
    ProxyConnectionClosedError = 15
    ProxyConnectionTimeoutError = 16
    ProxyNotFoundError = 17
    ProxyProtocolError = 18
    OperationError = 19
    SslInternalError = 20
    SslInvalidUserDataError = 21
    TemporaryError = 22
    UnknownSocketError = -1


class _SocketState(IntEnum):
    UnconnectedState = 0
    HostLookupState = 1
    ConnectingState = 2
    ConnectedState = 3
    BoundState = 4
    ListeningState = 5
    ClosingState = 6


_errors = {
    errno.ECONNREFUSED: _SocketError.ConnectionRefusedError,
    errno.ECONNRESET: _SocketError.RemoteHostClosedError,
    errno.EPIPE: _SocketError.RemoteHostClosedError,
    errno.EACCES: _SocketError.SocketAccessError,
    errno.EPERM: _SocketError.SocketAccessError,
    errno.ENOBUFS: _SocketError.SocketResourceError,
    errno.EMFILE: _SocketError.SocketResourceError,
    errno.ENFILE: _SocketError.SocketResourceError,
    errno.ETIMEDOUT: _SocketError.SocketTimeoutError,
    errno.EMSGSIZE: _SocketError.DatagramTooLargeError,
    errno.EADDRINUSE: _SocketError.AddressInUseError,
    errno.EADDRNOTAVAIL: _SocketError.SocketAddressNotAvailableError,
    errno.EAFNOSUPPORT: _SocketError.UnsupportedSocketOperationError,
    errno.EOPNOTSUPP: _SocketError.UnsupportedSocketOperationError,
    errno.ENOENT: _SocketError.HostNotFoundError,
    errno.EAGAIN: _SocketError.TemporaryError,
    10013: _SocketError.SocketAccessError,
    10024: _SocketError.SocketResourceError,
    10035: _SocketError.TemporaryError,
    10040: _SocketError.DatagramTooLargeError,
    10047: _SocketError.UnsupportedSocketOperationError,
    10048: _SocketError.AddressInUseError,
    10049: _SocketError.SocketAddressNotAvailableError,
    10054: _SocketError.RemoteHostClosedError,
    10060: _SocketError.SocketTimeoutError,
    10061: _SocketError.ConnectionRefusedError,
}
_in_progress = {errno.EINPROGRESS, errno.EWOULDBLOCK, errno.EALREADY,
                10035, 10036, 10037}  # Winsock uses its own error range.


def _socket_error(error):
    return _errors.get(error.errno, _SocketError.NetworkError)


def _wait_until(predicate, active, milliseconds):
    if predicate():
        return True
    deadline = monotonic() + milliseconds / 1000
    timer = QTimer()
    timer.setSingleShot(True)
    if milliseconds >= 0:
        timer.start(milliseconds)
    loop = QEventLoop()
    try:
        while active() and (milliseconds < 0 or monotonic() < deadline):
            loop.processEvents(QEventLoop.WaitForMoreEvents)
            if predicate():
                return True
        return False
    finally:
        timer.stop()


def _ip_endpoint(address, port):
    if address.protocol() == _Protocol.IPv6Protocol:
        text, _, scope = address.toString().partition("%")
        try:
            index = int(scope) if scope.isdecimal() else socket.if_nametoindex(scope) if scope else 0
        except OSError:
            index = 0
        return socket.AF_INET6, (text, int(port), 0, index)
    return socket.AF_INET, (address.toString() or "0.0.0.0", int(port))


def _new_bound(address, port, kind, reuse=False, exclusive=False, family=None):
    address = QHostAddress(address)
    dual = address.protocol() in (_Protocol.AnyIPProtocol, _Protocol.UnknownNetworkLayerProtocol)
    family, endpoint = _ip_endpoint(address, port) if not dual else (
        (socket.AF_INET6, ("::", port)) if family == socket.AF_INET6 or
        (family is None and socket.has_ipv6) else (socket.AF_INET, ("0.0.0.0", port)))
    try:
        sock = socket.socket(family, kind)
        try:
            if reuse:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if exclusive and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            if family == socket.AF_INET6:
                sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, int(not dual))
            sock.setblocking(False)
            sock.bind(endpoint)
        except BaseException:
            sock.close()
            raise
        return sock
    except OSError as error:
        if dual and family == socket.AF_INET6 and error.errno in {errno.EAFNOSUPPORT, errno.EPROTONOSUPPORT}:
            return _new_bound(QHostAddress.AnyIPv4, port, kind, reuse, exclusive)
        raise


def _host(endpoint):
    if not isinstance(endpoint, tuple):
        return QHostAddress()
    result = QHostAddress(endpoint[0])
    if len(endpoint) == 4 and endpoint[3]:
        try:
            result.setScopeId(socket.if_indextoname(endpoint[3]))
        except OSError:
            result.setScopeId(str(endpoint[3]))
    return result


def _bound_address(sock):
    address = _host(sock.getsockname())
    if address == QHostAddress.AnyIPv6 and not sock.getsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY):
        return QHostAddress(QHostAddress.Any)
    return address


def _resolve(name, port, family, kind):
    if not name or any(character.isspace() for character in name):
        raise socket.gaierror(socket.EAI_NONAME, "Host not found")
    return list(dict.fromkeys((entry[0], entry[4]) for entry in
                              socket.getaddrinfo(name, port, family, kind)))


class _StreamDevice(QIODevice):
    connected = Signal()
    disconnected = Signal()
    readyRead = QIODevice.readyRead
    stateChanged = Signal(_SocketState)
    errorOccurred = Signal(_SocketError)

    def __init__(self, parent):
        super().__init__(parent)
        self._sock = None
        self._read_watch = self._write_watch = None
        self._state = _SocketState.UnconnectedState
        self._error = _SocketError.UnknownSocketError
        self._out = bytearray()
        self._written = 0
        self._arrivals = 0
        self._read_limit = 0
        self._read_suspended = False
        self._candidates = deque()
        self._lookup = _Work(self._resolved, self)
        self._generation = 0
        self._signals_active = set()
        self._had_connection = False
        self._kind = socket.SOCK_STREAM

    def _emit_once(self, name, *args):
        if name not in self._signals_active:
            self._signals_active.add(name)
            try:
                getattr(self, name).emit(*args)
            finally:
                self._signals_active.discard(name)

    def _change_state(self, state):
        state = type(self._state)(state)
        if self._state != state:
            self._state = state
            _signal(self, "stateChanged").emit(state)

    def _set_error(self, code, message):
        self._error = type(self._error)(code)
        type(self).setErrorString(self, message)
        _signal(self, "errorOccurred").emit(self._error)
        # PyQt5 also exposes the legacy signal as an overload of error().
        self._legacyError.emit(self._error)

    _legacyError = Signal(_SocketError, name="error")

    @property
    def error(self):
        """Expose the last error as error() and the legacy error signal."""
        return _SocketErrorAccess(self)

    def state(self):
        """Return the current socket state."""
        return self._state

    def socketDescriptor(self):
        """Return the owned descriptor, or -1."""
        return self._sock.fileno() if self._sock is not None else -1

    def isValid(self):
        """Return whether this object currently owns a socket."""
        return type(self).socketDescriptor(self) != -1

    def isSequential(self):
        """Report that socket data is sequential."""
        return True

    def bytesToWrite(self):
        """Return the number of queued application bytes."""
        return len(self._out)

    def canReadLine(self):
        """Return whether a full line is buffered."""
        return b"\n" in self._pending

    def readBufferSize(self):
        """Return the read-buffer limit, with zero indicating unlimited."""
        return self._read_limit

    def setReadBufferSize(self, size):
        """Set a maximum number of buffered bytes."""
        self._read_limit = max(0, int(size))
        self._update_watches()

    def _read(self, *args, **kwargs):
        data = super()._read(*args, **kwargs)
        self._update_watches()
        return data

    def writeData(self, data):
        """Queue bytes for transport when the socket is connecting or connected."""
        if self._state not in (_SocketState.HostLookupState, _SocketState.ConnectingState,
                               _SocketState.ConnectedState):
            return -1
        self._out.extend(data)
        self._update_watches()
        return len(data)

    def _notify_write(self, count):
        # The device emits bytesWritten when the OS accepts the pending bytes.
        pass

    def _install(self, sock):
        self._dispose_socket()
        sock.setblocking(False)
        self._sock = sock
        self._read_watch = QSocketNotifier(sock, QSocketNotifier.Read, self)
        self._write_watch = QSocketNotifier(sock, QSocketNotifier.Write, self)
        self._read_watch.activated.connect(self._read_ready)
        self._write_watch.activated.connect(self._write_ready)
        self._update_watches()

    def _dispose_socket(self):
        for notifier in (self._read_watch, self._write_watch):
            if notifier is not None and not notifier._deleted:
                notifier.setEnabled(False)
                notifier.deleteLater()
        self._read_watch = self._write_watch = None
        sock, self._sock = self._sock, None
        if sock is not None:
            sock.close()

    def _update_watches(self):
        if self._sock is not None:
            self._read_watch.setEnabled(self._state in (_SocketState.ConnectedState, _SocketState.ClosingState,
                                                        _SocketState.BoundState)
                                        and not self._read_suspended
                                        and (not self._read_limit or len(self._pending) < self._read_limit))
            self._write_watch.setEnabled(self._state == _SocketState.ConnectingState or bool(self._out))

    def _begin(self, mode):
        if self._state not in (_SocketState.UnconnectedState, _SocketState.BoundState):
            self._set_error(_SocketError.OperationError, "Socket is already connecting or connected")
            return False
        self._generation += 1
        QIODevice.open(self, mode)
        self._error = type(self._error)(_SocketError.UnknownSocketError)
        type(self).setErrorString(self, "")
        self._out.clear()
        return True

    def _resolved(self, future):
        if self._state != _SocketState.HostLookupState:
            return
        try:
            candidates = future.result()
        except (OSError, UnicodeError) as error:
            self._connection_failed(_SocketError.HostNotFoundError, str(error))
            return
        if not candidates:
            self._connection_failed(_SocketError.HostNotFoundError, "Host not found")
            return
        generation = self._generation
        self._change_state(_SocketState.ConnectingState)
        if generation != self._generation:
            return
        self.hostFound.emit()
        if generation == self._generation:
            self._candidates.extend(candidates)
            self._next_candidate()

    def _next_candidate(self, failure=None):
        while self._candidates:
            family, address = self._candidates.popleft()
            try:
                if self._sock is None or self._sock.family != family:
                    self._install(socket.socket(family, self._kind))
                error = self._sock.connect_ex(address)
                if error in _in_progress:
                    self._update_watches()
                    return
                if not error or error == errno.EISCONN:
                    self._connected()
                    return
                failure = OSError(error, os.strerror(error))
            except OSError as error:
                failure = error
            self._dispose_socket()
        if failure is not None:
            self._connection_failed(_socket_error(failure), str(failure))

    def _connection_failed(self, code, message):
        self._finish_disconnect()
        if self._state == _SocketState.UnconnectedState:
            self._set_error(code, message)

    def _connected(self):
        self._candidates.clear()
        self._had_connection = True
        generation = self._generation
        self._change_state(_SocketState.ConnectedState)
        self._update_watches()
        if generation == self._generation and self._state == _SocketState.ConnectedState:
            _signal(self, "connected").emit()

    def _read_ready(self, *_):
        sock = self._sock
        if sock is None or self._state not in (_SocketState.ConnectedState, _SocketState.ClosingState):
            return
        received = 0
        end = False
        error = None
        while received < 256 * 1024 and self._sock is sock:
            available = self._read_limit - len(self._pending) if self._read_limit else 65536
            if available <= 0:
                break
            try:
                chunk = self._receive(min(available, 65536))
            except BlockingIOError:
                break
            except OSError as exc:
                error = exc
                end = True
                break
            if not chunk:
                end = True
                break
            received += len(chunk)
            self._pending.extend(chunk)
        self._update_watches()
        if received:
            self._arrivals += 1
            self._emit_once("readyRead")
        if end and self._sock is sock:
            if self._state != _SocketState.ClosingState:
                self._set_error(_socket_error(error) if error else _SocketError.RemoteHostClosedError,
                                str(error) if error else "The remote host closed the connection")
            if self._sock is sock:
                self._finish_disconnect()

    def _receive(self, maximum):
        return self._sock.recv(maximum)

    def _send(self, data):
        return self._sock.send(data)

    def _write_ready(self, *_):
        sock = self._sock
        if sock is None:
            return
        if self._state == _SocketState.ConnectingState:
            error = sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
            if error:
                self._dispose_socket()
                self._next_candidate(OSError(error, os.strerror(error)))
            else:
                self._connected()
        elif self._state in (_SocketState.ConnectedState, _SocketState.ClosingState):
            count = 0
            if self._out:
                try:
                    count = self._send(self._out[:256 * 1024])
                except BlockingIOError:
                    pass
                except OSError as error:
                    self._set_error(_socket_error(error), str(error))
                    if self._sock is sock:
                        self._finish_disconnect()
                    return
            if count:
                del self._out[:count]
                self._written += count
                self._emit_once("bytesWritten", count)
            if self._sock is sock and self._state == _SocketState.ClosingState and not self._out:
                self._finish_disconnect()
        self._update_watches()

    def flush(self):
        """Attempt one nonblocking send of buffered data."""
        written = self._written
        if self._state in (_SocketState.ConnectedState, _SocketState.ClosingState) and self._out:
            self._write_ready()
        return self._written != written

    def _disconnect(self):
        if self._state in (_SocketState.UnconnectedState, _SocketState.ClosingState):
            return
        generation = self._generation
        if self._state != _SocketState.HostLookupState:
            self._change_state(_SocketState.ClosingState)
        if generation != self._generation:
            return
        if not self._out or not self._had_connection:
            self._finish_disconnect()
        else:
            self._update_watches()

    def _finish_disconnect(self):
        self._generation += 1
        self._lookup._cancel()
        self._candidates.clear()
        self._dispose_socket()
        self._out.clear()
        was_connected, self._had_connection = self._had_connection, False
        self._change_state(_SocketState.UnconnectedState)
        if was_connected:
            _signal(self, "readChannelFinished").emit()
            _signal(self, "disconnected").emit()

    def abort(self):
        """Close the device immediately and discard queued writes."""
        QIODevice.close(self)
        self._finish_disconnect()

    def close(self):
        """Close the I/O device and send any queued writes before disconnecting."""
        QIODevice.close(self)
        self._disconnect()

    def _set_descriptor(self, descriptor, state, mode):
        try:
            sock = socket.socket(fileno=int(descriptor))
            self._install(sock)
        except (OSError, ValueError):
            return False
        QIODevice.open(self, mode)
        self._had_connection = state == _SocketState.ConnectedState
        self._change_state(state)
        self._update_watches()
        return True

    def waitForConnected(self, msecs=30000):
        """Wait for an outstanding connection attempt."""
        result = _wait_until(lambda: self._state == _SocketState.ConnectedState,
                             lambda: self._state in (_SocketState.HostLookupState, _SocketState.ConnectingState),
                             msecs)
        if not result and self._state in (_SocketState.HostLookupState, _SocketState.ConnectingState):
            self._connection_failed(_SocketError.SocketTimeoutError, "Socket operation timed out")
        return result

    def waitForReadyRead(self, msecs=30000):
        """Wait until input arrives, the socket closes, or the deadline expires."""
        arrivals = self._arrivals
        return self._wait(lambda: self._arrivals != arrivals, msecs)

    def waitForBytesWritten(self, msecs=30000):
        """Wait for some pending output to be accepted by the transport."""
        written = self._written
        return bool(self._out) and self._wait(lambda: self._written != written, msecs)

    def waitForDisconnected(self, msecs=30000):
        """Wait until an active socket disconnects."""
        if self._state == _SocketState.UnconnectedState:
            return False
        return self._wait(lambda: self._state == _SocketState.UnconnectedState, msecs)

    def _wait(self, predicate, msecs):
        result = _wait_until(predicate, lambda: self._state != _SocketState.UnconnectedState, msecs)
        if not result and self._state != _SocketState.UnconnectedState:
            self._set_error(_SocketError.SocketTimeoutError, "Socket operation timed out")
        return result

    def _destroy(self):
        if not self._deleted and not self._destroying:
            self._lookup._cancel()
            self._dispose_socket()
        super()._destroy()


class _SocketErrorAccess:
    def __init__(self, owner):
        self._owner = owner

    def __call__(self):
        return self._owner._error

    def __getitem__(self, signature):
        return self._owner._legacyError

    def connect(self, *args, **kwargs):
        return self._owner._legacyError.connect(*args, **kwargs)

    def disconnect(self, *args, **kwargs):
        return self._owner._legacyError.disconnect(*args, **kwargs)


class QAbstractSocket(_StreamDevice):
    """A sequential network device backed by a nonblocking IP socket."""

    class SocketType(IntEnum):
        """Transport type accepted by the socket constructor."""

        TcpSocket = 0
        UdpSocket = 1
        SctpSocket = 2
        UnknownSocketType = -1

    class BindFlag(IntFlag):
        """Address sharing preferences for bind."""

        DefaultForPlatform = 0
        ShareAddress = 1
        DontShareAddress = 2
        ReuseAddressHint = 4

    class SocketOption(IntEnum):
        """Socket options available through the OS."""

        LowDelayOption = 0
        KeepAliveOption = 1
        MulticastTtlOption = 2
        MulticastLoopbackOption = 3
        TypeOfServiceOption = 4
        SendBufferSizeSocketOption = 5
        ReceiveBufferSizeSocketOption = 6
        PathMtuSocketOption = 7

    class PauseMode(IntFlag):
        """Socket pause policies."""

        PauseNever = 0
        PauseOnSslErrors = 1

    NetworkLayerProtocol = _Protocol
    SocketState = _SocketState
    SocketError = _SocketError
    BindMode = BindFlag
    PauseModes = PauseMode
    locals().update(SocketType.__members__)
    locals().update(BindFlag.__members__)
    locals().update(SocketOption.__members__)
    locals().update(PauseMode.__members__)
    locals().update(NetworkLayerProtocol.__members__)
    locals().update(SocketState.__members__)
    locals().update(SocketError.__members__)

    hostFound = Signal()
    proxyAuthenticationRequired = Signal(object, object)

    def __init__(self, socketType, parent=None):
        super().__init__(parent)
        self._socket_type = self.SocketType(socketType)
        self._kind = socket.SOCK_DGRAM if self._socket_type == self.UdpSocket else socket.SOCK_STREAM
        self._peer_name = ""
        self._peer = self._local = None
        self._options = {}
        self._pause_mode = self.PauseNever
        self._proxy = None

    def socketType(self):
        """Return the socket transport type."""
        return self._socket_type

    def bind(self, address=QHostAddress.Any, port=0, mode=DefaultForPlatform):
        """Bind to an address and port, or to a port on wildcard addresses."""
        if isinstance(address, int) and not isinstance(address, QHostAddress.SpecialAddress):
            address, port, mode = QHostAddress.Any, address, port if port else mode
        if self._state != self.UnconnectedState:
            return False
        try:
            sock = _new_bound(address, port, self._kind,
                              bool(mode & (self.ShareAddress | self.ReuseAddressHint)),
                              bool(mode & self.DontShareAddress))
        except OSError as error:
            self._set_error(_socket_error(error), str(error))
            return False
        self._install(sock)
        self._local = sock.getsockname()
        self._change_state(self.BoundState)
        self._update_watches()
        return True

    def connectToHost(self, hostName, port, mode=QIODevice.ReadWrite, protocol=AnyIPProtocol):
        """Begin connecting to a host name or a numeric address."""
        if not self._begin(mode | self.Unbuffered if self._kind == socket.SOCK_DGRAM else mode):
            return
        self._peer_name = (QHostAddress(hostName).toString() if isinstance(hostName, (QHostAddress, QHostAddress.SpecialAddress))
                           else str(hostName))
        self._peer = None
        generation = self._generation
        self._change_state(self.HostLookupState)
        if generation != self._generation:
            return
        address = QHostAddress(self._peer_name)
        family = {self.IPv4Protocol: socket.AF_INET, self.IPv6Protocol: socket.AF_INET6}.get(protocol, 0)
        if self._sock is not None:
            family = self._sock.family
        if not address.isNull() and family in (0, _ip_endpoint(address, port)[0]):
            self._candidates.extend([_ip_endpoint(address, port)])
            self._change_state(self.ConnectingState)
            if generation == self._generation:
                _signal(self, "hostFound").emit()
            if generation == self._generation:
                self._next_candidate()
        else:
            self._lookup._submit(_resolve, self._peer_name, port, family, self._kind)

    def disconnectFromHost(self):
        """Finish queued writes and disconnect from the peer."""
        self._disconnect()

    def setSocketDescriptor(self, socketDescriptor, state=ConnectedState, openMode=QIODevice.ReadWrite):
        """Adopt the descriptor as a socket in the specified state."""
        if not self._set_descriptor(socketDescriptor, state, openMode):
            return False
        self._remember_endpoints()
        return True

    def peerName(self):
        """Return the name supplied for this connection."""
        return self._peer_name

    def peerAddress(self):
        """Return the connected peer's IP address."""
        return _host(self._peer)

    def peerPort(self):
        """Return the remote port, or zero."""
        return self._peer[1] if self._peer else 0

    def localAddress(self):
        """Return the local IP address of this socket."""
        if self._sock is not None and self._local is not None:
            return _bound_address(self._sock)
        return QHostAddress()

    def localPort(self):
        """Return the local port, or zero."""
        return self._local[1] if self._local else 0

    def _remember_endpoints(self):
        self._local = self._sock.getsockname()
        try:
            self._peer = self._sock.getpeername()
        except OSError:
            self._peer = None

    def _connected(self):
        self._remember_endpoints()
        super()._connected()

    def _finish_disconnect(self):
        self._local = self._peer = None
        super()._finish_disconnect()

    def _install(self, sock):
        super()._install(sock)
        for option, value in self._options.items():
            self._apply_option(option, value)

    def _option(self, option):
        ipv6 = self._sock is not None and self._sock.family == socket.AF_INET6
        protocol = socket.IPPROTO_IPV6 if ipv6 else socket.IPPROTO_IP
        return {
            self.LowDelayOption: (socket.IPPROTO_TCP, socket.TCP_NODELAY),
            self.KeepAliveOption: (socket.SOL_SOCKET, socket.SO_KEEPALIVE),
            self.MulticastTtlOption: (protocol, socket.IPV6_MULTICAST_HOPS if ipv6 else socket.IP_MULTICAST_TTL),
            self.MulticastLoopbackOption: (protocol, socket.IPV6_MULTICAST_LOOP if ipv6 else socket.IP_MULTICAST_LOOP),
            self.TypeOfServiceOption: (protocol, socket.IPV6_TCLASS if ipv6 else socket.IP_TOS),
            self.SendBufferSizeSocketOption: (socket.SOL_SOCKET, socket.SO_SNDBUF),
            self.ReceiveBufferSizeSocketOption: (socket.SOL_SOCKET, socket.SO_RCVBUF),
            self.PathMtuSocketOption: (protocol, getattr(socket, "IPV6_MTU" if ipv6 else "IP_MTU", -1)),
        }.get(option)

    def _apply_option(self, option, value):
        args = self._option(option)
        if self._sock is not None and args is not None:
            try:
                self._sock.setsockopt(*args, int(value))
            except OSError:
                pass

    def setSocketOption(self, option, value):
        """Set a supported OS socket option."""
        self._options[option] = value
        self._apply_option(option, value)

    def socketOption(self, option):
        """Read a supported OS socket option or return None."""
        args = self._option(option)
        if self._sock is not None and args is not None:
            try:
                return self._sock.getsockopt(*args)
            except OSError:
                return None
        return self._options.get(option)

    def setPauseMode(self, pauseMode):
        """Store the policy for pausing on transport notifications."""
        self._pause_mode = self.PauseMode(pauseMode)

    def pauseMode(self):
        """Return the configured pause policy."""
        return self._pause_mode

    def resume(self):
        """Resume monitoring this socket's readiness."""
        self._update_watches()

    def setProxy(self, networkProxy):
        """Set the socket's proxy preference."""
        from .http_values import QNetworkProxy

        self._proxy = QNetworkProxy(networkProxy)

    def proxy(self):
        """Return the socket's proxy preference."""
        from .http_values import QNetworkProxy

        return QNetworkProxy(self._proxy) if self._proxy is not None else QNetworkProxy()


class QTcpSocket(QAbstractSocket):
    """A reliable, byte-stream TCP socket."""

    def __init__(self, parent=None):
        super().__init__(self.TcpSocket, parent)


class _Listener(QObject):
    newConnection = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sock = self._watch = None
        self._accepted = deque()
        self._maximum = 30
        self._backlog = 50
        self._paused = False
        self._error = _SocketError.UnknownSocketError
        self._message = ""

    def _attach(self, sock):
        sock.setblocking(False)
        self._sock = sock
        self._watch = QSocketNotifier(sock, QSocketNotifier.Read, self)
        self._watch.activated.connect(self._accept)
        self._update_listener()

    def _accept(self, *_):
        sock = self._sock
        for _ in range(32):
            if sock is None or self._sock is not sock or self._paused or len(self._accepted) >= self._maximum:
                break
            try:
                connection, _ = sock.accept()
            except BlockingIOError:
                break
            except OSError as error:
                self._accept_failed(error)
                self._paused = True
                break
            type(self).incomingConnection(self, connection.detach())
            _signal(self, "newConnection").emit()
        self._update_listener()

    def _accept_failed(self, error):
        self._error, self._message = _socket_error(error), str(error)

    def _update_listener(self):
        if self._watch is not None:
            self._watch.setEnabled(not self._paused and len(self._accepted) < self._maximum)

    def _close_listener(self):
        if self._watch is not None:
            self._watch.setEnabled(False)
            self._watch.deleteLater()
            self._watch = None
        if self._sock is not None:
            self._sock.close()
            self._sock = None

    def close(self):
        """Stop listening."""
        self._close_listener()

    def isListening(self):
        """Return whether a listening socket is active."""
        return self._sock is not None

    def hasPendingConnections(self):
        """Return whether an accepted socket is waiting to be taken."""
        return bool(self._accepted)

    def nextPendingConnection(self):
        """Take the next accepted socket, or return None."""
        if not self._accepted:
            return None
        result = self._accepted.popleft()
        self._update_listener()
        return result

    def socketDescriptor(self):
        """Return the listening descriptor, or -1."""
        return self._sock.fileno() if self._sock is not None else -1

    def maxPendingConnections(self):
        """Return the maximum number of queued accepted sockets."""
        return self._maximum

    def setMaxPendingConnections(self, numConnections):
        """Set the maximum number of queued accepted sockets."""
        self._maximum = max(0, int(numConnections))
        self._update_listener()

    def serverError(self):
        """Return the last listening or accept error."""
        return self._error

    def errorString(self):
        """Return the last listening or accept error description."""
        return self._message

    def _destroy(self):
        if not self._deleted and not self._destroying:
            type(self).close(self)
        super()._destroy()


class QTcpServer(_Listener):
    """Accept TCP connections through the owning event loop."""

    acceptError = Signal(_SocketError)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._proxy = None

    def listen(self, address=QHostAddress.Any, port=0):
        """Start listening on an IP address and port."""
        if type(self).isListening(self):
            return False
        try:
            sock = _new_bound(address, port, socket.SOCK_STREAM, os.name != "nt")
            try:
                sock.listen(self._backlog)
            except OSError:
                sock.close()
                raise
        except OSError as error:
            self._accept_failed(error, emit=False)
            return False
        self._paused = False
        self._attach(sock)
        return True

    def _accept_failed(self, error, emit=True):
        super()._accept_failed(error)
        if emit:
            _signal(self, "acceptError").emit(self._error)

    def serverAddress(self):
        """Return the local address of the listener."""
        return _bound_address(self._sock) if self._sock is not None else QHostAddress()

    def serverPort(self):
        """Return the listening port, or zero."""
        return self._sock.getsockname()[1] if self._sock is not None else 0

    def setSocketDescriptor(self, socketDescriptor):
        """Adopt an already listening descriptor."""
        if type(self).isListening(self):
            return False
        sock = None
        try:
            sock = socket.socket(fileno=int(socketDescriptor))
            if not sock.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN):
                sock.detach()
                return False
            self._paused = False
            self._attach(sock)
        except (OSError, ValueError):
            if sock is not None:
                sock.detach()
            return False
        return True

    def incomingConnection(self, socketDescriptor):
        """Adopt a new connection and queue a QTcpSocket."""
        client = QTcpSocket(self)
        if client.setSocketDescriptor(socketDescriptor):
            type(self).addPendingConnection(self, client)
        else:
            client.deleteLater()

    def addPendingConnection(self, socket):
        """Enqueue a connection for nextPendingConnection."""
        self._accepted.append(socket)
        self._update_listener()

    def pauseAccepting(self):
        """Pause accepting new connections."""
        self._paused = True
        self._update_listener()

    def resumeAccepting(self):
        """Resume accepting new connections."""
        self._paused = False
        self._update_listener()

    def waitForNewConnection(self, msec=0):
        """Return (connection available, timed out) after a blocking wait."""
        received = _wait_until(_class_method(self, "hasPendingConnections"), _class_method(self, "isListening"), msec)
        return received, not received and type(self).isListening(self)

    def setProxy(self, networkProxy):
        """Store a listening proxy preference."""
        from .http_values import QNetworkProxy

        self._proxy = QNetworkProxy(networkProxy)

    def proxy(self):
        """Return the listening proxy preference."""
        from .http_values import QNetworkProxy

        return QNetworkProxy(self._proxy) if self._proxy is not None else QNetworkProxy()
