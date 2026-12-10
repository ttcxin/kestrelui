"""Check print form alignment, margin precision, and toolbar grouping."""

import pytest

from kestrelui.QtCore import QPoint, QSize, Qt
from kestrelui.QtGui import kestrelDarkPalette, kestrelLightPalette
from kestrelui.QtPrintSupport import QPageSetupDialog, QPrintDialog, QPrinter, QPrintPreviewDialog
from kestrelui.QtWidgets import QComboBox, QDoubleSpinBox, QSpinBox, QToolButton
from kestrelui.test import QTest, offscreen
from kestrelui.widgets.style.kestrel._print import PreviewSeparator


@pytest.mark.parametrize("dpr", [1, 2])
def test_print_fields_and_page_range_share_left_edge(dpr):
    with offscreen(dpr) as app:
        dialog = QPrintDialog(QPrinter())
        dialog.setFromTo(1, 3)
        dialog.show()
        app.processEvents()
        combos = [dialog.findChild(QComboBox, name) for name in (
            "printerCombo", "rangeCombo", "pageSizeCombo", "orientationCombo", "colorCombo", "duplexCombo",
        )]
        first = dialog.findChild(QSpinBox, "fromPageSpin")
        last = dialog.findChild(QSpinBox, "toPageSpin")
        copies = dialog.findChild(QSpinBox, "copiesSpin")
        edges = {field.mapTo(dialog, QPoint()).x() for field in [*combos, copies, first]}
        assert len(edges) == 1
        assert first.mapTo(dialog, QPoint()).y() == last.mapTo(dialog, QPoint()).y()
        QTest.keyClick(dialog, Qt.Key_F, Qt.AltModifier)
        assert first.hasFocus() or first.lineEdit().hasFocus()
        dialog.setOption(dialog.PrintPageRange, False)
        assert not first.isVisible()


@pytest.mark.parametrize("dialog_class", [QPageSetupDialog, QPrintDialog])
def test_margin_display_preserves_unedited_point_precision(dialog_class):
    with offscreen():
        printer = QPrinter()
        printer.setPageMargins(10, 11, 12, 13, QPrinter.Point)
        dialog = dialog_class(printer)
        fields = [dialog.findChild(QDoubleSpinBox, f"{edge}Margin") for edge in ("left", "top", "right", "bottom")]
        assert [field.text() for field in fields] == ["4 mm", "4 mm", "4 mm", "5 mm"]
        assert dialog._page.page_layout().margins() == printer.pageLayout().margins()
        fields[0].setValue(5)
        margins = dialog._page.page_layout().margins(QPrinter.Point)
        assert (margins.left(), margins.top(), margins.right(), margins.bottom()) == pytest.approx(
            (5 * 72 / 25.4, 11, 12, 13)
        )


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("dpr", [1, 2])
def test_preview_toolbar_uses_five_groups_and_native_scale_glyphs(dpr, dark):
    with offscreen(dpr) as app:
        app.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
        dialog = QPrintPreviewDialog(QPrinter())
        dialog.show()
        app.processEvents()
        separators = dialog.findChildren(PreviewSeparator)
        assert len(separators) == 4
        assert all(separator.size() == QSize(1, 20) and separator.isVisible() for separator in separators)
        x = [separator.x() for separator in separators]
        buttons = [dialog.findChild(QToolButton, name) for name in
                   ("zoomOut", "landscape", "lastPage", "allPages", "pageSetup")]
        assert [button.x() for button in buttons] == sorted(button.x() for button in buttons)
        for left, sep, right in zip(buttons, x, buttons[1:]):
            assert left.geometry().right() < sep < right.x()
        for button in buttons:
            assert button.iconSize() == QSize(20, 20)
            pixmap = button.icon().pixmap(button.iconSize(), devicePixelRatio=dpr)
            assert pixmap.size() == QSize(20 * dpr, 20 * dpr)
