"""Network cache metadata and a size-limited disk cache."""

from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock

from ..core import QBuffer, QDateTime, QIODevice, QObject, QUrl
from ..core._compat_bytes import _bytearray


class QNetworkCacheMetaData:
    """URL, freshness and header metadata stored alongside a cached body."""

    def __init__(self, other=None):
        self._url = QUrl()
        self._expires = QDateTime()
        self._modified = QDateTime()
        self._save = True
        self._headers = []
        self._attributes = {}
        if isinstance(other, QNetworkCacheMetaData):
            self.__dict__.update(other.__dict__)
            self._headers, self._attributes = list(other._headers), dict(other._attributes)

    def isValid(self):
        """Return whether this metadata identifies a valid URL."""
        return not self._url.isEmpty() and self._url.isValid()

    def url(self):
        """Return the URL of this cache entry."""
        return QUrl(self._url)

    def setUrl(self, url):
        """Set the URL of this cache entry."""
        self._url = QUrl(url)

    def expirationDate(self):
        """Return the expiration date, if set."""
        return QDateTime(self._expires)

    def setExpirationDate(self, dateTime):
        """Set the expiration date."""
        self._expires = QDateTime(dateTime)

    def lastModified(self):
        """Return the stored Last-Modified date."""
        return QDateTime(self._modified)

    def setLastModified(self, dateTime):
        """Set the Last-Modified date."""
        self._modified = QDateTime(dateTime)

    def saveToDisk(self):
        """Return whether the body may be persisted."""
        return self._save

    def setSaveToDisk(self, allow):
        """Set whether the body may be persisted."""
        self._save = bool(allow)

    def rawHeaders(self):
        """Return the cached header name and value pairs."""
        return [(_bytearray(key), _bytearray(value)) for key, value in self._headers]

    def setRawHeaders(self, headers):
        """Replace the cached headers."""
        self._headers = [(bytes(key), bytes(value)) for key, value in headers]

    def attributes(self):
        """Return a copy of the cache entry's attributes."""
        return dict(self._attributes)

    def setAttributes(self, attributes):
        """Replace the cache entry's attributes."""
        self._attributes = dict(attributes)

    def swap(self, other):
        """Exchange cache metadata values."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__

    def __eq__(self, other):
        if not isinstance(other, QNetworkCacheMetaData):
            return NotImplemented
        return self.__dict__ == other.__dict__


class QAbstractNetworkCache(QObject):
    """Interface for associating response metadata and bytes with URLs."""

    def metaData(self, url):
        """Return the metadata for a cached URL."""
        raise NotImplementedError

    def updateMetaData(self, metaData):
        """Replace an existing entry's metadata."""
        raise NotImplementedError

    def data(self, url):
        """Open the body of an existing entry for reading."""
        raise NotImplementedError

    def remove(self, url):
        """Remove an entry with this URL."""
        raise NotImplementedError

    def cacheSize(self):
        """Return the total storage consumed by cache entries."""
        raise NotImplementedError

    def prepare(self, metaData):
        """Create a writable device for a new entry."""
        raise NotImplementedError

    def insert(self, device):
        """Commit the contents of a prepared device."""
        raise NotImplementedError

    def clear(self):
        """Remove all cache entries."""
        raise NotImplementedError


class QNetworkDiskCache(QAbstractNetworkCache):
    """Persist response bytes and metadata in an application-chosen directory."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._directory = None
        self._maximum = 50 * 1024 * 1024
        self._lock = RLock()
        self._pending = {}
        self._revision = 0

    def cacheDirectory(self):
        """Return the cache directory, including its trailing separator."""
        return str(self._directory) + os.sep if self._directory is not None else ""

    def setCacheDirectory(self, cacheDir):
        """Select and create a directory for the cache files."""
        with self._lock:
            self._revision += 1
            self._directory = Path(cacheDir).absolute() if cacheDir else None
            if self._directory is not None:
                self._directory.mkdir(parents=True, exist_ok=True)

    def maximumCacheSize(self):
        """Return the storage budget in bytes."""
        return self._maximum

    def setMaximumCacheSize(self, size):
        """Set the storage budget and remove old entries when necessary."""
        with self._lock:
            self._maximum = max(0, int(size))
            type(self).expire(self)

    def _entry(self, url):
        name = sha256(bytes(QUrl(url).toEncoded())).hexdigest() + ".kestrelcache"
        return self._directory / name if self._directory is not None else None

    def _read_entry(self, url):
        with self._lock:
            path = self._entry(url)
            if path is None:
                return None
            try:
                with path.open("rb") as file:
                    metadata = _read_metadata(file)
                    if metadata.isValid() and metadata._url == QUrl(url):
                        return metadata, file.read()
            except (OSError, ValueError, TypeError, KeyError, OverflowError):
                pass
            return None

    def metaData(self, url):
        """Return metadata for a stored URL, or an invalid value."""
        entry = self._read_entry(url)
        return entry[0] if entry is not None else QNetworkCacheMetaData()

    def data(self, url):
        """Return a readable buffer for a stored body, or None."""
        entry = self._read_entry(url)
        if entry is None:
            return None
        buffer = QBuffer(self)
        buffer.setData(entry[1])
        buffer.open(QIODevice.ReadOnly)
        return buffer

    def updateMetaData(self, metaData):
        """Replace the metadata while retaining the cached body."""
        with self._lock:
            entry = self._read_entry(metaData.url())
            if entry is not None:
                self._write_entry(metaData, entry[1])

    def _write_entry(self, metadata, data, revision=None):
        with self._lock:
            path = self._entry(metadata._url)
            if (path is None or not metadata._save or len(data) > self._maximum or
                    revision is not None and revision != self._revision):
                return
            temporary = None
            try:
                with NamedTemporaryFile(dir=path.parent, delete=False) as file:
                    temporary = Path(file.name)
                    file.write(_encode_metadata(metadata))
                    file.write(data)
                temporary.replace(path)
                type(self).expire(self)
            except (OSError, TypeError, ValueError):
                pass
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)

    def prepare(self, metaData):
        """Create a writable buffer for a cacheable entry."""
        if self._directory is None or not metaData.isValid() or not metaData.saveToDisk():
            return None
        device = QBuffer(self)
        device.open(QIODevice.WriteOnly)
        self._pending[device] = QNetworkCacheMetaData(metaData)
        return device

    def insert(self, device):
        """Commit an entry prepared by this cache."""
        metadata = self._pending.pop(device, None)
        if metadata is not None:
            self._write_entry(metadata, bytes(device.data()))
            device.deleteLater()

    def remove(self, url):
        """Remove cached data for the URL and report success."""
        with self._lock:
            self._revision += 1
            path = self._entry(url)
            try:
                if path is not None:
                    path.unlink()
                    return True
            except OSError:
                pass
            return False

    def _files(self):
        if self._directory is not None:
            for path in self._directory.glob("*.kestrelcache"):
                try:
                    stats = path.stat()
                except OSError:
                    continue
                yield stats.st_mtime_ns, stats.st_size, path

    def cacheSize(self):
        """Return the total bytes used by cached entries."""
        with self._lock:
            return sum(size for _, size, _ in self._files())

    def expire(self):
        """Evict oldest entries until the size budget is met."""
        with self._lock:
            files = sorted(self._files())
            total = sum(size for _, size, _ in files)
            for _, size, path in files:
                if total <= self._maximum:
                    break
                try:
                    path.unlink()
                    total -= size
                except OSError:
                    continue
            return total

    def clear(self):
        """Remove the cache files managed by this instance."""
        with self._lock:
            self._revision += 1
            for _, _, path in self._files():
                try:
                    path.unlink()
                except OSError:
                    continue

    def fileMetaData(self, fileName):
        """Read metadata stored in a KestrelUI cache file."""
        try:
            with Path(fileName).open("rb") as file:
                return _read_metadata(file)
        except (OSError, ValueError, TypeError, KeyError, OverflowError):
            return QNetworkCacheMetaData()


def _encode_metadata(metadata):
    return json.dumps({
        "format": 1,
        "url": bytes(metadata._url.toEncoded()).decode("ascii"),
        "headers": [(key.decode("latin-1"), value.decode("latin-1")) for key, value in metadata._headers],
        "attributes": {str(int(key)): value for key, value in metadata._attributes.items()
                       if isinstance(value, (str, bool, int, float))},
        "expires": metadata._expires.toMSecsSinceEpoch() if metadata._expires.isValid() else None,
        "modified": metadata._modified.toMSecsSinceEpoch() if metadata._modified.isValid() else None,
    }, separators=(",", ":")).encode("ascii") + b"\n"


def _read_metadata(file):
    line = file.readline(262145)
    if not line.endswith(b"\n"):
        raise ValueError("Invalid cache header")
    record = json.loads(line)
    if record["format"] != 1:
        raise ValueError("Unknown cache version")
    metadata = QNetworkCacheMetaData()
    metadata._url = QUrl.fromEncoded(record["url"].encode("ascii"))
    metadata._headers = [(key.encode("latin-1"), value.encode("latin-1")) for key, value in record["headers"]]
    metadata._attributes = {int(key): value for key, value in record["attributes"].items()}
    if record["expires"] is not None:
        metadata._expires = QDateTime.fromMSecsSinceEpoch(record["expires"])
    if record["modified"] is not None:
        metadata._modified = QDateTime.fromMSecsSinceEpoch(record["modified"])
    return metadata
