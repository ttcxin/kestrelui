"""Base style protocol and shared style geometry."""

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QObject, QPoint, QRect, QSize, Qt
from kestrelui.gui import QColor, QIcon, QPainterPath, QPalette, QPixmap, kestrelLightPalette

from ._enums import (
    ComplexControl, ContentsType, ControlElement, PixelMetric, PrimitiveElement,
    StandardPixmap, StateFlag, StyleHint, SubControl, SubElement,
)


class QStyle(QObject):
    """Define the drawing, geometry, and metric interface used by widgets."""

    PrimitiveElement = PrimitiveElement
    ControlElement = ControlElement
    ComplexControl = ComplexControl
    SubElement = SubElement
    SubControl = SubControls = SubControl
    PixelMetric = PixelMetric
    StyleHint = StyleHint
    ContentsType = ContentsType
    StandardPixmap = StandardPixmap
    State = StateFlag = StateFlag

    def __init__(self):
        super().__init__()
        self._proxy = None

    def proxy(self):
        """Return the proxy through which this style resolves nested queries."""
        owner = self._proxy() if self._proxy is not None else None
        return owner if owner is not None and not owner._deleted else self

    def drawPrimitive(self, element, option, painter, widget=None):
        """Draw a basic part of a widget."""

    def focusRingPath(self, option, widget):
        """Return the filled ring shape in widget-local coordinates."""
        return QPainterPath()

    def focusRingColor(self, option):
        """Return the color of the focus overlay."""
        return QColor(Qt.transparent)

    def drawControl(self, element, option, painter, widget=None):
        """Draw a control or an independent layer of one."""

    def drawComplexControl(self, control, option, painter, widget=None):
        """Draw a control composed of several interactive parts."""

    def subElementRect(self, element, option, widget=None):
        """Return the rectangle for a component of a simple control."""
        return QRect()

    def subControlRect(self, control, option, subControl, widget=None):
        """Return the geometry of an interactive component."""
        return QRect()

    def hitTestComplexControl(self, control, option, pos, widget=None):
        """Return the interactive component at the supplied point."""
        return self.SC_None

    def sizeFromContents(self, kind, option, contentsSize, widget=None):
        """Return the complete size required by the control's contents."""
        return QSize(contentsSize)

    def pixelMetric(self, metric, option=None, widget=None):
        """Return a logical pixel dimension."""
        return 0

    def styleHint(self, hint, option=None, widget=None, returnData=None):
        """Return a style-specific behavior or appearance hint."""
        return 0

    def standardPalette(self):
        """Return the default palette supplied by the style."""
        return kestrelLightPalette()

    def standardPixmap(self, pixmap, option=None, widget=None):
        """Return a standard pixmap, if the style supplies it."""
        return QPixmap()

    def standardIcon(self, icon, option=None, widget=None):
        """Return an icon backed by the corresponding standard pixmap."""
        return QIcon(type(self).proxy(self).standardPixmap(icon, option, widget))

    def polish(self, target):
        """Prepare a widget, palette, or application for use with the style."""
        if isinstance(target, QPalette):
            return QPalette(target)
        return None

    def unpolish(self, target):
        """Release any style state attached to a widget or application."""

    def itemTextRect(self, metrics, rect, alignment, enabled, text):
        """Measure aligned text within the given rectangle."""
        return metrics.boundingRect(rect, alignment, text)

    def itemPixmapRect(self, rect, alignment, pixmap):
        """Return the aligned rectangle for a pixmap at its logical size."""
        dpr = pixmap.devicePixelRatio()
        return type(self).alignedRect(Qt.LeftToRight, alignment,
                                QSize(round(pixmap.width() / dpr), round(pixmap.height() / dpr)), rect)

    def drawItemText(self, painter, rect, alignment, palette, enabled, text, textRole=QPalette.NoRole):
        """Draw text using a palette role or the painter's current pen."""
        painter.save()
        try:
            if textRole != QPalette.NoRole:
                group = palette.currentColorGroup() if enabled else QPalette.Disabled
                painter.setPen(palette.color(group, textRole))
            painter.drawText(rect, alignment, text)
        finally:
            painter.restore()

    def drawItemPixmap(self, painter, rect, alignment, pixmap):
        """Draw an aligned pixmap clipped to its target rectangle."""
        target = _virtual(self, "itemPixmapRect")(rect, alignment, pixmap)
        painter.save()
        try:
            painter.setClipRect(rect, Qt.IntersectClip)
            painter.drawPixmap(target.topLeft(), pixmap)
        finally:
            painter.restore()

    def generatedIconPixmap(self, mode, pixmap, option):
        """Return a generated pixmap for the supplied icon mode."""
        return QPixmap(pixmap)

    def layoutSpacing(self, control1, control2, orientation, option=None, widget=None):
        """Return the spacing between two control types."""
        metric = self.PM_LayoutHorizontalSpacing if orientation == Qt.Horizontal else self.PM_LayoutVerticalSpacing
        return type(self).proxy(self).pixelMetric(metric, option, widget)

    def combinedLayoutSpacing(self, controls1, controls2, orientation, option=None, widget=None):
        """Return the greatest spacing for any pair of control types."""
        from ..sizepolicy import QSizePolicy

        return max((type(self).proxy(self).layoutSpacing(first, second, orientation, option, widget)
                    for first in QSizePolicy.ControlType if first & controls1
                    for second in QSizePolicy.ControlType if second & controls2), default=-1)

    @staticmethod
    def visualAlignment(direction, alignment):
        """Resolve leading and trailing alignment to physical sides."""
        alignment = Qt.AlignmentFlag(alignment)
        if not alignment & Qt.AlignHorizontal_Mask:
            alignment |= Qt.AlignLeft
        if direction == Qt.RightToLeft and not alignment & Qt.AlignAbsolute:
            left, right = alignment & Qt.AlignLeft, alignment & Qt.AlignRight
            alignment &= ~(Qt.AlignLeft | Qt.AlignRight)
            if left:
                alignment |= Qt.AlignRight
            if right:
                alignment |= Qt.AlignLeft
        return alignment | Qt.AlignAbsolute

    @staticmethod
    def visualRect(direction, boundingRect, logicalRect):
        """Mirror a logical rectangle inside its bounds for RTL layout."""
        rect = QRect(logicalRect)
        if direction == Qt.RightToLeft:
            rect.moveLeft(boundingRect.left() + boundingRect.right() - rect.right())
        return rect

    @staticmethod
    def visualPos(direction, boundingRect, logicalPos):
        """Mirror a logical point inside its bounds for RTL layout."""
        if direction == Qt.RightToLeft:
            return QPoint(boundingRect.left() + boundingRect.right() - logicalPos.x(), logicalPos.y())
        return QPoint(logicalPos)

    @staticmethod
    def alignedRect(direction, alignment, size, rectangle):
        """Place the size within a rectangle according to the alignment."""
        alignment = QStyle.visualAlignment(direction, alignment)
        width, height = size.width(), size.height()
        x, y = rectangle.x(), rectangle.y()
        if alignment & Qt.AlignRight:
            x += rectangle.width() - width
        elif alignment & Qt.AlignHCenter:
            x += (rectangle.width() - width) // 2
        if alignment & Qt.AlignBottom:
            y += rectangle.height() - height
        elif alignment & Qt.AlignVCenter:
            y += (rectangle.height() - height) // 2
        return QRect(x, y, width, height)

    @staticmethod
    def sliderPositionFromValue(minimum, maximum, value, span, upsideDown=False):
        """Map a bounded value to a slider position using integer rounding."""
        if minimum >= maximum or span <= 0:
            return 0
        value = min(maximum, max(minimum, value))
        offset = maximum - value if upsideDown else value - minimum
        extent = maximum - minimum
        return (offset * span + extent // 2) // extent

    @staticmethod
    def sliderValueFromPosition(minimum, maximum, position, span, upsideDown=False):
        """Map a bounded slider position to a value using integer rounding."""
        if minimum >= maximum:
            return minimum
        if span <= 0:
            return maximum if upsideDown else minimum
        position = min(span, max(0, position))
        offset = span - position if upsideDown else position
        return minimum + (offset * (maximum - minimum) + span // 2) // span


for _enum in (PrimitiveElement, ControlElement, ComplexControl, SubElement, SubControl,
              PixelMetric, StyleHint, ContentsType, StandardPixmap, StateFlag):
    for _name, _member in _enum.__members__.items():
        setattr(QStyle, _name, _member)


class QCommonStyle(QStyle):
    """Supply shared geometry and fallback behavior for unspecified elements."""

    def drawPrimitive(self, element, option, painter, widget=None):
        """Fill the background for a plain widget primitive."""
        if element == self.PE_Widget:
            painter.fillRect(option.rect, option.palette.brush(QPalette.Window))
        else:
            super().drawPrimitive(element, option, painter, widget)

    def subElementRect(self, element, option, widget=None):
        """Resolve basic content and focus geometry inside the option bounds."""
        if option is None:
            return QRect()
        rect = QRect(option.rect)
        if element == self.SE_ShapedFrameContents and widget is not None and hasattr(widget, "frameWidth"):
            frame = widget.frameWidth()
            return rect.adjusted(frame, frame, -frame, -frame)
        if element in (self.SE_PushButtonContents, self.SE_LineEditContents, self.SE_FrameContents):
            margin = type(self).proxy(self).pixelMetric(self.PM_DefaultFrameWidth, option, widget)
            return rect.adjusted(margin, margin, -margin, -margin)
        if element in (self.SE_PushButtonFocusRect, self.SE_CheckBoxFocusRect, self.SE_RadioButtonFocusRect):
            return rect
        return super().subElementRect(element, option, widget)

    def hitTestComplexControl(self, control, option, pos, widget=None):
        """Test the active subcontrol rectangles supplied by the style."""
        if option is not None:
            parts = tuple(self.SubControl(option.subControls))
            if control == self.CC_Slider and self.SC_SliderHandle in parts:
                parts = (self.SC_SliderHandle, *(part for part in parts if part != self.SC_SliderHandle))
            for part in parts:
                if type(self).proxy(self).subControlRect(control, option, part, widget).contains(pos):
                    return part
        return self.SC_None
