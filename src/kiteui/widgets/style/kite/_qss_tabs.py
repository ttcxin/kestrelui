"""Tab strip, tab pane, and individual stylesheet tab affordances."""

from kiteui.core import QRect, QSize, Qt
from kiteui.gui import QFontMetrics, QPalette

from ..base import QStyle as S
from . import _tabs
from ._qss_parts import dimensions, glyph, paint, place, rule
from ._qss_views import section_state


def tab_rule(widget, option, part="tab"):
    """Resolve a tab part against the current strip and tab option."""
    local = section_state(option)
    local[("top", "bottom", "left", "right")[int(option.shape) % 4]] = True
    if part == "close-button":
        local["hover"] = getattr(option, "closeHovered", False)
    return rule(widget, part, local)


def measure(widget, option, natural):
    """Return the styled tab extent, including signed margins."""
    part = tab_rule(widget, option)
    if not part.values:
        return natural
    face = part.apply_font(widget._tab_font()) if part.font else widget._tab_font()
    width = QFontMetrics(face).size(Qt.TextShowMnemonic, option.text).width()
    width += option.iconSize.width() + 6 if not option.icon.isNull() else 0
    if widget.tabsClosable():
        close = tab_rule(widget, option, "close-button")
        width += dimensions(widget, close, QSize(16, 16), intrinsic=True).width() + 6
    return dimensions(widget, part, QSize(width if part.box else natural.width(), natural.height()))


def close_rect(option, widget):
    """Return the close affordance relative to the tab, including offsets."""
    rect = option.rect
    default = S.alignedRect(option.direction, Qt.AlignRight | Qt.AlignVCenter, QSize(16, 16),
                            rect.adjusted(6, 0, -6, 0))
    if widget._vertical_strip():
        logical = QRect(rect.y(), widget.width() - rect.right() - 1, rect.height(), rect.width())
        dflt = S.alignedRect(option.direction, Qt.AlignRight | Qt.AlignVCenter, QSize(16, 16),
                              logical.adjusted(6, 0, -6, 0))
        close = place(widget, tab_rule(widget, option), tab_rule(widget, option, "close-button"),
                      logical, dflt, Qt.AlignRight | Qt.AlignVCenter, intrinsic=True)
        return widget._visual_tab_rect(close)
    return place(widget, tab_rule(widget, option), tab_rule(widget, option, "close-button"),
                 rect, default, Qt.AlignRight | Qt.AlignVCenter, intrinsic=True)


def draw(base, option, painter, widget):
    """Draw one tab and independently apply the close button's rules."""
    tab = tab_rule(widget, option)
    close = tab_rule(widget, option, "close-button")
    if not (tab.values or close.values):
        return False
    painter.save()
    painter.setRenderHint(painter.Antialiasing)
    if not paint(painter, widget, tab, option.rect):
        base.drawControl(S.CE_TabBarTabShape, option, painter, widget)
    _tabs.tab_label(base, option, painter, widget, part=tab, close_part=close)
    painter.restore()
    return True


def draw_scroller(base, option, painter, widget):
    """Apply scroller box and child tool-button styling to overflow arrows."""
    bar = widget.parentWidget()
    part = rule(bar, "scroller") if bar is not None else rule(widget, "scroller")
    child = rule(widget)
    if not (part.values or child.values):
        return False
    paint(painter, widget, part, option.rect)
    paint(painter, widget, child, option.rect)
    center = S.alignedRect(option.direction, Qt.AlignCenter, QSize(12, 12), option.rect)
    glyph(base, painter, widget, rule(widget, "arrow"), center,
          "chevron-left" if option.scrollArrow < 0 else "chevron-right", option.palette,
          option.palette.color(QPalette.WindowText))
    return True


def tear_rect(option, widget, right=False):
    """Return the tear mark at an obscured edge of the visible strip."""
    part = rule(widget, "tear")
    frame = widget._clip
    if not part.values or not (widget._offset if not right else widget._offset + frame.width() < widget._total_width):
        return QRect()
    horizontal = Qt.AlignRight if right else Qt.AlignLeft
    default = S.alignedRect(option.direction, horizontal | Qt.AlignVCenter, QSize(4, frame.height()), frame)
    return place(widget, rule(widget), part, frame, default, horizontal | Qt.AlignVCenter)
