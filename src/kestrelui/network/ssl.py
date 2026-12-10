"""TLS over the system library used by Python's ssl module."""

from enum import IntEnum, IntFlag
from pathlib import Path
import re
import socket
import ssl
from tempfile import TemporaryDirectory

from kestrelui.core._dispatch import _class_method, _signal

from ..core import QIODevice, QTimer, Signal
from ..core._compat_bytes import _bytearray
from ._work import _Work
from .socket import QTcpSocket, _in_progress, _wait_until


class QSsl:
    """Enumerations used by TLS configuration and certificate classes."""

    class SslProtocol(IntEnum):
        """Supported protocol selectors, subject to the system library."""

        UnknownProtocol = -1
        SslV3 = 0
        SslV2 = 1
        TlsV1_0 = 2
        TlsV1_1 = 3
        TlsV1_2 = 4
        AnyProtocol = 5
        TlsV1SslV3 = 6
        SecureProtocols = 7
        TlsV1_0OrLater = 8
        TlsV1_1OrLater = 9
        TlsV1_2OrLater = 10
        DtlsV1_0 = 11
        DtlsV1_0OrLater = 12
        DtlsV1_2 = 13
        DtlsV1_2OrLater = 14
        TlsV1_3 = 15
        TlsV1_3OrLater = 16

    class EncodingFormat(IntEnum):
        """Certificate and key encodings."""

        Pem = 0
        Der = 1

    class KeyAlgorithm(IntEnum):
        """Key algorithm identifiers."""

        Opaque = 0
        Rsa = 1
        Dsa = 2
        Ec = 3
        Dh = 4

    class KeyType(IntEnum):
        """Whether a key contains the private component."""

        PrivateKey = 0
        PublicKey = 1

    class AlternativeNameEntryType(IntEnum):
        """Subject alternative name categories."""

        EmailEntry = 0
        DnsEntry = 1
        IpAddressEntry = 2

    class SslOption(IntFlag):
        """TLS features which a configuration may disable."""

        SslOptionDisableEmptyFragments = 1
        SslOptionDisableSessionTickets = 2
        SslOptionDisableCompression = 4
        SslOptionDisableServerNameIndication = 8
        SslOptionDisableLegacyRenegotiation = 16
        SslOptionDisableSessionSharing = 32
        SslOptionDisableSessionPersistence = 64
        SslOptionDisableServerCipherPreference = 128

    SslOptions = SslOption
    locals().update(SslProtocol.__members__)
    locals().update(EncodingFormat.__members__)
    locals().update(KeyAlgorithm.__members__)
    locals().update(KeyType.__members__)
    locals().update(AlternativeNameEntryType.__members__)
    locals().update(SslOption.__members__)


class _PeerVerifyMode(IntEnum):
    VerifyNone = 0
    QueryPeer = 1
    VerifyPeer = 2
    AutoVerifyPeer = 3


def _bytes(data):
    return bytes(data.readAll() if hasattr(data, "readAll") else data)


def _certificate_blocks(data):
    return re.findall(rb"-----BEGIN CERTIFICATE-----[\s\S]*?-----END CERTIFICATE-----", data)


class QSslCertificate:
    """An X.509 certificate represented by its DER bytes."""

    class SubjectInfo(IntEnum):
        """Fields available in the certificate's subject or issuer name."""

        Organization = 0
        CommonName = 1
        LocalityName = 2
        OrganizationalUnitName = 3
        CountryName = 4
        StateOrProvinceName = 5
        DistinguishedNameQualifier = 6
        SerialNumber = 7
        EmailAddress = 8

    locals().update(SubjectInfo.__members__)
    _fields = ("organizationName", "commonName", "localityName", "organizationalUnitName",
               "countryName", "stateOrProvinceName", "dnQualifier", "serialNumber", "emailAddress")

    def __init__(self, data=b"", format=QSsl.Pem):
        self._info = {}
        if isinstance(data, QSslCertificate):
            self._der, self._info = data._der, data._info
            return
        data = _bytes(data)
        self._der = b""
        if format == QSsl.Der:
            if data[:1] == b"\x30":
                self._der = data
        else:
            blocks = _certificate_blocks(data)
            if blocks:
                try:
                    self._der = ssl.PEM_cert_to_DER_cert(blocks[0].decode("ascii"))
                except (ValueError, UnicodeError):
                    pass

    @staticmethod
    def fromData(data, format=QSsl.Pem):
        """Load all PEM certificates, or a single DER certificate."""
        data = _bytes(data)
        blocks = _certificate_blocks(data) if format == QSsl.Pem else [data]
        return [cert for block in blocks if not (cert := QSslCertificate(block, format)).isNull()]

    @staticmethod
    def fromPath(path, format=QSsl.Pem, syntax=0):
        """Load certificates from a file or a glob when requested."""
        import glob

        result = []
        for filename in glob.glob(path) if syntax else [path]:
            try:
                result.extend(QSslCertificate.fromData(Path(filename).read_bytes(), format))
            except OSError:
                continue
        return result

    def isNull(self):
        """Return whether there is any certificate material."""
        return not self._der

    def clear(self):
        """Discard the current certificate."""
        self._der, self._info = b"", {}

    def toDer(self):
        """Return the encoded DER bytes."""
        return _bytearray(self._der)

    def toPem(self):
        """Return the certificate as PEM bytes."""
        return _bytearray(ssl.DER_cert_to_PEM_cert(self._der).encode("ascii") if self._der else b"")

    def digest(self, algorithm=1):
        """Hash the DER encoding using the chosen QCryptographicHash algorithm."""
        from ..core import QCryptographicHash

        return QCryptographicHash.hash(self._der, algorithm)

    def _name_values(self, side, kind):
        name = self._fields[kind] if isinstance(kind, int) else (
            bytes(kind).decode("ascii") if not isinstance(kind, str) else kind)
        aliases = {"CN": "commonName", "O": "organizationName", "OU": "organizationalUnitName",
                   "C": "countryName", "L": "localityName", "ST": "stateOrProvinceName"}
        name = aliases.get(name, name)
        return [value for entry in self._info.get(side, ()) for field, value in entry if field == name]

    def subjectInfo(self, subject):
        """Return matching subject fields when metadata is available."""
        return self._name_values("subject", subject)

    def issuerInfo(self, subject):
        """Return matching issuer fields when metadata is available."""
        return self._name_values("issuer", subject)

    def subjectAlternativeNames(self):
        """Group the decoded alternative names by their name type."""
        result = {}
        for kind, value in self._info.get("subjectAltName", ()):
            key = {"DNS": QSsl.DnsEntry, "email": QSsl.EmailEntry, "IP Address": QSsl.IpAddressEntry}.get(kind)
            if key is not None:
                result.setdefault(key, []).append(value)
        return result

    def serialNumber(self):
        """Return the decoded serial number as hexadecimal fields."""
        serial = self._info.get("serialNumber", "").lower()
        return _bytearray(":".join(serial[i:i + 2] for i in range(0, len(serial), 2)).encode())

    def isSelfSigned(self):
        """Return whether the decoded issuer and subject coincide."""
        return bool(self._info.get("subject") and self._info.get("issuer") == self._info["subject"])

    def swap(self, other):
        """Exchange two certificates."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__

    def __eq__(self, other):
        if not isinstance(other, QSslCertificate):
            return NotImplemented
        return self._der == other._der

    def __hash__(self):
        return hash(self._der)


class QSslKey:
    """An encoded public or private key and optional passphrase."""

    def __init__(self, encoded=b"", algorithm=QSsl.Rsa, format=QSsl.Pem,
                 type=QSsl.PrivateKey, passPhrase=b""):
        if isinstance(encoded, QSslKey):
            self.__dict__.update(encoded.__dict__)
        else:
            self._data = _bytes(encoded)
            self._algorithm, self._format, self._type = algorithm, format, type
            self._password = bytes(passPhrase) or None

    def isNull(self):
        """Return whether key data is present."""
        return not self._data

    def clear(self):
        """Discard the key and passphrase."""
        self._data, self._password = b"", None

    def algorithm(self):
        """Return the supplied algorithm identifier."""
        return self._algorithm

    def type(self):
        """Return whether the key contains a private component."""
        return self._type

    def toPem(self, passPhrase=b""):
        """Return the originally supplied material when PEM encoded."""
        return _bytearray(self._data if self._format == QSsl.Pem else b"")

    def toDer(self, passPhrase=b""):
        """Return the originally supplied material when DER encoded."""
        return _bytearray(self._data if self._format == QSsl.Der else b"")

    def swap(self, other):
        """Exchange key material."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__

    def __eq__(self, other):
        if not isinstance(other, QSslKey):
            return NotImplemented
        return self._type == other._type and self._data == other._data


class QSslError:
    """A certificate verification error and its associated certificate."""

    class SslError(IntEnum):
        """Certificate and TLS error codes."""

        UnspecifiedError = -1
        NoError = 0
        UnableToGetIssuerCertificate = 1
        UnableToDecryptCertificateSignature = 2
        UnableToDecodeIssuerPublicKey = 3
        CertificateSignatureFailed = 4
        CertificateNotYetValid = 5
        CertificateExpired = 6
        InvalidNotBeforeField = 7
        InvalidNotAfterField = 8
        SelfSignedCertificate = 9
        SelfSignedCertificateInChain = 10
        UnableToGetLocalIssuerCertificate = 11
        UnableToVerifyFirstCertificate = 12
        CertificateRevoked = 13
        InvalidCaCertificate = 14
        PathLengthExceeded = 15
        InvalidPurpose = 16
        CertificateUntrusted = 17
        CertificateRejected = 18
        SubjectIssuerMismatch = 19
        AuthorityIssuerSerialNumberMismatch = 20
        NoPeerCertificate = 21
        HostNameMismatch = 22
        NoSslSupport = 23
        CertificateBlacklisted = 24
        CertificateStatusUnknown = 25
        OcspNoResponseFound = 26
        OcspMalformedRequest = 27
        OcspMalformedResponse = 28
        OcspInternalError = 29
        OcspTryLater = 30
        OcspSigRequred = 31
        OcspUnauthorized = 32
        OcspResponseCannotBeTrusted = 33
        OcspResponseCertIdUnknown = 34
        OcspResponseExpired = 35
        OcspStatusUnknown = 36

    locals().update(SslError.__members__)

    def __init__(self, error=NoError, certificate=None):
        if isinstance(error, QSslError):
            self._code, self._certificate, self._description = error._code, error._certificate, error._description
        else:
            self._code, self._certificate = self.SslError(error), QSslCertificate(certificate or b"")
            self._description = ""

    def error(self):
        """Return the reason code."""
        return self._code

    def certificate(self):
        """Return the certificate involved in this error, when available."""
        return QSslCertificate(self._certificate)

    def errorString(self):
        """Return a description of the verification result."""
        return self._description or re.sub(r"(?<=[a-z])(?=[A-Z])", " ", self._code.name)

    def __eq__(self, other):
        if not isinstance(other, QSslError):
            return NotImplemented
        return self._code == other._code and self._certificate == other._certificate


class QSslCipher:
    """Information about a configured or negotiated TLS cipher suite."""

    def __init__(self, name="", protocol=QSsl.UnknownProtocol):
        self._name, self._protocol, self._bits, self._version = name, protocol, 0, ""
        if isinstance(name, QSslCipher):
            self.__dict__.update(name.__dict__)

    def isNull(self):
        """Return whether this cipher has an identifying name."""
        return not self._name

    def name(self):
        """Return the OpenSSL cipher suite name."""
        return self._name

    def protocol(self):
        """Return the associated protocol selector."""
        return self._protocol

    def protocolString(self):
        """Return the library's protocol name."""
        return self._version

    def usedBits(self):
        """Return the reported effective encryption strength."""
        return self._bits

    def supportedBits(self):
        """Return the nominal strength of this cipher."""
        return self._bits

    def __eq__(self, other):
        if not isinstance(other, QSslCipher):
            return NotImplemented
        return (self._name, self._protocol) == (other._name, other._protocol)


class QSslPreSharedKeyAuthenticator:
    """Value object for a pre-shared key identity and key bytes."""

    def __init__(self, other=None):
        self._hint = self._identity = self._key = b""
        if isinstance(other, QSslPreSharedKeyAuthenticator):
            self.__dict__.update(other.__dict__)

    def identityHint(self):
        """Return the server's identity hint."""
        return _bytearray(self._hint)

    def identity(self):
        """Return the selected client identity."""
        return _bytearray(self._identity)

    def setIdentity(self, identity):
        """Set the proposed client identity."""
        self._identity = bytes(identity)

    def preSharedKey(self):
        """Return the stored pre-shared key."""
        return _bytearray(self._key)

    def setPreSharedKey(self, preSharedKey):
        """Store the proposed pre-shared key."""
        self._key = bytes(preSharedKey)

    def maximumIdentityLength(self):
        """Return the supported identity limit, or zero outside a handshake."""
        return 0

    def maximumPreSharedKeyLength(self):
        """Return the supported key limit, or zero outside a handshake."""
        return 0


_protocols = {
    "TLSv1": QSsl.TlsV1_0, "TLSv1.1": QSsl.TlsV1_1,
    "TLSv1.2": QSsl.TlsV1_2, "TLSv1.3": QSsl.TlsV1_3,
}


class QSslConfiguration:
    """Copyable policy and session data for a TLS socket."""

    class NextProtocolNegotiationStatus(IntEnum):
        """Status of application protocol negotiation."""

        NextProtocolNegotiationNone = 0
        NextProtocolNegotiationNegotiated = 1
        NextProtocolNegotiationUnsupported = 2

    locals().update(NextProtocolNegotiationStatus.__members__)
    _default = None

    def __init__(self, other=None):
        self._null = other is None
        self._protocol = QSsl.SecureProtocols
        self._verify = _PeerVerifyMode.AutoVerifyPeer
        self._depth = 0
        self._options = QSsl.SslOptionDisableCompression
        self._cas = None
        self._local_chain = ()
        self._key = QSslKey()
        self._ciphers = ()
        self._peer = QSslCertificate()
        self._cipher = QSslCipher()
        self._session_protocol = QSsl.UnknownProtocol
        self._alpn = ()
        self._negotiated = b""
        if isinstance(other, QSslConfiguration):
            self.__dict__.update(other.__dict__)

    def isNull(self):
        """Return whether the configuration is default-constructed and unmodified."""
        return self._null

    def protocol(self):
        """Return the configured protocol selector."""
        return self._protocol

    def setProtocol(self, protocol):
        """Select a protocol version or version range."""
        self._protocol, self._null = QSsl.SslProtocol(protocol), False

    def peerVerifyMode(self):
        """Return how the peer's certificate is checked."""
        return self._verify

    def setPeerVerifyMode(self, mode):
        """Set the certificate verification mode."""
        self._verify, self._null = _PeerVerifyMode(mode), False

    def peerVerifyDepth(self):
        """Return the requested verification depth."""
        return self._depth

    def setPeerVerifyDepth(self, depth):
        """Store a verification depth preference."""
        self._depth, self._null = int(depth), False

    def caCertificates(self):
        """Return the explicitly configured trust anchors or system defaults."""
        return self.systemCaCertificates() if self._cas is None else [QSslCertificate(c) for c in self._cas]

    def setCaCertificates(self, certificates):
        """Replace the default trust anchors with an explicit set."""
        self._cas, self._null = tuple(QSslCertificate(cert) for cert in certificates), False

    def addCaCertificate(self, certificate):
        """Add a trust anchor."""
        self.addCaCertificates([certificate])

    def addCaCertificates(self, certificates):
        """Add trust anchors to the active collection."""
        self.setCaCertificates(self.caCertificates() + list(certificates))

    def localCertificate(self):
        """Return the leaf certificate used to identify this endpoint."""
        return QSslCertificate(self._local_chain[0]) if self._local_chain else QSslCertificate()

    def setLocalCertificate(self, certificate):
        """Set the local leaf certificate."""
        self.setLocalCertificateChain([certificate])

    def localCertificateChain(self):
        """Return the configured certificate chain."""
        return [QSslCertificate(cert) for cert in self._local_chain]

    def setLocalCertificateChain(self, certificates):
        """Set the local certificate followed by intermediates."""
        self._local_chain, self._null = tuple(QSslCertificate(cert) for cert in certificates), False

    def privateKey(self):
        """Return the local private key."""
        return QSslKey(self._key)

    def setPrivateKey(self, key):
        """Set the local private key."""
        self._key, self._null = QSslKey(key), False

    def peerCertificate(self):
        """Return the peer's negotiated leaf certificate."""
        return QSslCertificate(self._peer)

    def peerCertificateChain(self):
        """Return the available peer certificates."""
        return [] if self._peer.isNull() else [self.peerCertificate()]

    def sessionCipher(self):
        """Return the negotiated cipher suite."""
        return QSslCipher(self._cipher)

    def sessionProtocol(self):
        """Return the negotiated protocol version."""
        return self._session_protocol

    def ciphers(self):
        """Return the configured cipher preferences."""
        return [QSslCipher(cipher) for cipher in self._ciphers] if self._ciphers else self.supportedCiphers()

    def setCiphers(self, ciphers):
        """Replace the cipher suite preferences."""
        if isinstance(ciphers, str):
            ciphers = ciphers.split(":")
        self._ciphers, self._null = tuple(QSslCipher(cipher) for cipher in ciphers), False

    def setSslOption(self, option, on):
        """Enable or disable a TLS option."""
        self._options = self._options | option if on else self._options & ~option
        self._null = False

    def testSslOption(self, option):
        """Return whether the selected TLS option is enabled."""
        return bool(self._options & option)

    def allowedNextProtocols(self):
        """Return the configured ALPN protocols."""
        return [_bytearray(protocol) for protocol in self._alpn]

    def setAllowedNextProtocols(self, protocols):
        """Set the list of ALPN protocols to advertise."""
        self._alpn, self._null = tuple(bytes(protocol) for protocol in protocols), False

    def nextNegotiatedProtocol(self):
        """Return the ALPN protocol negotiated with the peer."""
        return _bytearray(self._negotiated)

    def nextProtocolNegotiationStatus(self):
        """Return the result of application protocol negotiation."""
        return self.NextProtocolNegotiationNegotiated if self._negotiated else self.NextProtocolNegotiationNone

    @classmethod
    def defaultConfiguration(cls):
        """Return a copy of the process-wide defaults."""
        configuration = cls(cls._default)
        configuration._null = False
        return configuration

    @classmethod
    def setDefaultConfiguration(cls, configuration):
        """Replace defaults used by newly created sockets."""
        cls._default = cls(configuration)

    @staticmethod
    def systemCaCertificates():
        """Return trust anchors loaded by the system's OpenSSL defaults."""
        context = ssl.create_default_context()
        return [QSslCertificate(der, QSsl.Der) for der in context.get_ca_certs(binary_form=True)]

    @staticmethod
    def supportedCiphers():
        """List ciphers available in a default OpenSSL context."""
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        return [_cipher(row["name"], row["protocol"], row["strength_bits"])
                for row in context.get_ciphers()]

    def swap(self, other):
        """Exchange configuration contents."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__


def _cipher(name, protocol, bits):
    cipher = QSslCipher(name, _protocols.get(protocol, QSsl.UnknownProtocol))
    cipher._version, cipher._bits = protocol, bits
    return cipher


_versions = {
    QSsl.TlsV1_0: (ssl.TLSVersion.TLSv1, True),
    QSsl.TlsV1_1: (ssl.TLSVersion.TLSv1_1, True),
    QSsl.TlsV1_2: (ssl.TLSVersion.TLSv1_2, True),
    QSsl.TlsV1_3: (ssl.TLSVersion.TLSv1_3, True),
    QSsl.TlsV1_0OrLater: (ssl.TLSVersion.TLSv1, False),
    QSsl.TlsV1_1OrLater: (ssl.TLSVersion.TLSv1_1, False),
    QSsl.TlsV1_2OrLater: (ssl.TLSVersion.TLSv1_2, False),
    QSsl.TlsV1_3OrLater: (ssl.TLSVersion.TLSv1_3, False),
}


def _context(configuration, server, permissive=False):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
    mode = configuration._verify
    verify = not permissive and (mode in (_PeerVerifyMode.QueryPeer, _PeerVerifyMode.VerifyPeer) or
                                 mode == _PeerVerifyMode.AutoVerifyPeer and not server)
    context.check_hostname = verify and not server
    context.verify_mode = (ssl.CERT_OPTIONAL if server and mode == _PeerVerifyMode.QueryPeer else
                           ssl.CERT_REQUIRED) if verify else ssl.CERT_NONE
    if verify:
        if configuration._cas is None:
            context.load_default_certs(ssl.Purpose.CLIENT_AUTH if server else ssl.Purpose.SERVER_AUTH)
        elif configuration._cas:
            context.load_verify_locations(cadata=b"".join(bytes(cert.toPem()) for cert in configuration._cas).decode("ascii"))
    protocol = configuration._protocol
    if protocol in _versions:
        version, exact = _versions[protocol]
        context.minimum_version = version
        if exact:
            context.maximum_version = version
    elif protocol == QSsl.AnyProtocol:
        context.minimum_version = ssl.TLSVersion.MINIMUM_SUPPORTED
    elif protocol != QSsl.SecureProtocols:
        raise ValueError("Unsupported TLS protocol")
    if configuration.testSslOption(QSsl.SslOptionDisableSessionTickets):
        context.options |= ssl.OP_NO_TICKET
    if configuration._ciphers:
        suites = [cipher.name() for cipher in configuration._ciphers if not cipher.name().startswith("TLS_")]
        if suites:
            context.set_ciphers(":".join(suites))
    if configuration._alpn:
        context.set_alpn_protocols([protocol.decode("ascii") for protocol in configuration._alpn])
    if configuration._local_chain:
        if configuration._key.isNull() or configuration._key._format != QSsl.Pem:
            raise ValueError("TLS requires a matching PEM private key")
        with TemporaryDirectory(prefix="kestrelui-tls-") as directory:
            cert, key = Path(directory, "cert.pem"), Path(directory, "key.pem")
            cert.write_bytes(b"".join(bytes(item.toPem()) for item in configuration._local_chain))
            key.write_bytes(configuration._key._data)
            # A callable prevents OpenSSL from prompting interactively for a password.
            context.load_cert_chain(cert, key, lambda: configuration._key._password or b"")
    return context


_verify_codes = {
    2: QSslError.UnableToGetIssuerCertificate,
    7: QSslError.CertificateSignatureFailed,
    9: QSslError.CertificateNotYetValid,
    10: QSslError.CertificateExpired,
    18: QSslError.SelfSignedCertificate,
    19: QSslError.SelfSignedCertificateInChain,
    20: QSslError.UnableToGetLocalIssuerCertificate,
    21: QSslError.UnableToVerifyFirstCertificate,
    23: QSslError.CertificateRevoked,
    24: QSslError.InvalidCaCertificate,
    25: QSslError.PathLengthExceeded,
    26: QSslError.InvalidPurpose,
    27: QSslError.CertificateUntrusted,
    28: QSslError.CertificateRejected,
    62: QSslError.HostNameMismatch,
    64: QSslError.HostNameMismatch,
}


class QSslSocket(QTcpSocket):
    """A TCP socket with an optional nonblocking TLS layer."""

    class SslMode(IntEnum):
        """Whether and how the socket is performing TLS."""

        UnencryptedMode = 0
        SslClientMode = 1
        SslServerMode = 2

    PeerVerifyMode = _PeerVerifyMode
    locals().update(PeerVerifyMode.__members__)
    locals().update(SslMode.__members__)
    encrypted = Signal()
    encryptedBytesWritten = Signal(int)
    modeChanged = Signal(SslMode)
    sslErrors = Signal(list)
    peerVerifyError = Signal(QSslError)
    preSharedKeyAuthenticationRequired = Signal(QSslPreSharedKeyAuthenticator)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._configuration = QSslConfiguration.defaultConfiguration()
        self._tls_mode = self.UnencryptedMode
        self._tls_phase = ""
        self._verify_name = ""
        self._auto_encrypt = False
        self._ssl_errors = []
        self._ignore_all = False
        self._ignored = []
        self._want_read = True
        self._send_needs_read = self._receive_needs_write = False
        self._tls_work = _Work(self._context_ready, self)
        self._tls_buffer_timer = QTimer(self)
        self._tls_buffer_timer.setSingleShot(True)
        self._tls_buffer_timer.timeout.connect(self._read_ready)
        self._retry_allowed = False
        self._retry_tunnel = None

    @staticmethod
    def supportsSsl():
        """Return whether Python's OpenSSL-backed TLS module is available."""
        return bool(ssl.OPENSSL_VERSION_NUMBER)

    @staticmethod
    def sslLibraryVersionString():
        """Return the OpenSSL version reported by Python."""
        return ssl.OPENSSL_VERSION

    sslLibraryBuildVersionString = sslLibraryVersionString

    @staticmethod
    def sslLibraryVersionNumber():
        """Return the OpenSSL numeric version reported by Python."""
        return ssl.OPENSSL_VERSION_NUMBER

    sslLibraryBuildVersionNumber = sslLibraryVersionNumber

    def mode(self):
        """Return the TLS role of the socket."""
        return self._tls_mode

    def isEncrypted(self):
        """Return whether a TLS session has been negotiated."""
        return self._tls_phase == "encrypted"

    def sslConfiguration(self):
        """Return a copy of the socket's configuration and session metadata."""
        return QSslConfiguration(self._configuration)

    def setSslConfiguration(self, configuration):
        """Apply a configuration to the next handshake."""
        self._configuration = QSslConfiguration(configuration)

    def protocol(self):
        """Return the configured protocol selector."""
        return self._configuration.protocol()

    def setProtocol(self, protocol):
        """Set the TLS protocol selector."""
        self._configuration.setProtocol(protocol)

    def peerVerifyMode(self):
        """Return the configured certificate verification mode."""
        return self._configuration.peerVerifyMode()

    def setPeerVerifyMode(self, mode):
        """Set the certificate verification mode."""
        self._configuration.setPeerVerifyMode(mode)

    def peerVerifyDepth(self):
        """Return the requested verification depth."""
        return self._configuration.peerVerifyDepth()

    def setPeerVerifyDepth(self, depth):
        """Store the verification depth preference."""
        self._configuration.setPeerVerifyDepth(depth)

    def peerVerifyName(self):
        """Return the explicit certificate hostname override."""
        return self._verify_name

    def setPeerVerifyName(self, hostName):
        """Use a specific hostname for certificate verification and SNI."""
        self._verify_name = str(hostName)

    def localCertificate(self):
        """Return the local certificate."""
        return self._configuration.localCertificate()

    def setLocalCertificate(self, certificate, format=QSsl.Pem):
        """Set the local certificate from a certificate or file path."""
        if not isinstance(certificate, QSslCertificate):
            certificate = QSslCertificate(Path(certificate).read_bytes(), format)
        self._configuration.setLocalCertificate(certificate)

    def localCertificateChain(self):
        """Return the configured local certificate chain."""
        return self._configuration.localCertificateChain()

    def setLocalCertificateChain(self, certificates):
        """Set the local certificate chain."""
        self._configuration.setLocalCertificateChain(certificates)

    def privateKey(self):
        """Return the configured private key."""
        return self._configuration.privateKey()

    def setPrivateKey(self, key, algorithm=QSsl.Rsa, format=QSsl.Pem, passPhrase=b""):
        """Set a private key from a key object or file path."""
        if not isinstance(key, QSslKey):
            key = QSslKey(Path(key).read_bytes(), algorithm, format, QSsl.PrivateKey, passPhrase)
        self._configuration.setPrivateKey(key)

    def peerCertificate(self):
        """Return the negotiated leaf certificate."""
        return self._configuration.peerCertificate()

    def peerCertificateChain(self):
        """Return the available peer certificate chain."""
        return self._configuration.peerCertificateChain()

    def sessionCipher(self):
        """Return the active session cipher."""
        return self._configuration.sessionCipher()

    def sessionProtocol(self):
        """Return the active TLS protocol version."""
        return self._configuration.sessionProtocol()

    def caCertificates(self):
        """Return the trust anchors used by this socket."""
        return self._configuration.caCertificates()

    def setCaCertificates(self, certificates):
        """Replace this socket's trust anchors."""
        self._configuration.setCaCertificates(certificates)

    def addCaCertificates(self, certificates, format=QSsl.Pem, syntax=0):
        """Add certificates from a list or path."""
        if isinstance(certificates, (str, Path)):
            certificates = QSslCertificate.fromPath(certificates, format, syntax)
            if not certificates:
                return False
        self._configuration.addCaCertificates(certificates)
        return True

    def addCaCertificate(self, certificate):
        """Add a single trust anchor."""
        self._configuration.addCaCertificate(certificate)

    def connectToHostEncrypted(self, hostName, port, sslPeerName=None,
                               mode=QIODevice.ReadWrite, protocol=QTcpSocket.AnyIPProtocol):
        """Connect to a host and start TLS as soon as TCP connects."""
        if sslPeerName is not None and not isinstance(sslPeerName, str):
            if isinstance(mode, self.NetworkLayerProtocol):
                protocol = mode
            mode, sslPeerName = sslPeerName, None
        if sslPeerName is not None:
            type(self).setPeerVerifyName(self, sslPeerName)
        if self._state in (self.UnconnectedState, self.BoundState):
            self._auto_encrypt = self._retry_allowed = True
        QTcpSocket.connectToHost(self, hostName, port, mode, protocol)

    def _connected(self):
        super()._connected()
        if self._auto_encrypt and self._state == self.ConnectedState and not self._tls_phase:
            type(self).startClientEncryption(self)

    def startClientEncryption(self):
        """Start a client TLS handshake on the established connection."""
        self._start_tls(self.SslClientMode)

    def startServerEncryption(self):
        """Start a server TLS handshake using the configured certificate and key."""
        self._start_tls(self.SslServerMode)

    def _start_tls(self, mode, permissive=False):
        if self._sock is None or self._state != self.ConnectedState or (
                self._tls_phase and self._tls_phase not in ("retry", "proxy-retry")):
            return
        self._tls_phase = "context"
        self._update_watches()
        if self._tls_mode != mode:
            self._tls_mode = mode
            _signal(self, "modeChanged").emit(mode)
        if self._tls_phase == "context":
            self._tls_work._submit(_context, type(self).sslConfiguration(self), mode == self.SslServerMode, permissive)

    def _context_ready(self, future):
        if self._tls_phase != "context" or self._sock is None:
            return
        server = self._tls_mode == self.SslServerMode
        hostname = self._verify_name or self._peer_name
        try:
            context = future.result()
            # OpenSSL handles IP hostname checks without sending SNI.
            sock = context.wrap_socket(self._sock, server_side=server,
                                       server_hostname=None if server else hostname,
                                       do_handshake_on_connect=False)
            self._install(sock)
        except (OSError, ValueError, UnicodeError) as error:
            self._tls_failed(error)
            return
        self._tls_phase = "handshake"
        self._handshake()

    def _handshake(self):
        try:
            self._sock.do_handshake()
        except ssl.SSLWantReadError:
            self._want_read = True
        except ssl.SSLWantWriteError:
            self._want_read = False
        except ssl.SSLCertVerificationError as error:
            self._verification_failed(error)
            return
        except OSError as error:
            self._tls_failed(error)
            return
        else:
            sock = self._sock
            self._tls_phase = "encrypted"
            cert = QSslCertificate(sock.getpeercert(binary_form=True) or b"", QSsl.Der)
            cert._info = sock.getpeercert() or {}
            self._configuration._peer = cert
            self._configuration._cipher = _cipher(*sock.cipher())
            self._configuration._session_protocol = _protocols.get(sock.version(), QSsl.UnknownProtocol)
            self._configuration._negotiated = (sock.selected_alpn_protocol() or "").encode("ascii")
            self._update_watches()
            _signal(self, "encrypted").emit()
            if self._sock is sock:
                self._read_ready()
            return
        self._update_watches()

    def _verification_failed(self, exception):
        error = QSslError(_verify_codes.get(exception.verify_code, QSslError.UnspecifiedError))
        error._description = exception.verify_message
        self._ssl_errors = [error]
        sock = self._sock
        _signal(self, "peerVerifyError").emit(error)
        _signal(self, "sslErrors").emit(list(self._ssl_errors))
        if self._sock is not sock:
            return
        ignored = self._ignore_all or error in self._ignored or type(self).peerVerifyMode(self) == self.QueryPeer
        if ignored and self._retry_allowed and self._tls_mode == self.SslClientMode:
            self._retry_allowed = False
            endpoint = self._peer
            family = sock.family
            try:
                replacement = socket.socket(family, socket.SOCK_STREAM)
                self._tls_phase = "retry"
                self._install(replacement)
                result = replacement.connect_ex(endpoint)
                if result == 0:
                    self._retry_ready()
                elif result not in _in_progress:
                    raise OSError(result, "TLS retry connection failed")
                else:
                    self._update_watches()
                return
            except OSError as retry_error:
                exception = retry_error
        self._tls_failed(exception)

    def _retry_ready(self):
        error = self._sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
        if error:
            self._tls_failed(OSError(error, "TLS retry connection failed"))
        elif self._retry_tunnel is None:
            self._start_tls(self.SslClientMode, True)
        else:
            self._tls_phase = "proxy-retry"
            self._update_watches()
            self._retry_tunnel()

    def ignoreSslErrors(self, errors=None):
        """Allow a new unverified client handshake after selected errors."""
        self._ignore_all = errors is None
        self._ignored = [] if errors is None else list(errors)

    def _tls_failed(self, error):
        sock = self._sock
        self._set_error(self.SslHandshakeFailedError, str(error))
        if self._sock is sock:
            self._finish_disconnect()

    def _update_watches(self):
        if self._sock is None:
            return
        phase = self._tls_phase
        if phase == "context":
            read = write = False
        elif phase == "retry":
            read, write = False, True
        elif phase == "handshake":
            read, write = self._want_read, not self._want_read
        elif phase == "encrypted":
            read = self._send_needs_read or (not self._receive_needs_write and not self._read_suspended and (
                not self._read_limit or len(self._pending) < self._read_limit))
            write = self._receive_needs_write or (bool(self._out) and not self._send_needs_read)
            if read and not self._send_needs_read and self._sock.pending() and not self._tls_buffer_timer.isActive():
                self._tls_buffer_timer.start(0)
        else:
            return super()._update_watches()
        self._read_watch.setEnabled(read)
        self._write_watch.setEnabled(write)

    def _read_ready(self, *_):
        if self._tls_phase == "handshake":
            self._handshake()
        elif self._tls_phase == "encrypted" and self._send_needs_read:
            super()._write_ready()
        elif self._tls_phase in ("", "proxy-retry", "encrypted"):
            super()._read_ready()

    def _write_ready(self, *_):
        if self._tls_phase == "retry":
            self._retry_ready()
        elif self._tls_phase == "handshake":
            self._handshake()
        elif self._tls_phase == "encrypted" and self._receive_needs_write:
            super()._read_ready()
        elif self._tls_phase in ("", "proxy-retry", "encrypted"):
            super()._write_ready()

    def _receive(self, maximum):
        self._receive_needs_write = False
        try:
            return super()._receive(maximum)
        except ssl.SSLWantReadError as error:
            raise BlockingIOError from error
        except ssl.SSLWantWriteError as error:
            self._receive_needs_write = True
            raise BlockingIOError from error

    def _send(self, data):
        self._send_needs_read = False
        try:
            count = super()._send(data)
        except ssl.SSLWantReadError as error:
            self._send_needs_read = True
            raise BlockingIOError from error
        except ssl.SSLWantWriteError as error:
            raise BlockingIOError from error
        return count

    def waitForEncrypted(self, msecs=30000):
        """Wait until a TLS handshake completes or the connection ends."""
        return _wait_until(_class_method(self, "isEncrypted"), lambda: self._state != self.UnconnectedState, msecs)

    def _finish_disconnect(self):
        self._tls_work._cancel()
        self._tls_buffer_timer.stop()
        self._tls_phase = ""
        self._auto_encrypt = self._retry_allowed = False
        self._send_needs_read = self._receive_needs_write = False
        if self._tls_mode != self.UnencryptedMode:
            self._tls_mode = self.UnencryptedMode
            _signal(self, "modeChanged").emit(self._tls_mode)
        super()._finish_disconnect()
