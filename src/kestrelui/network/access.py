"""HTTP/1.1 requests and replies driven by KestrelUI's socket notifications."""

from base64 import b64decode, b64encode
from collections import defaultdict, deque
from datetime import datetime, timezone
from enum import IntEnum
from email.utils import parsedate_to_datetime
import mimetypes
import os
import re
import stat
from urllib.parse import unquote_to_bytes, urljoin, urlsplit, urlunsplit
from weakref import ref
import zlib

from kestrelui.core._dispatch import _signal

from ..core import QDateTime, QFile, QIODevice, QObject, QResource, QTimer, QUrl, Signal
from ..core._compat_bytes import _bytearray
from ._http_parser import _ContentDecoder, _ResponseParser
from ._work import _Work
from .cache import QNetworkCacheMetaData, QNetworkDiskCache
from .cookies import QNetworkCookie, QNetworkCookieJar
from .http_values import QAuthenticator, QHttpMultiPart, QNetworkProxy, QNetworkRequest, _Headers, _wire_headers
from .socket import QAbstractSocket, QTcpSocket
from .ssl import QSslConfiguration, QSslSocket


class QNetworkReply(QIODevice, _Headers):
    """The readable result of an asynchronous network request."""

    class NetworkError(IntEnum):
        """Transport, HTTP and content failure categories."""

        NoError = 0
        ConnectionRefusedError = 1
        RemoteHostClosedError = 2
        HostNotFoundError = 3
        TimeoutError = 4
        OperationCanceledError = 5
        SslHandshakeFailedError = 6
        TemporaryNetworkFailureError = 7
        NetworkSessionFailedError = 8
        BackgroundRequestNotAllowedError = 9
        TooManyRedirectsError = 10
        InsecureRedirectError = 11
        UnknownNetworkError = 99
        ProxyConnectionRefusedError = 101
        ProxyConnectionClosedError = 102
        ProxyNotFoundError = 103
        ProxyTimeoutError = 104
        ProxyAuthenticationRequiredError = 105
        UnknownProxyError = 199
        ContentAccessDenied = 201
        ContentOperationNotPermittedError = 202
        ContentNotFoundError = 203
        AuthenticationRequiredError = 204
        ContentReSendError = 205
        ContentConflictError = 206
        ContentGoneError = 207
        UnknownContentError = 299
        ProtocolUnknownError = 301
        ProtocolInvalidOperationError = 302
        ProtocolFailure = 399
        InternalServerError = 401
        OperationNotImplementedError = 402
        ServiceUnavailableError = 403
        UnknownServerError = 499

    locals().update(NetworkError.__members__)

    finished = Signal()
    metaDataChanged = Signal()
    downloadProgress = Signal(int, int)
    uploadProgress = Signal(int, int)
    errorOccurred = Signal(NetworkError)
    _legacyError = Signal(NetworkError, name="error")
    encrypted = Signal()
    sslErrors = Signal(list)
    redirected = Signal(QUrl)
    redirectAllowed = Signal()
    preSharedKeyAuthenticationRequired = Signal(object)

    def __init__(self, parent=None):
        QIODevice.__init__(self, parent)
        _Headers.__init__(self)
        self._manager_ref = None
        self._request = QNetworkRequest()
        self._url = QUrl()
        self._operation = 0
        self._attributes = {QNetworkRequest.Http2WasUsedAttribute: False,
                            QNetworkRequest.HttpPipeliningWasUsedAttribute: False}
        self._error = self.NoError
        self._finished = False
        self._read_limit = 0
        self._transaction = None
        self._configuration = None
        self._ignore = ()
        QIODevice.open(self, self.ReadOnly)

    @property
    def error(self):
        """Expose the error code as error() and the legacy error signal."""
        from .socket import _SocketErrorAccess

        return _SocketErrorAccess(self)

    def setError(self, errorCode, errorString):
        """Set the error code and description."""
        self._error = self.NetworkError(errorCode)
        type(self).setErrorString(self, errorString)

    def setFinished(self, finished):
        """Set the completion state of a custom reply."""
        self._finished = bool(finished)

    def isFinished(self):
        """Return whether the reply has completed."""
        return self._finished

    def isRunning(self):
        """Return whether the reply can still produce data."""
        return not self._finished

    def isSequential(self):
        """Report that the reply is a sequential device."""
        return True

    def manager(self):
        """Return the manager that started the operation."""
        return self._manager_ref() if self._manager_ref is not None else None

    def operation(self):
        """Return the request operation."""
        return self._operation

    def setOperation(self, operation):
        """Store the request operation for a custom reply."""
        self._operation = operation

    def request(self):
        """Return the original request."""
        return QNetworkRequest(self._request)

    def setRequest(self, request):
        """Set the original request for a custom reply."""
        self._request = QNetworkRequest(request)

    def url(self):
        """Return the current URL, including redirects already followed."""
        return QUrl(self._url)

    def setUrl(self, url):
        """Set the URL of a custom reply."""
        self._url = QUrl(url)

    def attribute(self, code):
        """Return a reply attribute, or None when absent."""
        return self._attributes.get(code)

    def setAttribute(self, code, value):
        """Set an attribute for a custom reply."""
        if value is None:
            self._attributes.pop(code, None)
        else:
            self._attributes[code] = value

    def rawHeaderPairs(self):
        """Return every response field, including repeated fields."""
        return [(_bytearray(key), _bytearray(value)) for key, value in self._headers]

    def readBufferSize(self):
        """Return the requested soft read-buffer limit."""
        return self._read_limit

    def setReadBufferSize(self, size):
        """Set the approximate amount of response data kept ahead of reads."""
        self._read_limit = max(0, int(size))
        if self._transaction is not None:
            self._transaction._update_backpressure()

    def _read(self, *args, **kwargs):
        data = super()._read(*args, **kwargs)
        if self._transaction is not None:
            self._transaction._update_backpressure()
        return data

    def sslConfiguration(self):
        """Return the TLS configuration and any negotiated metadata."""
        return QSslConfiguration(self._configuration) if self._configuration is not None else self._request.sslConfiguration()

    def setSslConfiguration(self, configuration):
        """Set the TLS configuration to use if negotiation has not started."""
        self._configuration = QSslConfiguration(configuration)

    def ignoreSslErrors(self, errors=None):
        """Allow a client retry for all or selected certificate errors."""
        self._ignore = errors
        if self._transaction is not None:
            connection = self._transaction._connection
            if connection is not None and isinstance(connection.socket(), QSslSocket):
                connection.socket().ignoreSslErrors(errors)

    def abort(self):
        """Stop network activity and complete the reply with a cancellation error."""
        if self._transaction is not None:
            self._transaction._fail(self.OperationCanceledError, "Operation canceled")
        elif not self._finished:
            self._finish(self.OperationCanceledError, "Operation canceled")

    def close(self):
        """Close the device and cancel any outstanding operation."""
        type(self).abort(self)
        QIODevice.close(self)

    def _finish(self, code=NoError, message="", uploaded=False):
        if self._finished:
            return
        self._finished = True
        type(self).setError(self, code, message)
        if code:
            _signal(self, "errorOccurred").emit(self._error)
            self._legacyError.emit(self._error)
        if uploaded:
            _signal(self, "uploadProgress").emit(0, 0)
        _signal(self, "readChannelFinished").emit()
        _signal(self, "finished").emit()

    def _destroy(self):
        if not self._deleted and not self._destroying and self._transaction is not None:
            self._transaction._retire(False)
        super()._destroy()


class QNetworkAccessManager(QObject):
    """Create asynchronous HTTP and local-resource replies."""

    class Operation(IntEnum):
        """Operation identifiers reported by network replies."""

        UnknownOperation = 0
        HeadOperation = 1
        GetOperation = 2
        PutOperation = 3
        PostOperation = 4
        DeleteOperation = 5
        CustomOperation = 6

    class NetworkAccessibility(IntEnum):
        """Application-level access state."""

        UnknownAccessibility = -1
        NotAccessible = 0
        Accessible = 1

    locals().update(Operation.__members__)
    locals().update(NetworkAccessibility.__members__)
    finished = Signal(QNetworkReply)
    encrypted = Signal(QNetworkReply)
    sslErrors = Signal(QNetworkReply, list)
    authenticationRequired = Signal(QNetworkReply, QAuthenticator)
    proxyAuthenticationRequired = Signal(QNetworkProxy, QAuthenticator)
    preSharedKeyAuthenticationRequired = Signal(QNetworkReply, object)
    networkAccessibleChanged = Signal(NetworkAccessibility)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._proxy = QNetworkProxy()
        self._jar = None
        self._cache = None
        self._pool = defaultdict(deque)
        self._redirect_policy = QNetworkRequest.ManualRedirectPolicy
        self._transfer_timeout = 0
        self._auto_delete = False
        self._accessibility = self.Accessible
        self._auth = {}

    def head(self, request):
        """Issue an HTTP HEAD request."""
        return type(self).createRequest(self, self.HeadOperation, request)

    def get(self, request):
        """Issue an HTTP GET request or read a local resource."""
        return type(self).createRequest(self, self.GetOperation, request)

    def post(self, request, data):
        """Issue an HTTP POST request with bytes or an open body device."""
        return type(self).createRequest(self, self.PostOperation, request, data)

    def put(self, request, data):
        """Issue an HTTP PUT request with bytes or an open body device."""
        return type(self).createRequest(self, self.PutOperation, request, data)

    def deleteResource(self, request):
        """Issue an HTTP DELETE request."""
        return type(self).createRequest(self, self.DeleteOperation, request)

    def sendCustomRequest(self, request, verb, data=None):
        """Issue a request with a caller-specified method."""
        request = QNetworkRequest(request)
        request.setAttribute(request.CustomVerbAttribute, bytes(verb))
        return type(self).createRequest(self, self.CustomOperation, request, data)

    def createRequest(self, op, request, outgoingData=None):
        """Create a reply and arrange for its operation to start asynchronously."""
        reply = QNetworkReply(self)
        reply._manager_ref = ref(self)
        reply.setOperation(op)
        reply.setRequest(request)
        reply.setUrl(reply._request.url())
        reply.finished.connect(lambda: self._reply_finished(reply))
        transaction = reply._transaction = _Transaction(self, reply, outgoingData)
        transaction._start_timer.start(0)
        return reply

    def _reply_finished(self, reply):
        _signal(self, "finished").emit(reply)
        if reply._request.attribute(QNetworkRequest.AutoDeleteReplyOnFinishAttribute, self._auto_delete):
            reply.deleteLater()

    def proxy(self):
        """Return the current proxy preference."""
        return QNetworkProxy(self._proxy)

    def setProxy(self, proxy):
        """Select a proxy for subsequent requests."""
        self._proxy = QNetworkProxy(proxy)
        type(self).clearConnectionCache(self)

    def _effective_proxy(self):
        proxy = self._proxy
        return QNetworkProxy.applicationProxy() if proxy.type() == QNetworkProxy.DefaultProxy else QNetworkProxy(proxy)

    def cookieJar(self):
        """Return this manager's cookie jar, creating one if necessary."""
        if self._jar is None:
            self._jar = QNetworkCookieJar(self)
        return self._jar

    def setCookieJar(self, cookieJar):
        """Use a supplied cookie jar."""
        self._jar = cookieJar
        if cookieJar is not None and cookieJar.parent() is None:
            cookieJar.setParent(self)

    def cache(self):
        """Return the current network cache, if set."""
        return self._cache

    def setCache(self, cache):
        """Associate a network cache with the manager."""
        if cache is self._cache:
            return
        if self._cache is not None:
            self._cache.deleteLater()
        self._cache = cache
        if cache is not None:
            cache.setParent(self)

    def redirectPolicy(self):
        """Return the default redirect policy for requests."""
        return self._redirect_policy

    def setRedirectPolicy(self, policy):
        """Set the default redirect policy for requests without an override."""
        self._redirect_policy = QNetworkRequest.RedirectPolicy(policy)

    def transferTimeout(self):
        """Return the default transfer inactivity timeout."""
        return self._transfer_timeout

    def setTransferTimeout(self, timeout=QNetworkRequest.DefaultTransferTimeoutConstant):
        """Set the default transfer inactivity timeout in milliseconds."""
        self._transfer_timeout = max(0, int(timeout))

    def autoDeleteReplies(self):
        """Return whether completed replies are scheduled for deletion."""
        return self._auto_delete

    def setAutoDeleteReplies(self, shouldAutoDelete):
        """Set the default lifetime policy for completed replies."""
        self._auto_delete = bool(shouldAutoDelete)

    def supportedSchemesImplementation(self):
        """Return the URL schemes this manager can load."""
        return ["http", "https", "file", "qrc", "data"]

    def supportedSchemes(self):
        """Return the supported URL schemes."""
        return type(self).supportedSchemesImplementation(self)

    def networkAccessible(self):
        """Return the application-level access policy."""
        return self._accessibility

    def setNetworkAccessible(self, accessible):
        """Set whether new network requests may use the network."""
        accessible = self.NetworkAccessibility(accessible)
        if self._accessibility != accessible:
            self._accessibility = accessible
            _signal(self, "networkAccessibleChanged").emit(accessible)

    def clearConnectionCache(self):
        """Close all idle pooled connections."""
        for connection in [connection for connections in self._pool.values() for connection in connections]:
            connection._discard()
        self._pool.clear()

    def clearAccessCache(self):
        """Clear cached credentials and close idle connections."""
        self._auth.clear()
        type(self).clearConnectionCache(self)

    def _checkout(self, key):
        queue = self._pool.get(key)
        if queue:
            connection = queue.popleft()
            if not queue:
                self._pool.pop(key, None)
            connection._idle.stop()
            return connection
        return None

    def _return_connection(self, connection):
        queue = self._pool[connection._key]
        if len(queue) >= 6:
            queue[0]._discard()
            queue = self._pool[connection._key]
        queue.append(connection)
        connection._idle.start(30000)


_methods = {QNetworkAccessManager.HeadOperation: b"HEAD", QNetworkAccessManager.GetOperation: b"GET",
            QNetworkAccessManager.PutOperation: b"PUT", QNetworkAccessManager.PostOperation: b"POST",
            QNetworkAccessManager.DeleteOperation: b"DELETE"}


class _HttpConnection(QObject):
    def __init__(self, manager, key, use_tls):
        super().__init__(manager)
        self._manager = manager
        self._key = key
        self._socket = QSslSocket(self) if use_tls else QTcpSocket(self)
        self._transaction = None
        self._idle = QTimer(self)
        self._idle.setSingleShot(True)
        self._idle.timeout.connect(self._discard)
        self._socket.readyRead.connect(self._read)
        self._socket.connected.connect(self._connected)
        self._socket.disconnected.connect(self._disconnected)
        self._socket.errorOccurred.connect(self._error)
        self._socket.bytesWritten.connect(self._written)
        if use_tls:
            self._socket.encrypted.connect(self._encrypted)
            self._socket.sslErrors.connect(self._ssl_errors)

    def socket(self):
        return self._socket

    def _read(self):
        transaction = self._transaction
        if transaction is None:
            self._discard()
        else:
            transaction._incoming(bytes(self._socket.readAll()))

    def _connected(self):
        if self._transaction is not None:
            self._transaction._connected()

    def _encrypted(self):
        if self._transaction is not None:
            self._transaction._encrypted()

    def _ssl_errors(self, errors):
        if self._transaction is not None:
            self._transaction._ssl_errors(errors)

    def _written(self, amount):
        if self._transaction is not None:
            self._transaction._written(amount)

    def _disconnected(self):
        if self._transaction is None:
            self._discard()
        else:
            self._transaction._eof()

    def _error(self, code):
        if self._transaction is not None and code != QAbstractSocket.RemoteHostClosedError:
            self._transaction._socket_error(code, self._socket.errorString())

    def _discard(self):
        queue = self._manager._pool.get(self._key)
        if queue is not None and self in queue:
            queue.remove(self)
            if not queue:
                self._manager._pool.pop(self._key, None)
        self._idle.stop()
        self._transaction = None
        if self._socket.state() != self._socket.UnconnectedState:
            self._socket.blockSignals(True)
            self._socket.abort()
        type(self).deleteLater(self)


class _Transaction(QObject):
    def __init__(self, manager, reply, body):
        super().__init__(reply)
        self._manager = manager
        self._reply = reply
        self._original = reply._request
        self._request = QNetworkRequest(self._original)
        self._method = _methods.get(reply.operation(), self._request.attribute(QNetworkRequest.CustomVerbAttribute))
        self._body_source, self._body = body, b""
        self._connection = None
        self._parser = None
        self._proxy = QNetworkProxy(QNetworkProxy.NoProxy)
        self._stage = ""
        self._decoder = None
        self._downloaded = self._sent = self._head_remaining = 0
        self._download_total = -1
        self._data_pending = False
        self._last_progress = None
        self._upload_started = False
        self._hops = 0
        self._auth_attempted = set()
        self._auth_pending = None
        self._redirect_pending = None
        self._proxy_auth_attempted = False
        self._closed = False
        self._pooled = False
        self._retried = False
        self._automatic_encoding = False
        self._cache_data = None
        self._pause = False
        self._upload_offset = 0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._timeout)
        self._start_timer = QTimer(self)
        self._start_timer.setSingleShot(True)
        self._start_timer.timeout.connect(self._start)
        self._work = _Work(self._work_result, self)
        self._work_kind = ""
        self._reply.redirectAllowed.connect(self._allow_redirect)

    def _activity(self):
        timeout = self._request.transferTimeout() or self._manager.transferTimeout()
        if timeout and not self._closed:
            self._timer.start(timeout)

    def _timeout(self):
        self._fail(self._reply.TimeoutError, "Network transfer timed out")

    def _start(self):
        if self._closed:
            return
        self._activity()
        if not self._method or not re.fullmatch(rb"[!#$%&'*+.^_`|~0-9A-Za-z-]+", self._method):
            self._fail(self._reply.ProtocolInvalidOperationError, "Invalid HTTP method")
            return
        source, self._body_source = self._body_source, None
        try:
            if isinstance(source, QHttpMultiPart):
                content_type, delimiter = source._form()
                if not self._request.hasRawHeader(b"Content-Type"):
                    self._request.setRawHeader(b"Content-Type", content_type)
                parts = [(_wire_headers(part._headers), _upload_piece(part._device, part._body))
                         for part in source._parts]
                self._work_kind = "upload"
                self._work._submit(_multipart_body, delimiter, parts)
                return
            if isinstance(source, QFile):
                self._work_kind = "upload"
                self._work._submit(_file_bytes, *_upload_piece(source))
                return
            if isinstance(source, QIODevice):
                self._body = _upload_piece(source)
            elif source is not None:
                self._body = bytes(source)
        except (OSError, TypeError, ValueError) as error:
            self._fail(self._reply.ContentReSendError, str(error))
            return
        self._route()

    def _route(self, check_cache=True):
        if self._closed:
            return
        self._reply.setUrl(self._request.url())
        url = self._request.url()
        if not url.scheme() and url.path().startswith(":/"):
            path = url.path()
            url = QUrl("qrc:/")
            url.setPath(path[1:])
        encoded = bytes(url.toEncoded()).decode("ascii")
        try:
            self._url = urlsplit(encoded)
            scheme = self._url.scheme
            if scheme in ("qrc", "file", "data"):
                if self._method not in (b"GET", b"HEAD"):
                    self._fail(self._reply.ProtocolInvalidOperationError, "Read-only URL scheme")
                    return
                self._work_kind = "local"
                local_path = self._request.url().toLocalFile() if scheme == "file" else ""
                self._work._submit(_local_response, self._url, local_path)
                return
            if scheme not in ("http", "https"):
                self._fail(self._reply.ProtocolUnknownError, "Unsupported URL scheme")
                return
            if not self._url.hostname or not self._request.url().isValid():
                raise ValueError("Invalid HTTP URL")
            if self._manager.networkAccessible() == self._manager.NotAccessible:
                self._fail(self._reply.NetworkSessionFailedError, "Network access is disabled")
                return
            self._host = self._url.hostname
            self._port = self._url.port or (443 if scheme == "https" else 80)
            self._tls = scheme == "https"
        except (UnicodeError, ValueError) as error:
            self._fail(self._reply.ProtocolInvalidOperationError, str(error))
            return
        cache = self._manager.cache()
        cache_control = self._request.attribute(QNetworkRequest.CacheLoadControlAttribute)
        if check_cache and self._method == b"GET" and cache_control in (
                QNetworkRequest.AlwaysCache, QNetworkRequest.PreferCache):
            if isinstance(cache, QNetworkDiskCache):
                self._work_kind = "cache"
                self._work._submit(cache._read_entry, self._request.url())
                return
            if cache_control == QNetworkRequest.AlwaysCache:
                self._fail(self._reply.ContentNotFoundError, "The URL is not cached")
                return
        self._open()

    def _work_result(self, future):
        try:
            result = future.result()
        except (OSError, ValueError, UnicodeError) as error:
            code = self._reply.ContentReSendError if self._work_kind == "upload" else self._reply.ContentNotFoundError
            self._fail(code, str(error))
            return
        if self._closed:
            return
        if self._work_kind == "upload":
            self._body = result
            self._route()
        elif self._work_kind == "local":
            content_type, data = result
            self._local_reply([(b"Content-Type", content_type), (b"Content-Length", str(len(data)).encode())], data)
        elif self._work_kind == "cache":
            always = self._request.attribute(QNetworkRequest.CacheLoadControlAttribute) == QNetworkRequest.AlwaysCache
            if result is not None:
                metadata, data = result
                expires = metadata.expirationDate()
                fresh = expires.isValid() and expires.toSecsSinceEpoch() > datetime.now(timezone.utc).timestamp()
                if always or fresh:
                    for key, value in metadata.attributes().items():
                        self._reply.setAttribute(key, value)
                    self._reply.setAttribute(QNetworkRequest.SourceIsFromCacheAttribute, True)
                    self._local_reply(metadata._headers, data)
                    return
            if always:
                self._fail(self._reply.ContentNotFoundError, "The URL is not cached")
            else:
                self._open()
        elif self._work_kind == "store":
            self._complete(*self._response_error)

    def _local_reply(self, headers, data):
        self._reply._headers = headers
        self._reply.metaDataChanged.emit()
        if self._closed:
            return
        data = b"" if self._method == b"HEAD" else data
        self._download_total = len(data)
        self._deliver(data)
        self._notify_data(final=True)
        if not self._closed:
            self._complete()

    def _open(self, retry_proxy=False):
        if not retry_proxy:
            self._proxy = self._manager._effective_proxy()
        proxy = self._proxy
        if proxy.type() not in (proxy.NoProxy, proxy.DefaultProxy, proxy.HttpProxy, proxy.HttpCachingProxy):
            self._fail(self._reply.ProxyNotFoundError, "Unsupported proxy type")
            return
        using_proxy = proxy.type() in (proxy.HttpProxy, proxy.HttpCachingProxy)
        configuration = self._reply._configuration or self._request.sslConfiguration()
        key = (self._url.scheme, self._host, self._port, proxy.type(), proxy.hostName(), proxy.port(),
               proxy.user(), proxy.password(), tuple(proxy._headers),
               self._request.peerVerifyName(), _configuration_key(configuration) if self._tls else None)
        # Each customized or explicitly ignored TLS session belongs to its request.
        share = (not self._tls or (self._request._ssl_configuration is None and self._reply._configuration is None
                                  and self._reply._ignore == ()))
        connection = self._manager._checkout(key) if share else None
        self._pooled = connection is not None
        if connection is None:
            connection = _HttpConnection(self._manager, key, self._tls)
        self._connection = connection
        connection._transaction = self
        self._stage = "connecting"
        self._using_proxy = using_proxy
        self._tunnel = using_proxy and self._tls
        self._share = share
        sock = connection.socket()
        sock.setReadBufferSize(256 * 1024)
        if self._pooled:
            if self._tls:
                self._reply._configuration = sock.sslConfiguration()
                self._reply.setAttribute(QNetworkRequest.ConnectionEncryptedAttribute, True)
            self._send_request()
        elif self._tls:
            sock.setSslConfiguration(configuration)
            sock.setPeerVerifyName(self._request.peerVerifyName() or self._host)
            if self._reply._ignore != ():
                sock.ignoreSslErrors(self._reply._ignore)
            if self._tunnel:
                sock._retry_allowed = True
                sock._retry_tunnel = self._start_tunnel
                sock.connectToHost(proxy.hostName(), proxy.port() or 8080)
            else:
                sock.connectToHostEncrypted(self._host, self._port)
        else:
            sock.connectToHost(proxy.hostName() if using_proxy else self._host,
                               (proxy.port() or 8080) if using_proxy else self._port)

    def _authority(self, always_port=False):
        host = "[" + self._host + "]" if ":" in self._host else self._host.encode("idna").decode("ascii")
        if always_port or self._port != (443 if self._tls else 80):
            host += ":" + str(self._port)
        return host

    def _connected(self):
        if self._tunnel:
            self._start_tunnel()
        elif not self._tls:
            self._send_request()

    def _proxy_authorization(self):
        if self._proxy.user() or self._proxy.password():
            return _basic(self._proxy.user(), self._proxy.password())
        return None

    def _start_tunnel(self):
        self._activity()
        self._stage = "tunnel"
        self._parser = _ResponseParser(b"CONNECT", self._tunnel_headers, lambda _: True, self._tunnel_end)
        target = self._authority(True).encode("ascii")
        headers = list(self._proxy._headers)
        headers = [(name, value) for name, value in headers if name.lower() != b"host"]
        headers.insert(0, (b"Host", target))
        authentication = self._proxy_authorization()
        if authentication and not any(key.lower() == b"proxy-authorization" for key, _ in headers):
            headers.append((b"Proxy-Authorization", authentication))
        try:
            data = b"CONNECT " + target + b" HTTP/1.1\r\n" + _wire_headers(headers) + b"\r\n"
        except ValueError as error:
            self._fail(self._reply.ProxyConnectionRefusedError, str(error))
            return
        self._connection.socket().write(data)

    def _tunnel_headers(self, code, reason, headers, total):
        if not 200 <= code < 300:
            if code == 407 and self._authenticate_proxy(headers):
                return False
            error = self._reply.ProxyAuthenticationRequiredError if code == 407 else self._reply.ProxyConnectionRefusedError
            self._fail(error, f"Proxy returned HTTP {code} {reason}")
            return False
        return True

    def _tunnel_end(self, reusable):
        if self._connection is not None:
            sock = self._connection.socket()
            if sock._tls_phase == "proxy-retry":
                sock._start_tls(sock.SslClientMode, True)
            else:
                sock.startClientEncryption()

    def _encrypted(self):
        self._reply._configuration = self._connection.socket().sslConfiguration()
        self._reply.setAttribute(QNetworkRequest.ConnectionEncryptedAttribute, True)
        self._reply.encrypted.emit()
        if not self._closed:
            self._manager.encrypted.emit(self._reply)
        if not self._closed:
            self._send_request()

    def _ssl_errors(self, errors):
        self._share = False
        self._reply.sslErrors.emit(errors)
        if not self._closed:
            self._manager.sslErrors.emit(self._reply, errors)

    def _send_request(self):
        if self._closed:
            return
        self._activity()
        self._stage = "request"
        self._decoder = None
        self._downloaded = self._sent = self._upload_offset = 0
        self._download_total = -1
        self._data_pending = False
        self._last_progress = None
        self._cache_data = None
        self._parser = _ResponseParser(self._method, self._headers_received, self._deliver, self._body_done)
        outgoing = QNetworkRequest(self._request)
        authority = self._authority()
        path = self._url.path or "/"
        target = urlunsplit(("", "", path, self._url.query, ""))
        if self._using_proxy and not self._tunnel:
            target = urlunsplit((self._url.scheme, authority, path, self._url.query, ""))
            for name, value in self._proxy._headers:
                if not outgoing.hasRawHeader(name):
                    outgoing.setRawHeader(name, value)
            authentication = self._proxy_authorization()
            if authentication and not outgoing.hasRawHeader(b"Proxy-Authorization"):
                outgoing.setRawHeader(b"Proxy-Authorization", authentication)
        else:
            outgoing.setRawHeader(b"Proxy-Authorization", None)
        if not outgoing.hasRawHeader(b"Host"):
            outgoing.setRawHeader(b"Host", authority.encode("ascii"))
        self._automatic_encoding = not outgoing.hasRawHeader(b"Accept-Encoding")
        if self._automatic_encoding:
            outgoing.setRawHeader(b"Accept-Encoding", b"gzip, deflate")
        if self._method == b"POST" and not outgoing.hasRawHeader(b"Content-Type"):
            outgoing.setRawHeader(b"Content-Type", b"application/x-www-form-urlencoded")
        if self._body or self._method in (b"POST", b"PUT"):
            outgoing.setRawHeader(b"Content-Length", str(len(self._body)).encode("ascii"))
        elif outgoing.hasRawHeader(b"Content-Length") and outgoing.rawHeader(b"Content-Length") != b"0":
            self._fail(self._reply.ProtocolInvalidOperationError, "Content-Length requires a request body")
            return
        if outgoing.hasRawHeader(b"Transfer-Encoding"):
            self._fail(self._reply.ProtocolInvalidOperationError, "Chunked request bodies are unsupported")
            return
        if (not outgoing.hasRawHeader(b"Cookie") and
                outgoing.attribute(QNetworkRequest.CookieLoadControlAttribute) != QNetworkRequest.Manual):
            jar = self._manager.cookieJar()
            cookies = type(jar).cookiesForUrl(jar, self._request.url())
            if cookies:
                outgoing.setHeader(QNetworkRequest.CookieHeader, cookies)
        if not outgoing.hasRawHeader(b"Authorization"):
            if self._url.username is not None:
                credentials = [unquote_to_bytes(value or "").decode("utf-8", "replace")
                               for value in (self._url.username, self._url.password)]
                outgoing.setRawHeader(b"Authorization", _basic(*credentials))
            elif outgoing.attribute(QNetworkRequest.AuthenticationReuseAttribute) != QNetworkRequest.Manual:
                value = self._cached_authorization()
                if value is not None:
                    outgoing.setRawHeader(b"Authorization", value)
        options = bytes(outgoing.rawHeader(b"Connection")).lower().split(b",")
        self._share = self._share and all(option.strip() != b"close" for option in options)
        try:
            if not target or any(ord(char) <= 32 or ord(char) == 127 for char in target):
                raise ValueError("Invalid HTTP request target")
            head = self._method + b" " + target.encode("ascii") + b" HTTP/1.1\r\n"
            head += _wire_headers(outgoing._headers) + b"\r\n"
        except (ValueError, UnicodeError) as error:
            self._fail(self._reply.ProtocolInvalidOperationError, str(error))
            return
        self._head_remaining = len(head)
        self._connection.socket().write(head)
        self._queue_upload()

    def _queue_upload(self):
        if self._connection is not None and self._upload_offset < len(self._body):
            end = self._upload_offset + 65536
            chunk = self._body[self._upload_offset:end]
            self._upload_offset += len(chunk)
            self._connection.socket().write(chunk)

    def _written(self, count):
        self._activity()
        if self._stage != "request":
            return
        headers = min(count, self._head_remaining)
        self._head_remaining -= headers
        count -= headers
        if count and self._body:
            self._upload_started = True
            self._sent += count
            self._reply.uploadProgress.emit(self._sent, len(self._body))
            if not self._closed and self._sent == self._upload_offset:
                self._queue_upload()

    def _incoming(self, data):
        self._activity()
        try:
            if self._parser is not None:
                parser = self._parser
                parser.feed(data)
                if parser is self._parser:
                    self._notify_data()
        except (ValueError, OverflowError, zlib.error) as error:
            self._fail(self._reply.ProtocolFailure, str(error))

    def _origin(self):
        return self._url.scheme, self._host, self._port

    def _cached_authorization(self):
        path = self._url.path or "/"
        scopes = self._manager._auth.get(self._origin(), {})
        return next((scopes[scope] for scope in sorted(scopes, key=len, reverse=True)
                     if path.startswith(scope)), None)

    def _headers_received(self, code, reason, headers, total):
        reply = self._reply
        request = self._request
        reply._headers = headers
        reply.setAttribute(request.HttpStatusCodeAttribute, code)
        reply.setAttribute(request.HttpReasonPhraseAttribute, reason)
        reply.setAttribute(request.SourceIsFromCacheAttribute, False)
        reply.setAttribute(request.ConnectionEncryptedAttribute, self._tls)
        reply.setAttribute(request.RedirectionTargetAttribute, None)
        if request.attribute(request.CookieSaveControlAttribute) != request.Manual:
            cookies = [cookie for field in reply._values(b"Set-Cookie") for cookie in QNetworkCookie.parseCookies(field)]
            if cookies:
                jar = self._manager.cookieJar()
                type(jar).setCookiesFromUrl(jar, cookies, request.url())
        if code == 407 and self._using_proxy and self._authenticate_proxy(headers):
            return False
        if code == 401 and self._authenticate(reply._values(b"WWW-Authenticate")):
            return False
        if self._auth_pending is not None:
            if 200 <= code < 400:
                origin, scope, token = self._auth_pending
                self._manager._auth.setdefault(origin, {})[scope] = token
            self._auth_pending = None
        location = bytes(reply.rawHeader(b"Location"))
        if code in (301, 302, 303, 305, 307, 308) and location:
            redirect = self._redirect(code, location)
            if redirect:
                return False
        content_encoding = bytes(reply.rawHeader(b"Content-Encoding")).lower()
        if self._method == b"HEAD":
            length = reply.header(request.ContentLengthHeader)
            total = length if length is not None and length >= 0 else 0
        elif self._automatic_encoding and content_encoding in (b"gzip", b"deflate") and total != 0:
            self._decoder = _ContentDecoder(content_encoding)
            if total >= 0:
                reply.setAttribute(request.OriginalContentLengthAttribute, total)
            reply._set_raw(b"Content-Length", None)
            total = -1
        self._download_total = total
        self._response_error = _reply_error(code, reason)
        if self._cacheable(code):
            self._cache_data = bytearray()
        reply.metaDataChanged.emit()
        return not self._closed

    def _authenticate_proxy(self, headers):
        if self._proxy_auth_attempted:
            return False
        authenticator = _basic_challenge(value for key, value in headers if key.lower() == b"proxy-authenticate")
        if authenticator is None:
            return False
        self._proxy_auth_attempted = True
        self._manager.proxyAuthenticationRequired.emit(QNetworkProxy(self._proxy), authenticator)
        if self._closed:
            return True
        if authenticator.isNull():
            return False
        self._proxy.setUser(authenticator.user())
        self._proxy.setPassword(authenticator.password())
        self._release(False)
        self._open(retry_proxy=True)
        return True

    def _authenticate(self, challenges):
        origin = self._origin()
        if origin in self._auth_attempted:
            return False
        authenticator = _basic_challenge(challenges)
        if authenticator is None:
            return False
        self._auth_attempted.add(origin)
        self._manager.authenticationRequired.emit(self._reply, authenticator)
        if self._closed:
            return True
        if authenticator.isNull():
            return False
        authorization = _basic(authenticator.user(), authenticator.password())
        self._request.setRawHeader(b"Authorization", authorization)
        if self._request.attribute(QNetworkRequest.AuthenticationReuseAttribute) != QNetworkRequest.Manual:
            path = self._url.path or "/"
            self._auth_pending = (origin, path.rpartition("/")[0] + "/", authorization)
        self._release(False)
        self._open()
        return True

    def _redirect(self, code, location):
        request = self._request
        policy = request.attribute(request.RedirectPolicyAttribute, self._manager.redirectPolicy())
        if request.attribute(request.FollowRedirectsAttribute, False) and policy == request.ManualRedirectPolicy:
            policy = request.NoLessSafeRedirectPolicy
        target = QUrl.fromEncoded(location)
        self._reply.setAttribute(request.RedirectionTargetAttribute, target)
        if policy == request.ManualRedirectPolicy:
            return False
        try:
            absolute = urljoin(bytes(request.url().toEncoded()).decode("ascii"), location.decode("latin-1"))
            dest = urlsplit(absolute)
            origin = (dest.scheme, dest.hostname, dest.port or (443 if dest.scheme == "https" else 80))
        except (ValueError, UnicodeError) as error:
            self._fail(self._reply.ProtocolInvalidOperationError, str(error))
            return True
        same_origin = origin == self._origin()
        if (dest.scheme not in ("http", "https") or self._tls and dest.scheme != "https" or
                policy == request.SameOriginRedirectPolicy and not same_origin):
            self._fail(self._reply.InsecureRedirectError, "Redirect blocked by request policy")
            return True
        if self._hops >= request.maximumRedirectsAllowed():
            self._fail(self._reply.TooManyRedirectsError, "Too many HTTP redirects")
            return True
        self._hops += 1
        target = QUrl(absolute)
        self._release(False)
        self._redirect_pending = (target, code, same_origin)
        self._reply.metaDataChanged.emit()
        if not self._closed:
            self._reply.redirected.emit(target)
            if policy != request.UserVerifiedRedirectPolicy:
                self._allow_redirect()
        return True

    def _allow_redirect(self):
        if self._closed or self._redirect_pending is None:
            return
        target, code, same_origin = self._redirect_pending
        self._redirect_pending = None
        self._reply._configuration = None
        self._proxy_auth_attempted = False
        self._request.setUrl(target)
        if not same_origin:
            for name in (b"Authorization", b"Cookie", b"Host"):
                self._request.setRawHeader(name, None)
            self._request.setPeerVerifyName("")
        if self._method != b"HEAD" and (code == 303 or code in (301, 302) and self._method == b"POST"):
            self._method, self._body = b"GET", b""
            for name in (b"Content-Length", b"Content-Type", b"Transfer-Encoding"):
                self._request.setRawHeader(name, None)
        self._route()

    def _deliver(self, data):
        if self._closed:
            return False
        if self._decoder is not None:
            data = self._decoder.feed(data)
        self._append(data)
        return not self._closed

    def _append(self, data):
        if not data:
            return
        reply = self._reply
        self._downloaded += len(data)
        if self._cache_data is not None:
            cache = self._manager.cache()
            if isinstance(cache, QNetworkDiskCache) and len(self._cache_data) + len(data) <= cache.maximumCacheSize():
                self._cache_data.extend(data)
            else:
                self._cache_data = None
        if reply.isOpen():
            reply._pending.extend(data)
        self._data_pending = True

    def _notify_data(self, final=False):
        if self._closed or not (self._data_pending or final):
            return
        if self._data_pending:
            self._data_pending = False
            if self._reply.isOpen():
                self._reply.readyRead.emit()
        if self._closed:
            return
        total = self._downloaded if final and self._download_total < 0 else self._download_total
        progress = (self._downloaded, total)
        if progress != self._last_progress:
            self._last_progress = progress
            self._reply.downloadProgress.emit(*progress)
        if not self._closed:
            self._update_backpressure()

    def _update_backpressure(self):
        if self._connection is None:
            return
        sock = self._connection.socket()
        paused = bool(self._reply._read_limit and self._reply.bytesAvailable() >= self._reply._read_limit)
        if paused != self._pause:
            self._pause = paused
            sock._read_suspended = paused
            sock._update_watches()

    def _body_done(self, reusable):
        if self._closed:
            return
        if self._decoder is not None:
            self._append(self._decoder.finish())
            if self._closed:
                return
        self._notify_data(final=True)
        if self._closed:
            return
        self._release(reusable and self._share and self._sent == len(self._body))
        cache = self._manager.cache()
        if self._cache_data is not None and isinstance(cache, QNetworkDiskCache):
            metadata = self._cache_metadata()
            self._work_kind = "store"
            self._work._submit(cache._write_entry, metadata, bytes(self._cache_data), cache._revision)
            self._cache_data = None
            return
        self._complete(*self._response_error)

    def _cacheable(self, code):
        return (code == 200 and self._method == b"GET" and not self._tls and
                isinstance(self._manager.cache(), QNetworkDiskCache) and
                self._request.attribute(QNetworkRequest.CacheSaveControlAttribute, True) and
                not self._reply.hasRawHeader(b"Set-Cookie") and not self._reply.hasRawHeader(b"Vary") and
                not self._request.hasRawHeader(b"Authorization") and self._url.username is None and
                not self._request.hasRawHeader(b"Cookie") and self._origin() not in self._manager._auth and
                not self._manager.cookieJar().cookiesForUrl(self._request.url()) and
                not re.search(rb"(?i)\b(?:no-store|no-cache|private)\b", bytes(self._reply.rawHeader(b"Cache-Control"))))

    def _cache_metadata(self):
        metadata = QNetworkCacheMetaData()
        metadata.setUrl(self._request.url())
        headers = [(key, value) for key, value in self._reply._headers
                   if key.lower() not in (b"transfer-encoding", b"content-length") and
                   (self._decoder is None or key.lower() != b"content-encoding")]
        headers.append((b"Content-Length", str(len(self._cache_data)).encode("ascii")))
        metadata.setRawHeaders(headers)
        metadata.setAttributes(self._reply._attributes)
        max_age = re.search(rb"(?i)\bmax-age=(\d{1,10})\b", bytes(self._reply.rawHeader(b"Cache-Control")))
        if max_age:
            metadata.setExpirationDate(QDateTime.fromSecsSinceEpoch(
                int(datetime.now(timezone.utc).timestamp()) + int(max_age[1])))
        else:
            try:
                expires = parsedate_to_datetime(bytes(self._reply.rawHeader(b"Expires")).decode("ascii"))
                metadata.setExpirationDate(QDateTime(expires))
            except (ValueError, OverflowError):
                pass
        return metadata

    def _socket_error(self, code, message):
        sock = QAbstractSocket
        reply = self._reply
        if self._using_proxy and self._stage in ("connecting", "tunnel") and code != sock.SslHandshakeFailedError:
            mapping = {sock.ConnectionRefusedError: reply.ProxyConnectionRefusedError,
                       sock.HostNotFoundError: reply.ProxyNotFoundError,
                       sock.SocketTimeoutError: reply.ProxyTimeoutError}
            self._fail(mapping.get(code, reply.UnknownProxyError), message)
        else:
            mapping = {sock.ConnectionRefusedError: reply.ConnectionRefusedError,
                       sock.HostNotFoundError: reply.HostNotFoundError,
                       sock.SocketTimeoutError: reply.TimeoutError,
                       sock.SslHandshakeFailedError: reply.SslHandshakeFailedError}
            self._fail(mapping.get(code, reply.UnknownNetworkError), message)

    def _eof(self):
        try:
            if self._parser is not None:
                self._parser.eof()
            elif self._stage in ("tunnel", "connecting"):
                raise EOFError("Connection closed")
        except EOFError as error:
            if (self._pooled and not self._retried and self._method in (b"GET", b"HEAD") and
                    self._reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) is None):
                self._retried = True
                self._release(False)
                self._open()
                return
            code = self._reply.ProxyConnectionClosedError if self._stage == "tunnel" else self._reply.RemoteHostClosedError
            self._fail(code, str(error))
        except (ValueError, zlib.error) as error:
            self._fail(self._reply.ProtocolFailure, str(error))

    def _release(self, reusable):
        connection, self._connection = self._connection, None
        self._parser = None
        self._pause = False
        if connection is not None:
            connection._transaction = None
            sock = connection.socket()
            sock._read_suspended = False
            if reusable and sock.state() == sock.ConnectedState and not sock.bytesToWrite():
                sock.setReadBufferSize(256 * 1024)
                self._manager._return_connection(connection)
            else:
                connection._discard()

    def _retire(self, reusable):
        self._closed = True
        self._start_timer.stop()
        self._timer.stop()
        self._work._cancel()
        self._release(reusable)
        self._reply._transaction = None

    def _complete(self, code=QNetworkReply.NoError, message=""):
        if not self._closed:
            self._retire(False)
            self._reply._finish(code, message, self._upload_started)

    def _fail(self, code, message):
        self._complete(code, message)


def _basic_challenge(values):
    for value in values:
        challenge = re.search(rb'(?i)(?:^|,\s*)Basic(?:\s+realm\s*=\s*(?:"([^"]*)"|([^,\s]+)))?', value)
        if challenge:
            authenticator = QAuthenticator()
            authenticator._realm = (challenge[1] or challenge[2] or b"").decode("latin-1")
            return authenticator
    return None


def _basic(user, password):
    return b"Basic " + b64encode(f"{user}:{password}".encode("utf-8"))


def _configuration_key(config):
    return (config._protocol, config._verify, config._options, config._alpn,
            tuple(cipher.name() for cipher in config._ciphers),
            tuple(cert._der for cert in config._cas or ()), config._cas is None,
            tuple(cert._der for cert in config._local_chain), config._key._data, config._key._password)


def _reply_error(code, reason):
    reply = QNetworkReply
    errors = {400: reply.ProtocolInvalidOperationError, 401: reply.AuthenticationRequiredError,
              403: reply.ContentAccessDenied, 404: reply.ContentNotFoundError,
              405: reply.ContentOperationNotPermittedError, 407: reply.ProxyAuthenticationRequiredError,
              409: reply.ContentConflictError, 410: reply.ContentGoneError,
              500: reply.InternalServerError, 501: reply.OperationNotImplementedError,
              503: reply.ServiceUnavailableError}
    default = reply.UnknownServerError if code >= 500 else reply.UnknownContentError if code >= 400 else reply.NoError
    error = errors.get(code, default)
    return error, f"HTTP {code} {reason}" if error else ""


def _upload_piece(device, fallback=b""):
    if device is None:
        return fallback
    if not type(device).isReadable(device):
        raise ValueError("The request body device is not open for reading")
    if isinstance(device, QFile):
        return type(device).fileName(device), type(device).pos(device)
    return bytes(type(device).readAll(device))


def _multipart_body(delimiter, parts):
    chunks = []
    for headers, body in parts:
        if isinstance(body, tuple):
            body = _file_bytes(*body)
        chunks.extend((delimiter, b"\r\n", headers, b"\r\n", body, b"\r\n"))
    chunks.extend((delimiter, b"--\r\n"))
    return b"".join(chunks)


def _file_bytes(path, offset):
    if path.startswith(":/"):
        return QResource._read(path)[max(0, offset):]
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags), "rb") as file:
        if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
            raise OSError("The file is not a regular file")
        file.seek(max(0, offset))
        return file.read()


def _local_response(url, local_path):
    if url.scheme == "data":
        media, separator, payload = url.path.partition(",")
        if url.query:
            payload += "?" + url.query
        if not separator:
            raise ValueError("Invalid data URL")
        encoded = unquote_to_bytes(payload)
        if media.lower().endswith(";base64"):
            media = media[:-7]
            encoded = b64decode(encoded, validate=True)
        content_type = unquote_to_bytes(media) if media else b"text/plain;charset=US-ASCII"
        if content_type.startswith(b";"):
            content_type = b"text/plain" + content_type
        return content_type, encoded
    if url.scheme == "file":
        if url.hostname not in (None, "localhost"):
            raise ValueError("File URL is not local")
        data = _file_bytes(local_path, 0)
    else:
        data = QResource._read(unquote_to_bytes(url.path))
    content_type = mimetypes.guess_type(url.path)[0] or "application/octet-stream"
    return content_type.encode("ascii"), data
