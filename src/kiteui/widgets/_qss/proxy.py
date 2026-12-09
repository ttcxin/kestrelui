"""Stylesheet interception layered over the current widget style."""

from kiteui.core import Qt
from kiteui.gui import QPainterPath, QPalette

from ..style import QProxyStyle, QStyle
from ..style.kite import _qss as controls
from ..style.kite._mainwindow import DOCK_DIVIDER, STATUS_PANEL
from ..style.kite._textedit import TEXT_EDIT_PANEL
from ..style.kite._tooltip import TOOLTIP_PADDING_X, TOOLTIP_PADDING_Y
from .computed import EMPTY
from .render import draw_box, draw_image


def _rule(widget, part=""):
    return widget._qss_rule(part) if widget is not None else EMPTY


def _owner_part(widget, part):
    owner = widget.parentWidget()
    context = owner._qss_context if owner is not None else None
    if context is None:
        return EMPTY
    return context.resolve(owner, part, {"hover": widget.underMouse(),
                                         "pressed": getattr(widget, "_anchor", None) is not None})


class StyleSheetStyle(QProxyStyle):
    """Delegate unchanged drawing and overlay the parts covered by QSS."""

    def __init__(self, base, engine):
        QStyle.__init__(self)
        self._base_style = base
        self._engine = engine

    def __getattr__(self, name):
        return getattr(self._base_style, name)

    def polish(self, target):
        """Run base polish and recompute the widget's stylesheet values."""
        result = self._base_style.polish(target)
        if hasattr(target, "_qss_context"):
            self._engine.polish(target)
        return result

    def unpolish(self, target):
        """Remove the widget's stylesheet overlays until polish runs."""
        if hasattr(target, "_qss_context"):
            self._engine.unpolish(target)
        self._base_style.unpolish(target)

    def drawPrimitive(self, element, option, painter, widget=None):
        """Draw styled panels and retain independent content primitives."""
        rule = _rule(widget)
        if element == self.PE_Widget and rule.box:
            return draw_box(painter, widget, rule, option.rect)
        if element in (self.PE_PanelLineEdit, self.PE_FrameLineEdit, TEXT_EDIT_PANEL) and rule.box:
            return
        if element == STATUS_PANEL:
            self._base_style.drawPrimitive(element, option, painter, widget)
            item = _rule(widget, "item")
            if item.box:
                for child, _, _ in widget._items:
                    if not child.isHidden():
                        draw_box(painter, widget, item, child.geometry())
            return
        if element == self.PE_PanelTipLabel and rule.values:
            if rule.box:
                draw_box(painter, widget, rule, option.rect)
            elif rule.get("opacity") is None and not rule.font:
                return self._base_style.drawPrimitive(element, option, painter, widget)
            else:
                painter.setRenderHint(painter.Antialiasing)
                painter.setPen(Qt.NoPen)
                painter.setBrush(option.palette.brush(QPalette.ToolTipBase))
                painter.drawRoundedRect(option.rect, 4, 4)
            layout = widget._text_layout
            if layout is not None:
                rect = (rule.metrics(widget).rects(option.rect)["content"] if rule.box else
                        option.rect.adjusted(TOOLTIP_PADDING_X, TOOLTIP_PADDING_Y, 0, 0))
                layout.draw(painter._canvas, rect.x(), rect.y(), option.palette.color(QPalette.ToolTipText).rgba())
            return
        if element == DOCK_DIVIDER and widget is not None:
            separator = _owner_part(widget, "separator")
            if separator.box or separator.get("image"):
                draw_box(painter, widget, separator, option.rect)
                draw_image(painter, separator, option.rect)
                return
        return self._base_style.drawPrimitive(element, option, painter, widget)

    def drawControl(self, element, option, painter, widget=None):
        """Draw push buttons, splitter handles, and size-grip images."""
        rule = _rule(widget)
        if element == self.CE_ShapedFrame and rule.box:
            return
        if element == self.CE_PushButton and (rule.box or rule.get("text-align") is not None
                                              or rule.get("icon-size") is not None
                                              or _rule(widget, "menu-indicator").values):
            return controls.button(self._base_style, option, painter, widget, rule)
        if element == self.CE_PushButton and rule.get("color") is not None:
            from ..style import QStyleOptionButton

            if option.features & QStyleOptionButton.DefaultButton:
                option.palette.setBrush(QPalette.HighlightedText, option.palette.brush(QPalette.ButtonText))
        if element == self.CE_Splitter and widget is not None and not getattr(option, "preview", False):
            part = _owner_part(widget, "handle")
            if part.box or part.get("image"):
                draw_box(painter, widget, part, option.rect)
                draw_image(painter, part, option.rect)
                return
        if element == self.CE_SizeGrip and draw_image(painter, rule, option.rect):
            return
        return self._base_style.drawControl(element, option, painter, widget)

    def drawComplexControl(self, control, option, painter, widget=None):
        """Draw titled group frames and tool buttons with stylesheet geometry."""
        rule = _rule(widget)
        if control == self.CC_ToolButton and (rule.box or rule.get("text-align") is not None
                                             or rule.get("icon-size") is not None):
            return controls.button(self._base_style, option, painter, widget, rule, tool=True)
        if control == self.CC_GroupBox and widget is not None:
            if controls.group_box(self._base_style, option, painter, widget, rule, _rule(widget, "title")):
                return
        return self._base_style.drawComplexControl(control, option, painter, widget)

    def focusRingPath(self, option, widget):
        """Keep Kite's focus overlay unless the sheet overrides it."""
        rule = _rule(widget)
        if rule.get("outline") == "none":
            return QPainterPath()
        if rule.box:
            box = rule.metrics(widget)
            if rule.focus_border and any(box.border):
                return QPainterPath()
            option.rect = box.rects(option.rect)["border"]
        return self._base_style.focusRingPath(option, widget)

    def sizeFromContents(self, kind, option, size, widget=None):
        """Apply stylesheet box sizing to push and tool button measurements."""
        rule = _rule(widget)
        if kind in (self.CT_PushButton, self.CT_ToolButton) and rule.values:
            return controls.button_size(self._base_style, kind, option, size, widget, rule)
        return self._base_style.sizeFromContents(kind, option, size, widget)

    def pixelMetric(self, metric, option=None, widget=None):
        """Resolve stylesheet metrics used by layouts and splitter geometry."""
        rule = _rule(widget)
        if metric == self.PM_SplitterWidth and widget is not None:
            handle = _rule(widget, "handle")
            if handle.values:
                axis = "width" if widget.orientation() == Qt.Horizontal else "height"
                if handle.get(axis) is not None:
                    return max(1, handle.metrics(widget).length(axis))
        if metric in (self.PM_LayoutHorizontalSpacing, self.PM_LayoutVerticalSpacing) and rule.get("spacing") is not None:
            return rule.metrics(widget).length("spacing")
        if metric in (self.PM_ButtonIconSize, self.PM_SmallIconSize) and rule.get("icon-size") is not None:
            return rule.metrics(widget).length("icon-size")
        return self._base_style.pixelMetric(metric, option, widget)

    def styleHint(self, hint, option=None, widget=None, returnData=None):
        """Supply stylesheet-specific password echo hints."""
        name = {self.SH_LineEdit_PasswordCharacter: "lineedit-password-character",
                self.SH_LineEdit_PasswordMaskDelay: "lineedit-password-mask-delay"}.get(hint)
        if name is not None:
            value = _rule(widget).get(name)
            if value is not None:
                return value
        return self._base_style.styleHint(hint, option, widget, returnData)
