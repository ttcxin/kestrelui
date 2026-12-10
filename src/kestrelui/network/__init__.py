"""KestrelUI's asynchronous sockets, TLS, and HTTP client."""

# --- p19_net exports ---
from .address import QHostAddress, QHostInfo, QNetworkAddressEntry, QNetworkInterface
from .socket import QAbstractSocket, QTcpServer, QTcpSocket
from .datagram import QNetworkDatagram, QUdpSocket
from .local import QLocalServer, QLocalSocket
from .ssl import (
    QSsl, QSslCertificate, QSslCipher, QSslConfiguration, QSslError, QSslKey,
    QSslPreSharedKeyAuthenticator, QSslSocket,
)
from .cookies import QNetworkCookie, QNetworkCookieJar
from .http_values import QAuthenticator, QHttpMultiPart, QHttpPart, QNetworkProxy, QNetworkRequest
from .cache import QAbstractNetworkCache, QNetworkCacheMetaData, QNetworkDiskCache
from .access import QNetworkAccessManager, QNetworkReply

__all__ = [
    "QAbstractNetworkCache", "QAbstractSocket", "QAuthenticator", "QHostAddress", "QHostInfo",
    "QHttpMultiPart", "QHttpPart", "QLocalServer", "QLocalSocket", "QNetworkAccessManager",
    "QNetworkAddressEntry", "QNetworkCacheMetaData", "QNetworkCookie", "QNetworkCookieJar",
    "QNetworkDatagram", "QNetworkDiskCache", "QNetworkInterface", "QNetworkProxy", "QNetworkReply",
    "QNetworkRequest", "QSsl", "QSslCertificate", "QSslCipher", "QSslConfiguration", "QSslError",
    "QSslKey", "QSslPreSharedKeyAuthenticator", "QSslSocket", "QTcpServer", "QTcpSocket", "QUdpSocket",
]
