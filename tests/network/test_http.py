"""Event-loop HTTP requests against local stdlib fixtures."""

from base64 import b64encode
from pathlib import Path
from time import monotonic

import pytest

from kestrelui.QtCore import QBuffer, QFile, QIODevice, QResource, QTimer, QUrl
from kestrelui.QtNetwork import (
    QHttpMultiPart, QHttpPart, QNetworkCacheMetaData, QNetworkDiskCache,
    QNetworkReply, QNetworkRequest, QSsl, QSslCertificate, QSslError, QSslSocket,
)
from kestrelui.test import QSignalSpy


def _request(server, path):
    return QNetworkRequest(QUrl(server.url + path))


def _finish(wait, reply, expected=QNetworkReply.NoError):
    wait(reply.isFinished, reply.finished)
    assert reply.error() == expected, reply.errorString()
    return bytes(reply.readAll())


@pytest.mark.parametrize("path", ["/echo", "/some/path", "/encoded%20space", "/echo?value=a%26b", "/echo?empty="])
@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_get_head_signals_headers_and_body(manager, http, wait, path, method):
    request = _request(http, path)
    signals = []
    manager.finished.connect(lambda _: signals.append("manager"))
    reply = manager.head(request) if method == "HEAD" else manager.get(request)
    reply.metaDataChanged.connect(lambda: signals.append("headers"))
    reply.readyRead.connect(lambda: signals.append("ready"))
    reply.downloadProgress.connect(lambda got, total: signals.append((got, total)))
    reply.finished.connect(lambda: signals.append("finished"))
    assert reply.isRunning() and reply.operation() == (manager.HeadOperation if method == "HEAD" else manager.GetOperation)
    assert reply.manager() is manager and reply.request() == request and reply.url() == request.url()
    assert _finish(wait, reply) == (b"" if method == "HEAD" else b"echo")
    assert reply.attribute(request.HttpStatusCodeAttribute) == 200
    assert reply.attribute(request.HttpReasonPhraseAttribute) == "OK"
    assert reply.attribute(request.Http2WasUsedAttribute) is False
    assert reply.header(request.ContentTypeHeader) == "text/plain"
    assert reply.header(request.ContentLengthHeader) == 4
    assert bytes(reply.rawHeader(b"x-test")) == b"fixture"
    assert http.paths == [path]
    if method == "HEAD":
        assert signals == ["headers", (0, 4), "manager", "finished"]
    else:
        assert signals == ["headers", "ready", (4, 4), "manager", "finished"]


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH", "OPTIONS", "PROPFIND"])
@pytest.mark.parametrize("payload", [b"", b"utf-8: \xc3\xa9", b"\x00\xff" * 75001])
def test_upload_verbs_and_progress(manager, http, wait, method, payload):
    request = _request(http, "/echo")
    request.setHeader(request.ContentTypeHeader, "application/octet-stream")
    if method == "POST":
        reply = manager.post(request, payload)
    elif method == "PUT":
        reply = manager.put(request, payload)
    elif method == "DELETE" and not payload:
        reply = manager.deleteResource(request)
    else:
        reply = manager.sendCustomRequest(request, method.encode(), payload)
    spy = QSignalSpy(reply.uploadProgress)
    assert _finish(wait, reply) == method.encode() + b":" + payload
    assert reply.rawHeader(b"X-Received-Content-Type") == b"application/octet-stream"
    if payload:
        assert spy[-2:] == [[len(payload), len(payload)], [0, 0]]
        assert all(new[0] >= old[0] for old, new in zip(spy[:-1], spy[1:-1])), spy


@pytest.mark.parametrize("kind,offset", [("buffer", 0), ("buffer", 3), ("file", 0), ("file", 3)])
def test_upload_device(manager, http, wait, tmp_path, kind, offset):
    data = b"device payload\0"
    if kind == "buffer":
        source = QBuffer()
        source.setData(data)
    else:
        path = tmp_path / "upload"
        path.write_bytes(data)
        source = QFile(str(path))
    assert source.open(QIODevice.ReadOnly)
    assert source.seek(offset)
    try:
        reply = manager.post(_request(http, "/echo"), source)
        assert _finish(wait, reply) == b"POST:" + data[offset:]
    finally:
        source.close()


@pytest.mark.parametrize("part_type,name", [
    (QHttpMultiPart.MixedType, b"mixed"), (QHttpMultiPart.FormDataType, b"form-data"),
    (QHttpMultiPart.RelatedType, b"related"), (QHttpMultiPart.AlternativeType, b"alternative"),
])
def test_multipart_upload(manager, http, wait, part_type, name):
    multipart = QHttpMultiPart(part_type)
    multipart.setBoundary(b"kestrel-test-boundary")
    first, second = QHttpPart(), QHttpPart()
    first.setRawHeader(b"X-Part", b"first")
    first.setBody(b"alpha")
    second.setHeader(QNetworkRequest.ContentTypeHeader, "text/plain")
    device = QBuffer()
    device.setData(b"beta")
    device.open(QIODevice.ReadOnly)
    second.setBodyDevice(device)
    multipart.append(first)
    multipart.append(second)
    reply = manager.post(_request(http, "/echo"), multipart)
    received = _finish(wait, reply)
    assert reply.rawHeader(b"X-Received-Content-Type") == b'multipart/' + name + b'; boundary="kestrel-test-boundary"'
    assert received == (b"POST:--kestrel-test-boundary\r\nX-Part: first\r\n\r\nalpha\r\n"
                        b"--kestrel-test-boundary\r\nContent-Type: text/plain\r\n\r\nbeta\r\n"
                        b"--kestrel-test-boundary--\r\n")


def test_multipart_file_is_read_off_the_dispatcher(manager, http, wait, tmp_path, monkeypatch):
    from threading import get_ident
    from kestrelui.network import access

    caller = get_ident()
    read_threads = []
    read_file = access._file_bytes

    def record_read(*args):
        read_threads.append(get_ident())
        return read_file(*args)

    monkeypatch.setattr(access, "_file_bytes", record_read)
    path = tmp_path / "multipart"
    path.write_bytes(b"local file")
    file = QFile(str(path))
    assert file.open(QIODevice.ReadOnly)
    part = QHttpPart()
    part.setBodyDevice(file)
    body = QHttpMultiPart(QHttpMultiPart.FormDataType)
    body.append(part)
    try:
        reply = manager.post(_request(http, "/echo"), body)
        assert b"\r\nlocal file\r\n" in _finish(wait, reply)
        assert len(read_threads) == 1 and read_threads[0] != caller
    finally:
        file.close()


@pytest.mark.parametrize("code", [301, 302, 303, 307, 308])
@pytest.mark.parametrize("policy", [
    QNetworkRequest.ManualRedirectPolicy, QNetworkRequest.NoLessSafeRedirectPolicy,
    QNetworkRequest.SameOriginRedirectPolicy, QNetworkRequest.UserVerifiedRedirectPolicy,
])
def test_redirect_policies(manager, http, wait, code, policy):
    request = _request(http, "/redirect?" + str(code))
    request.setAttribute(request.RedirectPolicyAttribute, policy)
    reply = manager.post(request, b"redirect body")
    redirects = QSignalSpy(reply.redirected)
    if policy == request.UserVerifiedRedirectPolicy:
        reply.redirected.connect(reply.redirectAllowed.emit)
    result = _finish(wait, reply)
    if policy == request.ManualRedirectPolicy:
        assert not redirects
        assert reply.attribute(request.RedirectionTargetAttribute) == QUrl("/echo")
        assert reply.attribute(request.HttpStatusCodeAttribute) == code
        assert result == b""
    else:
        assert redirects == [[QUrl(http.url + "/echo")]]
        assert reply.attribute(request.HttpStatusCodeAttribute) == 200
        assert reply.url() == QUrl(http.url + "/echo")
        assert result == (b"echo" if code in (301, 302, 303) else b"POST:redirect body")


@pytest.mark.parametrize("limit", [0, 1, 3])
def test_redirect_limit(manager, http, wait, limit):
    request = _request(http, "/loop")
    manager.setRedirectPolicy(request.NoLessSafeRedirectPolicy)
    request.setMaximumRedirectsAllowed(limit)
    reply = manager.get(request)
    _finish(wait, reply, reply.TooManyRedirectsError)
    assert len(http.paths) == limit + 1


@pytest.mark.parametrize("header", [b"Authorization", b"Cookie"])
def test_redirect_strips_cross_origin_credentials(manager, http, other_http, wait, header):
    request = _request(http, "/redirect-cross?" + other_http.url + "/header-check")
    request.setRawHeader(header, b"private")
    request.setAttribute(request.RedirectPolicyAttribute, request.NoLessSafeRedirectPolicy)
    reply = manager.get(request)
    assert _finish(wait, reply) == b"|"
    assert other_http.paths == ["/header-check"]


@pytest.mark.parametrize("debug_target", ["file:///etc/hosts", "ftp://127.0.0.1/test", "data:,local"])
def test_reject_redirect_to_another_scheme(manager, http, wait, debug_target):
    manager.setRedirectPolicy(QNetworkRequest.NoLessSafeRedirectPolicy)
    reply = manager.get(_request(http, "/redirect-cross?" + debug_target))
    assert _finish(wait, reply, reply.InsecureRedirectError) == b""


@pytest.mark.parametrize("kind", ["gzip", "deflate", "raw-deflate", "gzip-members"])
@pytest.mark.parametrize("size", [1, 16, 65537])
def test_automatic_content_decoding(manager, http, wait, kind, size):
    reply = manager.get(_request(http, f"/{kind}?{size}"))
    spy = QSignalSpy(reply.downloadProgress)
    expected = b"KestrelUI" * size
    assert _finish(wait, reply) == expected
    assert reply.attribute(QNetworkRequest.OriginalContentLengthAttribute) > 0
    assert reply.header(QNetworkRequest.ContentLengthHeader) is None
    assert spy[-1] == [len(expected), len(expected)]


@pytest.mark.parametrize("path,body", [("/chunked", b"alphabetagamma"), ("/eof", b"close framed"), ("/close", b"closed")])
def test_other_response_framing(manager, http, wait, path, body):
    reply = manager.get(_request(http, path))
    assert _finish(wait, reply) == body


@pytest.mark.parametrize("path,code,body", [
    ("/truncated", QNetworkReply.RemoteHostClosedError, b"short"),
    ("/invalid-length", QNetworkReply.ProtocolFailure, b""),
    ("/status?401", QNetworkReply.AuthenticationRequiredError, b"fixture"),
    ("/status?403", QNetworkReply.ContentAccessDenied, b"fixture"),
    ("/status?404", QNetworkReply.ContentNotFoundError, b"fixture"),
    ("/status?405", QNetworkReply.ContentOperationNotPermittedError, b"fixture"),
    ("/status?409", QNetworkReply.ContentConflictError, b"fixture"),
    ("/status?410", QNetworkReply.ContentGoneError, b"fixture"),
    ("/status?500", QNetworkReply.InternalServerError, b"fixture"),
    ("/status?501", QNetworkReply.OperationNotImplementedError, b"fixture"),
    ("/status?503", QNetworkReply.ServiceUnavailableError, b"fixture"),
])
def test_response_error_signals(manager, http, wait, path, code, body):
    reply = manager.get(_request(http, path))
    seen = []
    reply.errorOccurred.connect(lambda error: seen.append(error))
    manager.finished.connect(lambda _: seen.append("manager"))
    reply.finished.connect(lambda: seen.append("finished"))
    assert _finish(wait, reply, code) == body
    assert seen == [code, "manager", "finished"]
    assert reply.errorString()


@pytest.mark.parametrize("use_cookies,expected", [(True, b"other=xyz; session=abc"), (False, b"")])
def test_http_cookies(manager, http, wait, use_cookies, expected):
    first = _request(http, "/cookie")
    if not use_cookies:
        first.setAttribute(first.CookieSaveControlAttribute, first.Manual)
    reply = manager.get(first)
    _finish(wait, reply)
    assert len(reply.header(first.SetCookieHeader)) == 2
    subsequent = manager.get(_request(http, "/private/cookie-check"))
    assert _finish(wait, subsequent) == expected


@pytest.mark.parametrize("provide_credentials", [False, True])
def test_basic_authentication(manager, http, wait, provide_credentials):
    authentications = []

    def authenticate(reply, auth):
        authentications.append((reply, auth.realm()))
        if provide_credentials:
            auth.setUser("user")
            auth.setPassword("pass")

    manager.authenticationRequired.connect(authenticate)
    reply = manager.get(_request(http, "/auth"))
    error = reply.NoError if provide_credentials else reply.AuthenticationRequiredError
    assert _finish(wait, reply, error) == (b"authorized" if provide_credentials else b"credentials required")
    assert authentications == [(reply, "Fixture")]
    if provide_credentials:
        assert _finish(wait, manager.get(_request(http, "/auth"))) == b"authorized"
        assert len(authentications) == 1


def test_pool_reuse_closure_and_parallel_requests(manager, http, wait):
    for _ in range(3):
        assert _finish(wait, manager.get(_request(http, "/echo"))) == b"echo"
    assert http.connections == 1
    assert _finish(wait, manager.get(_request(http, "/close"))) == b"closed"
    assert http.connections == 1
    first = manager.get(_request(http, "/echo"))
    second = manager.get(_request(http, "/echo"))
    assert _finish(wait, first) == _finish(wait, second) == b"echo"
    assert http.connections == 3


@pytest.mark.parametrize("cancel_when", ["immediate", "timer", "metadata", "readyRead"])
def test_abort(manager, http, wait, cancel_when):
    reply = manager.get(_request(http, "/slow" if cancel_when == "timer" else "/echo"))
    if cancel_when == "immediate":
        reply.abort()
    elif cancel_when == "timer":
        QTimer.singleShot(20, reply.abort)
    else:
        signal = reply.metaDataChanged if cancel_when == "metadata" else reply.readyRead
        signal.connect(reply.abort)
    _finish(wait, reply, reply.OperationCanceledError)
    assert reply.isFinished() and not reply.isRunning()


@pytest.mark.parametrize("set_on", ["manager", "request"])
def test_transfer_timeout(manager, http, wait, set_on):
    request = _request(http, "/slow")
    (manager if set_on == "manager" else request).setTransferTimeout(40)
    reply = manager.get(request)
    _finish(wait, reply, reply.TimeoutError)


@pytest.mark.parametrize("data,expected_type,expected", [
    ("data:,Hello%20world%3F", "text/plain;charset=US-ASCII", b"Hello world?"),
    ("data:text/plain,%00%FF", "text/plain", b"\x00\xff"),
    ("data:;charset=utf-8,%C3%A9", "text/plain;charset=utf-8", b"\xc3\xa9"),
    ("data:application/octet-stream;base64," + b64encode(b"\0data/\xff").decode(),
     "application/octet-stream", b"\0data/\xff"),
    ("data:,a?b", "text/plain;charset=US-ASCII", b"a?b"),
])
def test_data_urls(manager, wait, data, expected_type, expected):
    reply = manager.get(QNetworkRequest(QUrl(data)))
    assert _finish(wait, reply) == expected
    assert reply.header(QNetworkRequest.ContentTypeHeader) == expected_type


@pytest.mark.parametrize("scheme", ["file", "qrc", "colon"])
def test_file_and_resource_urls(manager, wait, tmp_path, scheme):
    path = tmp_path / "with space.txt"
    path.write_bytes(b"resource data")
    assert QResource.registerResource(str(tmp_path), "/test_network")
    try:
        url = {"file": QUrl.fromLocalFile(str(path)), "qrc": QUrl("qrc:/test_network/with%20space.txt"),
               "colon": QUrl(":/test_network/with%20space.txt")}[scheme]
        reply = manager.get(QNetworkRequest(url))
        assert _finish(wait, reply) == b"resource data"
    finally:
        QResource.unregisterResource(str(tmp_path), "/test_network")


def test_disk_cache_is_persistent_and_serves_without_network(manager, http, wait, tmp_path):
    directory = str(tmp_path / "cache")
    storage = QNetworkDiskCache()
    storage.setCacheDirectory(directory)
    manager.setCache(storage)
    request = _request(http, "/cache")
    assert _finish(wait, manager.get(request)) == b"cached response"
    assert storage.cacheSize() > 0
    replacement = QNetworkDiskCache()
    replacement.setCacheDirectory(directory)
    manager.setCache(replacement)
    request.setAttribute(request.CacheLoadControlAttribute, request.AlwaysCache)
    reply = manager.get(request)
    assert _finish(wait, reply) == b"cached response"
    assert reply.attribute(request.SourceIsFromCacheAttribute)
    assert http.paths == ["/cache"]
    assert replacement.metaData(request.url()).isValid()
    assert replacement.remove(request.url())
    missing = manager.get(request)
    _finish(wait, missing, missing.ContentNotFoundError)


@pytest.mark.parametrize("budget", [0, 16, 4096])
def test_direct_disk_cache_api(manager, tmp_path, budget):
    cache = QNetworkDiskCache(manager)
    cache.setCacheDirectory(str(tmp_path))
    cache.setMaximumCacheSize(budget)
    meta = QNetworkCacheMetaData()
    url = QUrl("http://localhost/item")
    meta.setUrl(url)
    meta.setRawHeaders([(b"X-Cache", b"fixture")])
    writer = cache.prepare(meta)
    assert writer.write(b"cached") == 6
    cache.insert(writer)
    reader = cache.data(url)
    if budget == 4096:
        assert reader.readAll() == b"cached"
        assert cache.metaData(url) == meta
        meta.setRawHeaders([(b"X-Cache", b"updated")])
        cache.updateMetaData(meta)
        assert cache.metaData(url) == meta
    else:
        assert reader is None
    cache.clear()
    assert cache.cacheSize() == 0


@pytest.mark.parametrize("verify", ["reject", "ignore", "ignore-code", "ignore-unrelated", "trust", "none"])
def test_https_verification(manager, https, wait, verify):
    request = _request(https, "/echo")
    cert = QSslCertificate(Path(__file__).with_name("test-only-cert.pem").read_bytes())
    configuration = request.sslConfiguration()
    if verify == "trust":
        configuration.setCaCertificates([cert])
        request.setSslConfiguration(configuration)
    elif verify == "none":
        configuration.setPeerVerifyMode(QSslSocket.VerifyNone)
        request.setSslConfiguration(configuration)
    reply = manager.get(request)
    errors, manager_errors = QSignalSpy(reply.sslErrors), QSignalSpy(manager.sslErrors)
    encrypted = QSignalSpy(reply.encrypted)

    def ignore(values):
        if verify == "ignore":
            reply.ignoreSslErrors()
        elif verify == "ignore-code":
            reply.ignoreSslErrors(values)
        elif verify == "ignore-unrelated":
            reply.ignoreSslErrors([QSslError(QSslError.CertificateExpired)])

    reply.sslErrors.connect(ignore)
    accepted = verify in ("ignore", "ignore-code", "trust", "none")
    data = _finish(wait, reply, reply.NoError if accepted else reply.SslHandshakeFailedError)
    assert data == (b"echo" if accepted else b"")
    assert bool(errors) == bool(manager_errors) == (verify not in ("trust", "none"))
    if errors:
        assert errors[0][0][0].error() == QSslError.SelfSignedCertificate
    assert bool(encrypted) == accepted
    if accepted:
        assert reply.attribute(request.ConnectionEncryptedAttribute)
        assert reply.sslConfiguration().peerCertificate() == cert
        assert reply.sslConfiguration().sessionProtocol() in (QSsl.TlsV1_2, QSsl.TlsV1_3)


@pytest.mark.parametrize("path", ["/large", "/slow"])
def test_timer_remains_responsive_during_transfer(manager, http, wait, path):
    timer = QTimer()
    timer.setInterval(8)
    ticks = []
    timer.timeout.connect(lambda: ticks.append(monotonic()))
    begin = monotonic()
    timer.start()
    reply = manager.get(_request(http, path))
    if path == "/slow":
        timer.timeout.connect(lambda: http.release.set() if monotonic() - begin >= 0.32 else None)
    try:
        payload = _finish(wait, reply)
    finally:
        timer.stop()
    elapsed = monotonic() - begin
    if path == "/large":
        assert len(payload) == 5 * 1024 * 1024
    else:
        assert payload == b"slow response"
    frequency = len(ticks) / elapsed
    print(f"{path}: {len(ticks)} ticks in {elapsed:.3f} s = {frequency:.1f} Hz")
    assert elapsed >= 0.28 and frequency >= 50
