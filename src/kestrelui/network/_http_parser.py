"""Incremental HTTP/1.1 response framing, independent of the transport."""

import re
import zlib


class _ResponseParser:
    def __init__(self, method, on_headers, on_data, on_end):
        self._method = method
        self._on_headers, self._on_data, self._on_end = on_headers, on_data, on_end
        self._buffer = bytearray()
        self._stage = "headers"
        self._remaining = 0
        self._version = b""
        self.reusable = False
        self.complete = False

    def feed(self, data):
        self._buffer.extend(data)
        while not self.complete:
            if self._stage == "headers":
                end = self._buffer.find(b"\r\n\r\n")
                if end < 0:
                    if len(self._buffer) > 65536:
                        raise ValueError("HTTP response headers exceed the size limit")
                    return
                if end > 65536:
                    raise ValueError("HTTP response headers exceed the size limit")
                block = bytes(self._buffer[:end])
                del self._buffer[:end + 4]
                if not self._headers(block):
                    return
            elif self._stage == "done":
                self._finish()
            elif self._stage == "eof":
                if self._buffer:
                    block = bytes(self._buffer)
                    self._buffer.clear()
                    self._on_data(block)
                return
            elif self._stage in ("length", "chunk"):
                if not self._buffer:
                    return
                count = min(len(self._buffer), self._remaining)
                block = bytes(self._buffer[:count])
                del self._buffer[:count]
                self._remaining -= count
                if self._remaining == 0:
                    self._stage = "chunk-end" if self._stage == "chunk" else "done"
                if not self._on_data(block):
                    return
            else:
                position = self._buffer.find(b"\r\n")
                if position < 0:
                    if len(self._buffer) > 8192:
                        raise ValueError("HTTP chunk framing exceeds the size limit")
                    return
                line = bytes(self._buffer[:position])
                del self._buffer[:position + 2]
                if self._stage == "chunk-size":
                    size = line.split(b";", 1)[0].strip()
                    if not re.fullmatch(rb"[0-9a-fA-F]{1,16}", size):
                        raise ValueError("Invalid HTTP chunk size")
                    self._remaining = int(size, 16)
                    self._stage = "chunk" if self._remaining else "trailers"
                elif self._stage == "chunk-end":
                    if line:
                        raise ValueError("Invalid HTTP chunk terminator")
                    self._stage = "chunk-size"
                elif not line:
                    self._finish()

    def _headers(self, block):
        status, *lines = block.split(b"\r\n")
        match = re.fullmatch(rb"(HTTP/1\.[01]) +([1-5][0-9]{2})(?: +([^\r\n]*))?", status)
        if match is None:
            raise ValueError("Invalid HTTP status line")
        self._version, code, reason = match.groups()
        code = int(code)
        headers = []
        for line in lines:
            name, colon, value = line.partition(b":")
            if not colon or not re.fullmatch(rb"[!#$%&'*+.^_`|~0-9A-Za-z-]+", name):
                raise ValueError("Invalid HTTP response header")
            headers.append((name, value.strip(b" \t")))
        if 100 <= code < 200 and code != 101:
            return True
        if code == 101:
            raise ValueError("HTTP protocol upgrade is unsupported")

        def tokens(name):
            return [part.strip().lower() for key, value in headers if key.lower() == name
                    for part in value.split(b",")]

        lengths = tokens(b"content-length")
        codings = tokens(b"transfer-encoding")
        connection = tokens(b"connection")
        self.reusable = b"close" not in connection and (
            self._version == b"HTTP/1.1" or b"keep-alive" in connection)
        total = -1
        if self._method == b"HEAD" or code in (204, 205, 304) or (
                self._method == b"CONNECT" and 200 <= code < 300):
            self._stage = "done"
            total = 0
        elif codings:
            if codings != [b"chunked"] or lengths:
                raise ValueError("Unsupported or ambiguous HTTP transfer framing")
            self._stage = "chunk-size"
        elif lengths:
            if len(set(lengths)) != 1 or not re.fullmatch(rb"[0-9]{1,19}", lengths[0]):
                raise ValueError("Invalid HTTP Content-Length")
            total = self._remaining = int(lengths[0])
            self._stage = "length" if total else "done"
        else:
            self.reusable = False
            self._stage = "eof"
        return self._on_headers(code, (reason or b"").decode("latin-1"), headers, total)

    def _finish(self):
        self.complete = True
        self._on_end(self.reusable and not self._buffer)

    def eof(self):
        if self.complete:
            return
        if self._stage == "eof":
            self._finish()
        else:
            raise EOFError("Connection closed before the HTTP response completed")


class _ContentDecoder:
    def __init__(self, encoding):
        self._encoding = encoding
        self._decoder = zlib.decompressobj(31) if encoding == b"gzip" else None
        self._prefix = b""

    def feed(self, data):
        if self._decoder is None:
            self._prefix += data
            if len(self._prefix) < 2:
                return b""
            data, self._prefix = self._prefix, b""
            first, second = data[:2]
            wrapped = first & 15 == 8 and (first * 256 + second) % 31 == 0
            self._decoder = zlib.decompressobj(15 if wrapped else -15)
        result = self._decoder.decompress(data)
        if self._encoding == b"gzip":
            while self._decoder.unused_data:
                data = self._decoder.unused_data
                self._decoder = zlib.decompressobj(31)
                result += self._decoder.decompress(data)
        elif self._decoder.unused_data:
            raise ValueError("Unexpected data after deflate stream")
        return result

    def finish(self):
        if self._decoder is None or not self._decoder.eof:
            raise ValueError("Incomplete compressed HTTP response")
        return self._decoder.flush()
