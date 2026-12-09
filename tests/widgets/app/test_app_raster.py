"""Compare the specified application chrome colors and sizing at both DPRs."""

import pytest

from kiteui.core import QPoint, Qt
from kiteui.gui import kiteDarkPalette, kiteLightPalette
from kiteui.gui.tokens import tokenColor
from kiteui.test import QTest, offscreen
from kiteui.widgets import QDialog, QDialogButtonBox, QMenu, QMessageBox, QStatusBar, QVBoxLayout


def _colors(image, x, y, width, height):
    return [image.pixelColor(i, j).getRgb()[:3] for j in range(y, y + height) for i in range(x, x + width)]


def _rgb(color):
    return color.getRgb()[:3]


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("dark", [False, True])
def test_menu_highlight_and_shortcut_colors(dpr, dark):
    with offscreen(dpr=dpr) as app:
        app.setPalette(kiteDarkPalette() if dark else kiteLightPalette())
        menu = QMenu()
        action = menu.addAction("&Save")
        action.setShortcut("Ctrl+S")
        menu.popup(QPoint(105, 123))
        QTest.keyClick(menu, Qt.Key_Down)
        image = menu.grab().toImage()
        rect = menu.actionGeometry(action)
        assert _rgb(image.pixelColor((rect.x() + 6) * dpr, rect.center().y() * dpr)) == _rgb(tokenColor("hover", dark))
        shortcut = _colors(image, (rect.right() - 68) * dpr, (rect.y() + 3) * dpr, 58 * dpr, 22 * dpr)
        expected = _rgb(tokenColor("text-secondary", dark))
        assert min(max(abs(a - b) for a, b in zip(pixel, expected)) for pixel in shortcut) <= 12


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("dark", [False, True])
def test_status_divider_and_default_button(dpr, dark):
    with offscreen(dpr=dpr) as app:
        app.setPalette(kiteDarkPalette() if dark else kiteLightPalette())
        status = QStatusBar()
        status.resize(250, 26)
        status.show()
        image = status.grab().toImage()
        assert _rgb(image.pixelColor(10 * dpr, 0)) == _rgb(tokenColor("divider", dark))
        dialog = QDialog()
        layout = QVBoxLayout(dialog)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel, dialog)
        layout.addWidget(buttons)
        button = buttons.button(QDialogButtonBox.Cancel)
        button.setText("")
        button.setDefault(True)
        dialog.show()
        app.processEvents()
        image = button.grab().toImage()
        assert _rgb(image.pixelColor(button.width() * dpr // 2, button.height() * dpr // 2)) == _rgb(
            tokenColor("accent", dark))


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("icon,token", [(QMessageBox.Information, "accent"), (QMessageBox.Question, "accent"),
                                      (QMessageBox.Warning, "warning"), (QMessageBox.Critical, "danger")])
def test_message_box_icon_ink(dpr, dark, icon, token):
    with offscreen(dpr=dpr) as app:
        app.setPalette(kiteDarkPalette() if dark else kiteLightPalette())
        box = QMessageBox(icon, "Title", "Document status", QMessageBox.Ok)
        box.show()
        app.processEvents()
        pixmap = box.iconPixmap()
        assert pixmap.width() == pixmap.height() == 32 * dpr
        colors = _colors(pixmap.toImage(), 0, 0, 32 * dpr, 32 * dpr)
        assert colors.count(_rgb(tokenColor(token, dark))) > 55 * dpr * dpr
