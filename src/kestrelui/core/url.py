"""URI references and ordered URL query parameters."""

from enum import IntEnum, IntFlag
from ipaddress import IPv6Address
import os
from os import path as _path
from pathlib import Path
import re
from urllib.parse import quote, unquote

from .bytearray import QByteArray


_UNRESERVED = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"
_HEX = re.compile(r"%([0-9a-fA-F]{2})")
_BAD_PERCENT = re.compile(r"%(?![0-9a-fA-F]{2})")
_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*")
_REFERENCE = re.compile(r"(?:(?P<scheme>[A-Za-z][A-Za-z0-9+.-]*):)?(?://(?P<authority>[^/?#]*))?"
                        r"(?P<path>[^?#]*)(?:\?(?P<query>[^#]*))?(?:#(?P<fragment>.*))?\Z", re.S)
_SUBDELIMS = "!$&'()*+,;="
_PATH_SAFE = _SUBDELIMS + ":@/"
_QUERY_SAFE = _PATH_SAFE + "?"
_QUERY_ITEM_SAFE = _QUERY_SAFE.replace("&", "").replace("=", "")


def _encode(text, safe, decoded=False):
    if decoded or _BAD_PERCENT.search(text):
        return quote(text, safe=safe)

    def normalize(match):
        char = chr(int(match[1], 16))
        return char if char in _UNRESERVED else match[0].upper()

    return quote(_HEX.sub(normalize, text), safe=safe + "%")


def _remove_dots(path):
    """Follow RFC 3986 section 5.2.4 while retaining empty path segments."""
    out = []
    while path:
        if path.startswith(("../", "./")):
            path = path[path.index("/") + 1:]
        elif path.startswith("/./") or path == "/.":
            path = path[2:] or "/"
        elif path.startswith("/../") or path == "/..":
            path = path[3:] or "/"
            if out:
                out.pop()
        elif path in (".", ".."):
            break
        else:
            split = path.find("/", 1 if path.startswith("/") else 0)
            if split < 0:
                out.append(path)
                break
            out.append(path[:split])
            path = path[split:]
    return "".join(out)


class QUrl:
    """A URL or relative URI reference with mutable components.

    Keep the URL unchanged while using it as a dictionary key or set member.
    """

    class ParsingMode(IntEnum):
        """Control how percent escapes and malformed input are interpreted."""

        TolerantMode = 0
        StrictMode = 1
        DecodedMode = 2

    class UrlFormattingOption(IntFlag):
        """Select components to omit or normalize on output."""

        None_ = 0
        RemoveScheme = 0x1
        RemovePassword = 0x2
        RemoveUserInfo = 0x6
        RemovePort = 0x8
        RemoveAuthority = 0x1E
        RemovePath = 0x20
        RemoveQuery = 0x40
        RemoveFragment = 0x80
        PreferLocalFile = 0x200
        StripTrailingSlash = 0x400
        RemoveFilename = 0x800
        NormalizePathSegments = 0x1000

    class ComponentFormattingOption(IntFlag):
        """Control representation of spaces, Unicode and reserved characters."""

        PrettyDecoded = 0
        EncodeSpaces = 0x100000
        EncodeUnicode = 0x200000
        EncodeDelimiters = 0xC00000
        EncodeReserved = 0x1000000
        DecodeReserved = 0x2000000
        FullyEncoded = 0x1F00000
        FullyDecoded = 0x7F00000

    class UserInputResolutionOption(IntFlag):
        """Control interpretation of user-entered paths."""

        DefaultResolution = 0
        AssumeLocalFile = 1

    ComponentFormattingOptions = ComponentFormattingOption
    FormattingOptions = UrlFormattingOption
    UserInputResolutionOptions = UserInputResolutionOption

    def __init__(self, url="", mode=ParsingMode.TolerantMode):
        self.clear()
        if isinstance(url, QUrl):
            self.__dict__.update(url.__dict__)
            self._errors = url._errors.copy()
        elif url:
            self.setUrl(url, mode)

    def clear(self):
        """Reset all components."""
        self._scheme = ""
        self._user = self._password = self._host = None
        self._port = -1
        self._path = ""
        self._query = self._fragment = None
        self._errors = {}

    def setUrl(self, url, mode=ParsingMode.TolerantMode):
        """Parse a new URL using the requested parsing mode."""
        if not isinstance(url, str):
            raise TypeError("URL must be a string")
        if mode == self.DecodedMode:
            raise ValueError("DecodedMode applies to individual components")
        self.clear()
        if not url:
            return
        match = _REFERENCE.fullmatch(url)
        self._scheme = (match["scheme"] or "").lower()
        if mode == self.StrictMode and re.search(r"[\x00-\x20\x7f<>\"{}|\\^`]", url):
            self._errors["url"] = "invalid character in URL"
        if match["authority"] is not None:
            self.setAuthority(match["authority"], mode)
        self.setPath(match["path"], mode)
        self.setQuery(match["query"], mode)
        self.setFragment(match["fragment"], mode)

    def _set_component(self, name, text, safe, mode):
        self._errors.pop(name, None)
        if text is not None:
            if mode == self.StrictMode and (_BAD_PERCENT.search(text) or re.search(r"[\x00-\x20\x7f<>\"{}|\\^`]", text)):
                self._errors[name] = f"invalid {name}"
            text = _encode(text, safe, mode == self.DecodedMode)
        setattr(self, "_" + name, text)

    def _set_authority_present(self):
        self._host = self._host or ""

    def scheme(self):
        """Return the lowercased scheme."""
        return self._scheme

    def setScheme(self, scheme):
        """Set the scheme without its trailing colon."""
        self._errors.pop("scheme", None)
        if scheme and not _SCHEME.fullmatch(scheme):
            self._errors["scheme"] = "invalid scheme"
        self._scheme = scheme.lower() if scheme else ""

    def userName(self, options=ComponentFormattingOption.FullyDecoded):
        """Return the username in the selected representation."""
        return _format(self._user, options)

    def setUserName(self, userName, mode=ParsingMode.DecodedMode):
        """Set or clear the user name."""
        self._set_component("user", userName, _SUBDELIMS, mode)
        if userName is not None:
            self._set_authority_present()

    def password(self, options=ComponentFormattingOption.FullyDecoded):
        """Return the password in the selected representation."""
        return _format(self._password, options)

    def setPassword(self, password, mode=ParsingMode.DecodedMode):
        """Set or clear the password."""
        self._set_component("password", password, _SUBDELIMS + ":", mode)
        if password is not None:
            self._set_authority_present()
            self._user = self._user or ""

    def userInfo(self, options=ComponentFormattingOption.PrettyDecoded):
        """Return the combined user name and password."""
        result = _format(self._user, options)
        if self._password is not None:
            result += ":" + _format(self._password, options)
        return result

    def setUserInfo(self, userInfo, mode=ParsingMode.TolerantMode):
        """Set combined username and password from a URL authority."""
        user, colon, password = (userInfo or "").partition(":")
        self.setUserName(user if userInfo is not None else None, mode)
        self.setPassword(password if colon else None, mode)

    def host(self, options=ComponentFormattingOption.FullyDecoded):
        """Return the hostname, or an IPv6 address without brackets."""
        host = self._host or ""
        if ":" in host or options & self.EncodeUnicode and not _fully_decoded(options):
            return host
        try:
            return host.encode("ascii").decode("idna")
        except UnicodeError:
            return host

    def setHost(self, host, mode=ParsingMode.DecodedMode):
        """Set a domain name or IP address."""
        self._errors.pop("host", None)
        if host is None:
            self._host = None if self._user is None and self._port < 0 else ""
            return
        original = host
        host = unquote(host) if mode != self.DecodedMode else host
        try:
            if ":" in host:
                if host.startswith("[") and host.endswith("]"):
                    host = host[1:-1]
                host = str(IPv6Address(host))
            else:
                host = host.encode("idna").decode("ascii").lower()
                if re.search(r"[^a-z0-9_.-]", host):
                    raise ValueError("invalid domain")
            self._host = host
        except (UnicodeError, ValueError):
            self._host = original
            self._errors["host"] = "invalid host"

    def port(self, defaultPort=-1):
        """Return the port or the supplied default."""
        return self._port if self._port >= 0 else defaultPort

    def setPort(self, port):
        """Set the port, with -1 clearing it."""
        self._errors.pop("port", None)
        if not -1 <= port <= 65535:
            self._errors["port"] = "invalid port"
            self._port = -1
        else:
            self._port = port
            if port >= 0:
                self._set_authority_present()

    def authority(self, options=ComponentFormattingOption.PrettyDecoded):
        """Return the combined authentication, host and port."""
        user = self.userInfo(options) + "@" if self._user is not None else ""
        host = self.host(options)
        if ":" in host:
            if options & self.EncodeReserved:
                host = host.replace("%", "%25")
            host = f"[{host}]"
        return user + host + (f":{self._port}" if self._port >= 0 else "")

    def setAuthority(self, authority, mode=ParsingMode.TolerantMode):
        """Parse a combined authority string."""
        self.setUserInfo(None, mode)
        self.setPort(-1)
        if authority is None:
            self.setHost(None)
            return
        user, at, hostport = authority.rpartition("@")
        if at:
            self.setUserInfo(user, mode)
        if hostport.startswith("["):
            close = hostport.find("]")
            host, tail = hostport[:close + 1], hostport[close + 1:]
            port = tail[1:] if tail.startswith(":") else tail
            if close < 0 or tail and not tail.startswith(":"):
                self.setHost(authority)
                self._errors["host"] = "invalid IP literal"
                return
        else:
            host, _, port = hostport.partition(":")
        self.setHost(host, mode)
        if port:
            if re.fullmatch(r"[0-9]{1,5}", port):
                self.setPort(int(port))
            else:
                self._errors["port"] = "invalid port"

    def path(self, options=ComponentFormattingOption.FullyDecoded):
        """Return the URL path."""
        return _format(self._path, options)

    def setPath(self, path, mode=ParsingMode.DecodedMode):
        """Set the URL path."""
        self._set_component("path", path or "", _PATH_SAFE, mode)

    def hasQuery(self):
        """Return whether the query delimiter is present."""
        return self._query is not None

    def query(self, options=ComponentFormattingOption.PrettyDecoded):
        """Return the query text without its delimiter."""
        return _format(self._query, options)

    def setQuery(self, query, mode=ParsingMode.TolerantMode):
        """Set a query string or QUrlQuery, or clear the query with None."""
        if isinstance(query, QUrlQuery):
            query = query.toString(self.FullyEncoded)
        self._set_component("query", query, _QUERY_SAFE, mode)

    def hasFragment(self):
        """Return whether the fragment delimiter is present."""
        return self._fragment is not None

    def fragment(self, options=ComponentFormattingOption.PrettyDecoded):
        """Return the fragment text without its delimiter."""
        return _format(self._fragment, options)

    def setFragment(self, fragment, mode=ParsingMode.TolerantMode):
        """Set or clear the fragment."""
        self._set_component("fragment", fragment, _QUERY_SAFE, mode)

    def isValid(self):
        """Return whether this reference has a valid component structure."""
        return not self.isEmpty() and not self.errorString()

    def errorString(self):
        """Return an explanation of the first invalid component."""
        if self._errors:
            return next(iter(self._errors.values()))
        if self._host is not None and self._path and not self._path.startswith("/"):
            return "an authority requires an absolute path"
        if self._host is None and self._path.startswith("//"):
            return "a path without authority cannot begin with two slashes"
        if not self._scheme and self._host is None and ":" in self._path.split("/", 1)[0]:
            return "a relative path cannot contain a colon in its first segment"
        return ""

    def isEmpty(self):
        """Return whether all URI components are absent."""
        return not self._scheme and self._host is None and not self._path and self._query is None and self._fragment is None

    def isRelative(self):
        """Return whether the URL has no scheme."""
        return not self._scheme

    def isLocalFile(self):
        """Return whether the URL uses the file scheme."""
        return self._scheme == "file"

    @staticmethod
    def fromLocalFile(localfile):
        """Construct a file URL, accepting drive paths and UNC paths on any host."""
        path = os.fspath(localfile)
        result = QUrl()
        if not path:
            return result
        if re.match(r"^[A-Za-z]:[/\\]", path) or path.startswith(("\\\\", "//")) or _path.sep == "\\":
            path = path.replace("\\", "/")
            if path[:8].upper() == "//?/UNC/":
                path = "//" + path[8:]
            elif re.match(r"^//\?/[A-Za-z]:/", path):
                path = path[4:]
        result.setScheme("file")
        if path.startswith("//") and not path.startswith("///"):
            host, sep, rest = path[2:].partition("/")
            result.setHost(host)
            path = sep + rest
        elif re.match(r"^[A-Za-z]:/", path):
            result.setHost("")
            path = "/" + path
        elif path.startswith("/"):
            result.setHost("")
        result.setPath(path)
        return result

    def toLocalFile(self):
        """Return a decoded forward-slash file path, including drive or UNC prefix."""
        if not self.isLocalFile():
            return ""
        path = self.path()
        host = self.host()
        if host and host != "localhost":
            return "//" + host + path
        return path[1:] if re.match(r"^/[A-Za-z]:/", path) else path

    @staticmethod
    def fromUserInput(userInput, workingDirectory="", options=UserInputResolutionOption.DefaultResolution):
        """Interpret an entered web address or local filesystem path."""
        text = userInput.strip()
        if not text:
            return QUrl()
        if text.startswith(("/", "\\\\")) or re.match(r"^[A-Za-z]:[/\\]", text):
            return QUrl.fromLocalFile(text)
        explicit = _SCHEME.match(text)
        if explicit and text[explicit.end():].startswith(":") and not re.match(r":[0-9]+(?:[/?#]|$)", text[explicit.end():]):
            return QUrl(text)
        path = Path(workingDirectory or os.curdir) / os.path.expanduser(text)
        if text.startswith(("./", "../", "~/")) or options & QUrl.AssumeLocalFile or path.exists():
            return QUrl.fromLocalFile(os.path.abspath(path))
        return QUrl(("ftp://" if text.lower().startswith("ftp.") else "http://") + text)

    def resolved(self, relative):
        """Resolve a URI reference by RFC 3986 section 5.2."""
        ref = QUrl(relative)
        if ref._scheme:
            ref._path = _remove_dots(ref._path)
            return ref
        result = QUrl(ref)
        result._scheme = self._scheme
        if ref._host is None:
            result._user, result._password, result._host, result._port = (
                self._user, self._password, self._host, self._port)
            if not ref._path:
                result._path = self._path
                if ref._query is None:
                    result._query = self._query
                return result
            if not ref._path.startswith("/"):
                prefix, sep, _ = self._path.rpartition("/")
                result._path = (prefix + sep or ("/" if self._host is not None else "")) + ref._path
        result._path = _remove_dots(result._path)
        return result

    def adjusted(self, options):
        """Copy the URL while removing or normalizing selected components."""
        result = QUrl(self)
        if options & self.RemoveScheme:
            result.setScheme("")
        if options & self.RemoveAuthority == self.RemoveAuthority:
            result.setAuthority(None)
        else:
            if options & self.RemoveUserInfo == self.RemoveUserInfo:
                result.setUserInfo(None)
            elif options & self.RemovePassword:
                result.setPassword(None)
            if options & self.RemovePort:
                result.setPort(-1)
        if options & self.RemovePath:
            result.setPath("")
        else:
            if options & self.NormalizePathSegments:
                result._path = _remove_dots(result._path)
            if options & self.RemoveFilename:
                prefix, sep, _ = result._path.rpartition("/")
                result._path = prefix + sep
            if options & self.StripTrailingSlash:
                result._path = result._path.rstrip("/") or ("/" if result._path else "")
        if options & self.RemoveQuery:
            result.setQuery(None)
        if options & self.RemoveFragment:
            result.setFragment(None)
        return result

    def matches(self, url, options):
        """Compare after applying the specified adjustments to both URLs."""
        return self.adjusted(options) == QUrl(url).adjusted(options)

    def fileName(self, options=ComponentFormattingOption.FullyDecoded):
        """Return the last slash-delimited path component."""
        return _format(self._path.rsplit("/", 1)[-1], options)

    def toString(self, options=ComponentFormattingOption.PrettyDecoded):
        """Serialize the URL in the requested form."""
        url = self.adjusted(options) if int(options) & 0xFFFF else self
        if url.errorString():
            return ""
        if options & self.PreferLocalFile and not options & self.EncodeUnicode and url.isLocalFile() and not url.hasQuery() and not url.hasFragment():
            return url.toLocalFile()
        if _fully_decoded(options):
            options = self.PrettyDecoded
        prefix = f"{url._scheme}:" if url._scheme else ""
        if url._host is not None:
            prefix += "//" + url.authority(options)
        text = prefix + _format(url._path, options)
        if url._query is not None:
            text += "?" + url.query(options)
        if url._fragment is not None:
            text += "#" + url.fragment(options)
        return text

    url = toString

    def toDisplayString(self, options=ComponentFormattingOption.PrettyDecoded):
        """Serialize without including the password."""
        return self.toString(int(options) | int(self.RemovePassword))

    def toEncoded(self, options=ComponentFormattingOption.FullyEncoded):
        """Serialize as an ASCII byte array."""
        return QByteArray(self.toString((int(options) & 0xFFFF) | int(self.FullyEncoded)).encode("ascii"))

    @staticmethod
    def fromEncoded(input, mode=ParsingMode.TolerantMode):
        """Parse an encoded byte array."""
        return QUrl(bytes(input).decode("utf-8", errors="replace"), mode)

    @staticmethod
    def toPercentEncoding(input, exclude=b"", include=b""):
        """Encode UTF-8 text as percent-escaped bytes."""
        return QByteArray(input.encode()).toPercentEncoding(exclude, include)

    @staticmethod
    def fromPercentEncoding(input):
        """Decode percent-escaped UTF-8 bytes."""
        return bytes(QByteArray.fromPercentEncoding(input)).decode("utf-8", errors="replace")

    @staticmethod
    def fromAce(domain):
        """Decode an ASCII-compatible domain name into Unicode."""
        try:
            return bytes(domain).decode("idna")
        except UnicodeError:
            return ""

    @staticmethod
    def toAce(domain):
        """Encode a Unicode domain as a lowercase ASCII-compatible domain."""
        if not domain:
            return QByteArray()
        try:
            encoded = domain.encode("idna").lower()
        except UnicodeError:
            return QByteArray()
        return QByteArray(encoded) if re.fullmatch(rb"[a-z0-9_.-]+", encoded) else QByteArray()

    @staticmethod
    def fromStringList(urls, mode=ParsingMode.TolerantMode):
        """Parse a URL for each string, preserving the order of the input."""
        return [QUrl(url, mode) for url in urls]

    @staticmethod
    def toStringList(urls, options=ComponentFormattingOption.PrettyDecoded):
        """Format each URL with the same formatting options."""
        return [url.toString(options) for url in urls]

    def isParentOf(self, url):
        """Test whether both URLs share an authority and the path contains the other."""
        if self._key()[:5] != url._key()[:5]:
            return False
        return url._path != self._path and url._path.startswith(self._path.rstrip("/") + "/")

    def swap(self, other):
        """Exchange the URL components and parse state of both values."""
        for name in ("_scheme", "_user", "_password", "_host", "_port", "_path",
                     "_query", "_fragment", "_errors"):
            first, second = getattr(self, name), getattr(other, name)
            setattr(self, name, second)
            setattr(other, name, first)

    def __str__(self):
        return self.toString()

    def __repr__(self):
        return f"kestrelui.QtCore.QUrl({self.toString()!r})"

    def _key(self):
        return self._scheme, self._user, self._password, self._host, self._port, self._path, self._query, self._fragment

    def __eq__(self, other):
        if not isinstance(other, QUrl):
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self):
        return hash(self._key())


for _enum in (QUrl.ParsingMode, QUrl.UrlFormattingOption, QUrl.ComponentFormattingOption, QUrl.UserInputResolutionOption):
    for _name, _member in _enum.__members__.items():
        setattr(QUrl, _name, _member)
del _enum, _name, _member


def _fully_decoded(options):
    return int(options) & 0x4000000


def _format(encoded, options):
    text = encoded or ""
    if _fully_decoded(options):
        return unquote(text)
    if not options & QUrl.EncodeUnicode:
        def decode_utf8(match):
            return unquote(match[0], errors="strict")

        def safe_utf8(match):
            try:
                return decode_utf8(match)
            except UnicodeError:
                return match[0]

        text = re.sub(r"(?:%[89A-F][0-9A-F])+", safe_utf8, text)
    if not options & QUrl.EncodeSpaces:
        text = text.replace("%20", " ")
    if options & QUrl.DecodeReserved:
        text = _HEX.sub(lambda m: chr(int(m[1], 16)) if chr(int(m[1], 16)) in '<>"{}|\\^`' else m[0], text)
    return text


class QUrlQuery:
    """An ordered list of query fields, preserving duplicates and empty values."""

    def __init__(self, query=None):
        self._pair_delimiter, self._value_delimiter = "&", "="
        self._items = []
        if isinstance(query, QUrlQuery):
            self._pair_delimiter, self._value_delimiter = query._pair_delimiter, query._value_delimiter
            self._items = query._items.copy()
        elif query is not None:
            self.setQuery(query.query(QUrl.FullyEncoded) if isinstance(query, QUrl) else query)

    def setQueryDelimiters(self, valueDelimiter, pairDelimiter):
        """Set the single characters used to serialize and parse query fields."""
        if len(valueDelimiter) != 1 or len(pairDelimiter) != 1 or valueDelimiter == pairDelimiter:
            raise ValueError("query delimiters must be distinct single characters")
        old = self._items
        self._value_delimiter, self._pair_delimiter = valueDelimiter, pairDelimiter
        self._items = [(self._encode(key), self._encode(value) if value is not None else None)
                       for key, value in old]

    def queryPairDelimiter(self):
        """Return the delimiter between fields."""
        return self._pair_delimiter

    def queryValueDelimiter(self):
        """Return the delimiter between a key and value."""
        return self._value_delimiter

    def _encode(self, value):
        safe = _QUERY_ITEM_SAFE + "&="
        safe = safe.replace(self._pair_delimiter, "").replace(self._value_delimiter, "")
        return _encode(value, safe)

    def setQuery(self, query):
        """Replace fields by parsing an encoded query string."""
        self._items = []
        if query:
            for field in query.split(self._pair_delimiter):
                key, sep, value = field.partition(self._value_delimiter)
                self.addQueryItem(key, value if sep else None)

    def query(self, options=QUrl.PrettyDecoded):
        """Serialize the fields as query text."""
        return self.toString(options)

    def clear(self):
        """Remove all fields."""
        self._items.clear()

    def isEmpty(self):
        """Return whether there are no fields."""
        return not self._items

    def addQueryItem(self, key, value):
        """Append a key and value, accepting percent-encoded components."""
        self._items.append((self._encode(key), self._encode(value) if value is not None else None))

    def queryItemValue(self, key, options=QUrl.PrettyDecoded):
        """Return the value for the first matching key."""
        key = self._encode(key)
        return next((_format(v, options) for k, v in self._items if k == key), "")

    def allQueryItemValues(self, key, options=QUrl.PrettyDecoded):
        """Return all values for the key in query order."""
        key = self._encode(key)
        return [_format(v, options) for k, v in self._items if k == key]

    def hasQueryItem(self, key):
        """Return whether the key is present."""
        key = self._encode(key)
        return any(k == key for k, _ in self._items)

    def removeQueryItem(self, key):
        """Remove only the first field with this key."""
        key = self._encode(key)
        for i, (field, _) in enumerate(self._items):
            if field == key:
                del self._items[i]
                break

    def removeAllQueryItems(self, key):
        """Remove every field with this key."""
        key = self._encode(key)
        self._items = [(k, v) for k, v in self._items if k != key]

    def queryItems(self, options=QUrl.PrettyDecoded):
        """Return the ordered list of key and value pairs."""
        return [(_format(k, options), _format(v, options)) for k, v in self._items]

    def setQueryItems(self, query):
        """Replace the fields from a sequence of key and value pairs."""
        result = QUrlQuery(self)
        result.clear()
        for key, value in query:
            result.addQueryItem(key, value)
        self._items = result._items

    def toString(self, options=QUrl.PrettyDecoded):
        """Serialize all fields without a leading question mark."""
        return self._pair_delimiter.join(_format(k, options) +
                                         (self._value_delimiter + _format(v, options) if v is not None else "")
                                         for k, v in self._items)

    def __eq__(self, other):
        if not isinstance(other, QUrlQuery):
            return NotImplemented
        return (self._items, self._pair_delimiter, self._value_delimiter) == (
            other._items, other._pair_delimiter, other._value_delimiter)
