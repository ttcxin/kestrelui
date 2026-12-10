"""IP addresses, system name resolution, and network interface information."""

from enum import IntEnum, IntFlag
from itertools import count
import ipaddress
from pathlib import Path
import socket
import struct
import sys

from ._work import _Work


class _Protocol(IntEnum):
    """Internet address families."""

    UnknownNetworkLayerProtocol = -1
    IPv4Protocol = 0
    IPv6Protocol = 1
    AnyIPProtocol = 2


class QHostAddress:
    """An IPv4 or IPv6 address, optionally including an IPv6 scope."""

    class SpecialAddress(IntEnum):
        """Well-known addresses accepted by the constructor."""

        Null = 0
        Broadcast = 1
        LocalHost = 2
        LocalHostIPv6 = 3
        AnyIPv6 = 5
        AnyIPv4 = 6
        Any = 4

    class ConversionModeFlag(IntFlag):
        """IPv4/IPv6 equivalences permitted by isEqual."""

        ConvertV4MappedToIPv4 = 1
        ConvertV4CompatToIPv4 = 2
        ConvertUnspecifiedAddress = 4
        ConvertLocalHost = 8
        TolerantConversion = 255
        StrictConversion = 0

    ConversionMode = ConversionModeFlag
    locals().update(SpecialAddress.__members__)
    locals().update(ConversionModeFlag.__members__)

    def __init__(self, address=None):
        self.clear()
        if address is not None:
            self.setAddress(address)

    def clear(self):
        """Reset to a null address."""
        self._ip = None
        self._any = False

    def setAddress(self, address):
        """Replace this address from a numeric value, string, or special address."""
        if isinstance(address, QHostAddress):
            self._ip, self._any = address._ip, address._any
            return True
        self.clear()
        if isinstance(address, self.SpecialAddress):
            self._any = address == self.Any
            address = (None, "255.255.255.255", "127.0.0.1", "::1", "0.0.0.0",
                       "::", "0.0.0.0")[address]
        try:
            if isinstance(address, str):
                address = address.strip()
                if any(character.isspace() for character in address):
                    return False
                if ":" not in address and address:
                    address = socket.inet_aton(address)
            if address is not None:
                self._ip = ipaddress.ip_address(address)
        except (OSError, ValueError):
            return False
        return True

    def protocol(self):
        """Return the address family."""
        if self._any:
            return _Protocol.AnyIPProtocol
        if self._ip is None:
            return _Protocol.UnknownNetworkLayerProtocol
        return _Protocol.IPv4Protocol if self._ip.version == 4 else _Protocol.IPv6Protocol

    def toString(self):
        """Return the conventional printable form."""
        ip = self._ip
        if isinstance(ip, ipaddress.IPv6Address):
            suffix = "%" + self.scopeId() if self.scopeId() else ""
            if ip.ipv4_mapped is not None:
                return "::ffff:" + str(ip.ipv4_mapped) + suffix
            if 65536 <= int(ip) < 2 ** 32:
                return "::" + str(ipaddress.IPv4Address(int(ip))) + suffix
        return "" if ip is None else str(ip)

    def toIPv4Address(self):
        """Return a 32-bit address, or zero when it cannot be represented."""
        ip = self._ip
        if isinstance(ip, ipaddress.IPv6Address):
            ip = ip.ipv4_mapped
        return int(ip) if ip is not None else 0

    def toIPv6Address(self):
        """Return the 16-byte IPv6 representation."""
        if isinstance(self._ip, ipaddress.IPv6Address):
            return self._ip.packed
        ipv4 = self.toIPv4Address()
        return b"\0" * 10 + (b"\xff\xff" if ipv4 else b"\0\0") + ipv4.to_bytes(4, "big")

    def scopeId(self):
        """Return the IPv6 interface scope, if present."""
        return getattr(self._ip, "scope_id", None) or ""

    def setScopeId(self, id):
        """Set or clear the scope of an IPv6 address."""
        if self.protocol() == _Protocol.IPv6Protocol:
            suffix = "%" + id if id else ""
            self._ip = ipaddress.IPv6Address(str(self._ip).split("%", 1)[0] + suffix)

    def isNull(self):
        """Return whether the address is invalid or unset."""
        return self._ip is None

    def isLoopback(self):
        """Return whether this denotes the local loopback."""
        return bool(self._ip and (self._ip.is_loopback or
                    (self.toIPv4Address() >> 24) == 127))

    def isMulticast(self):
        """Return whether this denotes an IP multicast group."""
        return bool(self._ip and self._ip.is_multicast)

    def isLinkLocal(self):
        """Return whether this address has link-local scope."""
        return bool(self._ip and self._ip.is_link_local)

    def isGlobal(self):
        """Return whether the address has global scope."""
        if self._ip is None:
            return False
        ip = getattr(self._ip, "ipv4_mapped", None) or self._ip
        if ip.version == 4 and ((int(ip) >> 24) in (0, 127) or int(ip) >> 28 == 15):
            return False
        return not (ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified)

    def isBroadcast(self):
        """Return whether this denotes the IPv4 limited broadcast."""
        return self == self.Broadcast

    def isSiteLocal(self):
        """Return whether this is an IPv6 site-local address."""
        return bool(getattr(self._ip, "is_site_local", False))

    def isUniqueLocalUnicast(self):
        """Return whether this is in the IPv6 unique-local range."""
        return self.isInSubnet(QHostAddress("fc00::"), 7)

    def isEqual(self, other, mode=TolerantConversion):
        """Compare addresses with optional cross-family equivalences."""
        other = QHostAddress(other)
        if self == other:
            return True
        if self.isNull() or other.isNull() or self.protocol() == other.protocol():
            return False
        mode = self.ConversionMode(mode)
        if mode & self.ConvertUnspecifiedAddress and self._ip.is_unspecified and other._ip.is_unspecified:
            return True
        first, second = self._ip, other._ip
        if first.version == 4:
            first, second = second, first
        if first.version != 6 or second.version != 4:
            return False
        if mode & self.ConvertV4MappedToIPv4 and first.ipv4_mapped == second:
            return True
        if mode & self.ConvertV4CompatToIPv4 and 1 < int(first) == int(second):
            return True
        return bool(mode & self.ConvertLocalHost and int(first) == 1 and str(second) == "127.0.0.1")

    def isInSubnet(self, subnet, netmask=None):
        """Check membership in a subnet specified by address and prefix length."""
        if netmask is None:
            subnet, netmask = subnet
        subnet = QHostAddress(subnet)
        if self.isNull() or subnet.isNull() or self.protocol() != subnet.protocol():
            return False
        try:
            return self._ip in ipaddress.ip_network((subnet._ip, netmask), strict=False)
        except ValueError:
            return False

    @staticmethod
    def parseSubnet(subnet):
        """Return the masked network address and prefix length, or (null, -1)."""
        address, divider, prefix = str(subnet).strip().partition("/")
        try:
            if divider and not prefix:
                raise ValueError
            if ":" not in address:
                parts = address.split(".")
                if not all(part.isascii() and part.isdecimal() and int(part) < 256 for part in parts):
                    raise ValueError
                address = ".".join([str(int(part)) for part in parts] + ["0"] * (4 - len(parts)))
                if not divider:
                    prefix = str(8 * len(parts))
            network = ipaddress.ip_network(address + ("/" + prefix if prefix else ""), strict=False)
            return QHostAddress(str(network.network_address)), network.prefixlen
        except ValueError:
            return QHostAddress(), -1

    def swap(self, other):
        """Exchange addresses with another value."""
        self._ip, other._ip = other._ip, self._ip
        self._any, other._any = other._any, self._any

    def __eq__(self, other):
        if isinstance(other, self.SpecialAddress):
            other = QHostAddress(other)
        if not isinstance(other, QHostAddress):
            return NotImplemented
        return self._key() == other._key()

    def _key(self):
        if self._ip is None:
            return -1, 0
        return self.protocol(), int(self._ip)

    def __hash__(self):
        return hash(self._key())


class QHostInfo:
    """The addresses or error from a hostname lookup."""

    class HostInfoError(IntEnum):
        """Outcomes of the resolver."""

        NoError = 0
        HostNotFound = 1
        UnknownError = 2

    locals().update(HostInfoError.__members__)
    _ids = count()
    _lookups = {}

    def __init__(self, id=-1):
        if isinstance(id, QHostInfo):
            self._id, self._name, self._error, self._message = id._id, id._name, id._error, id._message
            self.setAddresses(id._addresses)
        else:
            self._id, self._name, self._error, self._message = int(id), "", self.NoError, "Unknown error"
            self._addresses = []

    def lookupId(self):
        """Return the identifier of this lookup."""
        return self._id

    def setLookupId(self, id):
        """Set the identifier of this lookup."""
        self._id = int(id)

    def hostName(self):
        """Return the resolved or queried host name."""
        return self._name

    def setHostName(self, name):
        """Set the host name."""
        self._name = str(name)

    def addresses(self):
        """Return copies of the resolved addresses."""
        return [QHostAddress(address) for address in self._addresses]

    def setAddresses(self, addresses):
        """Set the resolved addresses."""
        self._addresses = [QHostAddress(address) for address in addresses]

    def error(self):
        """Return the lookup error code."""
        return self._error

    def setError(self, error):
        """Set the lookup error code."""
        self._error = self.HostInfoError(error)

    def errorString(self):
        """Return a human-readable description of the result."""
        return self._message

    def setErrorString(self, message):
        """Set the result description."""
        self._message = str(message)

    @staticmethod
    def localHostName():
        """Return the system's local hostname."""
        return socket.gethostname()

    @staticmethod
    def localDomainName():
        """Return the suffix configured in the system hostname."""
        return socket.gethostname().partition(".")[2]

    @classmethod
    def fromName(cls, name):
        """Resolve a name synchronously with the system resolver."""
        result = cls()
        result._name = name
        try:
            records = socket.getaddrinfo(name, 0, type=socket.SOCK_STREAM)
            addresses = dict.fromkeys(row[4][0] for row in records)
            result.setAddresses(addresses)
            if QHostAddress(name).isNull() is False:
                try:
                    result._name = socket.getnameinfo(records[0][4], socket.NI_NAMEREQD)[0]
                except OSError:
                    pass
        except (OSError, UnicodeError) as error:
            result._error = cls.HostNotFound if isinstance(error, socket.gaierror) else cls.UnknownError
            result._message = str(error)
        return result

    @classmethod
    def lookupHost(cls, name, slot):
        """Resolve a name asynchronously and call slot in the calling thread."""
        lookup_id = next(cls._ids)

        def deliver(future):
            worker = cls._lookups.pop(lookup_id, None)
            if worker is not None:
                worker.deleteLater()
                result = future.result()
                result.setLookupId(lookup_id)
                slot(result)

        worker = cls._lookups[lookup_id] = _Work(deliver)
        worker._submit(cls.fromName, name)
        return lookup_id

    @classmethod
    def abortHostLookup(cls, lookupId):
        """Cancel delivery of a pending lookup."""
        worker = cls._lookups.pop(lookupId, None)
        if worker is not None:
            worker._cancel()
            worker.deleteLater()


class QNetworkAddressEntry:
    """An interface address with its netmask and optional broadcast address."""

    def __init__(self, other=None):
        self._ip = other.ip() if other is not None else QHostAddress()
        self._mask = other.netmask() if other is not None else QHostAddress()
        self._broadcast = other.broadcast() if other is not None else QHostAddress()
        self._prefix = other.prefixLength() if other is not None else -1

    def ip(self):
        """Return the interface address."""
        return QHostAddress(self._ip)

    def setIp(self, address):
        """Set the interface address."""
        self._ip = QHostAddress(address)

    def netmask(self):
        """Return the subnet mask."""
        return QHostAddress(self._mask)

    def setNetmask(self, mask):
        """Set the subnet mask and derive the prefix length."""
        self._mask = QHostAddress(mask)
        bits = self._mask._ip
        encoded = bin(int(bits))[2:].zfill(bits.max_prefixlen) if bits is not None else ""
        self._prefix = encoded.count("1") if encoded == "".join(sorted(encoded, reverse=True)) and encoded else -1

    def prefixLength(self):
        """Return the subnet prefix length, or -1 when unset."""
        return self._prefix

    def setPrefixLength(self, length):
        """Set the prefix length and compute its address-family mask."""
        ip = self._ip._ip
        try:
            self.setNetmask(str(ipaddress.ip_network((ip, length), strict=False).netmask))
        except (TypeError, ValueError):
            self.setNetmask(QHostAddress())

    def broadcast(self):
        """Return the broadcast address."""
        return QHostAddress(self._broadcast)

    def setBroadcast(self, address):
        """Set the broadcast address."""
        self._broadcast = QHostAddress(address)

    def swap(self, other):
        """Exchange address entries."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__

    def __eq__(self, other):
        if not isinstance(other, QNetworkAddressEntry):
            return NotImplemented
        return self.__dict__ == other.__dict__


class QNetworkInterface:
    """Snapshot of an OS network interface."""

    class InterfaceFlag(IntFlag):
        """Properties reported for an interface."""

        IsUp = 1
        IsRunning = 2
        CanBroadcast = 4
        IsLoopBack = 8
        IsPointToPoint = 16
        CanMulticast = 32

    class InterfaceType(IntEnum):
        """Known network medium types."""

        Unknown = 0
        Loopback = 1
        Virtual = 2
        Ethernet = 3
        Slip = 4
        CanBus = 5
        Ppp = 6
        Fddi = 7
        Wifi = 8
        Ieee80211 = 8
        Phonet = 9
        Ieee802154 = 10
        SixLoWPAN = 11
        Ieee80216 = 12
        Ieee1394 = 13

    InterfaceFlags = InterfaceFlag
    locals().update(InterfaceFlag.__members__)
    locals().update(InterfaceType.__members__)

    def __init__(self, other=None):
        self._name, self._index, self._flags = "", 0, self.InterfaceFlags(0)
        self._hardware, self._mtu, self._type, self._entries = "", 0, self.Unknown, []
        if isinstance(other, QNetworkInterface):
            self.__dict__.update(other.__dict__)
            self._entries = other.addressEntries()

    def isValid(self):
        """Return whether the interface exists."""
        return bool(self._name)

    def name(self):
        """Return the system interface name."""
        return self._name

    def humanReadableName(self):
        """Return the name presented to the user."""
        return self._name

    def index(self):
        """Return the system interface index."""
        return self._index

    def flags(self):
        """Return the known interface flags."""
        return self._flags

    def hardwareAddress(self):
        """Return the known hardware address."""
        return self._hardware

    def maximumTransmissionUnit(self):
        """Return the known link MTU."""
        return self._mtu

    def type(self):
        """Return the known underlying link type."""
        return self._type

    def addressEntries(self):
        """Return copies of the known address entries."""
        return [QNetworkAddressEntry(entry) for entry in self._entries]

    def swap(self, other):
        """Exchange interface snapshots."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__

    @classmethod
    def allInterfaces(cls):
        """Enumerate system interfaces and supplemental platform information."""
        try:
            pairs = socket.if_nameindex()
        except OSError:
            pairs = []
        result = []
        ipv6 = _linux_ipv6() if sys.platform == "linux" else {}
        for index, name in pairs:
            interface = cls()
            interface._name, interface._index = name, index
            if sys.platform == "linux":
                interface._linux_populate(ipv6.get(name, []))
            result.append(interface)
        return result

    def _linux_populate(self, ipv6):
        import fcntl

        directory = Path("/sys/class/net") / self._name

        def field(name, default):
            try:
                return (directory / name).read_text().strip()
            except OSError:
                return default

        self._hardware = field("address", "").upper()
        self._mtu = int(field("mtu", "0"))
        kind = int(field("type", "0"))
        self._type = {1: self.Ethernet, 772: self.Loopback, 512: self.Ppp}.get(kind, self.Unknown)
        if (directory / "wireless").is_dir():
            self._type = self.Wifi
        request = struct.pack("256s", self._name.encode()[:15])
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            def ioctl(code):
                try:
                    return fcntl.ioctl(probe, code, request)
                except OSError:
                    return None

            flags = ioctl(0x8913)
            if flags is not None:
                raw = struct.unpack_from("H", flags, 16)[0]
                self._flags = self.InterfaceFlags((raw & 0x1d) |
                                                  (2 if raw & 0x40 else 0) |
                                                  (32 if raw & 0x1000 else 0))
            data = ioctl(0x8915)
            if data is not None:
                entry = QNetworkAddressEntry()
                entry.setIp(socket.inet_ntoa(data[20:24]))
                mask = ioctl(0x891b)
                if mask is not None:
                    entry.setNetmask(socket.inet_ntoa(mask[20:24]))
                if self._flags & self.CanBroadcast:
                    broadcast = ioctl(0x8919)
                    if broadcast is not None:
                        entry.setBroadcast(socket.inet_ntoa(broadcast[20:24]))
                self._entries.append(entry)
        for address, length in ipv6:
            entry = QNetworkAddressEntry()
            entry.setIp(address)
            entry.setPrefixLength(length)
            self._entries.append(entry)

    @classmethod
    def allAddresses(cls):
        """Return the addresses of all up interfaces."""
        return [entry.ip() for interface in cls.allInterfaces()
                if interface.flags() & cls.IsUp for entry in interface.addressEntries()]

    @classmethod
    def interfaceFromName(cls, name):
        """Find an interface by its system name."""
        return next((interface for interface in cls.allInterfaces() if interface.name() == name), cls())

    @classmethod
    def interfaceFromIndex(cls, index):
        """Find an interface by its system index."""
        return next((interface for interface in cls.allInterfaces() if interface.index() == index), cls())

    @staticmethod
    def interfaceIndexFromName(name):
        """Return the index assigned to a name, or zero."""
        try:
            return socket.if_nametoindex(name)
        except OSError:
            return 0

    @staticmethod
    def interfaceNameFromIndex(index):
        """Return the name assigned to an index, or an empty string."""
        try:
            return socket.if_indextoname(index)
        except OSError:
            return ""


def _linux_ipv6():
    result = {}
    try:
        lines = Path("/proc/net/if_inet6").read_text().splitlines()
    except OSError:
        return result
    for line in lines:
        ip, _, prefix, scope, _, name = line.split()
        address = str(ipaddress.IPv6Address(int(ip, 16)))
        if int(scope, 16) == 32:
            address += "%" + name
        result.setdefault(name, []).append((address, int(prefix, 16)))
    return result
