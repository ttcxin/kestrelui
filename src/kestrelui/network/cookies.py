"""HTTP cookies and an in-memory cookie jar."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import ipaddress
import re

from ..core import QDateTime, QObject, QUrl
from ..core._compat_bytes import _bytearray
from enum import IntEnum


class QNetworkCookie:
    """A single HTTP cookie and its scope and lifetime attributes."""

    class RawForm(IntEnum):
        """The attributes included in a serialized cookie."""

        NameAndValueOnly = 0
        Full = 1

    locals().update(RawForm.__members__)

    def __init__(self, name=b"", value=b""):
        if isinstance(name, QNetworkCookie):
            self.__dict__.update(name.__dict__)
            return
        self._name, self._value = bytes(name), bytes(value)
        self._domain = self._path = ""
        self._secure = self._http_only = False
        self._expiration = QDateTime()
        self._host_only = True

    def name(self):
        """Return the cookie name."""
        return _bytearray(self._name)

    def setName(self, name):
        """Set the cookie name."""
        self._name = bytes(name)

    def value(self):
        """Return the cookie value."""
        return _bytearray(self._value)

    def setValue(self, value):
        """Set the cookie value."""
        self._value = bytes(value)

    def domain(self):
        """Return the cookie domain."""
        return self._domain

    def setDomain(self, domain):
        """Set the cookie domain and its subdomain matching preference."""
        self._domain = str(domain).lower()
        self._host_only = not self._domain.startswith(".")

    def path(self):
        """Return the cookie path."""
        return self._path

    def setPath(self, path):
        """Set the cookie path."""
        self._path = str(path)

    def isSecure(self):
        """Return whether the cookie is restricted to HTTPS."""
        return self._secure

    def setSecure(self, enable):
        """Restrict the cookie to HTTPS when enabled."""
        self._secure = bool(enable)

    def isHttpOnly(self):
        """Return the HttpOnly flag."""
        return self._http_only

    def setHttpOnly(self, enable):
        """Set the HttpOnly flag."""
        self._http_only = bool(enable)

    def expirationDate(self):
        """Return the expiration time or an invalid date for a session cookie."""
        return QDateTime(self._expiration)

    def setExpirationDate(self, date):
        """Set the expiration time."""
        self._expiration = QDateTime(date)

    def isSessionCookie(self):
        """Return whether no explicit expiration is set."""
        return not self._expiration.isValid()

    def hasSameIdentifier(self, other):
        """Compare cookie names and their domain and path scopes."""
        return (self._name, self._domain, self._path) == (other._name, other._domain, other._path)

    def normalize(self, url):
        """Fill in missing host and path from the originating URL."""
        url = QUrl(url)
        if not self._domain:
            self._domain, self._host_only = url.host().lower(), True
        if not self._path.startswith("/"):
            self._path = url.path().rpartition("/")[0] or "/"

    def toRawForm(self, form=Full):
        """Serialize the cookie as a Cookie or Set-Cookie field value."""
        if not self._name:
            return _bytearray()
        fields = [self._name + b"=" + self._value]
        if form == self.Full:
            if self._secure:
                fields.append(b"secure")
            if self._http_only:
                fields.append(b"HttpOnly")
            if self._expiration.isValid():
                date = self._expiration.toPyDateTime().astimezone(timezone.utc)
                fields.append(b"expires=" + date.strftime("%a, %d-%b-%Y %H:%M:%S GMT").encode("ascii"))
            if self._domain:
                fields.append(b"domain=" + self._domain.encode("idna"))
            if self._path:
                fields.append(b"path=" + self._path.encode("utf-8"))
        return _bytearray(b"; ".join(fields))

    @staticmethod
    def parseCookies(cookieString):
        """Parse Set-Cookie fields and their standard attributes."""
        result = []
        for line in bytes(cookieString).splitlines():
            for raw in re.split(rb",(?=\s*[^;,=\s]+=)", line):
                pair, *attributes = raw.split(b";")
                name, equals, value = pair.strip().partition(b"=")
                if not equals or not re.fullmatch(rb"[^\x00-\x20\x7f()<>@,;:\\\"/\[\]?={}]+", name):
                    continue
                cookie = QNetworkCookie(name, value.strip())
                max_age = None
                for attribute in attributes:
                    key, _, val = attribute.strip().partition(b"=")
                    text = val.decode("latin-1")
                    key = key.lower()
                    if key == b"domain" and text:
                        cookie.setDomain("." + text.lstrip("."))
                    elif key == b"path":
                        cookie.setPath(text)
                    elif key == b"secure":
                        cookie.setSecure(True)
                    elif key == b"httponly":
                        cookie.setHttpOnly(True)
                    elif key == b"max-age":
                        try:
                            max_age = int(text)
                        except ValueError:
                            pass
                    elif key == b"expires":
                        try:
                            cookie._expiration = QDateTime(parsedate_to_datetime(text))
                        except (TypeError, ValueError, OverflowError):
                            pass
                if max_age is not None:
                    when = min(253402300799, int(datetime.now(timezone.utc).timestamp()) + max_age) if max_age > 0 else 0
                    cookie._expiration = QDateTime.fromSecsSinceEpoch(when)
                result.append(cookie)
        return result

    def swap(self, other):
        """Exchange the contents of two cookies."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__

    def __eq__(self, other):
        if not isinstance(other, QNetworkCookie):
            return NotImplemented
        return self.__dict__ == other.__dict__


def _domain_matches(host, domain):
    candidate = domain.lstrip(".")
    if host == candidate:
        return True
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        return "." in candidate and host.endswith("." + candidate)


def _expired(cookie):
    return cookie._expiration.isValid() and cookie._expiration.toSecsSinceEpoch() <= datetime.now(timezone.utc).timestamp()


class QNetworkCookieJar(QObject):
    """Store and select cookies by URL, path, and transport security."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cookies = []

    def allCookies(self):
        """Return copies of the stored cookies."""
        return [QNetworkCookie(cookie) for cookie in self._cookies]

    def setAllCookies(self, cookieList):
        """Replace the current store."""
        self._cookies = [QNetworkCookie(cookie) for cookie in cookieList]

    def cookiesForUrl(self, url):
        """Return current cookies eligible for this URL, longest path first."""
        url = QUrl(url)
        host, path = url.host().lower(), url.path() or "/"
        self._cookies[:] = [cookie for cookie in self._cookies if not _expired(cookie)]
        matches = []
        for cookie in self._cookies:
            if cookie._secure and url.scheme().lower() != "https":
                continue
            domain_match = host == cookie._domain if cookie._host_only else _domain_matches(host, cookie._domain)
            path_match = path == cookie._path or path.startswith(cookie._path if cookie._path.endswith("/") else cookie._path + "/")
            if domain_match and path_match:
                matches.append(QNetworkCookie(cookie))
        return sorted(matches, key=lambda cookie: -len(cookie._path))

    def validateCookie(self, cookie, url):
        """Check that the issuing URL may set this domain and security scope."""
        return (_domain_matches(QUrl(url).host().lower(), cookie._domain) and
                (not cookie._secure or QUrl(url).scheme().lower() == "https"))

    def setCookiesFromUrl(self, cookieList, url):
        """Normalize and store cookies for their issuing URL."""
        inserted = False
        for original in cookieList:
            cookie = QNetworkCookie(original)
            cookie.normalize(url)
            if type(self).validateCookie(self, cookie, url):
                inserted |= type(self).insertCookie(self, cookie)
        return inserted

    def insertCookie(self, cookie):
        """Insert or replace a cookie, applying expiry as deletion."""
        type(self).deleteCookie(self, cookie)
        if _expired(cookie):
            return False
        self._cookies.append(QNetworkCookie(cookie))
        return True

    def updateCookie(self, cookie):
        """Update a cookie if it already exists."""
        return any(stored.hasSameIdentifier(cookie) for stored in self._cookies) and type(self).insertCookie(self, cookie)

    def deleteCookie(self, cookie):
        """Delete the stored cookie with the same identifier."""
        for index, stored in enumerate(self._cookies):
            if stored.hasSameIdentifier(cookie):
                del self._cookies[index]
                return True
        return False
