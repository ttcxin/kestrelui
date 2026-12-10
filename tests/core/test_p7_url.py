"""URI parsing, local paths, query fields and RFC resolution."""

import pytest

from kestrelui.QtCore import QByteArray, QUrl, QUrlQuery
from kestrelui.QtGui import QDesktopServices
from kestrelui.gui import desktopservices


@pytest.mark.parametrize("reference,expected", (
    ("g:h", "g:h"),
    ("g", "http://a/b/c/g"),
    ("./g", "http://a/b/c/g"),
    ("g/", "http://a/b/c/g/"),
    ("/g", "http://a/g"),
    ("//g", "http://g"),
    ("?y", "http://a/b/c/d;p?y"),
    ("g?y", "http://a/b/c/g?y"),
    ("#s", "http://a/b/c/d;p?q#s"),
    ("g#s", "http://a/b/c/g#s"),
    ("g?y#s", "http://a/b/c/g?y#s"),
    (";x", "http://a/b/c/;x"),
    ("g;x", "http://a/b/c/g;x"),
    ("g;x?y#s", "http://a/b/c/g;x?y#s"),
    ("", "http://a/b/c/d;p?q"),
    (".", "http://a/b/c/"),
    ("./", "http://a/b/c/"),
    ("..", "http://a/b/"),
    ("../", "http://a/b/"),
    ("../g", "http://a/b/g"),
    ("../..", "http://a/"),
    ("../../", "http://a/"),
    ("../../g", "http://a/g"),
    ("../../../g", "http://a/g"),
    ("../../../../g", "http://a/g"),
    ("/./g", "http://a/g"),
    ("/../g", "http://a/g"),
    ("g.", "http://a/b/c/g."),
    (".g", "http://a/b/c/.g"),
    ("g..", "http://a/b/c/g.."),
    ("..g", "http://a/b/c/..g"),
    ("./../g", "http://a/b/g"),
    ("./g/.", "http://a/b/c/g/"),
    ("g/./h", "http://a/b/c/g/h"),
    ("g/../h", "http://a/b/c/h"),
    ("g;x=1/./y", "http://a/b/c/g;x=1/y"),
    ("g;x=1/../y", "http://a/b/c/y"),
    ("g?y/./x", "http://a/b/c/g?y/./x"),
    ("g?y/../x", "http://a/b/c/g?y/../x"),
    ("g#s/./x", "http://a/b/c/g#s/./x"),
    ("g#s/../x", "http://a/b/c/g#s/../x"),
    ("http:g", "http:g"),
    ("?", "http://a/b/c/d;p?"),
    ("#", "http://a/b/c/d;p?q#"),
    ("//other//path", "http://other//path"),
    ("dir//path", "http://a/b/c/dir//path"),
))
def test_rfc3986_examples(reference, expected):
    """Resolve all section 5.4 examples using strict scheme semantics."""
    assert QUrl("http://a/b/c/d;p?q").resolved(QUrl(reference)).toString() == expected


@pytest.mark.parametrize("path,normalized,encoded", (
    ("/tmp/a b#c", "/tmp/a b#c", b"file:///tmp/a%20b%23c"),
    ("C:\\Kestrel UI\\a#b", "C:/Kestrel UI/a#b", b"file:///C:/Kestrel%20UI/a%23b"),
    ("\\\\host\\share\\a b", "//host/share/a b", b"file://host/share/a%20b"),
    ("relative/a?#", "relative/a?#", b"file:relative/a%3F%23"),
    ("/tmp/%20", "/tmp/%20", b"file:///tmp/%2520"),
    ("/tmp/日本語", "/tmp/日本語", b"file:///tmp/%E6%97%A5%E6%9C%AC%E8%AA%9E"),
))
def test_local_file_round_trip(path, normalized, encoded):
    """File conversion preserves reserved characters and handles drive and UNC paths."""
    url = QUrl.fromLocalFile(path)
    assert url.isLocalFile()
    assert url.toEncoded() == encoded
    assert QUrl.fromEncoded(QByteArray(encoded)) == url
    assert url.toLocalFile() == normalized


@pytest.mark.parametrize("text,expected", (
    ("example.com", "http://example.com"), ("  EXAMPLE.com/test ", "http://example.com/test"),
    ("ftp.example.com", "ftp://ftp.example.com"), ("https://example.com", "https://example.com"),
    ("localhost:8080", "http://localhost:8080"), ("/assets/a b", "file:///assets/a b"),
    ("mailto:user@example.com", "mailto:user@example.com"),
))
def test_user_input(text, expected):
    """Input heuristics handle hosts, explicit schemes, ports and paths."""
    assert QUrl.fromUserInput(text).toString() == expected


def test_components_and_adjustments():
    """Component readers retain decoding rules and flags compose across enums."""
    value = QUrl("HTTP://user:pass@EXAMPLE.com:8080/a%2Fb/c%20d?q=%23#f")
    assert (value.scheme(), value.userName(), value.password(), value.host(), value.port()) == (
        "http", "user", "pass", "example.com", 8080)
    assert value.userInfo() == "user:pass"
    assert value.authority() == "user:pass@example.com:8080"
    assert value.query() == "q=%23"
    assert value.fragment() == "f"
    assert value.path() == "/a/b/c d"
    assert value.fileName() == "c d"
    assert value.toDisplayString() == "http://user@example.com:8080/a%2Fb/c d?q=%23#f"
    assert value.toString(QUrl.FullyEncoded | QUrl.RemoveUserInfo | QUrl.RemoveQuery) == (
        "http://example.com:8080/a%2Fb/c%20d#f")
    assert value.matches("http://user:other@example.com:8080/a%2Fb/c%20d?q=%23#other",
                         QUrl.RemoveFragment | QUrl.RemovePassword)
    assert hash(value) == hash(QUrl(value))


def test_url_setters_and_validation():
    """Explicit setters escape data and validate authority independently."""
    url = QUrl()
    assert url.isEmpty() and url.isRelative() and not url.isValid()
    url.setScheme("Https")
    url.setHost("::1")
    url.setPort(70000)
    url.setPath("/x #y")
    assert not url.isValid()
    copy = QUrl(url)
    copy.setPort(9000)
    assert copy.isValid() and not url.isValid()
    copy.setUserName("a@b")
    copy.setPassword("p%q")
    copy.setQuery("")
    copy.setFragment("a b")
    assert copy.toEncoded() == b"https://a%40b:p%25q@[::1]:9000/x%20%23y?#a%20b"
    assert not QUrl("http://x/a%bad%", QUrl.StrictMode).isValid()
    assert QUrl("http://x/a%bad%").toEncoded() == b"http://x/a%25bad%25"


@pytest.mark.parametrize("key,value", (("a%26b", "c%3Dd"), ("a+b", "%2B"),
                                        ("a%3Db", "c%26d"), ("你好", "d e"), ("x", "")))
def test_query_escaped_pairs(key, value):
    """Encoded delimiters and plus characters survive repeated-key round trips."""
    query = QUrlQuery()
    query.addQueryItem(key, value)
    query.addQueryItem(key, "next")
    url = QUrl("http://example.com")
    url.setQuery(query)
    parsed = QUrlQuery(QUrl.fromEncoded(url.toEncoded()))
    assert parsed == query
    assert parsed.hasQueryItem(key)
    assert parsed.queryItemValue(key, QUrl.FullyDecoded) == QUrl.fromPercentEncoding(value.encode())
    assert parsed.allQueryItemValues(key)[1] == "next"
    parsed.removeQueryItem(key)
    assert len(parsed.queryItems()) == 1
    parsed.removeAllQueryItems(key)
    assert parsed.isEmpty()


def test_query_delimiters():
    """Custom delimiters and empty flags preserve ordering."""
    query = QUrlQuery()
    query.setQueryDelimiters(":", ";")
    query.setQueryItems([("a", "1"), ("flag", None), ("b", "x;y")])
    assert query.toString() == "a:1;flag;b:x%3By"
    assert query.queryPairDelimiter() == ";" and query.queryValueDelimiter() == ":"
    assert query.queryItems() == [("a", "1"), ("flag", ""), ("b", "x%3By")]


def test_desktop_accepts_url_and_string(monkeypatch):
    """Desktop dispatch preserves encoded browser URLs and plain callers."""
    opened = []
    monkeypatch.setattr(desktopservices.webbrowser, "open", lambda url: opened.append(url) or True)
    assert QDesktopServices.openUrl(QUrl("http://example.com/a b"))
    assert QDesktopServices.openUrl("https://example.com/")
    assert not QDesktopServices.openUrl(QUrl())
    assert opened == ["http://example.com/a%20b", "https://example.com/"]
