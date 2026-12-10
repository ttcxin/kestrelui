"""Text, rich-text links, and pixmaps in a frame widget."""

from math import ceil
import re
from weakref import WeakSet, ref

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QEvent, QPointF, QSize, Qt, Signal, delete
from kestrelui.gui import QDesktopServices, QKeySequence, QPalette, QPixmap, QTextDocumentLite
from kestrelui.gui.text import HAlign, LayoutOptions, TextLayout, WrapMode
from kestrelui.gui.textdocument_lite import _styled_spans
from kestrelui.gui.accessible import QAccessible as _Accessible

from . import _accessible_notify as _a11y

from .application import QApplication
from ._buttons_properties import _ButtonProperties
from .frame import QFrame
from .shortcut import QShortcut
from .sizepolicy import QSizePolicy
from .style import KestrelStyle, QStyle, QStyleOption, QStylePainter
from .style.kestrel._label import LABEL_CONTENTS, draw_label_text
from .widget import QWidget


class QLabel(_ButtonProperties, QFrame):
    """Display text or a pixmap and optionally expose links and selection."""

    linkActivated = Signal(str)
    linkHovered = Signal(str)
    _property_readers = dict.fromkeys((
        "text", "textFormat", "alignment", "wordWrap", "indent", "margin", "pixmap",
        "openExternalLinks", "textInteractionFlags", "selectedText", "hasSelectedText",
    )) | {"scaledContents": "hasScaledContents"}

    def __init__(self, text="", parent=None, flags=Qt.Widget):
        if not isinstance(text, str):
            if parent is not None:
                flags = parent
            parent, text = text, ""
        super().__init__(parent, flags)
        self._text = ""
        self._pixmap = None
        self._movie = None
        self._format = Qt.AutoText
        self._alignment = Qt.AlignLeft | Qt.AlignVCenter
        self._wrap = self._scaled = self._open_external = False
        self._margin, self._indent = 0, -1
        self._buddy = self._mnemonic = None
        self._mnemonic_span = ()
        self._interaction = Qt.LinksAccessibleByMouse
        self._selection = (0, 0)
        self._drag_anchor = None
        self._pressed_link = self._hovered_link = ""
        self._focused_link = None
        self._document = None
        self._layouts = {}
        type(self).setSizePolicy(self, QSizePolicy.Preferred, QSizePolicy.Preferred, QSizePolicy.Label)
        type(self).setText(self, text)

    def text(self):
        """Return the source string, including markup and mnemonic markers."""
        return self._text

    def setText(self, text):
        """Replace the current content with a string."""
        old_text = self._text
        self._disconnect_movie()
        self._text = str(text)
        self._pixmap = None
        self._content_changed()
        if _Accessible._active and old_text != self._text:
            if not type(self).accessibleName(self):
                _a11y.event(self, _Accessible.NameChanged)
            buddy = type(self).buddy(self)
            if buddy is not None and not buddy.accessibleName():
                _a11y.event(buddy, _Accessible.NameChanged)

    def textFormat(self):
        """Return how the source string is interpreted."""
        return self._format

    def setTextFormat(self, format):
        """Choose plain text, rich text, or automatic detection."""
        self._format = Qt.TextFormat(format)
        self._content_changed()

    def alignment(self):
        """Return the horizontal and vertical alignment flags."""
        return self._alignment

    def setAlignment(self, alignment):
        """Align the content within the label."""
        self._alignment = Qt.AlignmentFlag(alignment)
        self._invalidate_layout()

    def wordWrap(self):
        """Return whether lines can wrap to the available width."""
        return self._wrap

    def setWordWrap(self, enabled):
        """Enable wrapping and width-dependent layout heights."""
        self._wrap = bool(enabled)
        policy = type(self).sizePolicy(self)
        policy.setHeightForWidth(self._wrap)
        type(self).setSizePolicy(self, policy)
        self._invalidate_layout()

    def indent(self):
        """Return the explicit indent, or -1 for a frame-dependent indent."""
        return self._indent

    def setIndent(self, indent):
        """Set the indent applied to aligned text edges."""
        self._indent = int(indent)
        self._invalidate_layout()

    def margin(self):
        """Return the margin between the frame and the content."""
        return self._margin

    def setMargin(self, margin):
        """Set the margin between the frame and the content."""
        self._margin = max(0, int(margin))
        self._invalidate_layout()

    def pixmap(self):
        """Return a copy of the current pixmap, or None when absent."""
        return QPixmap(self._pixmap) if self._pixmap is not None and self._movie is None else None

    def setPixmap(self, pixmap):
        """Replace the text or previous pixmap with a pixmap."""
        self._disconnect_movie()
        self._text = ""
        self._pixmap = QPixmap(pixmap)
        self._content_changed()

    def movie(self):
        """Return the attached movie, if any."""
        return self._movie

    def setMovie(self, movie):
        """Display frames from a movie without starting or stopping its playback."""
        if movie is self._movie:
            return
        self._disconnect_movie()
        self._text = ""
        self._movie = movie
        self._pixmap = None if movie is None else movie.currentPixmap()
        if movie is not None:
            movie.frameChanged.connect(self._movie_frame)
            movie.destroyed.connect(self._movie_destroyed)
        self._content_changed()

    def _disconnect_movie(self):
        if self._movie is not None:
            self._movie.frameChanged.disconnect(self._movie_frame)
            self._movie.destroyed.disconnect(self._movie_destroyed)
            self._movie = None

    def _movie_destroyed(self, *_):
        self._movie = self._pixmap = None
        self._invalidate_layout()

    def _movie_frame(self, number):
        previous = self._pixmap_size()
        self._pixmap = self._movie.currentPixmap()
        if previous != self._pixmap_size():
            type(self).updateGeometry(self)
        self._request_update()

    def setNum(self, number):
        """Display an integer or a decimal number using general formatting."""
        type(self).setText(self, format(number, "g") if isinstance(number, float) else str(number))

    def clear(self):
        """Remove the current text or pixmap."""
        type(self).setText(self, "")

    def buddy(self):
        """Return the live widget focused by this label's mnemonic."""
        buddy = self._buddy() if self._buddy is not None else None
        return buddy if buddy is not None and not buddy._deleted else None

    def setBuddy(self, buddy):
        """Assign the widget to focus when the mnemonic is used."""
        if buddy is not None and not isinstance(buddy, QWidget):
            raise TypeError("a buddy must be a QWidget or None")
        previous = type(self).buddy(self)
        if previous is buddy:
            return
        if previous is not None:
            previous.destroyed.disconnect(self._buddy_destroyed)
            previous._a11y_buddy_labels.discard(self)
        self._buddy = ref(buddy) if buddy is not None else None
        if buddy is not None:
            _signal(buddy, "destroyed").connect(self._buddy_destroyed)
            labels = getattr(buddy, "_a11y_buddy_labels", None)
            if labels is None:
                buddy._a11y_buddy_labels = labels = WeakSet()
            labels.add(self)
        self._content_changed()
        if _Accessible._active:
            for widget in (previous, buddy):
                if widget is not None and not widget.accessibleName():
                    _a11y.event(widget, _Accessible.NameChanged)

    def _buddy_destroyed(self):
        self._buddy = None
        self._content_changed()

    def _focus_buddy(self):
        buddy = type(self).buddy(self)
        if buddy is not None and buddy.isVisible() and buddy.isEnabled():
            buddy.setFocus(Qt.ShortcutFocusReason)

    def openExternalLinks(self):
        """Return whether link clicks are delegated to the desktop."""
        return self._open_external

    def setOpenExternalLinks(self, enabled):
        """Choose external navigation for links in place of linkActivated."""
        self._open_external = bool(enabled)

    def textInteractionFlags(self):
        """Return the enabled text interaction modes."""
        return self._interaction

    def setTextInteractionFlags(self, flags):
        """Choose whether the text can be selected or its links followed."""
        self._interaction = flags = Qt.TextInteractionFlag(flags)
        self._focused_link = None
        self._selection = (0, 0)
        self._pressed_link = ""
        self._drag_anchor = None
        if flags & Qt.LinksAccessibleByKeyboard:
            policy = Qt.StrongFocus
        elif flags & (Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard):
            policy = Qt.ClickFocus
        else:
            policy = Qt.NoFocus
        type(self).setFocusPolicy(self, policy)
        type(self).setMouseTracking(self, self._rich() and bool(flags & Qt.LinksAccessibleByMouse))
        self._request_update()

    def selectionStart(self):
        """Return the first selected character, or -1 without a selection."""
        return self._selection[0] if type(self).hasSelectedText(self) else -1

    def selectedText(self):
        """Return the selected part of the displayed string."""
        start, end = self._selection
        return self._text_document().toPlainText()[start:end] if start != end else ""

    def hasSelectedText(self):
        """Return whether the current text selection is nonempty."""
        return self._selection[0] != self._selection[1]

    def setSelection(self, start, length):
        """Select a range of displayed characters when selection is enabled."""
        if self._interaction & (Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard):
            limit = len(self._text_document().toPlainText())
            end = max(0, min(limit, start + length))
            start = max(0, min(limit, start))
            self._selection = min(start, end), max(start, end)
            self._request_update()

    def hasScaledContents(self):
        """Return whether a pixmap will fill the content area."""
        return self._scaled

    def setScaledContents(self, enabled):
        """Choose whether to stretch the pixmap to the content rectangle."""
        self._scaled = bool(enabled)
        self._request_update()

    def _rich(self):
        return self._format == Qt.RichText or (self._format == Qt.AutoText and Qt.mightBeRichText(self._text))

    def _content_changed(self):
        self._focused_link = None
        self._selection = (0, 0)
        self._pressed_link = ""
        self._drag_anchor = None
        self._document = None
        mnemonic = QKeySequence.mnemonic(self._text) if type(self).buddy(self) is not None else QKeySequence()
        if not mnemonic.isEmpty():
            if self._mnemonic is None:
                self._mnemonic = QShortcut(mnemonic, self, self._focus_buddy)
            else:
                self._mnemonic.setKey(mnemonic)
        elif self._mnemonic is not None:
            delete(self._mnemonic)
            self._mnemonic = None
        type(self).setMouseTracking(self, self._rich() and bool(self._interaction & Qt.LinksAccessibleByMouse))
        self._invalidate_layout()

    def _invalidate_layout(self):
        self._layouts.clear()
        type(self).updateGeometry(self)
        self._request_update()

    def _text_document(self):
        if self._document is None:
            text = self._text
            self._mnemonic_span = ()
            if type(self).buddy(self) is not None and not self._rich():
                match = re.search(r"(?<!&)(?:&&)*&([^&\s])", text)
                if match is not None:
                    position = len(text[:match.start(1) - 1].replace("&&", "&"))
                    self._mnemonic_span = ((position, position + 1),)
                text = re.sub(r"&&|&(?=[^&\s])", lambda match: "&" if match[0] == "&&" else "", text)
            self._document = QTextDocumentLite(text, type(self).font(self),
                                               Qt.RichText if self._rich() else Qt.PlainText,
                                               type(self).palette(self).color(QPalette.Link))
        return self._document

    def _layout_for(self, width):
        if width not in self._layouts:
            document = self._text_document()
            alignment = QStyle.visualAlignment(type(self).layoutDirection(self), self._effective_alignment())
            horizontal = (HAlign.Center if alignment & Qt.AlignHCenter else
                          HAlign.Right if alignment & Qt.AlignRight else
                          HAlign.Justify if alignment & Qt.AlignJustify else HAlign.Left)
            options = LayoutOptions(width, WrapMode.WordWrap if self._wrap else WrapMode.NoWrap,
                                    horizontal)
            if type(self).isEnabled(self):
                layout = document.layout(options)
            else:
                layout = TextLayout(document.toPlainText(), document._spec, options,
                                    spans=_styled_spans(document.runs(), document._spec, True))
            if len(self._layouts) >= 8:
                self._layouts.clear()
            self._layouts[width] = layout
        return self._layouts[width]

    def _effective_alignment(self):
        return self._qss_rule().get("text-align", self._alignment) if self._qss_context is not None else self._alignment

    def _insets(self):
        left, top, right, bottom = (edge + self._margin for edge in type(self).getContentsMargins(self))
        if self._pixmap is None:
            indent = self._indent
            if indent < 0:
                indent = type(self).fontMetrics(self).horizontalAdvance("x") // 2 if type(self).frameWidth(self) else 0
            if indent:
                alignment = QStyle.visualAlignment(type(self).layoutDirection(self), self._effective_alignment())
                left += indent if alignment & Qt.AlignLeft else 0
                right += indent if alignment & Qt.AlignRight else 0
                top += indent if alignment & Qt.AlignTop else 0
                bottom += indent if alignment & Qt.AlignBottom else 0
        return left, top, right, bottom

    def _content_rect(self):
        left, top, right, bottom = self._insets()
        return type(self).rect(self).adjusted(left, top, -right, -bottom)

    def _text_position(self, rect, layout):
        spare = rect.height() - layout.height
        align = self._effective_alignment()
        offset = spare if align & Qt.AlignBottom else spare / 2 if align & Qt.AlignVCenter else 0
        return QPointF(rect.x(), rect.y() + max(0., offset))

    def _pixmap_size(self):
        if self._qss_context is not None:
            rule = self._qss_rule()
            if rule.get("icon-size") is not None:
                size = rule.metrics(self).length("icon-size")
                return self._pixmap.size().scaled(QSize(size, size), Qt.KeepAspectRatio)
        ratio = self._pixmap.devicePixelRatio()
        return QSize(ceil(self._pixmap.width() / ratio), ceil(self._pixmap.height() / ratio))

    def hasHeightForWidth(self):
        """Return whether the current text wraps with the label's width."""
        return self._wrap and self._pixmap is None

    def heightForWidth(self, width):
        """Return the height needed at the supplied width when word wrapping."""
        if not self._wrap or self._pixmap is not None:
            return -1
        left, top, right, bottom = self._insets()
        layout = self._layout_for(max(1, width - left - right))
        return ceil(layout.height) + top + bottom

    def sizeHint(self):
        """Return a natural size for the displayed content."""
        left, top, right, bottom = self._insets()
        if self._pixmap is not None:
            return self._qss_size(self._pixmap_size() + QSize(left + right, top + bottom))
        layout = self._layout_for(None)
        width = ceil(layout.naturalWidth)
        if self._wrap:
            width = min(width, max(ceil(layout.minIntrinsicWidth), type(self).fontMetrics(self).averageCharWidth() * 40))
            layout = self._layout_for(max(1, width))
        return self._qss_size(QSize(width + left + right, ceil(layout.height) + top + bottom))

    def minimumSizeHint(self):
        """Return a small width for wrapped text. Its height is width-dependent."""
        if self._wrap and self._pixmap is None:
            left, top, right, bottom = self._insets()
            return self._qss_size(QSize(left + right + max(1, type(self).fontMetrics(self).averageCharWidth() * 2),
                                        top + bottom + type(self).fontMetrics(self).height()))
        return _virtual(self, "sizeHint")()

    def _point_in_text(self, pos):
        rect = self._content_rect()
        layout = self._layout_for(max(1, rect.width()))
        return QPointF(pos) - self._text_position(rect, layout), layout

    def _link_at(self, pos):
        if (not self._interaction & Qt.LinksAccessibleByMouse or not self._rich()
                or not self._content_rect().contains(pos)):
            return ""
        point, layout = self._point_in_text(pos)
        return self._text_document().anchorAt(point, layout)

    def mousePressEvent(self, event):
        """Begin a text selection or capture a link press."""
        if event.button() != Qt.LeftButton or not self._text:
            event.ignore()
            return
        self._pressed_link = self._link_at(event.pos())
        if self._interaction & Qt.TextSelectableByMouse:
            point, layout = self._point_in_text(event.pos())
            self._drag_anchor = layout.hitTest(point.x(), point.y())
            type(self).setSelection(self, self._drag_anchor, 0)
        if self._drag_anchor is not None or self._pressed_link:
            event.accept()
        else:
            event.ignore()

    def mouseMoveEvent(self, event):
        """Extend a held selection and report link hover changes."""
        link = self._link_at(event.pos())
        if self._drag_anchor is not None:
            point, layout = self._point_in_text(event.pos())
            end = layout.hitTest(point.x(), point.y())
            type(self).setSelection(self, self._drag_anchor, end - self._drag_anchor)
            if type(self).hasSelectedText(self):
                self._pressed_link = ""
            event.accept()
        else:
            event.ignore()
        self._set_hovered_link(link)

    def mouseReleaseEvent(self, event):
        """Activate a link only when the pointer releases the same link."""
        if event.button() != Qt.LeftButton:
            event.ignore()
            return
        link, self._pressed_link = self._pressed_link, ""
        selecting, self._drag_anchor = self._drag_anchor, None
        if selecting is not None:
            point, layout = self._point_in_text(event.pos())
            type(self).setSelection(self, selecting, layout.hitTest(point.x(), point.y()) - selecting)
        if selecting is not None or link:
            event.accept()
            if link and not type(self).hasSelectedText(self) and self._link_at(event.pos()) == link:
                self._activate_link(link)
        else:
            event.ignore()

    def _activate_link(self, link):
        if self._open_external:
            QDesktopServices.openUrl(link)
        else:
            _signal(self, "linkActivated").emit(link)

    def _set_hovered_link(self, link):
        if link != self._hovered_link:
            self._hovered_link = link
            _signal(self, "linkHovered").emit(link)

    def leaveEvent(self, event):
        """Report that the pointer left any hovered link."""
        self._set_hovered_link("")

    def _links(self):
        return [run for run in self._text_document().runs() if run.href]

    def event(self, event):
        """Navigate links before sending Tab out to the window focus chain."""
        kind = event.type()
        if kind in (QEvent.FocusIn, QEvent.FocusOut):
            if kind == QEvent.FocusOut:
                self._focused_link = None
            elif self._interaction & Qt.LinksAccessibleByKeyboard:
                links = self._links()
                if links:
                    self._focused_link = len(links) - 1 if event.reason() == Qt.BacktabFocusReason else 0
            self._request_update()
        elif (kind == QEvent.KeyPress and self._interaction & Qt.LinksAccessibleByKeyboard
              and event.key() in (Qt.Key_Tab, Qt.Key_Backtab)
              and not event.modifiers() & (Qt.ControlModifier | Qt.AltModifier)):
            links = self._links()
            forward = event.key() == Qt.Key_Tab and not event.modifiers() & Qt.ShiftModifier
            current = self._focused_link
            if current is None:
                next_link = 0 if forward else len(links) - 1
            else:
                next_link = current + (1 if forward else -1)
            if 0 <= next_link < len(links):
                self._focused_link = next_link
                self._request_update()
                event.accept()
                return True
        return super().event(event)

    def keyPressEvent(self, event):
        """Copy selected text or activate the current keyboard link."""
        if type(self).hasSelectedText(self) and event.matches(QKeySequence.Copy):
            self._kestrel_app.clipboard().setText(type(self).selectedText(self))
            event.accept()
        elif self._focused_link is not None and event.key() in (Qt.Key_Return, Qt.Key_Enter):
            event.accept()
            self._activate_link(self._links()[self._focused_link].href)
        else:
            super().keyPressEvent(event)

    def changeEvent(self, event):
        """Invalidate cached text after appearance changes."""
        super().changeEvent(event)
        if event.type() == QEvent.PaletteChange:
            # A palette updates rich-text link ink and leaves text metrics intact.
            if self._rich():
                self._document = None
                self._layouts.clear()
            type(self).update(self)
        elif event.type() in (QEvent.FontChange, QEvent.EnabledChange,
                              QEvent.LayoutDirectionChange, QEvent.StyleChange):
            self._document = None
            self._invalidate_layout()

    def paintEvent(self, event):
        """Draw the frame first, then clipped label content."""
        if (type(self) is QLabel and self._pixmap is None and type(self).frameShape(self) == self.NoFrame
                and type(self).drawFrame is QFrame.drawFrame and self._paint_canvas is not None
                and type(type(self).style(self)) is KestrelStyle and not type(self).paintingActive(self)):
            draw_label_text(type(self).style(self), self, self._paint_canvas, self._content_rect(),
                            type(self).palette(self), dpr=self._paint_dpr)
            return
        with QStylePainter(self) as painter:
            type(self).drawFrame(self, painter)
            option = QStyleOption._from_widget(self)
            option.rect = self._content_rect()
            painter.drawControl(LABEL_CONTENTS, option)


def _form_label(text):
    """Create form row labels when widgets can be constructed."""
    if QApplication.instance() is None:
        raise RuntimeError("QLabel factory requires a QApplication to create form labels")
    return QLabel(text)
