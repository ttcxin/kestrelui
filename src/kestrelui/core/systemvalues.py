"""UUIDs, random generation, version numbers, and platform metadata."""

from enum import IntEnum
import hashlib
import math
import platform
import random
import re
import struct
import sys
import sysconfig
from functools import total_ordering
from pathlib import Path
import uuid

from kestrelui import __version__
from kestrelui._version import QT_VERSION

from .bytearray import QByteArray, _bytes


class QUuid:
    """A 128-bit UUID with string and RFC 4122 representations."""

    class StringFormat(IntEnum):
        """Text serialization formats."""

        WithBraces = 0
        WithoutBraces = 1
        Id128 = 3

    class Variant(IntEnum):
        """UUID variant identifiers."""

        VarUnknown = -1
        NCS = 0
        DCE = 2
        Microsoft = 6
        Reserved = 7

    class Version(IntEnum):
        """RFC 4122 UUID version identifiers."""

        VerUnknown = -1
        Time = 1
        EmbeddedPOSIX = 2
        Name = 3
        Md5 = 3
        Random = 4
        Sha1 = 5

    def __init__(self, value=None, *fields):
        if fields:
            if len(fields) != 10:
                raise TypeError("QUuid expects 11 numeric fields")
            self._uuid = uuid.UUID(bytes=struct.pack(">IHH8B", value, *fields))
        elif isinstance(value, QUuid):
            self._uuid = value._uuid
        elif isinstance(value, uuid.UUID):
            self._uuid = value
        elif value is None:
            self._uuid = uuid.UUID(int=0)
        else:
            try:
                text = value if isinstance(value, str) else _bytes(value).decode("ascii")
                if not re.fullmatch(r"\{?[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\}?", text):
                    raise ValueError("invalid UUID text")
                if text.startswith("{") != text.endswith("}"):
                    raise ValueError("unbalanced UUID braces")
                self._uuid = uuid.UUID(text)
            except ValueError:
                self._uuid = uuid.UUID(int=0)

    @staticmethod
    def createUuid():
        """Return a randomly generated version 4 UUID."""
        return QUuid(uuid.uuid4())

    @staticmethod
    def fromString(string):
        """Parse a hyphenated UUID, allowing surrounding braces."""
        return QUuid(string)

    def toString(self, format=StringFormat.WithBraces):
        """Return a UUID string in the selected layout."""
        if format == self.Id128:
            return self._uuid.hex
        text = str(self._uuid)
        return text if format == self.WithoutBraces else "{" + text + "}"

    def toByteArray(self, format=StringFormat.WithBraces):
        """Return the UUID text as ASCII bytes."""
        return QByteArray(self.toString(format).encode())

    def toRfc4122(self):
        """Return the 16 UUID bytes in network byte order."""
        return QByteArray(self._uuid.bytes)

    @staticmethod
    def fromRfc4122(bytes_):
        """Construct from a sequence of 16 network-order bytes."""
        raw = _bytes(bytes_)
        return QUuid(uuid.UUID(bytes=raw)) if len(raw) == 16 else QUuid()

    def isNull(self):
        """Return whether all 128 bits are zero."""
        return self._uuid.int == 0

    def version(self):
        """Return the version encoded in an RFC variant UUID."""
        number = self._uuid.version
        return self.Version(number) if number in (1, 2, 3, 4, 5) else self.VerUnknown

    def variant(self):
        """Return the variant indicated by the UUID bit layout."""
        if self.isNull():
            return self.VarUnknown
        return {uuid.RESERVED_NCS: self.NCS, uuid.RFC_4122: self.DCE,
                uuid.RESERVED_MICROSOFT: self.Microsoft, uuid.RESERVED_FUTURE: self.Reserved}[self._uuid.variant]

    @staticmethod
    def createUuidV3(ns, baseData):
        """Derive a version 3 UUID from a namespace and UTF-8 text or bytes."""
        return QUuid._name_based(ns, baseData, 3)

    @staticmethod
    def createUuidV5(ns, baseData):
        """Derive a version 5 UUID from a namespace and UTF-8 text or bytes."""
        return QUuid._name_based(ns, baseData, 5)

    @staticmethod
    def _name_based(ns, data, version):
        value = QUuid(ns)._uuid.bytes + (data.encode("utf-8") if isinstance(data, str) else _bytes(data))
        digest = hashlib.md5(value, usedforsecurity=False) if version == 3 else hashlib.sha1(value, usedforsecurity=False)
        return QUuid(uuid.UUID(bytes=digest.digest()[:16], version=version))

    def __eq__(self, other):
        if not isinstance(other, QUuid):
            return NotImplemented
        return self._uuid == other._uuid

    def __lt__(self, other):
        if not isinstance(other, QUuid):
            return NotImplemented
        return (self.variant(), self._uuid) < (other.variant(), other._uuid)

    def __hash__(self):
        return hash(self._uuid)

    def __repr__(self):
        return f"kestrelui.QtCore.QUuid({self.toString()!r})"


class QRandomGenerator:
    """Random number stream with reproducible integer seeding."""

    def __init__(self, seedValue=1):
        self._shared = False
        if isinstance(seedValue, QRandomGenerator):
            if isinstance(seedValue._rng, random.SystemRandom):
                self._rng = random.SystemRandom()
            else:
                self._rng = random.Random()
                self._rng.setstate(seedValue._rng.getstate())
        else:
            self._rng = random.Random(seedValue)

    def seed(self, seedValue=1):
        """Reset an independently owned generator to the given seed."""
        if self._shared:
            raise ValueError("a shared generator cannot be reseeded")
        self._rng = random.Random(seedValue)

    def generate(self):
        """Return 32 random bits as an unsigned integer."""
        return self._rng.getrandbits(32)

    def generate64(self):
        """Return 64 random bits as an unsigned integer."""
        return self._rng.getrandbits(64)

    def generateDouble(self):
        """Return a float in the half-open interval [0, 1)."""
        return self._rng.random()

    def bounded(self, lowest, highest=None):
        """Return a number within a half-open range with an optional lower bound."""
        if highest is None:
            highest, lowest = lowest, 0
            if isinstance(highest, float):
                return self.generateDouble() * highest
        if isinstance(lowest, int) and isinstance(highest, int):
            return self._rng.randrange(lowest, highest)
        if not lowest < highest:
            raise ValueError("highest must exceed lowest")
        weight = self.generateDouble()
        result = lowest * (1.0 - weight) + highest * weight
        return result if result < highest else math.nextafter(highest, lowest)

    @staticmethod
    def global_():
        """Return the process-wide securely seeded generator."""
        return _GLOBAL_RANDOM

    @staticmethod
    def system():
        """Return the generator backed directly by the operating system."""
        return _SYSTEM_RANDOM

    @staticmethod
    def securelySeeded():
        """Create an independent generator seeded from the operating system."""
        return QRandomGenerator(random.SystemRandom().getrandbits(256))


_GLOBAL_RANDOM = QRandomGenerator.securelySeeded()
_GLOBAL_RANDOM._shared = True
_SYSTEM_RANDOM = QRandomGenerator()
_SYSTEM_RANDOM._rng = random.SystemRandom()
_SYSTEM_RANDOM._shared = True
QRandomGenerator.globalInstance = staticmethod(QRandomGenerator.global_)
setattr(QRandomGenerator, "global", staticmethod(QRandomGenerator.global_))


@total_ordering
class QVersionNumber:
    """Ordered integer segments of a dotted version number."""

    def __init__(self, *segments):
        if len(segments) == 1:
            first = segments[0]
            if isinstance(first, QVersionNumber):
                segments = first._segments
            elif not isinstance(first, int):
                segments = tuple(first)
        self._segments = tuple(segments)
        if any(not isinstance(seg, int) for seg in self._segments):
            raise TypeError("version segments must be integers")

    @staticmethod
    def fromString(string):
        """Return a parsed version and the starting index of its suffix."""
        version, index = [], 0
        for match in re.finditer(r"(?:\A|\.)([0-9]+)", string):
            if match.start() != index:
                break
            digits = match[1].lstrip("0") or "0"
            if len(digits) > 10 or int(digits) > 2**31 - 1:
                break
            version.append(int(digits))
            index = match.end()
        return QVersionNumber(version), index

    def toString(self):
        """Join the version segments with dots."""
        return ".".join(map(str, self._segments))

    def isNull(self):
        """Return whether the version has no segments."""
        return not self._segments

    def isNormalized(self):
        """Return whether there are no trailing zero segments."""
        return not self._segments or self._segments[-1] != 0

    def segments(self):
        """Return a copy of the version segments."""
        return list(self._segments)

    def segmentCount(self):
        """Return how many segments the version has."""
        return len(self._segments)

    def segmentAt(self, index):
        """Return the segment at index, or zero outside the range."""
        return self._segments[index] if 0 <= index < len(self._segments) else 0

    def majorVersion(self):
        """Return the major segment."""
        return self.segmentAt(0)

    def minorVersion(self):
        """Return the minor segment."""
        return self.segmentAt(1)

    def microVersion(self):
        """Return the micro segment."""
        return self.segmentAt(2)

    def normalized(self):
        """Return the version with trailing zeroes removed."""
        size = len(self._segments)
        while size and self._segments[size - 1] == 0:
            size -= 1
        return QVersionNumber(self._segments[:size])

    def isPrefixOf(self, other):
        """Return whether this version's segments start the other version."""
        return self._segments == other._segments[:len(self._segments)]

    @staticmethod
    def commonPrefix(v1, v2):
        """Return the identical leading segments of two versions."""
        prefix = []
        for left, right in zip(v1._segments, v2._segments):
            if left != right:
                break
            prefix.append(left)
        return QVersionNumber(prefix)

    @staticmethod
    def compare(v1, v2):
        """Return a negative, zero, or positive comparison result."""
        for left, right in zip(v1._segments, v2._segments):
            if left != right:
                return left - right
        if len(v1._segments) < len(v2._segments):
            return -v2._segments[len(v1._segments)] or -1
        if len(v1._segments) > len(v2._segments):
            return v1._segments[len(v2._segments)] or 1
        return 0

    def __lt__(self, other):
        if not isinstance(other, QVersionNumber):
            return NotImplemented
        return self.compare(self, other) < 0

    def __eq__(self, other):
        if not isinstance(other, QVersionNumber):
            return NotImplemented
        return self._segments == other._segments

    def __hash__(self):
        return hash(self._segments)

    def __repr__(self):
        args = ", ".join(map(str, self._segments))
        return f"kestrelui.QtCore.QVersionNumber({args})"


def _os_release():
    try:
        return platform.freedesktop_os_release()
    except OSError:
        return {}


def _architecture(machine):
    machine = machine.lower()
    if machine in ("amd64", "x64", "x86_64"):
        return "x86_64"
    if re.fullmatch(r"i[3-6]86|x86", machine):
        return "i386"
    if machine in ("arm64", "aarch64"):
        return "arm64"
    if machine.startswith("arm"):
        return "arm"
    return machine or "unknown"


class QSysInfo:
    """Information reported by the host system and Python build."""

    class Endian(IntEnum):
        """Byte order for the running Python process."""

        BigEndian = 0
        LittleEndian = 1
        ByteOrder = 1

    locals().update(Endian.__members__)
    ByteOrder = LittleEndian if sys.byteorder == "little" else BigEndian
    WordSize = struct.calcsize("P") * 8

    @staticmethod
    def productType():
        """Return an identifier for the operating-system product."""
        if sys.platform.startswith("linux"):
            return _os_release().get("ID", "unknown")
        return {"darwin": "osx", "win32": "windows"}.get(sys.platform, sys.platform)

    @staticmethod
    def productVersion():
        """Return the OS product version."""
        if sys.platform.startswith("linux"):
            return _os_release().get("VERSION_ID", "unknown")
        return (platform.mac_ver()[0] if sys.platform == "darwin" else platform.release()) or "unknown"

    @staticmethod
    def prettyProductName():
        """Return a user-readable operating-system name."""
        if sys.platform.startswith("linux"):
            return _os_release().get("PRETTY_NAME", "Linux")
        if sys.platform == "darwin":
            return f"macOS {QSysInfo.productVersion()}"
        return f"{platform.system()} {platform.release()}".strip()

    @staticmethod
    def kernelType():
        """Return the operating-system kernel identifier."""
        return "winnt" if sys.platform == "win32" else platform.system().lower()

    @staticmethod
    def kernelVersion():
        """Return the operating-system kernel version."""
        return platform.version() if sys.platform == "win32" else platform.release()

    @staticmethod
    def currentCpuArchitecture():
        """Return the architecture of the current machine."""
        return _architecture(platform.machine())

    @staticmethod
    def buildCpuArchitecture():
        """Return the architecture targeted by the Python interpreter."""
        multiarch = sysconfig.get_config_var("MULTIARCH")
        if multiarch:
            return _architecture(multiarch.split("-", 1)[0])
        build = sysconfig.get_platform().lower()
        if sys.platform == "win32":
            return "i386" if build == "win32" else _architecture(build.rsplit("-", 1)[-1])
        return QSysInfo.currentCpuArchitecture()

    @staticmethod
    def machineHostName():
        """Return the local network hostname."""
        return platform.node()


class QOperatingSystemVersion:
    """An operating-system family and up to three version segments."""

    class OSType(IntEnum):
        """Operating-system family identifiers from the Qt 5 API."""

        Unknown = 0
        Windows = 1
        MacOS = 2
        IOS = 3
        TvOS = 4
        WatchOS = 5
        Android = 6

    def __init__(self, osType=OSType.Unknown, vmajor=-1, vminor=-1, vmicro=-1):
        if isinstance(osType, QOperatingSystemVersion):
            self._type, self._segments = osType._type, osType._segments
        else:
            self._type = self.OSType(osType)
            values = (vmajor, vminor, vmicro)
            stop = next((i for i, value in enumerate(values) if value < 0), len(values))
            self._segments = values[:stop]

    @staticmethod
    def current():
        """Return the known family and version of the current operating system."""
        cls = QOperatingSystemVersion
        family = cls.currentType()
        if family == cls.Windows:
            data = sys.getwindowsversion()
            return cls(family, data.major, data.minor, data.build)
        if family == cls.MacOS:
            version = platform.mac_ver()[0]
        elif family == cls.Android and hasattr(sys, "getandroidapilevel"):
            version = platform.release()
        else:
            return cls(family)
        segments, _ = QVersionNumber.fromString(version)
        return cls(family, *segments.segments()[:3])

    @staticmethod
    def currentType():
        """Return the family of the current operating system."""
        cls = QOperatingSystemVersion
        if hasattr(sys, "getandroidapilevel"):
            return cls.Android
        return {"win32": cls.Windows, "darwin": cls.MacOS, "ios": cls.IOS,
                "tvos": cls.TvOS, "watchos": cls.WatchOS}.get(sys.platform, cls.Unknown)

    def type(self):
        """Return the operating-system family."""
        return self._type

    def majorVersion(self):
        """Return the major segment, or -1 if unknown."""
        return self._segments[0] if self._segments else -1

    def minorVersion(self):
        """Return the minor segment, or -1 if unknown."""
        return self._segments[1] if len(self._segments) > 1 else -1

    def microVersion(self):
        """Return the micro segment, or -1 if unknown."""
        return self._segments[2] if len(self._segments) > 2 else -1

    def segmentCount(self):
        """Return the count of known version segments."""
        return len(self._segments)

    def name(self):
        """Return a user-readable family name."""
        return {self.MacOS: "macOS", self.IOS: "iOS", self.TvOS: "tvOS",
                self.WatchOS: "watchOS", self.Unknown: ""}.get(self._type, self._type.name)

    def _compare(self, other):
        if not isinstance(other, QOperatingSystemVersion) or self._type != other._type:
            return None
        length = min(len(self._segments), len(other._segments))
        left, right = self._segments[:length], other._segments[:length]
        return (left > right) - (left < right)

    def __eq__(self, other):
        if not isinstance(other, QOperatingSystemVersion):
            return NotImplemented
        return (self._type, self._segments) == (other._type, other._segments)

    def __lt__(self, other):
        return self._compare(other) == -1

    def __le__(self, other):
        return self._compare(other) in (-1, 0)

    def __gt__(self, other):
        return self._compare(other) == 1

    def __ge__(self, other):
        return self._compare(other) in (0, 1)


for _class, _enums in ((QUuid, (QUuid.StringFormat, QUuid.Variant, QUuid.Version)),
                       (QOperatingSystemVersion, (QOperatingSystemVersion.OSType,))):
    for _enum in _enums:
        for _name, _member in _enum.__members__.items():
            setattr(_class, _name, _member)
del _class, _enums, _enum, _name, _member


for _name, _family, *_version in (
    ('AndroidJellyBean', 'Android', 4, 1),
    ('AndroidJellyBean_MR1', 'Android', 4, 2),
    ('AndroidJellyBean_MR2', 'Android', 4, 3),
    ('AndroidKitKat', 'Android', 4, 4),
    ('AndroidLollipop', 'Android', 5, 0),
    ('AndroidLollipop_MR1', 'Android', 5, 1),
    ('AndroidMarshmallow', 'Android', 6, 0),
    ('AndroidNougat', 'Android', 7, 0),
    ('AndroidNougat_MR1', 'Android', 7, 1),
    ('AndroidOreo', 'Android', 8, 0),
    ('MacOSBigSur', 'MacOS', 10, 16),
    ('MacOSCatalina', 'MacOS', 10, 15),
    ('MacOSHighSierra', 'MacOS', 10, 13),
    ('MacOSMojave', 'MacOS', 10, 14),
    ('MacOSSierra', 'MacOS', 10, 12),
    ('OSXElCapitan', 'MacOS', 10, 11),
    ('OSXMavericks', 'MacOS', 10, 9),
    ('OSXYosemite', 'MacOS', 10, 10),
    ('Windows10', 'Windows', 10),
    ('Windows7', 'Windows', 6, 1),
    ('Windows8', 'Windows', 6, 2),
    ('Windows8_1', 'Windows', 6, 3),
):
    setattr(QOperatingSystemVersion, _name,
            QOperatingSystemVersion(QOperatingSystemVersion.OSType[_family], *_version))
del _name, _family, _version


class QLibraryInfo:
    """Metadata about the installed KestrelUI library."""

    _compat_version = None

    class LibraryLocation(IntEnum):
        """Named installation locations from the Qt 5 API."""

        PrefixPath = 0
        DocumentationPath = 1
        HeadersPath = 2
        LibrariesPath = 3
        LibraryExecutablesPath = 4
        BinariesPath = 5
        PluginsPath = 6
        ImportsPath = 7
        Qml2ImportsPath = 8
        ArchDataPath = 9
        DataPath = 10
        TranslationsPath = 11
        ExamplesPath = 12
        TestsPath = 13
        SettingsPath = 100

    @staticmethod
    def location(loc):
        """Return a KestrelUI installation path, or an empty string for absent locations."""
        loc = QLibraryInfo.LibraryLocation(loc)
        if loc == QLibraryInfo.PrefixPath:
            return sys.prefix
        if loc == QLibraryInfo.BinariesPath:
            return sysconfig.get_path("scripts")
        if loc in (QLibraryInfo.DataPath, QLibraryInfo.LibrariesPath):
            return str(Path(__file__).resolve().parents[1])
        return ""

    LibraryPath = LibraryLocation
    path = location

    @staticmethod
    def version():
        """Return the native or active compatibility version as segments."""
        compat = sys.modules.get("kestrelui.compat")
        version = compat.QT_COMPAT_VERSION if compat and compat._finder.roots else __version__
        return QVersionNumber.fromString(QLibraryInfo._compat_version or version)[0]


for _name, _location in QLibraryInfo.LibraryLocation.__members__.items():
    setattr(QLibraryInfo, _name, _location)
del _name, _location
