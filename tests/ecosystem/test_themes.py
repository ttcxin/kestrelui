"""Verify that original stylesheet resources and icon fonts paint pixels."""

from importlib.resources import files
from io import BytesIO
import re

import pytest

from kiteui.test import QTest, offscreen
from kiteui.widgets._qss.parser import parse


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_qdarkstyle_showcase(library, palette):
    qdarkstyle = library("qdarkstyle")
    from examples.theme_switcher import build_showcase
    from PyQt5.QtCore import QFile
    from PyQt5.QtGui import QImage

    with offscreen(2) as app:
        showcase, _ = build_showcase(app)
        sheet = qdarkstyle.load_stylesheet(qt_api="pyqt5", palette=getattr(qdarkstyle, f"{palette.title()}Palette"))
        parsed = parse(sheet)
        assert len(parsed.rules) > 100
        allowed = (
            r"background-color: transparent #[0-9A-Fa-f]+",
            r"background-image: transparent",
            r"border: [01]px transparent #[0-9A-Fa-f]+",
            r"padding-(?:right|top): -[0-9]+px",
            r"titlebar-(?:close|normal)-icon: url\(.+\)",
            r"(?:color|background): #[0-9A-Fa-f]+;",
            r"border-(?:left|top): 1px solid #[0-9A-Fa-f]+;",
            r"padding-top:.*;.*border-(?:left|top):.*;",
        )
        unexpected = [drop for drop in parsed.dropped_declarations
                      if not any(re.fullmatch(pattern, drop, re.DOTALL) for pattern in allowed)]
        assert not unexpected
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
