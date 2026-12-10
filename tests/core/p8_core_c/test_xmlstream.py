"""XML token ordering, incomplete input recovery, and writer round-trips."""

from io import StringIO
import xml.etree.ElementTree as ET

import pytest

from kestrelui.QtCore import (
    QBuffer, QByteArray, QIODevice, QXmlStreamAttribute, QXmlStreamAttributes,
    QXmlStreamEntityResolver, QXmlStreamReader as Reader, QXmlStreamWriter as Writer,
)

_DOCUMENT = b'<?xml version="1.0"?><n:root xmlns:n="urn:test" n:a="2">one<![CDATA[two]]><!--note--><n:item/>three</n:root>'
_SEQUENCE = [
    (Reader.StartDocument, "", ""),
    (Reader.StartElement, "n:root", ""),
    (Reader.Characters, "", "one"),
    (Reader.Characters, "", "two"),
    (Reader.Comment, "", "note"),
    (Reader.StartElement, "n:item", ""),
    (Reader.EndElement, "n:item", ""),
    (Reader.Characters, "", "three"),
    (Reader.EndElement, "n:root", ""),
    (Reader.EndDocument, "", ""),
]


def _collect(reader):
    tokens = []
    while not reader.atEnd():
        kind = reader.readNext()
        if reader.hasError():
            break
        tokens.append((kind, reader.qualifiedName(), reader.text()))
    return tokens


@pytest.mark.parametrize("split", range(0, len(_DOCUMENT), 2))
def test_every_other_incremental_split(split):
    reader = Reader(_DOCUMENT[:split])
    seen = _collect(reader)
    assert reader.error() == Reader.PrematureEndOfDocumentError
    reader.addData(QByteArray(_DOCUMENT[split:]))
    assert not reader.hasError()
    seen.extend(_collect(reader))
    assert seen == _SEQUENCE
    assert reader.isEndDocument() and reader.atEnd()


def test_incremental_epilog():
    reader = Reader(b"<root/><!--par")
    assert _collect(reader) == [
        (Reader.StartDocument, "", ""), (Reader.StartElement, "root", ""), (Reader.EndElement, "root", ""),
    ]
    assert reader.error() == Reader.PrematureEndOfDocumentError
    reader.addData(b"tial-->")
    assert _collect(reader) == [(Reader.Comment, "", "partial"), (Reader.EndDocument, "", "")]


def test_namespaces_attributes_and_special_tokens():
    reader = Reader(_DOCUMENT)
    assert reader.readNextStartElement()
    assert reader.isStartElement() and reader.name() == "root"
    assert reader.namespaceUri() == "urn:test" and reader.prefix() == "n"
    attrs = reader.attributes()
    assert isinstance(attrs, QXmlStreamAttributes) and len(attrs) == 1
    assert attrs.hasAttribute("urn:test", "a")
    assert not attrs.hasAttribute("other", "a")
    assert attrs.value("n:a") == attrs.value("urn:test", "a") == "2"
    assert attrs[0].name() == "a" and attrs[0].prefix() == "n"
    assert [(decl.prefix(), decl.namespaceUri()) for decl in reader.namespaceDeclarations()] == [("n", "urn:test")]
    reader.readNext()
    assert reader.isCharacters() and not reader.isCDATA()
    reader.readNext()
    assert reader.isCharacters() and reader.isCDATA() and reader.text() == "two"
    reader.readNext()
    assert reader.isComment() and reader.text() == "note"
    assert attrs.value("n:a") == "2"


@pytest.mark.parametrize("data,line,column", [
    (b"<root>\n <x>\n </root>", 3, 3),
    (b'<root first="1" first="2"/>', 1, 16),
    (b"<root></bad>", 1, 8),
    (b"<root/>\n<second/>", 2, 0),
    (b"<root>\n&missing;</root>", 2, 0),
])
def test_error_location(data, line, column):
    reader = Reader(data)
    _collect(reader)
    assert reader.hasError() and reader.atEnd()
    assert reader.error() == Reader.NotWellFormedError
    assert reader.errorString()
    assert (reader.lineNumber(), reader.columnNumber()) == (line, column)


@pytest.mark.parametrize("behaviour,text,code", [
    (Reader.IncludeChildElements, "abcd", Reader.NoError),
    (Reader.SkipChildElements, "ad", Reader.NoError),
    (Reader.ErrorOnUnexpectedElement, "a", Reader.UnexpectedElementError),
])
def test_nested_element_text(behaviour, text, code):
    reader = Reader("<root>a<one>b<two>c</two></one>d</root>")
    assert reader.readNextStartElement()
    assert reader.readElementText(behaviour) == text
    assert reader.error() == code
    assert reader.isEndElement() == (code == Reader.NoError)


def test_device_skip_reset_and_character_offset():
    data = QByteArray("<root>é🙂<skip>abc</skip><keep>ok</keep></root>".encode())
    device = QBuffer(data)
    assert device.open(QIODevice.ReadOnly)
    reader = Reader(device)
    assert reader.device() == device
    assert reader.readNextStartElement() and reader.name() == "root"
    assert reader.readNextStartElement() and reader.name() == "skip"
    assert reader.characterOffset() == len("<root>é🙂")
    reader.skipCurrentElement()
    assert reader.isEndElement() and reader.name() == "skip"
    assert reader.readNextStartElement() and reader.readElementText() == "ok"
    reader.clear()
    assert reader.device() is None and reader.tokenType() == Reader.NoToken
    assert not reader.atEnd()


def test_dtd_processing_instructions_and_resolver_interface():
    xml = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<?app flag?>
<!DOCTYPE root [
  <!ELEMENT root (#PCDATA)>
  <!ATTLIST root status CDATA "open">
  <!ENTITY internal "hello">
  <!NOTATION sample SYSTEM "test">
  <!ENTITY external SYSTEM "x.dat" NDATA sample>
]>
<root>&internal;</root>'''
    reader = Reader(xml)
    resolver = QXmlStreamEntityResolver()
    reader.setEntityResolver(resolver)
    assert reader.entityResolver() is resolver
    assert reader.readNext() == Reader.StartDocument
    assert reader.documentVersion() == "1.0"
    assert reader.documentEncoding() == "UTF-8" and reader.isStandaloneDocument()
    assert reader.readNext() == Reader.ProcessingInstruction
    assert reader.processingInstructionTarget() == "app" and reader.processingInstructionData() == "flag"
    assert reader.readNext() == Reader.DTD and reader.dtdName() == "root"
    assert reader.text().startswith("<!DOCTYPE")
    entities = {entry.name(): entry for entry in reader.entityDeclarations()}
    assert entities["internal"].value() == "hello"
    assert entities["external"].notationName() == "sample"
    assert entities["external"].systemId() == "x.dat"
    assert reader.notationDeclarations()[0].name() == "sample"
    assert reader.readNextStartElement() and reader.attributes()[0].isDefault()
    assert reader.attributes().value("status") == "open"
    assert reader.readElementText() == "hello"


@pytest.mark.parametrize("indent", [0, 2, 4, -1, -2])
@pytest.mark.parametrize("target_type", ["inline", "stringio", "qbuffer", "qbytearray", "list"])
def test_formatted_writer(indent, target_type):
    raw = QByteArray()
    device = QBuffer(raw)
    assert device.open(QIODevice.WriteOnly)
    targets = {"inline": None, "stringio": StringIO(), "qbuffer": device, "qbytearray": raw, "list": []}
    writer = Writer(targets[target_type])
    writer.setAutoFormatting(True)
    writer.setAutoFormattingIndent(indent)
    writer.writeStartDocument("1.0")
    writer.writeStartElement("root")
    writer.writeTextElement("item", "&<")
    writer.writeEmptyElement("empty")
    writer.writeAttribute("label", '"')
    writer.writeEndDocument()
    assert not writer.hasError()
    result = bytes(raw).decode() if target_type in ("qbuffer", "qbytearray") else writer.string()
    encoding = ' encoding="UTF-8"' if target_type in ("qbuffer", "qbytearray") else ""
    padding = " " * indent if indent >= 0 else "\t" * -indent
    assert result == (f'<?xml version="1.0"{encoding}?>\n<root>\n'
                      f'{padding}<item>&amp;&lt;</item>\n{padding}<empty label="&quot;"/>\n</root>\n')


def test_writer_namespaces_attributes_entities_comments_and_cdata():
    writer = Writer("")
    writer.writeDTD('<!DOCTYPE root [<!ENTITY product "Kestrel">]>')
    writer.writeDefaultNamespace("urn:r")
    writer.writeStartElement("urn:r", "root")
    writer.writeNamespace("urn:attrs", "a")
    attrs = QXmlStreamAttributes()
    attrs.append(QXmlStreamAttribute("class", "primary"))
    attrs.append("level", "2")
    writer.writeAttributes(attrs)
    writer.writeAttribute("urn:attrs", "name", "det\rail")
    writer.writeComment("comment")
    writer.writeProcessingInstruction("kestrel", "true")
    writer.writeCDATA("x]]>y")
    writer.writeEntityReference("product")
    writer.writeEmptyElement("urn:child", "item")
    writer.writeEndDocument()
    root = ET.fromstring(writer.string())
    assert root.tag == "{urn:r}root"
    assert root.attrib == {"class": "primary", "level": "2", "{urn:attrs}name": "det\rail"}
    assert root.text == "x]]>yKestrel"
    assert root[0].tag == "{urn:child}item"


@pytest.mark.parametrize("encoding", ["utf-16", "utf-16-le", "utf-16-be", "iso-8859-1"])
def test_encoded_dtd_and_text(encoding):
    declared = {"utf-16-le": "UTF-16LE", "utf-16-be": "UTF-16BE"}.get(encoding, encoding)
    xml = f'<?xml version="1.0" encoding="{declared}"?><!DOCTYPE r [<!ENTITY e "é">]><r>&e;</r>'
    reader = Reader(xml.encode(encoding))
    assert reader.readNext() == Reader.StartDocument
    assert reader.readNext() == Reader.DTD
    assert reader.text() == '<!DOCTYPE r [<!ENTITY e "é">]>'
    assert reader.readNextStartElement()
    assert reader.readElementText() == "é"


def test_unicode_source_uses_already_decoded_text():
    reader = Reader('<?xml version="1.0" encoding="ISO-8859-1"?><root>é絹</root>')
    assert reader.readNextStartElement()
    assert reader.documentEncoding() == "ISO-8859-1"
    assert reader.readElementText() == "é絹"


def test_dtd_default_attribute_in_an_inherited_namespace():
    reader = Reader('<!DOCTYPE r [<!ATTLIST c n:a CDATA "yes">]><r xmlns:n="urn:ns"><c/></r>')
    assert reader.readNextStartElement()
    assert reader.readNextStartElement()
    assert reader.attributes().value("urn:ns", "a") == "yes"
    assert reader.attributes()[0].isDefault()
