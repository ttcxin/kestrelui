"""Round trips through the supported document markup formats."""

import pytest

from kestrelui.gui import QColor, QFont, QTextDocument


def _runs(document):
    block = document.begin()
    result = []
    while block.isValid():
        result.append((block.text(), block.blockFormat(), [(part.text(), part.charFormat()) for part in block]))
        block = block.next()
    return result


@pytest.mark.parametrize("html", (
    '<p><b>B</b> <i>I</i> <span style="color:#ff0000">R</span> <a href="u">L</a></p>',
    '<p>A<br>B</p><p></p><p><em>é</em>&nbsp;漢字</p>',
    '<pre>A  B\nC\tD</pre><p><code>code</code></p>',
    '<h1>Heading</h1><h6>Note</h6><ul><li><b>First</b></li><li>Second</li></ul>',
    '<ol start="4"><li>Fourth</li><li><a href="a?b&amp;c">Fifth</a></li></ol>',
    '<span style="background-color:yellow;font-family:monospace;font-size:24px;font-weight:600;'
    'font-style:italic;text-decoration:underline line-through">styled</span>',
    '<span style="color:#88223344"><u>One</u></span><s>Two</s>',
    '<p style="text-align:right;margin-top:2px;margin-bottom:3px">right</p>',
    '<p>Image <img src="key" width="32" height="12"> end</p>',
    '<p><span style="white-space:pre-wrap">  preserved   spaces  </span></p>',
    '<strong><em>Combined</em></strong>',
))
def test_html_round_trip(html):
    original = QTextDocument()
    original.setHtml(html)
    restored = QTextDocument()
    restored.setHtml(original.toHtml())
    assert restored.toPlainText() == original.toPlainText()
    assert _runs(restored) == _runs(original)


@pytest.mark.parametrize("markdown", (
    "# Heading\n\n- *first*\n- **second**",
    "Title\n=====\n\nA [link](https://example.test/hello).",
    "### Section\n\n4. code is `x`\n5. ***both***",
    "Words with _emphasis_ and __strength__.",
    "One  \ntwo.\n\nNext paragraph.",
    "```python\na = 1\nprint(a)\n```",
    "Escaped \\*star\\* while `a b` is code",
    "![placeholder](image.png) and [relative](guide.html)",
    "inline `` a ` b `` end",
    "> literal block text in the supported subset",
))
def test_markdown_round_trip(markdown):
    original = QTextDocument()
    original.setMarkdown(markdown)
    restored = QTextDocument()
    restored.setMarkdown(original.toMarkdown())
    assert restored.toPlainText() == original.toPlainText()
    assert _runs(restored) == _runs(original)


def test_html_uses_sparse_run_formats_and_exact_positions():
    doc = QTextDocument()
    doc.setHtml('<p><strong>B</strong> <em>I</em> <span style="color:#ff0000">R</span> <a href="u">L</a></p>')
    fragments = list(doc.begin())
    assert [fragment.position() for fragment in fragments] == list(range(7))
    assert "".join(f.text() for f in fragments) == "B I R L"
    assert fragments[0].charFormat().fontWeight() == QFont.Bold
    assert fragments[2].charFormat().fontItalic()
    assert fragments[4].charFormat().foreground().color() == QColor("red")
    assert fragments[6].charFormat().isAnchor()
    assert fragments[6].charFormat().anchorHref() == "u"


def test_markdown_keeps_supported_html_styles_and_entities():
    original = QTextDocument()
    original.setHtml('<p><u>U</u> <s>S</s> <span style="color:#f00;background-color:#ff0;font-size:18pt">'
                     'Color</span> &amp;amp; <img src="key" width="18">.</p>')
    restored = QTextDocument()
    restored.setMarkdown(original.toMarkdown())
    assert _runs(restored) == _runs(original)


def test_lite_reader_preserves_new_inline_aliases_and_font_css():
    from kestrelui.gui import QTextDocumentLite

    document = QTextDocumentLite('<p><strong>Bold</strong> <em>Italic</em> '
                                 '<span style="font-family:monospace;text-decoration:underline">Code</span></p>')
    assert document.toPlainText() == "Bold Italic Code"
    runs = document.runs()
    assert runs[0].font.weight == 700
    assert runs[2].font.italic
    assert runs[4].font.families == ("monospace",)
    assert runs[4].font.underline
