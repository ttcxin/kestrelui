"""HTTP request settings, proxy preferences, and multipart bodies."""

from enum import IntEnum, IntFlag
from email.utils import format_datetime, parsedate_to_datetime
import secrets
from weakref import ref

from ..core import QDateTime, QObject, QUrl
from ..core._compat_bytes import _bytearray
from .ssl import QSslConfiguration


class _Headers:
    def __init__(self):
        self._headers = []

    def _set_raw(self, name, value):
        name, key = bytes(name), bytes(name).lower()
        index = next((i for i, (old, _) in enumerate(self._headers) if old.lower() == key), None)
        if index is None:
            if value is not None:
                self._headers.append((name, bytes(value)))
        elif value is None:
            self._headers[:] = [(old, val) for old, val in self._headers if old.lower() != key]
        else:
            self._headers[index] = (name, bytes(value))

    def _values(self, name):
        key = bytes(name).lower()
        return [value for field, value in self._headers if field.lower() == key]

    def setRawHeader(self, headerName, value):
        """Set a header, replacing the previous field with the same name."""
        self._set_raw(headerName, value)

    def rawHeader(self, headerName):
        """Return header values joined for a case-insensitive field name."""
        separator = b"\n" if bytes(headerName).lower() == b"set-cookie" else b", "
        return _bytearray(separator.join(self._values(headerName)))

    def hasRawHeader(self, headerName):
        """Return whether a header is present."""
        return bool(self._values(headerName))

    def rawHeaderList(self):
        """Return the field names in their original order."""
        unique = {}
        for name, _ in self._headers:
            unique.setdefault(name.lower(), name)
        return [_bytearray(name) for name in unique.values()]

    def setHeader(self, header, value):
        """Set a recognized HTTP header from its typed value."""
        name = _header_names[header]
        self._set_raw(name, _encode_header(header, value))

    def header(self, header):
        """Return a recognized HTTP header in its typed representation."""
        values = self._values(_header_names[header])
        return _decode_header(header, values) if values else None


class QNetworkRequest(_Headers):
    """A value object with a destination URL, headers and HTTP policies."""

    class KnownHeaders(IntEnum):
        """HTTP fields with typed header accessors."""

        ContentTypeHeader = 0
        ContentLengthHeader = 1
        LocationHeader = 2
        LastModifiedHeader = 3
        CookieHeader = 4
        SetCookieHeader = 5
        ContentDispositionHeader = 6
        UserAgentHeader = 7
        ServerHeader = 8
        IfModifiedSinceHeader = 9
        ETagHeader = 10
        IfMatchHeader = 11
        IfNoneMatchHeader = 12

    class Attribute(IntEnum):
        """Request and reply attributes."""

        HttpStatusCodeAttribute = 0
        HttpReasonPhraseAttribute = 1
        RedirectionTargetAttribute = 2
        ConnectionEncryptedAttribute = 3
        CacheLoadControlAttribute = 4
        CacheSaveControlAttribute = 5
        SourceIsFromCacheAttribute = 6
        DoNotBufferUploadDataAttribute = 7
        HttpPipeliningAllowedAttribute = 8
        HttpPipeliningWasUsedAttribute = 9
        CustomVerbAttribute = 10
        CookieLoadControlAttribute = 11
        AuthenticationReuseAttribute = 12
        CookieSaveControlAttribute = 13
        BackgroundRequestAttribute = 17
        SpdyAllowedAttribute = 18
        SpdyWasUsedAttribute = 19
        EmitAllUploadProgressSignalsAttribute = 20
        FollowRedirectsAttribute = 21
        Http2AllowedAttribute = 22
        HTTP2AllowedAttribute = 22
        Http2WasUsedAttribute = 23
        HTTP2WasUsedAttribute = 23
        OriginalContentLengthAttribute = 24
        RedirectPolicyAttribute = 25
        Http2DirectAttribute = 26
        AutoDeleteReplyOnFinishAttribute = 28
        User = 1000
        UserMax = 32767

    class CacheLoadControl(IntEnum):
        """How a cache entry should influence a request."""

        AlwaysNetwork = 0
        PreferNetwork = 1
        PreferCache = 2
        AlwaysCache = 3

    class LoadControl(IntEnum):
        """Whether a manager should handle an operation automatically."""

        Automatic = 0
        Manual = 1

    class Priority(IntEnum):
        """Relative request priorities."""

        HighPriority = 1
        NormalPriority = 3
        LowPriority = 5

    class RedirectPolicy(IntEnum):
        """When a reply may follow an HTTP redirect."""

        ManualRedirectPolicy = 0
        NoLessSafeRedirectPolicy = 1
        SameOriginRedirectPolicy = 2
        UserVerifiedRedirectPolicy = 3

    class TransferTimeoutConstant(IntEnum):
        """The default timeout used by setTransferTimeout."""

        DefaultTransferTimeoutConstant = 30000

    locals().update(KnownHeaders.__members__)
    locals().update(Attribute.__members__)
    locals().update(CacheLoadControl.__members__)
    locals().update(LoadControl.__members__)
    locals().update(Priority.__members__)
    locals().update(RedirectPolicy.__members__)
    locals().update(TransferTimeoutConstant.__members__)

    def __init__(self, url=QUrl()):
        super().__init__()
        if isinstance(url, QNetworkRequest):
            self.__dict__.update(url.__dict__)
            self._headers = list(url._headers)
            self._attributes = dict(url._attributes)
            return
        self._url = QUrl(url)
        self._priority = self.NormalPriority
        self._ssl_configuration = None
        self._attributes = {}
        self._maximum_redirects = 50
        self._originating_object = None
        self._verify_name = ""
        self._transfer_timeout = 0

    def url(self):
        """Return a copy of the target URL."""
        return QUrl(self._url)

    def setUrl(self, url):
        """Set the target URL."""
        self._url = QUrl(url)

    def attribute(self, code, defaultValue=None):
        """Return the requested attribute or the supplied default."""
        return self._attributes.get(code, defaultValue)

    def setAttribute(self, code, value):
        """Set an attribute, clearing it when value is None."""
        if value is None:
            self._attributes.pop(code, None)
        else:
            self._attributes[code] = value

    def priority(self):
        """Return the request priority."""
        return self._priority

    def setPriority(self, priority):
        """Set the request's priority preference."""
        self._priority = self.Priority(priority)

    def maximumRedirectsAllowed(self):
        """Return the maximum number of automatic redirect hops."""
        return self._maximum_redirects

    def setMaximumRedirectsAllowed(self, maximumRedirectsAllowed):
        """Set the automatic redirect limit."""
        self._maximum_redirects = max(0, int(maximumRedirectsAllowed))

    def originatingObject(self):
        """Return the originating QObject while it is alive."""
        return self._originating_object() if self._originating_object is not None else None

    def setOriginatingObject(self, object):
        """Associate the request with a QObject without taking ownership."""
        self._originating_object = ref(object) if object is not None else None

    def sslConfiguration(self):
        """Return the TLS configuration for this request."""
        if self._ssl_configuration is None:
            return QSslConfiguration.defaultConfiguration()
        return QSslConfiguration(self._ssl_configuration)

    def setSslConfiguration(self, configuration):
        """Set the TLS configuration for this request."""
        self._ssl_configuration = QSslConfiguration(configuration)

    def peerVerifyName(self):
        """Return the peer hostname override."""
        return self._verify_name

    def setPeerVerifyName(self, peerName):
        """Set a hostname override for TLS peer verification."""
        self._verify_name = str(peerName)

    def transferTimeout(self):
        """Return the inactivity timeout in milliseconds, or zero."""
        return self._transfer_timeout

    def setTransferTimeout(self, timeout=DefaultTransferTimeoutConstant):
        """Set the transfer inactivity timeout in milliseconds."""
        self._transfer_timeout = max(0, int(timeout))

    def swap(self, other):
        """Exchange request contents."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__

    def __eq__(self, other):
        if not isinstance(other, QNetworkRequest):
            return NotImplemented
        return self.__dict__ == other.__dict__


_header_names = (b"Content-Type", b"Content-Length", b"Location", b"Last-Modified", b"Cookie",
                 b"Set-Cookie", b"Content-Disposition", b"User-Agent", b"Server",
                 b"If-Modified-Since", b"ETag", b"If-Match", b"If-None-Match")


def _encode_header(kind, value):
    request = QNetworkRequest
    if value is None:
        return None
    if kind == request.LocationHeader:
        return bytes(QUrl(value).toEncoded())
    if kind in (request.LastModifiedHeader, request.IfModifiedSinceHeader) and isinstance(value, QDateTime):
        return format_datetime(value.toPyDateTime().astimezone(), usegmt=False).encode("ascii")
    if kind in (request.CookieHeader, request.SetCookieHeader):
        from .cookies import QNetworkCookie

        form = QNetworkCookie.Full if kind == request.SetCookieHeader else QNetworkCookie.NameAndValueOnly
        return (b", " if form else b"; ").join(bytes(cookie.toRawForm(form)) for cookie in value)
    if kind in (request.IfMatchHeader, request.IfNoneMatchHeader) and isinstance(value, (list, tuple)):
        return b", ".join(item.encode("latin-1") if isinstance(item, str) else bytes(item) for item in value)
    if isinstance(value, (str, int)):
        return str(value).encode("latin-1")
    return bytes(value)


def _decode_header(kind, values):
    request = QNetworkRequest
    value = b", ".join(values)
    if kind in (request.ContentLengthHeader, request.LastModifiedHeader, request.IfModifiedSinceHeader):
        try:
            return (int(value) if kind == request.ContentLengthHeader else
                    QDateTime(parsedate_to_datetime(value.decode("ascii"))))
        except (TypeError, ValueError, OverflowError):
            return None
    if kind == request.LocationHeader:
        return QUrl.fromEncoded(value)
    if kind in (request.CookieHeader, request.SetCookieHeader):
        from .cookies import QNetworkCookie

        return [cookie for field in values for part in (
                    field.split(b";") if kind == request.CookieHeader else (field,))
                for cookie in QNetworkCookie.parseCookies(part)]
    return value.decode("latin-1")


class QNetworkProxy(_Headers):
    """Settings for connecting directly or through an HTTP proxy."""

    class ProxyType(IntEnum):
        """Network proxy types."""

        DefaultProxy = 0
        Socks5Proxy = 1
        NoProxy = 2
        HttpProxy = 3
        HttpCachingProxy = 4
        FtpCachingProxy = 5

    class Capability(IntFlag):
        """Operations a proxy can advertise."""

        TunnelingCapability = 1
        ListeningCapability = 2
        UdpTunnelingCapability = 4
        CachingCapability = 8
        HostNameLookupCapability = 16
        SctpTunnelingCapability = 32
        SctpListeningCapability = 64

    Capabilities = Capability
    locals().update(ProxyType.__members__)
    locals().update(Capability.__members__)
    _application_proxy = None

    def __init__(self, type=DefaultProxy, hostName="", port=0, user="", password=""):
        super().__init__()
        if isinstance(type, QNetworkProxy):
            self.__dict__.update(type.__dict__)
            self._headers = list(type._headers)
        else:
            self.setType(type)
            self._host, self._port, self._user, self._password = hostName, int(port), user, password

    def type(self):
        """Return the configured proxy type."""
        return self._type

    def setType(self, type):
        """Select a proxy type and its default capabilities."""
        self._type = self.ProxyType(type)
        defaults = {
            self.HttpProxy: self.TunnelingCapability | self.CachingCapability | self.HostNameLookupCapability,
            self.HttpCachingProxy: self.CachingCapability | self.HostNameLookupCapability,
            self.NoProxy: self.TunnelingCapability | self.ListeningCapability | self.UdpTunnelingCapability,
        }
        self._capabilities = defaults.get(self._type, self.Capability(0))

    def capabilities(self):
        """Return the proxy's declared capabilities."""
        return self._capabilities

    def setCapabilities(self, capabilities):
        """Set the proxy's declared capabilities."""
        self._capabilities = self.Capability(capabilities)

    def hostName(self):
        """Return the network address of the proxy."""
        return self._host

    def setHostName(self, hostName):
        """Set the proxy hostname."""
        self._host = str(hostName)

    def port(self):
        """Return the proxy port."""
        return self._port

    def setPort(self, port):
        """Set the proxy port."""
        self._port = int(port)

    def user(self):
        """Return the proxy login name."""
        return self._user

    def setUser(self, userName):
        """Set the proxy login name."""
        self._user = str(userName)

    def password(self):
        """Return the proxy password."""
        return self._password

    def setPassword(self, password):
        """Set the proxy password."""
        self._password = str(password)

    def isCachingProxy(self):
        """Return whether this proxy advertises HTTP caching."""
        return bool(self._capabilities & self.CachingCapability)

    def isTransparentProxy(self):
        """Return whether the proxy can make tunneled connections."""
        return bool(self._capabilities & self.TunnelingCapability)

    @classmethod
    def applicationProxy(cls):
        """Return the application-wide proxy preference."""
        return cls(cls._application_proxy) if cls._application_proxy is not None else cls(cls.NoProxy)

    @classmethod
    def setApplicationProxy(cls, networkProxy):
        """Set the fallback application-wide proxy."""
        cls._application_proxy = cls(networkProxy)

    def swap(self, other):
        """Exchange proxy settings."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__

    def __eq__(self, other):
        if not isinstance(other, QNetworkProxy):
            return NotImplemented
        return self.__dict__ == other.__dict__


class QAuthenticator:
    """Credentials passed to an HTTP authentication callback."""

    def __init__(self, other=None):
        self._user = self._password = self._realm = ""
        self._options = {}
        self._null = True
        if isinstance(other, QAuthenticator):
            self.__dict__.update(other.__dict__)
            self._options = dict(other._options)

    def isNull(self):
        """Return whether there are any supplied credentials or options."""
        return self._null

    def user(self):
        """Return the user name."""
        return self._user

    def setUser(self, user):
        """Supply a user name for the authentication attempt."""
        self._user, self._null = str(user), False

    def password(self):
        """Return the supplied password."""
        return self._password

    def setPassword(self, password):
        """Supply a password for the authentication attempt."""
        self._password, self._null = str(password), False

    def realm(self):
        """Return the server's authentication realm."""
        return self._realm

    def option(self, opt):
        """Return one stored option."""
        return self._options.get(opt)

    def options(self):
        """Return a copy of the stored options."""
        return dict(self._options)

    def setOption(self, opt, value):
        """Store an authentication option."""
        self._options[opt] = value
        self._null = False


class QHttpPart(_Headers):
    """One part of a multipart HTTP request body."""

    def __init__(self, other=None):
        super().__init__()
        self._body = b""
        self._device = None
        if isinstance(other, QHttpPart):
            self._headers, self._body, self._device = list(other._headers), other._body, other._device

    def setBody(self, body):
        """Use in-memory bytes for the part body."""
        self._body, self._device = bytes(body), None

    def setBodyDevice(self, device):
        """Use an open I/O device as the source of the part body."""
        self._device = device

    def swap(self, other):
        """Exchange the two parts."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__


class QHttpMultiPart(QObject):
    """A multipart HTTP entity with a generated or application-chosen boundary."""

    class ContentType(IntEnum):
        """Multipart subtypes used in Content-Type."""

        MixedType = 0
        RelatedType = 1
        FormDataType = 2
        AlternativeType = 3

    locals().update(ContentType.__members__)

    def __init__(self, contentType=MixedType, parent=None):
        if isinstance(contentType, QObject):
            parent, contentType = contentType, self.MixedType
        super().__init__(parent)
        self._type = self.ContentType(contentType)
        self._boundary = b"kestrelui-" + secrets.token_hex(16).encode("ascii")
        self._parts = []

    def append(self, part):
        """Append a copy of a part to the multipart entity."""
        self._parts.append(QHttpPart(part))

    def boundary(self):
        """Return the boundary used to delimit parts."""
        return _bytearray(self._boundary)

    def setBoundary(self, boundary):
        """Set the boundary used to delimit parts."""
        self._boundary = bytes(boundary)

    def setContentType(self, contentType):
        """Select the multipart subtype."""
        self._type = self.ContentType(contentType)

    def _form(self):
        subtype = (b"mixed", b"related", b"form-data", b"alternative")[self._type]
        if not self._boundary or any(char in self._boundary for char in (b'"', b"\r", b"\n", b"\0")):
            raise ValueError("Invalid multipart boundary")
        return b"multipart/" + subtype + b'; boundary="' + self._boundary + b'"', b"--" + self._boundary


def _wire_headers(headers):
    import re

    lines = []
    for key, value in headers:
        if not re.fullmatch(rb"[!#$%&'*+.^_`|~0-9A-Za-z-]+", key) or any(
                char in value for char in (b"\r", b"\n", b"\0")):
            raise ValueError("Invalid HTTP header")
        lines.append(key + b": " + value + b"\r\n")
    return b"".join(lines)
