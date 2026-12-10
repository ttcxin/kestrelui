"""Pull-style XML tokens and streaming XML output using only the stdlib."""

import re
from collections import deque
from dataclasses import dataclass, field
from enum import IntEnum
from xml.parsers import expat
from xml.sax.saxutils import escape

from .bytearray import QByteArray
from .iodevice import QIODevice

_NS = "\x1f"
_XML_NAMESPACE = "http://www.w3.org/XML/1998/namespace"


class QXmlStreamAttribute:
    """An attribute name, namespace and value from a start tag."""

    def __init__(self, *args):
        self._uri, self._qualified, self._value, self._default = "", "", "", False
        if len(args) == 1 and isinstance(args[0], QXmlStreamAttribute):
            self.__dict__.update(args[0].__dict__)
        elif len(args) == 2:
            self._qualified, self._value = args
        elif len(args) == 3:
            self._uri, self._qualified, self._value = args
        elif args:
            raise TypeError("expected a name and value, optionally preceded by a namespace")

    def name(self):
        """Return the local name."""
        return self._qualified.rsplit(":", 1)[-1]

    def namespaceUri(self):
        """Return the namespace URI."""
        return self._uri

    def qualifiedName(self):
        """Return the attribute name including its prefix, if any."""
        return self._qualified

    def prefix(self):
        """Return the attribute's prefix, if any."""
        return self._qualified.partition(":")[0] if ":" in self._qualified else ""

    def value(self):
        """Return the parsed attribute value."""
        return self._value

    def isDefault(self):
        """Return whether the attribute value came from a DTD default."""
        return self._default

    def __eq__(self, other):
        if not isinstance(other, QXmlStreamAttribute):
            return NotImplemented
        return (self.namespaceUri(), self.name(), self.value()) == (
            other.namespaceUri(), other.name(), other.value()
        )


class QXmlStreamAttributes(list):
    """An ordered list of attributes with qualified and namespace lookups."""

    def append(self, *args):
        """Append an attribute or construct one from name and value arguments."""
        super().append(QXmlStreamAttribute(*args))

    def value(self, *args):
        """Return the first matching attribute value or an empty string."""
        found = self._lookup(args)
        return found.value() if found is not None else ""

    def hasAttribute(self, *args):
        """Find an attribute by qualified name or namespace and local name."""
        return self._lookup(args) is not None

    def _lookup(self, args):
        if len(args) == 1:
            return next((attr for attr in self if attr.qualifiedName() == args[0]), None)
        if len(args) == 2:
            return next((attr for attr in self if (attr.namespaceUri(), attr.name()) == args), None)
        raise TypeError("expected a qualified name or namespace and local name")


@dataclass(frozen=True)
class QXmlStreamNamespaceDeclaration:
    """A prefix binding on an XML element."""

    _prefix: str = ""
    _uri: str = ""

    def prefix(self):
        """Return the declared prefix, empty for the default namespace."""
        return self._prefix

    def namespaceUri(self):
        """Return the declared namespace URI."""
        return self._uri


@dataclass(frozen=True)
class QXmlStreamNotationDeclaration:
    """A notation declared by the document type definition."""

    _name: str = ""
    _system: str = ""
    _public: str = ""

    def name(self):
        """Return the notation name."""
        return self._name

    def systemId(self):
        """Return the system identifier."""
        return self._system

    def publicId(self):
        """Return the public identifier."""
        return self._public


@dataclass(frozen=True)
class QXmlStreamEntityDeclaration(QXmlStreamNotationDeclaration):
    """A general entity definition from the document type declaration."""

    _notation: str = ""
    _value: str = ""

    def notationName(self):
        """Return the associated notation for an unparsed entity."""
        return self._notation

    def value(self):
        """Return the replacement text for an internal entity."""
        return self._value


class QXmlStreamEntityResolver:
    """Interface stub for applications that supply custom XML entities."""

    def resolveEntity(self, publicId, systemId):
        """Return replacement content for an external identifier."""
        return ""

    def resolveUndeclaredEntity(self, name):
        """Return replacement content for an undeclared entity name."""
        return ""


@dataclass
class _Token:
    kind: int = 0
    location: tuple = (0, 0, 0)
    parts: tuple = ("", "", "")
    attributes: tuple = ()
    namespaces: tuple = ()
    text: str = ""
    cdata: bool = False
    target: str = ""
    dtd: tuple = ("", "", "")
    entities: tuple = ()
    notations: tuple = ()


def _name_parts(name):
    parts = name.split(_NS)
    if len(parts) == 1:
        prefix, _, local = name.rpartition(":")
        return "", local, prefix
    return parts[0], parts[1], parts[2] if len(parts) == 3 else ""


class QXmlStreamReader:
    """Read XML tokens from a device or from incrementally supplied chunks."""

    class TokenType(IntEnum):
        """Kinds of XML tokens returned by the reader."""

        NoToken = 0
        Invalid = 1
        StartDocument = 2
        EndDocument = 3
        StartElement = 4
        EndElement = 5
        Characters = 6
        Comment = 7
        DTD = 8
        EntityReference = 9
        ProcessingInstruction = 10

    class Error(IntEnum):
        """Failure state, including recoverable incomplete input."""

        NoError = 0
        UnexpectedElementError = 1
        CustomError = 2
        NotWellFormedError = 3
        PrematureEndOfDocumentError = 4

    class ReadElementTextBehaviour(IntEnum):
        """Treatment of child elements during readElementText."""

        ErrorOnUnexpectedElement = 0
        IncludeChildElements = 1
        SkipChildElements = 2

    locals().update(TokenType.__members__)
    locals().update(Error.__members__)
    locals().update(ReadElementTextBehaviour.__members__)

    def __init__(self, source=None):
        self._namespace_processing = True
        self._resolver = None
        self.clear()
        if isinstance(source, QIODevice):
            self._device = source
        elif source is not None:
            self.addData(source)

    def clear(self):
        """Reset parsing state and detach the current device."""
        self._device = None
        self._parser = None
        self._queue = deque()
        self._pending = deque()
        self._token = _Token()
        self._source = bytearray()
        self._encoding = ""
        self._input_encoding = None
        self._offset_encoding = ""
        self._offset_position, self._offset_chars = 0, 0
        self._version, self._standalone = "", False
        self._error, self._error_string = self.NoError, ""
        self._failure = None
        self._started = self._root_closed = self._cdata = False
        self._depth = 0
        self._namespaces = []
        self._namespace_frames = [{"xml": _XML_NAMESPACE}]
        self._characters, self._characters_location = [], None
        self._dtd, self._entities, self._notations = ("", "", ""), [], []
        self._dtd_start = 0

    def setDevice(self, device):
        """Reset the reader and read subsequent tokens from this device."""
        self.clear()
        self._device = device

    def device(self):
        """Return the current input device."""
        return self._device

    def setNamespaceProcessing(self, enabled):
        """Choose namespace-aware parsing before the first token is read."""
        if self._parser is None:
            self._namespace_processing = bool(enabled)

    def namespaceProcessing(self):
        """Return whether namespace expansion is enabled."""
        return self._namespace_processing

    def setEntityResolver(self, resolver):
        """Store a resolver object for API compatibility."""
        self._resolver = resolver

    def entityResolver(self):
        """Return the stored resolver object."""
        return self._resolver

    def addData(self, data):
        """Append XML input and clear a recoverable premature-end token."""
        if self._device is None and self._token.kind != self.EndDocument:
            is_text = isinstance(data, str)
            data = data.encode("utf-8") if is_text else bytes(data)
            if data:
                if is_text and self._parser is None and not self._pending:
                    self._input_encoding = "UTF-8"
                self._pending.append(memoryview(data))
                if self._error == self.PrematureEndOfDocumentError:
                    self._error, self._error_string = self.NoError, ""
                    self._token = _Token()

    def _make_parser(self):
        separator = _NS if self._namespace_processing else None
        p = self._parser = expat.ParserCreate(encoding=self._input_encoding, namespace_separator=separator)
        p.namespace_prefixes = True
        p.ordered_attributes = True
        p.specified_attributes = True
        p.XmlDeclHandler = self._declaration
        p.StartElementHandler = self._start
        p.EndElementHandler = self._end
        p.CharacterDataHandler = self._character_data
        p.StartCdataSectionHandler = self._start_cdata
        p.EndCdataSectionHandler = self._end_cdata
        p.CommentHandler = lambda text: self._emit(self.Comment, text=text)
        p.ProcessingInstructionHandler = lambda target, text: self._emit(
            self.ProcessingInstruction, target=target, text=text
        )
        p.StartNamespaceDeclHandler = lambda prefix, uri: self._namespaces.append(
            QXmlStreamNamespaceDeclaration(prefix or "", uri or "")
        )
        p.StartDoctypeDeclHandler = self._start_doctype
        p.EndDoctypeDeclHandler = self._end_doctype
        p.EntityDeclHandler = self._entity
        p.NotationDeclHandler = self._notation
        p.AttlistDeclHandler = self._attribute_declaration
        p.SkippedEntityHandler = self._skipped_entity
        p.ExternalEntityRefHandler = self._external_entity
        self._default_attributes = {}

    def _location(self):
        p = self._parser
        return p.CurrentLineNumber, p.CurrentColumnNumber, p.CurrentByteIndex

    def _ensure_start(self):
        if not self._started:
            self._queue.append(_Token(self.StartDocument, (1, 0, 0)))
            self._started = True

    def _declaration(self, version, encoding, standalone):
        self._version, self._encoding, self._standalone = version, encoding or "", standalone == 1
        self._ensure_start()

    def _attribute_declaration(self, element, name, kind, default, required):
        if default is not None:
            self._default_attributes.setdefault(element, {})[name] = default

    def _start(self, name, attrs):
        parts = _name_parts(name) if self._namespace_processing else ("", name, "")
        _, local, prefix = parts
        qualified = prefix + ":" + local if prefix else local
        attributes = []
        for key, value in zip(attrs[::2], attrs[1::2]):
            uri, attr, pre = _name_parts(key)
            attributes.append(QXmlStreamAttribute(uri, pre + ":" + attr if pre else attr, value))
        scope = self._namespace_frames[-1].copy() if self._namespaces else self._namespace_frames[-1]
        for declaration in self._namespaces:
            scope[declaration.prefix()] = declaration.namespaceUri()
        self._namespace_frames.append(scope)
        supplied = {attr.qualifiedName() for attr in attributes}
        for key, value in self._default_attributes.get(qualified, {}).items():
            if key not in supplied and key != "xmlns" and not key.startswith("xmlns:"):
                uri = scope.get(key.partition(":")[0], "") if ":" in key else ""
                attr = QXmlStreamAttribute(uri, key, value)
                attr._default = True
                attributes.append(attr)
        self._emit(self.StartElement, parts=parts, attributes=tuple(attributes),
                   namespaces=tuple(self._namespaces))
        self._namespaces.clear()
        self._depth += 1

    def _end(self, name):
        parts = _name_parts(name) if self._namespace_processing else ("", name, "")
        self._emit(self.EndElement, parts=parts)
        self._namespace_frames.pop()
        self._depth -= 1
        self._root_closed = self._depth == 0

    def _start_doctype(self, name, system, public, internal):
        self._dtd = name, public or "", system or ""
        encoding = self._source_encoding()
        marker = "<!DOCTYPE".encode(encoding)
        end = self._parser.CurrentByteIndex + len(marker)
        self._dtd_start = max(0, self._source.rfind(marker, 0, end))

    def _end_doctype(self):
        encoding = self._source_encoding()
        end = self._parser.CurrentByteIndex + len(">".encode(encoding))
        text = self._source[self._dtd_start:end].decode(encoding, errors="replace")
        self._emit(self.DTD, dtd=self._dtd, text=text, entities=tuple(self._entities),
                   notations=tuple(self._notations))

    def _entity(self, name, parameter, value, base, system, public, notation):
        if not parameter:
            self._entities.append(QXmlStreamEntityDeclaration(
                name, system or "", public or "", notation or "", value or ""
            ))

    def _notation(self, name, base, system, public):
        self._notations.append(QXmlStreamNotationDeclaration(name, system or "", public or ""))

    def _skipped_entity(self, name, parameter):
        if not parameter:
            self._emit(self.EntityReference, parts=("", name, ""))

    def _external_entity(self, context, base, system, public):
        if context:
            self._skipped_entity(context.rsplit("\f", 1)[-1], False)
        return 1

    def _character_data(self, data):
        if not self._characters:
            self._characters_location = self._location()
        self._characters.append(data)

    def _flush_characters(self):
        if self._characters:
            self._queue.append(_Token(self.Characters, self._characters_location,
                                      text="".join(self._characters), cdata=self._cdata))
            self._characters.clear()

    def _start_cdata(self):
        self._flush_characters()
        self._cdata = True

    def _end_cdata(self):
        self._flush_characters()
        self._cdata = False

    def _emit(self, kind, **kwargs):
        self._ensure_start()
        self._flush_characters()
        self._queue.append(_Token(kind, self._location(), **kwargs))

    def _parse(self, data, final=False):
        self._source.extend(data)
        try:
            self._parser.Parse(data, final)
        except (expat.ExpatError, LookupError, ValueError) as error:
            self._failure = str(error), self._location()
            self._ensure_start()
            self._flush_characters()

    def readNext(self):
        """Advance one token, reporting malformed or incomplete input as Invalid."""
        if self._token.kind in (self.EndDocument, self.Invalid) and (
            self._error != self.PrematureEndOfDocumentError or self._device is None
        ):
            return self._token.kind
        if self._parser is None:
            self._make_parser()
        while not self._queue and self._failure is None:
            if self._pending:
                data = self._pending.popleft()
                if len(data) > 8192:
                    self._pending.appendleft(data[8192:])
                    data = data[:8192]
            else:
                data = b"" if self._device is None else bytes(self._device.read(8192))
            if data:
                self._parse(data)
            elif self._root_closed and self._parser.CurrentByteIndex == len(self._source):
                self._parse(b"", final=True)
                if self._failure is None:
                    self._emit(self.EndDocument)
            else:
                self._error = self.PrematureEndOfDocumentError
                self._error_string = "Premature end of document."
                self._token = _Token(self.Invalid, self._location())
                return self.Invalid
        self._error, self._error_string = self.NoError, ""
        if self._queue:
            self._token = self._queue.popleft()
        else:
            self._error = self.NotWellFormedError
            self._error_string, location = self._failure
            self._token = _Token(self.Invalid, location)
        return self._token.kind

    def readNextStartElement(self):
        """Advance to the next start element, stopping at an end tag or document end."""
        while not self.atEnd():
            kind = self.readNext()
            if kind == self.StartElement:
                return True
            if kind == self.EndElement:
                break
        return False

    def readElementText(self, behaviour=ErrorOnUnexpectedElement):
        """Collect text through the current element's matching end tag."""
        if not self.isStartElement():
            return ""
        chunks = []
        depth = 1
        while not self.atEnd():
            kind = self.readNext()
            if kind == self.StartElement:
                if behaviour == self.ErrorOnUnexpectedElement:
                    self.raiseError("Unexpected child element.")
                    self._error = self.UnexpectedElementError
                    break
                if behaviour == self.SkipChildElements:
                    self.skipCurrentElement()
                else:
                    depth += 1
            elif kind == self.EndElement:
                depth -= 1
                if not depth:
                    break
            elif kind in (self.Characters, self.EntityReference):
                chunks.append(self.text())
        return "".join(chunks)

    def skipCurrentElement(self):
        """Consume the current start tag's contents including its end tag."""
        if self.isStartElement():
            depth = 1
            while depth and not self.atEnd():
                kind = self.readNext()
                depth += (kind == self.StartElement) - (kind == self.EndElement)

    def tokenType(self):
        """Return the current token kind."""
        return self._token.kind

    def tokenString(self):
        """Return the name of the current token kind."""
        return self._token.kind.name if self._token.kind else "NoToken"

    def namespaceUri(self):
        """Return the current element's namespace URI."""
        return self._token.parts[0]

    def name(self):
        """Return the current local element or entity name."""
        return self._token.parts[1]

    def prefix(self):
        """Return the prefix of the current element."""
        return self._token.parts[2]

    def qualifiedName(self):
        """Return the current QName, including its prefix."""
        return self.prefix() + ":" + self.name() if self.prefix() else self.name()

    def text(self):
        """Return the text of the current character, comment, entity, or DTD token."""
        return self._token.text

    def attributes(self):
        """Return a snapshot of the current start tag's attributes."""
        return QXmlStreamAttributes(map(QXmlStreamAttribute, self._token.attributes))

    def namespaceDeclarations(self):
        """Return the namespace bindings declared on this start tag."""
        return list(self._token.namespaces)

    def entityDeclarations(self):
        """Return general entity declarations on the current DTD token."""
        return list(self._token.entities)

    def notationDeclarations(self):
        """Return notation declarations on the current DTD token."""
        return list(self._token.notations)

    def dtdName(self):
        """Return the current document type name."""
        return self._token.dtd[0]

    def dtdPublicId(self):
        """Return the current document type's public identifier."""
        return self._token.dtd[1]

    def dtdSystemId(self):
        """Return the current document type's system identifier."""
        return self._token.dtd[2]

    def processingInstructionTarget(self):
        """Return the current processing instruction's target."""
        return self._token.target

    def processingInstructionData(self):
        """Return the current processing instruction's data."""
        return self.text() if self.isProcessingInstruction() else ""

    def documentVersion(self):
        """Return the XML version from the declaration."""
        return self._version

    def documentEncoding(self):
        """Return the declared XML input encoding."""
        return self._encoding

    def isStandaloneDocument(self):
        """Return whether the declaration marks the document standalone."""
        return self._standalone

    def isStartDocument(self):
        """Check for a start-document token."""
        return self._token.kind == self.StartDocument

    def isEndDocument(self):
        """Check for an end-document token."""
        return self._token.kind == self.EndDocument

    def isStartElement(self):
        """Check for an element start tag."""
        return self._token.kind == self.StartElement

    def isEndElement(self):
        """Check for an element end tag."""
        return self._token.kind == self.EndElement

    def isCharacters(self):
        """Check for a character data token."""
        return self._token.kind == self.Characters

    def isWhitespace(self):
        """Check for a character token consisting only of XML whitespace."""
        return self.isCharacters() and not self.text().strip(" \t\r\n")

    def isCDATA(self):
        """Check for text originating from a CDATA section."""
        return self._token.cdata

    def isComment(self):
        """Check for a comment token."""
        return self._token.kind == self.Comment

    def isDTD(self):
        """Check for a document type token."""
        return self._token.kind == self.DTD

    def isEntityReference(self):
        """Check for an unresolved entity token."""
        return self._token.kind == self.EntityReference

    def isProcessingInstruction(self):
        """Check for a processing instruction token."""
        return self._token.kind == self.ProcessingInstruction

    def atEnd(self):
        """Return whether reading reached document end or an error."""
        return self._token.kind in (self.EndDocument, self.Invalid)

    def hasError(self):
        """Return whether the current read is in an error state."""
        return self._error != self.NoError

    def error(self):
        """Return the current error code."""
        return self._error

    def errorString(self):
        """Return the current error description."""
        return self._error_string

    def raiseError(self, message=""):
        """Stop the read with an application-defined error."""
        self._error, self._error_string = self.CustomError, message
        self._token = _Token(self.Invalid, self._token.location)

    def lineNumber(self):
        """Return the parser's one-based source line for this token."""
        return self._token.location[0]

    def columnNumber(self):
        """Return the parser's zero-based source column for this token."""
        return self._token.location[1]

    def _source_encoding(self):
        if self._input_encoding:
            return self._input_encoding
        if self._source.startswith((b"\xff\xfe", b"<\0")):
            return "utf-16-le"
        if self._source.startswith((b"\xfe\xff", b"\0<")):
            return "utf-16-be"
        return self._encoding or "utf-8"

    def characterOffset(self):
        """Return the code-point offset of the current token in the input."""
        end = max(0, self._token.location[2])
        if not end:
            return 0
        if not self._offset_encoding:
            self._offset_encoding = self._source_encoding()
        encoding = self._offset_encoding
        if end < self._offset_position:
            self._offset_position, self._offset_chars = 0, 0
        span = self._source[self._offset_position:end]
        try:
            self._offset_chars += len(span.decode(encoding, errors="replace"))
        except LookupError:
            self._offset_chars += len(span)
        self._offset_position = end
        return self._offset_chars


@dataclass
class _Element:
    name: str
    namespaces: dict = field(default_factory=dict)
    start_open: bool = True
    empty: bool = False
    has_text: bool = False
    has_children: bool = False
    declared: set = field(default_factory=set)


_INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_ATTRIBUTE_ESCAPES = {'"': "&quot;", "\t": "&#9;", "\n": "&#10;", "\r": "&#13;"}


class QXmlStreamWriter:
    """Write escaped XML to a QIODevice, QByteArray, or text buffer."""

    def __init__(self, target=None):
        self._target = target
        self._parts = [target] if isinstance(target, str) else []
        self._stack = []
        self._format = False
        self._indent = 4
        self._error = False
        self._written = bool(self._parts)
        self._prefix_number = 0
        self._pending_namespaces = {}

    def device(self):
        """Return the output QIODevice, if one was supplied."""
        return self._target if isinstance(self._target, QIODevice) else None

    def setDevice(self, device):
        """Send subsequent output to a different QIODevice."""
        self._target = device

    def string(self):
        """Return accumulated text when constructed with a text buffer."""
        if hasattr(self._target, "getvalue"):
            return self._target.getvalue()
        if isinstance(self._target, list):
            return "".join(self._target)
        return "".join(self._parts)

    def hasError(self):
        """Return whether output encountered an invalid character or write failure."""
        return self._error

    def autoFormatting(self):
        """Return whether the writer inserts indentation and line breaks."""
        return self._format

    def setAutoFormatting(self, enabled):
        """Enable or disable automatic layout."""
        self._format = bool(enabled)

    def autoFormattingIndent(self):
        """Return spaces per level, or a negative tab count."""
        return self._indent

    def setAutoFormattingIndent(self, spacesOrTabs):
        """Set spaces per level, or tabs per level using a negative value."""
        self._indent = spacesOrTabs

    def _write(self, text):
        self._written = True
        if _INVALID_XML.search(text):
            self._error = True
            text = _INVALID_XML.sub("", text)
        try:
            if isinstance(self._target, (QIODevice, QByteArray, bytearray)):
                encoded = text.encode("utf-8")
                if isinstance(self._target, QIODevice):
                    self._error |= self._target.write(encoded) != len(encoded)
                elif isinstance(self._target, bytearray):
                    self._target.extend(encoded)
                else:
                    self._target.append(encoded)
            elif isinstance(self._target, list):
                self._target.append(text)
            elif self._target is None or isinstance(self._target, str):
                self._parts.append(text)
            else:
                self._target.write(text)
        except (OSError, ValueError):
            self._error = True

    def _newline(self, depth):
        char = " " if self._indent >= 0 else "\t"
        self._write("\n" + char * (abs(self._indent) * depth))

    def _seal(self):
        if self._stack and self._stack[-1].start_open:
            element = self._stack[-1]
            element.start_open = False
            self._write("/>" if element.empty else ">")
            if element.empty:
                self._stack.pop()

    def _before_child(self):
        self._seal()
        if self._stack:
            parent = self._stack[-1]
            parent.has_children = True
            if self._format and not parent.has_text:
                self._newline(len(self._stack))
        elif self._format and self._written:
            self._newline(0)

    def _before_text(self):
        self._seal()
        if self._stack:
            self._stack[-1].has_text = True

    def _allocate_prefix(self, namespaces):
        while True:
            self._prefix_number += 1
            candidate = f"n{self._prefix_number}"
            if candidate not in namespaces:
                return candidate

    def _qualify(self, uri, name, namespaces, attribute=False):
        if not uri:
            return name, None
        for prefix, bound in reversed(tuple(namespaces.items())):
            if bound == uri and (prefix or not attribute):
                return (prefix + ":" + name if prefix else name), None
        prefix = self._allocate_prefix(namespaces)
        return prefix + ":" + name, prefix

    def _start(self, args, empty=False):
        self._before_child()
        namespaces = self._stack[-1].namespaces.copy() if self._stack else {"xml": _XML_NAMESPACE}
        pending, self._pending_namespaces = self._pending_namespaces, {}
        namespaces.update(pending)
        if len(args) == 1:
            name = args[0]
        elif len(args) == 2:
            name, prefix = self._qualify(*args, namespaces)
            if prefix is not None:
                pending[prefix] = args[0]
        else:
            raise TypeError("expected a qualified name or namespace and local name")
        self._stack.append(_Element(name, namespaces, empty=empty))
        self._write("<" + name)
        for prefix, uri in pending.items():
            self._declare(prefix, uri)

    def _declare(self, prefix, uri):
        element = self._stack[-1]
        if prefix in element.declared:
            if element.namespaces[prefix] != uri:
                self._error = True
            return
        element.declared.add(prefix)
        element.namespaces[prefix] = uri
        name = "xmlns:" + prefix if prefix else "xmlns"
        self._write_attribute(name, uri)

    def _write_attribute(self, name, value):
        self._write(f' {name}="{escape(value, _ATTRIBUTE_ESCAPES)}"')

    def writeStartDocument(self, version="1.0", standalone=None):
        """Write an XML declaration with an optional standalone flag."""
        encoding = "" if self._target is None or isinstance(self._target, (str, list)) or hasattr(self._target, "getvalue") else ' encoding="UTF-8"'
        flag = "" if standalone is None else ' standalone="yes"' if standalone else ' standalone="no"'
        self._write(f'<?xml version="{version}"{encoding}{flag}?>')

    def writeEndDocument(self):
        """Close open elements and finish with a newline."""
        if self._stack and self._stack[-1].empty:
            self._seal()
        while self._stack:
            self.writeEndElement()
        self._write("\n")

    def writeStartElement(self, *args):
        """Start an element by qualified name or namespace and local name."""
        self._start(args)

    def writeEmptyElement(self, *args):
        """Start an empty element that can still receive attributes."""
        self._start(args, empty=True)

    def writeEndElement(self):
        """Finish the most recent open nonempty element."""
        if self._stack and self._stack[-1].empty:
            self._seal()
        if not self._stack:
            return
        element = self._stack.pop()
        if element.start_open:
            self._write("/>")
        else:
            if self._format and element.has_children and not element.has_text:
                self._newline(len(self._stack))
            self._write(f"</{element.name}>")

    def writeAttribute(self, *args):
        """Add an attribute to the open start tag."""
        if not self._stack or not self._stack[-1].start_open:
            self._error = True
            return
        if len(args) == 1 and isinstance(args[0], QXmlStreamAttribute):
            attribute = args[0]
            self._write_attribute(attribute.qualifiedName(), attribute.value())
        elif len(args) == 2:
            self._write_attribute(*args)
        elif len(args) == 3:
            uri, name, value = args
            qualified, prefix = self._qualify(uri, name, self._stack[-1].namespaces, attribute=True)
            if prefix is not None:
                self._declare(prefix, uri)
            self._write_attribute(qualified, value)
        else:
            raise TypeError("expected an attribute, or a name and value with optional namespace")

    def writeAttributes(self, attributes):
        """Add the supplied ordered attributes to the open tag."""
        for attribute in attributes:
            self.writeAttribute(attribute)

    def writeTextElement(self, *args):
        """Write an entire element with escaped text content."""
        self.writeStartElement(*args[:-1])
        self.writeCharacters(args[-1])
        self.writeEndElement()

    def writeCharacters(self, text):
        """Write escaped character data."""
        self._before_text()
        self._write(escape(text, {"\r": "&#13;"}))

    def writeCDATA(self, text):
        """Write character data in CDATA sections, splitting embedded end markers."""
        self._before_text()
        self._write("<![CDATA[" + text.replace("]]>", "]]]]><![CDATA[>") + "]]>")

    def writeComment(self, text):
        """Write an XML comment."""
        if "--" in text or text.endswith("-"):
            self._error = True
            return
        self._before_child()
        self._write("<!--" + text + "-->")

    def writeDTD(self, dtd):
        """Write a complete document type declaration."""
        self._before_child()
        self._write(dtd)

    def writeNamespace(self, namespaceUri, prefix=""):
        """Declare a prefix on the current or next start tag."""
        if not prefix:
            namespaces = self._stack[-1].namespaces if self._stack else {}
            prefix = self._allocate_prefix(namespaces | self._pending_namespaces)
        self._namespace(prefix, namespaceUri)

    def writeDefaultNamespace(self, namespaceUri):
        """Declare a default namespace for elements."""
        self._namespace("", namespaceUri)

    def _namespace(self, prefix, uri):
        if self._stack and self._stack[-1].start_open:
            self._declare(prefix, uri)
        else:
            self._pending_namespaces[prefix] = uri

    def writeProcessingInstruction(self, target, data=""):
        """Write a processing instruction with optional data."""
        if "?>" in data:
            self._error = True
            return
        self._before_child()
        self._write("<?" + target + (" " + data if data else "") + "?>")

    def writeEntityReference(self, name):
        """Write a named entity reference."""
        self._before_text()
        self._write("&" + name + ";")
