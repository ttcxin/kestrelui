"""POSIX filesystem local sockets and servers."""

from enum import IntEnum, IntFlag
import errno
import os
from pathlib import Path
import socket
import stat
import tempfile
from weakref import finalize

from kestrelui.core._dispatch import _class_method

from ..core import QIODevice, Signal
from .socket import _Listener, _StreamDevice, _SocketError, _in_progress, _socket_error, _wait_until


class _LocalSocketState(IntEnum):
    UnconnectedState = 0
    ConnectingState = 2
    ConnectedState = 3
    ClosingState = 6


class _LocalSocketError(IntEnum):
    ConnectionRefusedError = 0
    PeerClosedError = 1
    ServerNotFoundError = 2
    SocketAccessError = 3
    SocketResourceError = 4
    SocketTimeoutError = 5
    DatagramTooLargeError = 6
    ConnectionError = 7
    UnsupportedSocketOperationError = 10
    OperationError = 19
    UnknownSocketError = -1


def _path(name):
    return os.path.abspath(os.path.join(tempfile.gettempdir(), name))


def _unlink(path, identity=None):
    try:
        info = os.lstat(path)
        if stat.S_ISSOCK(info.st_mode) and (identity is None or identity == (info.st_dev, info.st_ino)):
            os.unlink(path)
            return True
        return False
    except FileNotFoundError:
        return True
    except OSError:
        return False


class QLocalSocket(_StreamDevice):
    """A sequential socket connected to a local server."""

    LocalSocketState = _LocalSocketState
    LocalSocketError = _LocalSocketError
    locals().update(LocalSocketState.__members__)
    locals().update(LocalSocketError.__members__)
    stateChanged = Signal(LocalSocketState)
    errorOccurred = Signal(LocalSocketError)
    _legacyError = Signal(LocalSocketError, name="error")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = self.UnconnectedState
        self._error = self.UnknownSocketError
        self._name = self._full_name = ""

    def _set_error(self, code, message):
        try:
            code = self.LocalSocketError(code)
        except ValueError:
            code = self.ConnectionError
        super()._set_error(code, message)

    def setServerName(self, name):
        """Set the server name used by the next connection attempt."""
        if self._state == self.UnconnectedState:
            self._name = os.fsdecode(name)

    def serverName(self):
        """Return the configured local server name."""
        return self._name

    def fullServerName(self):
        """Return the filesystem path for the active connection."""
        return self._full_name

    def connectToServer(self, name=None, openMode=QIODevice.ReadWrite):
        """Connect to a local server by its name or absolute path."""
        if isinstance(name, int):
            name, openMode = None, name
        if not self._begin(openMode):
            return
        if name is not None:
            self._name = os.fsdecode(name)
        generation = self._generation
        self._change_state(self.ConnectingState)
        if generation != self._generation:
            return
        if not self._name:
            self._connection_failed(self.ServerNotFoundError, "Invalid local server name")
            return
        if os.name == "nt" or not hasattr(socket, "AF_UNIX"):
            self._connection_failed(self.UnsupportedSocketOperationError, "Local sockets require POSIX AF_UNIX")
            return
        self._full_name = _path(self._name)
        self._candidates.append((socket.AF_UNIX, self._full_name))
        self._next_candidate()

    def disconnectFromServer(self):
        """Send any queued writes and disconnect."""
        self._disconnect()

    def setSocketDescriptor(self, socketDescriptor, socketState=ConnectedState, openMode=QIODevice.ReadWrite):
        """Adopt an existing local socket descriptor."""
        return self._set_descriptor(socketDescriptor, socketState, openMode)

    def _finish_disconnect(self):
        self._full_name = ""
        super()._finish_disconnect()


class QLocalServer(_Listener):
    """A local server listening on a POSIX AF_UNIX socket."""

    class SocketOption(IntFlag):
        """Grant access to the owner, group, or other local users."""

        NoOptions = 0
        UserAccessOption = 1
        GroupAccessOption = 2
        OtherAccessOption = 4
        WorldAccessOption = 7

    SocketOptions = SocketOption
    locals().update(SocketOption.__members__)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._name = self._full_name = ""
        self._options = self.NoOptions
        self._unlink_socket = None

    def listen(self, name):
        """Listen on a local socket name or adopt a listening descriptor."""
        if type(self).isListening(self):
            return False
        if os.name == "nt" or not hasattr(socket, "AF_UNIX"):
            self._error, self._message = _SocketError.UnsupportedSocketOperationError, "Local sockets require POSIX AF_UNIX"
            return False
        sock = None
        cleanup = None
        try:
            if isinstance(name, int):
                sock = socket.socket(fileno=name)
                path = sock.getsockname()
                if not sock.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN):
                    raise OSError(errno.EINVAL, "Descriptor is not listening")
            else:
                if not name:
                    raise OSError(errno.ENOENT, "Invalid local server name")
                path = _path(name)
                sock = socket.socket(socket.AF_UNIX)
                sock.bind(path)
                info = os.lstat(path)
                cleanup = (path, (info.st_dev, info.st_ino))
                if self._options:
                    mode = (0o700 if self._options & self.UserAccessOption else 0)
                    mode |= 0o070 if self._options & self.GroupAccessOption else 0
                    mode |= 0o007 if self._options & self.OtherAccessOption else 0
                    os.chmod(path, mode)
                sock.listen(self._backlog)
            self._attach(sock)
        except (OSError, ValueError) as error:
            if sock is not None:
                sock.close()
            if cleanup:
                _unlink(*cleanup)
            self._accept_failed(error if isinstance(error, OSError) else OSError(str(error)))
            return False
        self._name, self._full_name = (path if isinstance(name, int) else name), path
        self._unlink_socket = finalize(self, _unlink, *cleanup) if cleanup else None
        return True

    def close(self):
        """Stop listening and remove the pathname owned by this server."""
        super().close()
        if self._unlink_socket is not None:
            self._unlink_socket()
            self._unlink_socket = None
        self._name = self._full_name = ""

    @staticmethod
    def removeServer(name):
        """Remove a stale local socket pathname."""
        return bool(name) and os.name != "nt" and _unlink(_path(name))

    def serverName(self):
        """Return the specified listening name."""
        return self._name

    def fullServerName(self):
        """Return the listening socket pathname."""
        return self._full_name

    def setSocketOptions(self, options):
        """Set access options to apply when listening."""
        self._options = self.SocketOptions(options)

    def socketOptions(self):
        """Return the configured access options."""
        return self._options

    def incomingConnection(self, socketDescriptor):
        """Queue a newly accepted local socket."""
        client = QLocalSocket(self)
        if client.setSocketDescriptor(socketDescriptor):
            self._accepted.append(client)
        else:
            client.deleteLater()

    def waitForNewConnection(self, msec=0):
        """Return (connection available, timed out) after a blocking wait."""
        received = _wait_until(_class_method(self, "hasPendingConnections"), _class_method(self, "isListening"), msec)
        return received, not received and type(self).isListening(self)
