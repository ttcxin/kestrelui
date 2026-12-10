"""Address, request, certificate and cookie value compatibility."""

from datetime import datetime, timezone
import ipaddress
import socket
import ssl
from threading import get_ident

import pytest

from kestrelui.QtCore import QDateTime, QUrl
from kestrelui import QtNetwork as net


@pytest.mark.parametrize("name,text,protocol", [
    ("Null", "", -1), ("Broadcast", "255.255.255.255", 0), ("LocalHost", "127.0.0.1", 0),
    ("LocalHostIPv6", "::1", 1), ("Any", "0.0.0.0", 2), ("AnyIPv6", "::", 1),
    ("AnyIPv4", "0.0.0.0", 0),
])
def test_special_addresses(name, text, protocol):
    special = getattr(net.QHostAddress, name)
    address = net.QHostAddress(special)
    assert address == special
    assert address.toString() == text
    assert address.protocol() == protocol
    assert address.isNull() == (name == "Null")
    assert net.QHostAddress(address) == address


@pytest.mark.parametrize("address", [
    "0.0.0.0", "0.0.0.1", "10.1.2.3", "100.64.1.3", "127.0.0.1", "127.1.2.3",
    "169.254.1.100", "192.0.2.64", "198.51.100.1", "203.0.113.2", "224.0.0.1",
    "239.255.255.1", "255.255.255.255",
])
def test_ipv4_roundtrip(address):
    value = net.QHostAddress(address)
    number = int(ipaddress.IPv4Address(address))
    assert value.toIPv4Address() == number
    assert net.QHostAddress(number).toString() == address
    assert value.protocol() == net.QAbstractSocket.IPv4Protocol


@pytest.mark.parametrize("text", [
    "::", "::1", "::ffff:192.0.2.1", "::192.0.2.1", "2001:db8::1",
    "2001:db8:1234:5678:9abc:def0:1234:5678", "fe80::1%lo", "ff02::1",
    "fd00:1234::3", "fe80::abc%2", "fec0::1",
])
def test_ipv6_roundtrip(text):
    address = net.QHostAddress(text)
    parsed = ipaddress.IPv6Address(text)
    assert address.protocol() == net.QAbstractSocket.IPv6Protocol
    assert address.toIPv6Address() == parsed.packed
    assert address.scopeId() == (parsed.scope_id or "")
    assert net.QHostAddress(parsed.packed) == address
    assert int(ipaddress.IPv6Address(address.toString())) == int(parsed)


@pytest.mark.parametrize("value", ["", "invalid", "1.2.3.256", "999.1.1.1", "127.0.0.1/32",
                                  "2001::abc::1", "g::1", "::1%", "127.0.0.1 garbage"])
def test_invalid_addresses_clear(value):
    address = net.QHostAddress("127.0.0.1")
    assert not address.setAddress(value)
    assert address.isNull()


@pytest.mark.parametrize("text,result,length", [
    ("10", "10.0.0.0", 8), ("192.168", "192.168.0.0", 16),
    ("172.16.5", "172.16.5.0", 24), ("192.168.12.91/24", "192.168.12.0", 24),
    ("192.168.12.91/255.255.0.0", "192.168.0.0", 16), ("8.8.8.8", "8.8.8.8", 32),
    ("255.255.255.255/0", "0.0.0.0", 0), ("::1/0", "::", 0),
    ("2001:db8:10:11::9/32", "2001:db8::", 32), ("2001:db8::ffff/120", "2001:db8::ff00", 120),
    ("fc00::1", "fc00::1", 128), ("", "", -1), ("10/33", "", -1),
    ("127.0.0.1/", "", -1), ("::1/129", "", -1), ("192.0.2.1/255.0.255.0", "", -1),
    ("bad/8", "", -1), ("10/-1", "", -1), ("2001:db8::/bad", "", -1),
])
def test_parse_subnet(text, result, length):
    address, prefix = net.QHostAddress.parseSubnet(text)
    assert (address.toString(), prefix) == (result, length)


@pytest.mark.parametrize("text,prefix,inside", [
    ("127.2.0.1", "127.0.0.0/8", True), ("127.0.0.1", "127.0.0.1/32", True),
    ("128.0.0.1", "127.0.0.0/8", False), ("192.168.3.253", "192.168.3.252/30", True),
    ("192.168.3.251", "192.168.3.252/30", False), ("172.16.0.5", "172.16.0.0/31", False),
    ("::ffff:127.0.0.1", "127.0.0.0/8", False), ("::1", "::/0", True),
    ("fe80::1%lo", "fe80::/10", True), ("2001:db8::", "fc00::/7", False),
    ("fd00::dead", "fc00::/7", True), ("192.0.2.1", "invalid", False),
])
def test_subnet_membership(text, prefix, inside):
    address, subnet = net.QHostAddress(text), net.QHostAddress.parseSubnet(prefix)
    assert address.isInSubnet(subnet) == inside
    assert address.isInSubnet(*subnet) == inside


@pytest.mark.parametrize("left,right,flag", [
    ("::ffff:127.0.0.1", "127.0.0.1", "ConvertV4MappedToIPv4"),
    ("::192.0.2.1", "192.0.2.1", "ConvertV4CompatToIPv4"),
    ("::", "0.0.0.0", "ConvertUnspecifiedAddress"),
    ("::1", "127.0.0.1", "ConvertLocalHost"),
])
def test_address_conversion(left, right, flag):
    address, other = net.QHostAddress(left), net.QHostAddress(right)
    assert address != other
    assert not address.isEqual(other, address.StrictConversion)
    assert address.isEqual(other, getattr(address, flag))
    assert other.isEqual(address)


@pytest.mark.parametrize("text,prefix", [
    ("192.168.1.4", 0), ("192.168.1.4", 1), ("192.168.1.4", 8), ("192.168.1.4", 24),
    ("192.168.1.4", 31), ("192.168.1.4", 32), ("fe80::1", 0), ("fe80::1", 32),
    ("fe80::1", 64), ("fe80::1", 127), ("fe80::1", 128),
])
def test_address_entry_masks(text, prefix):
    entry = net.QNetworkAddressEntry()
    entry.setIp(net.QHostAddress(text))
    entry.setPrefixLength(prefix)
    assert entry.prefixLength() == prefix
    assert entry.netmask().toString() == str(ipaddress.ip_network((text, prefix), strict=False).netmask)
    duplicate = net.QNetworkAddressEntry(entry)
    duplicate.setNetmask(entry.netmask())
    assert entry == duplicate


@pytest.mark.parametrize("name", ["localhost", "127.0.0.1", "::1"])
def test_host_lookup_on_dispatcher(app, wait, name):
    from kestrelui.QtCore import QObject, Signal

    class Lookup(QObject):
        completed = Signal()

        def result(self, result):
            self.data = (get_ident(), result)
            self.completed.emit()

    callback = Lookup()
    caller = get_ident()
    number = net.QHostInfo.lookupHost(name, callback.result)
    wait(lambda: hasattr(callback, "data"), callback.completed)
    thread, result = callback.data
    assert thread == caller and result.lookupId() == number
    assert result.error() == net.QHostInfo.NoError
    assert all(address.isLoopback() for address in result.addresses())
    assert result.addresses()


def test_host_info_cancel_and_interfaces(app):
    called = []
    lookup = net.QHostInfo.lookupHost("localhost", called.append)
    net.QHostInfo.abortHostLookup(lookup)
    app.processEvents()
    assert not called
    for interface in net.QNetworkInterface.allInterfaces():
        assert interface.isValid()
        assert net.QNetworkInterface.interfaceFromName(interface.name()).index() == interface.index()
        assert net.QNetworkInterface.interfaceNameFromIndex(interface.index()) == interface.name()
    if socket.if_nameindex() and net.QNetworkInterface.interfaceFromName("lo").isValid():
        assert net.QHostAddress("127.0.0.1") in net.QNetworkInterface.allAddresses()


@pytest.mark.parametrize("kind,value,raw", [
    ("ContentTypeHeader", "text/html; charset=utf-8", b"text/html; charset=utf-8"),
    ("ContentLengthHeader", 0, b"0"), ("ContentLengthHeader", 153, b"153"),
    ("LocationHeader", QUrl("/redirect?q=1"), b"/redirect?q=1"),
    ("ContentDispositionHeader", "attachment", b"attachment"),
    ("UserAgentHeader", "Kestrel/1", b"Kestrel/1"), ("ServerHeader", "fixture", b"fixture"),
    ("ETagHeader", '"test"', b'"test"'),
])
def test_known_headers(kind, value, raw):
    request = net.QNetworkRequest()
    code = getattr(request, kind)
    request.setHeader(code, value)
    assert request.header(code) == value
    assert bytes(request.rawHeader(request.rawHeaderList()[0])) == raw
    request.setHeader(code, None)
    assert request.header(code) is None


@pytest.mark.parametrize("name", [b"X-Kestrel-Test", b"content-type", b"Content-Length", b"content-location",
                                  b"Cache-Control", b"X.header_with-symbols", b"X-Digit9"])
def test_request_raw_header_and_copy(name):
    request = net.QNetworkRequest(QUrl("http://localhost/"))
    request.setRawHeader(name, b"test")
    request.setAttribute(request.User + 1, {"fixture": 1})
    copy = net.QNetworkRequest(request)
    copy.setRawHeader(name.upper(), b"other")
    copy.setAttribute(request.User + 1, None)
    assert bytes(request.rawHeader(name.lower())) == b"test"
    assert bytes(copy.rawHeader(name)) == b"other"
    assert request.attribute(request.User + 1) == {"fixture": 1}
    assert copy.attribute(request.User + 1, 9) == 9


@pytest.mark.parametrize("line,name,value,domain,path,secure,http_only", [
    (b"a=b", b"a", b"b", "", "", False, False),
    (b"theme=dark; Path=/docs", b"theme", b"dark", "", "/docs", False, False),
    (b'n="quoted value"; HttpOnly', b"n", b'"quoted value"', "", "", False, True),
    (b"SID=x; Domain=.localhost; Secure", b"SID", b"x", ".localhost", "", True, False),
    (b"a=;path=/;secure;httponly", b"a", b"", "", "/", True, True),
    (b"auth=foo=bar; UNKNOWN=ignored", b"auth", b"foo=bar", "", "", False, False),
])
def test_parse_cookie(line, name, value, domain, path, secure, http_only):
    cookie, = net.QNetworkCookie.parseCookies(line)
    assert (bytes(cookie.name()), bytes(cookie.value())) == (name, value)
    assert (cookie.domain(), cookie.path(), cookie.isSecure(), cookie.isHttpOnly()) == (domain, path, secure, http_only)
    assert bytes(cookie.toRawForm(cookie.NameAndValueOnly)) == name + b"=" + value
    assert cookie.isSessionCookie()


@pytest.mark.parametrize("path,url,match", [
    ("/", "http://localhost/", True), ("/", "http://localhost/doc", True),
    ("/docs", "http://localhost/docs", True), ("/docs", "http://localhost/docs/page", True),
    ("/docs", "http://localhost/docs-top", False), ("/docs/", "http://localhost/docs", False),
    ("/docs/", "http://localhost/docs/page", True), ("/", "http://127.0.0.1/", False),
    ("/docs", "http://localhost/", False),
])
def test_cookie_scope(path, url, match):
    jar = net.QNetworkCookieJar()
    cookie = net.QNetworkCookie(b"test", b"value")
    cookie.setPath(path)
    assert jar.setCookiesFromUrl([cookie], QUrl("http://localhost/"))
    assert bool(jar.cookiesForUrl(QUrl(url))) == match


@pytest.mark.parametrize("line", [
    b"test=value; Expires=Thu, 01-Jan-1970 00:00:00 GMT",
    b"test=value; Max-Age=0", b"test=value; Max-Age=-1", b"test=value; Max-Age=-10",
])
def test_expired_cookie_deletes(line):
    jar = net.QNetworkCookieJar()
    url = QUrl("http://localhost/")
    assert jar.setCookiesFromUrl([net.QNetworkCookie(b"test", b"initial")], url)
    cookie, = net.QNetworkCookie.parseCookies(line)
    assert not cookie.isSessionCookie()
    jar.setCookiesFromUrl([cookie], url)
    assert not jar.cookiesForUrl(url)


def test_cookie_expiration_copy():
    expires = QDateTime(datetime(2035, 4, 2, 1, 0, tzinfo=timezone.utc))
    cookie = net.QNetworkCookie(b"fixture", b"true")
    cookie.setExpirationDate(expires)
    assert cookie.expirationDate() == expires
    assert b"02-Apr-2035" in bytes(cookie.toRawForm())


def test_ssl_library_version_matches_system():
    assert net.QSslSocket.supportsSsl()
    assert net.QSslSocket.sslLibraryVersionString() == ssl.OPENSSL_VERSION
    assert net.QSslSocket.sslLibraryVersionNumber() == ssl.OPENSSL_VERSION_NUMBER
    assert net.QSslConfiguration.supportedCiphers()
