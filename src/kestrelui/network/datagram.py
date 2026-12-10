"""UDP datagrams and multicast group membership."""

from collections import deque
import socket
import struct
import sys

from ..core._compat_bytes import _bytearray
from .address import QHostAddress, QNetworkInterface
from .socket import QAbstractSocket, _host, _ip_endpoint, _socket_error


class QNetworkDatagram:
    """A UDP payload and its source and destination metadata."""

    def __init__(self, data=None, destinationAddress=QHostAddress(), port=0):
        if isinstance(data, QNetworkDatagram):
            self.__dict__.update(data.__dict__)
            return
        self._data = None if data is None else bytes(data)
        self._sender = QHostAddress()
        self._destination = QHostAddress(destinationAddress)
        self._sender_port = -1
        self._destination_port = int(port) if not self._destination.isNull() else -1
        self._index = 0
        self._hops = -1

    def isNull(self):
        """Return whether neither source nor destination is set."""
        return not self.isValid()

    def isValid(self):
        """Return whether the datagram has a source or destination."""
        return not (self._sender.isNull() and self._destination.isNull())

    def clear(self):
        """Reset the payload and metadata."""
        self.__init__()

    def data(self):
        """Return a copy of the payload."""
        return _bytearray(self._data or b"")

    def setData(self, data):
        """Replace the payload."""
        self._data = bytes(data)

    def senderAddress(self):
        """Return the address from which the datagram was sent."""
        return QHostAddress(self._sender)

    def senderPort(self):
        """Return the source port, or -1."""
        return self._sender_port

    def setSender(self, address, port=0):
        """Set source metadata."""
        self._sender, self._sender_port = QHostAddress(address), int(port)

    def destinationAddress(self):
        """Return the destination address."""
        return QHostAddress(self._destination)

    def destinationPort(self):
        """Return the destination port, or -1."""
        return self._destination_port

    def setDestination(self, address, port):
        """Set destination metadata."""
        self._destination, self._destination_port = QHostAddress(address), int(port)

    def interfaceIndex(self):
        """Return the associated network interface index."""
        return self._index

    def setInterfaceIndex(self, index):
        """Set the interface index."""
        self._index = int(index)

    def hopLimit(self):
        """Return the hop limit, or -1 when unknown."""
        return self._hops

    def setHopLimit(self, count):
        """Set the requested hop limit."""
        self._hops = int(count)

    def makeReply(self, payload):
        """Construct a datagram addressed back to the sender."""
        reply = QNetworkDatagram(payload, self._sender, self._sender_port)
        reply.setInterfaceIndex(self._index)
        if not self._destination.isMulticast() and not self._destination.isBroadcast():
            reply.setSender(self._destination, self._destination_port)
        return reply

    def swap(self, other):
        """Exchange payloads and metadata."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__


class QUdpSocket(QAbstractSocket):
    """Send and receive IPv4 or IPv6 datagrams."""

    def __init__(self, parent=None):
        super().__init__(self.UdpSocket, parent)
        self._packets = deque()
        self._multicast_interface = QNetworkInterface()

    def _install(self, sock):
        if sock.family == socket.AF_INET:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        if sys.platform == "linux":
            options = [(socket.IPPROTO_IP, getattr(socket, "IP_PKTINFO", 8)),
                       (socket.IPPROTO_IP, getattr(socket, "IP_RECVTTL", 12))]
            if sock.family == socket.AF_INET6:
                options.extend(((socket.IPPROTO_IPV6, socket.IPV6_RECVPKTINFO),
                                (socket.IPPROTO_IPV6, socket.IPV6_RECVHOPLIMIT)))
            for level, option in options:
                try:
                    sock.setsockopt(level, option, 1)
                except OSError:
                    pass
        super()._install(sock)

    def _read_ready(self, *_):
        sock = self._sock
        if sock is None or self._state not in (self.BoundState, self.ConnectedState):
            return
        received = False
        for _ in range(32):
            if self._read_limit and type(self).bytesAvailable(self) >= self._read_limit:
                break
            try:
                packet = self._receive_packet(sock)
            except BlockingIOError:
                break
            except OSError as error:
                self._set_error(_socket_error(error), str(error))
                break
            self._packets.append(packet)
            received = True
        self._update_watches()
        if received:
            self._arrivals += 1
            self._emit_once("readyRead")

    def _receive_packet(self, sock):
        records = ()
        if sys.platform == "linux":
            data, records, _, endpoint = sock.recvmsg(65536, 256)
        else:
            data, endpoint = sock.recvfrom(65536)
        packet = QNetworkDatagram(data, type(self).localAddress(self), type(self).localPort(self))
        sender = _host(endpoint)
        if sender._ip is not None and getattr(sender._ip, "ipv4_mapped", None) is not None:
            sender = QHostAddress(sender.toIPv4Address())
        packet.setSender(sender, endpoint[1])
        for level, kind, payload in records:
            if level == socket.IPPROTO_IP and kind == getattr(socket, "IP_PKTINFO", 8) and len(payload) >= 12:
                index, _, address = struct.unpack_from("=I4s4s", payload)
                packet.setInterfaceIndex(index)
                packet.setDestination(socket.inet_ntoa(address), type(self).localPort(self))
            elif level == socket.IPPROTO_IPV6 and kind == socket.IPV6_PKTINFO and len(payload) >= 20:
                address, index = struct.unpack_from("=16sI", payload)
                packet.setInterfaceIndex(index)
                packet.setDestination(socket.inet_ntop(socket.AF_INET6, address), type(self).localPort(self))
            elif ((level, kind) in ((socket.IPPROTO_IP, socket.IP_TTL),
                                    (socket.IPPROTO_IPV6, socket.IPV6_HOPLIMIT)) and len(payload) >= 4):
                packet.setHopLimit(struct.unpack_from("=i", payload)[0])
        return packet

    def _update_watches(self):
        super()._update_watches()
        if self._read_watch is not None and self._read_limit and type(self).bytesAvailable(self) >= self._read_limit:
            self._read_watch.setEnabled(False)

    def bytesAvailable(self):
        """Return the buffered bytes and the size of the next pending packet."""
        return super().bytesAvailable() + max(0, type(self).pendingDatagramSize(self))

    def readData(self, maxlen):
        """Consume bytes from the next datagram through the device API."""
        return bytes(type(self).receiveDatagram(self, maxlen).data())

    def canReadLine(self):
        """Return whether the next datagram or byte buffer contains a newline."""
        return type(self).isReadable(self) and (super().canReadLine() or bool(
            self._packets and b"\n" in self._packets[0]._data))

    def hasPendingDatagrams(self):
        """Return whether there are any pending packets, including empty ones."""
        return bool(self._packets)

    def pendingDatagramSize(self):
        """Return the next packet's length, or -1 if the queue is empty."""
        return len(self._packets[0]._data) if self._packets else -1

    def waitForReadyRead(self, msecs=30000):
        """Wait for a pending datagram or a socket error."""
        return type(self).hasPendingDatagrams(self) or super().waitForReadyRead(msecs)

    def receiveDatagram(self, maxSize=-1):
        """Take a packet, optionally truncating its payload."""
        if not self._packets:
            return QNetworkDatagram()
        packet = self._packets.popleft()
        if maxSize >= 0:
            packet._data = packet._data[:maxSize]
        self._update_watches()
        return packet

    def readDatagram(self, maxlen):
        """Take a packet as (payload, sender address, sender port)."""
        packet = type(self).receiveDatagram(self, maxlen)
        return bytes(packet.data()), packet.senderAddress(), max(0, packet.senderPort())

    def writeData(self, data):
        """Send one connected datagram, preserving its packet boundary."""
        if self._sock is None or self._state != self.ConnectedState:
            return -1
        try:
            return self._sock.send(data)
        except OSError as error:
            self._set_error(_socket_error(error), str(error))
            return -1

    def _notify_write(self, count):
        self._written += count
        self._emit_once("bytesWritten", count)

    def writeDatagram(self, datagram, host=None, port=None):
        """Send a datagram to a specific address and port."""
        packet = datagram if isinstance(datagram, QNetworkDatagram) else None
        if packet is not None:
            host, port, datagram = packet.destinationAddress(), packet.destinationPort(), packet._data or b""
        host = QHostAddress(host)
        if host.isNull() or port is None or not 0 < port < 65536:
            self._set_error(self.SocketAddressNotAvailableError, "Invalid datagram destination")
            return -1
        family, endpoint = _ip_endpoint(host, port)
        try:
            if self._sock is None:
                self._install(socket.socket(family, socket.SOCK_DGRAM))
            sock = self._sock
            if sock.family == socket.AF_INET6 and family == socket.AF_INET:
                endpoint = ("::ffff:" + endpoint[0], endpoint[1], 0, 0)
            controls = self._packet_controls(packet, family) if packet is not None and sys.platform == "linux" else []
            count = sock.sendmsg([bytes(datagram)], controls, 0, endpoint) if controls else sock.sendto(bytes(datagram), endpoint)
            if self._state == self.UnconnectedState:
                self._local = sock.getsockname()
                self._change_state(self.BoundState)
                self._update_watches()
            self._notify_write(count)
            return count
        except OSError as error:
            self._set_error(_socket_error(error), str(error))
            return -1

    def _packet_controls(self, packet, family):
        controls = []
        if family == socket.AF_INET:
            address = packet.senderAddress().toIPv4Address()
            if packet.interfaceIndex() or address:
                value = struct.pack("=I4s4x", packet.interfaceIndex(), address.to_bytes(4, "big"))
                controls.append((socket.IPPROTO_IP, getattr(socket, "IP_PKTINFO", 8), value))
            if packet.hopLimit() >= 0:
                controls.append((socket.IPPROTO_IP, socket.IP_TTL, struct.pack("=i", packet.hopLimit())))
        else:
            address = packet.senderAddress()
            if packet.interfaceIndex() or not address.isNull():
                value = struct.pack("=16sI", address.toIPv6Address(), packet.interfaceIndex())
                controls.append((socket.IPPROTO_IPV6, socket.IPV6_PKTINFO, value))
            if packet.hopLimit() >= 0:
                controls.append((socket.IPPROTO_IPV6, socket.IPV6_HOPLIMIT, struct.pack("=i", packet.hopLimit())))
        return controls

    def _finish_disconnect(self):
        self._packets.clear()
        super()._finish_disconnect()

    def _multicast(self, address, interface, join):
        address = QHostAddress(address)
        sock = self._sock
        if sock is None or not address.isMulticast():
            self._set_error(self.UnsupportedSocketOperationError, "Bind before joining a multicast group")
            return False
        interface = interface if interface is not None else QNetworkInterface()
        try:
            if address.protocol() == self.IPv6Protocol:
                option = socket.IPV6_JOIN_GROUP if join else socket.IPV6_LEAVE_GROUP
                _, endpoint = _ip_endpoint(address, 0)
                value = address.toIPv6Address() + struct.pack("@I", interface.index() or endpoint[3])
                sock.setsockopt(socket.IPPROTO_IPV6, option, value)
            else:
                option = socket.IP_ADD_MEMBERSHIP if join else socket.IP_DROP_MEMBERSHIP
                value = socket.inet_aton(address.toString()) + _ipv4_interface(interface)
                sock.setsockopt(socket.IPPROTO_IP, option, value)
        except OSError as error:
            self._set_error(_socket_error(error), str(error))
            return False
        return True

    def joinMulticastGroup(self, groupAddress, iface=None):
        """Join a multicast group on the selected or default interface."""
        return self._multicast(groupAddress, iface, True)

    def leaveMulticastGroup(self, groupAddress, iface=None):
        """Leave a multicast group on the selected or default interface."""
        return self._multicast(groupAddress, iface, False)

    def multicastInterface(self):
        """Return the configured outgoing multicast interface."""
        return QNetworkInterface(self._multicast_interface)

    def setMulticastInterface(self, iface):
        """Select an outgoing interface for multicast datagrams."""
        if self._sock is None:
            return
        try:
            if self._sock.family == socket.AF_INET6:
                self._sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_MULTICAST_IF, iface.index())
            else:
                self._sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, _ipv4_interface(iface))
            self._multicast_interface = QNetworkInterface(iface)
        except OSError as error:
            self._set_error(_socket_error(error), str(error))


def _ipv4_interface(interface):
    return next((socket.inet_aton(entry.ip().toString()) for entry in interface.addressEntries()
                 if entry.ip().protocol() == QAbstractSocket.IPv4Protocol), b"\0" * 4)
