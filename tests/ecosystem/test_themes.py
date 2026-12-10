"""Verify that original stylesheet resources and icon fonts paint pixels."""

from importlib.resources import files
from io import BytesIO
import re

import pytest

from kestrelui.test import QTest, offscreen
from kestrelui.widgets._qss.parser import parse


@pytest.mark.parametrize("palette", ["light", "dark"])
@pytest.mark.parametrize("dpr", [1, 2])
def test_qdarkstyle_showcase(library, palette, dpr):
    qdarkstyle = library("qdarkstyle")
    from examples.theme_switcher import build_showcase
    from PyQt5.QtCore import QFile
    from PyQt5.QtGui import QColor, QImage
    from PyQt5.QtWidgets import QComboBox, QDateTimeEdit, QDockWidget, QSlider, QSpinBox, QStyle

    with offscreen(dpr) as app:
        showcase, _ = build_showcase(app)
        sheet = qdarkstyle.load_stylesheet(qt_api="pyqt5", palette=getattr(qdarkstyle, f"{palette.title()}Palette"))
        parsed = parse(sheet)
        assert len(parsed.rules) == 480
        remaining = list(parsed.dropped_declarations)
        for pattern, count in (
            (r"background-color: transparent #[0-9A-Fa-f]+", 2),
            (r"background-image: transparent", 2),
            (r"border: [01]px transparent #[0-9A-Fa-f]+", 5),
            (r"background: #[0-9A-Fa-f]+;", 1),
        ):
            matches = [drop for drop in remaining if re.fullmatch(pattern, drop)]
            assert len(matches) == count
            for drop in matches:
                remaining.remove(drop)
        assert not remaining
        urls = set(re.findall(r"""url\(\s*["']?(:[^"'\s)]+)["']?\s*\)""", sheet))
        assert len(urls) > 40
        for url in sorted(urls):
            assert QFile.exists(url)
            assert not QImage(url).isNull()
        app.setStyleSheet(sheet)
        showcase.show()
        app.processEvents()
        pixels = bytes(showcase.grab().toImage().constBits())
        assert len(set(pixels)) > 50
        for owner in (QSpinBox(), QDateTimeEdit(), QComboBox()):
            if isinstance(owner, QComboBox):
                owner.setEditable(True)
            owner.resize(180, 40)
            owner.show()
            app.processEvents()
            editor = owner.lineEdit()
            before = bytes(owner.grab().toImage().constBits())
            editor.setStyleSheet("border:3px solid #fc203c; background:#26ea9d;")
            assert not editor.hasFrame()
            assert bytes(owner.grab().toImage().constBits()) == before
            owner.close()
        for slider in showcase.findChildren(QSlider):
            option = slider._option()
            handle = slider.style().subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderHandle, slider)
            color = slider._qss_rule("handle").get("background-color")
            shot = slider.grab().toImage()
            assert shot.pixelColor(handle.center().x() * dpr, handle.center().y() * dpr) == QColor(color)
        dock = showcase.findChild(QDockWidget)
        assert dock._close_button.isVisible() and dock._float_button.isVisible()
        assert not dock._close_button.geometry().intersects(dock._float_button.geometry())
        showcase.close()


def test_icon_font_and_spin(library):
    qta = library("qtawesome")
    from PyQt5.QtCore import QSize
    from PyQt5.QtGui import QFontDatabase

    with offscreen(2) as app:
        font = next(files(qta).joinpath("fonts").glob("fontawesome5-solid-*.ttf"))
        font_id = QFontDatabase.addApplicationFontFromData(font.read_bytes())
        assert font_id >= 0
        assert any("Font Awesome 5 Free" in face for face in QFontDatabase.applicationFontFamilies(font_id))
        assert QFontDatabase.removeApplicationFont(font_id)
        icon = qta.icon("fa5s.flag", color="#d84825")
        pm = icon.pixmap(48, 48)
        assert any("Font Awesome 5 Free" in name for name in QFontDatabase.families())
        assert max(bytes(pm.toImage().constBits())) > 100
        assert len(set(bytes(pm.toImage().constBits()))) > 25

        widget = qta.IconWidget("fa5s.flag", size=QSize(48, 48))
        spin = qta.Spin(widget, interval=10, step=23)
        widget.setIcon(qta.icon("fa5s.flag", animation=spin, color="#d84825"))
        widget.resize(80, 80)
        widget.show()
        initial = BytesIO()
        assert widget.grab().save(initial, "PNG")
        QTest.qWait(65)
        spin.stop()
        final = BytesIO()
        assert widget.grab().save(final, "PNG")
        assert final.getvalue() != initial.getvalue()
        widget.close()
