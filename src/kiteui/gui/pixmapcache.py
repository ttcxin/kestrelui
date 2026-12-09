"""A bounded least-recently-used pixmap cache."""

from collections import OrderedDict
from threading import RLock

from .image import QPixmap


class QPixmapCache:
    """Store pixmap copies under string or generated keys, subject to a KiB limit."""

    class Key:
        """Opaque identifier for a generated cache entry."""

        __slots__ = ("_token",)

        def __init__(self, other=None):
            self._token = other._token if isinstance(other, QPixmapCache.Key) else None

        def __hash__(self):
            return hash(self._token)

        def __eq__(self, other):
            return isinstance(other, QPixmapCache.Key) and self._token is other._token

        def isValid(self):
            """Return whether this key still identifies a cached pixmap."""
            with QPixmapCache._lock:
                return self in QPixmapCache._entries

    _entries = OrderedDict()
    _limit = 10240
    _cost = 0
    _lock = RLock()

    @classmethod
    def cacheLimit(cls):
        """Return the cache limit in 1024-byte units."""
        return cls._limit

    @classmethod
    def setCacheLimit(cls, limit):
        """Set the limit and evict older entries as needed."""
        with cls._lock:
            cls._limit = max(0, int(limit))
            cls._trim()

    @classmethod
    def _trim(cls):
        while cls._cost > cls._limit * 1024:
            _, (_, cost) = cls._entries.popitem(last=False)
            cls._cost -= cost

    @classmethod
    def find(cls, key, pixmap=None):
        """Return a pixmap copy or None, or fill an output pixmap and return a boolean."""
        with cls._lock:
            entry = cls._entries.get(key)
            if entry is None:
                return None if pixmap is None else False
            cls._entries.move_to_end(key)
            result = QPixmap(entry[0])
        if pixmap is None:
            return result
        if pixmap.paintingActive():
            return False
        pixmap._image = result._image
        return True

    @classmethod
    def _store(cls, key, pixmap):
        cost = pixmap._image.sizeInBytes()
        if not cost or cost > cls._limit * 1024:
            return False
        cls.remove(key)
        cls._entries[key] = QPixmap(pixmap), cost
        cls._cost += cost
        cls._trim()
        return True

    @classmethod
    def insert(cls, *args):
        """Insert a named pixmap or allocate an opaque Key for a pixmap."""
        with cls._lock:
            if len(args) == 2:
                key, pixmap = args
                if not isinstance(key, str):
                    raise TypeError("expected a string cache key")
                return cls._store(key, pixmap)
            pixmap, = args
            key = cls.Key()
            key._token = object()
            return key if cls._store(key, pixmap) else cls.Key()

    @classmethod
    def remove(cls, key):
        """Remove an entry and release its cache cost."""
        with cls._lock:
            entry = cls._entries.pop(key, None)
            if entry is not None:
                cls._cost -= entry[1]

    @classmethod
    def replace(cls, key, pixmap):
        """Replace an existing entry, making it the most recently used."""
        with cls._lock:
            return key in cls._entries and cls._store(key, pixmap)

    @classmethod
    def clear(cls):
        """Evict all cached pixmaps and invalidate generated keys."""
        with cls._lock:
            cls._entries.clear()
            cls._cost = 0
