# Networking

Import the Qt-style API from `kestrelui.QtNetwork` or `kestrelui.network`. The
`kestrelui.run` runtime alias and the `kestrelui.port` import rewriter also support
`PyQt5.QtNetwork`.

## Fetch a URL

Keep the access manager alive while its replies are active. Each transaction
starts after the dispatcher returns control to the event loop.

```python
from kestrelui.QtCore import QCoreApplication, QUrl
from kestrelui.QtNetwork import QNetworkAccessManager, QNetworkRequest

app = QCoreApplication([])
manager = QNetworkAccessManager()
reply = manager.get(QNetworkRequest(QUrl("data:text/plain,Hello%20KestrelUI")))

def finished():
    if reply.error() == reply.NoError:
        print(bytes(reply.readAll()).decode())
    else:
        print(reply.errorString())
    reply.deleteLater()
    app.quit()

reply.finished.connect(finished)
app.exec()
```

Use `readyRead` to consume body bytes incrementally and `downloadProgress`
to update a progress bar. A total of `-1` signals that a response's final
size is still unknown. `metaDataChanged` makes status, headers and redirect
metadata available. A reply can finish with both an error and readable
response content, such as the body of an HTTP 404. Use `abort()` to cancel
a running request.

Run `python3 examples/network_fetch.py --echo` for a paced download from an
ephemeral loopback HTTP server. The example also accepts a URL and a
`--frames N` option for offscreen runs.

## Sockets and resolution

- `QTcpSocket` and `QLocalSocket` are buffered sequential byte devices. Connect
  to `readyRead` before starting the connection and consume with `read`,
  `readAll` or `readLine`. `bytesWritten` reports bytes accepted by the transport.
  Use `disconnectFromHost` or `disconnectFromServer` to drain pending writes,
  and `abort` to discard them. Accepted sockets are children of their listener.
- `QUdpSocket` supports unicast, broadcast and multicast. Bind a specific family
  wildcard when using multicast, join the group on a selected interface and
  drain `receiveDatagram()` while `hasPendingDatagrams()` is true. The bound
  unconnected socket uses the datagram methods. Connected UDP also accepts
  sequential writes. Linux exposes destination address, hop limit and
  interface index when packet ancillary data is available. Other platforms
  can fall back to the bound address and unknown hop or interface values.
- `QHostInfo.lookupHost` submits system DNS work on a worker and calls the slot on
  the originating dispatcher. `abortHostLookup` cancels delivery. Calls to
  `QHostInfo.fromName` use the synchronous system resolver. Interfaces come from
  `socket.if_nameindex`. Linux obtains flags, MTU and hardware address from
  system interfaces and reports the primary IPv4 address and discovered IPv6
  addresses. Other systems can return just names and indices.
- Local sockets use pathname-based POSIX `AF_UNIX`. Relative names resolve
  under the OS temp directory. Windows named pipes and Linux abstract sockets
  are outside this implementation. Interface snapshots and local socket
  pathname operations query the OS synchronously.
- Network readiness is delivered through `QSocketNotifier`. Blocking
  `waitFor*` methods run the local dispatcher until the condition, an error,
  or the deadline. Callbacks and timers can run during these waits.

## TLS

`QSslSocket` starts client encryption on connect via
`connectToHostEncrypted`. Use `startClientEncryption` on an existing stream or
`startServerEncryption` on an accepted descriptor. For server mode, configure
the local certificate chain and matching PEM private key before starting the
handshake. HTTPS uses this same socket transport.

Clients verify certificate trust and the peer hostname by default. Set
`QSslConfiguration.setCaCertificates` to supply a custom trust store and
`setPeerVerifyName` if the certificate names a different host than the socket
address. `encrypted` reports a completed TLS handshake. The configuration
supports TLS version selection, ALPN, explicit trust anchors and available
cipher preferences. TLS 1.3 cipher selection and certificate verification
depth are governed by OpenSSL.

When verification fails, Python's `ssl` has already stopped the handshake.
An application that explicitly accepts the reported errors via
`ignoreSslErrors()` can retry an automatically encrypted client connection
once with verification disabled. This requires a server that accepts a second
connection. Continuing a failed server-side or upgraded stream handshake on
the same connection is unavailable. An error's certificate object may be
empty. The established connection exposes the leaf certificate. Full chain
inspection, PSK negotiation, OCSP, DTLS and live certificate callbacks fall
outside this subset.

Python's standard-library `ssl` uses its linked OpenSSL library.
`QSslSocket.sslLibraryVersionString()` reports that library's version. OpenSSL
3.x is system-provided and licensed Apache-2.0. KestrelUI ships no copy of OpenSSL.

## HTTP support and limits

- HTTP/1.1 supports GET, HEAD, POST, PUT, DELETE and custom methods. Idle
  connections can be reused per origin, proxy and TLS policy. Replies accept
  length-delimited, chunked and close-delimited bodies. KestrelUI decodes gzip and
  deflate when it adds the `Accept-Encoding` header. HTTP/2, protocol upgrades,
  request pipelining and chunked uploads are unavailable.
- Requests can carry bytes, a readable device or a `QHttpMultiPart`. Request
  bodies are buffered before sending. File uploads and local `file`, `qrc`
  and `data` responses use background reads. A caller-supplied generic body
  device should return promptly when read.
- Manual redirects are the default. Set `RedirectPolicyAttribute` on a request
  or set a policy on the manager. Explicit cookies and authorization are
  removed on cross-origin redirects. The initial redirect may emit
  `metaDataChanged` before `redirected`; the destination emits metadata
  independently.
- The cookie jar matches host, domain, path, security and expiration. It has no
  public suffix database or browser SameSite context.
- Basic origin and HTTP proxy authentication are supported. An HTTP proxy
  handles HTTP requests in absolute form and HTTPS through CONNECT.
  Proxy selection is explicit or application-wide. SOCKS, proxy factories,
  system proxy discovery and automatic authentication beyond Basic are
  unavailable. Raw TCP/UDP proxy setters store preferences only.
- `setTransferTimeout` measures inactivity. Incremental upload and download
  progress signal timing can vary from Qt because buffering follows the
  notifier reads and writes. The HTTP/2 usage attribute is always false.
- `QNetworkDiskCache` persists cacheable HTTP GET bodies with metadata in a
  KestrelUI format. `PreferCache` reads fresh entries and `AlwaysCache` permits
  stale entries without going to the network. Conditional HTTP revalidation,
  authenticated responses and HTTPS persistence are outside this cache subset.

See the [API coverage table](API_COVERAGE.md#qtnetwork) for class-level support.
