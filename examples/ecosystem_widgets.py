"""Show superqt controls, a magicgui form, or the PyQtDarkTheme showcase."""

import argparse
from datetime import date
from enum import Enum
from importlib.resources import files
from pathlib import Path

from kestrelui.core import Qt
from kestrelui.gui import kestrelDarkPalette
from kestrelui.test import QTest
from kestrelui.widgets import QApplication, QLabel, QPushButton, QStyle, QVBoxLayout, QWidget

from tools.ecosystem.examples import install_alias


class Interval(Enum):
    """Sample collection rates."""

    Daily = 1
    Weekly = 7
    Monthly = 30


def superqt_showcase():
    """Build a small sampler with one instance of each tested control."""
    from superqt import (
        QCollapsible, QElidingLabel, QEnumComboBox, QLabeledRangeSlider,
        QLargeIntSpinBox, QRangeSlider, QSearchableComboBox, fonticon,
    )

    window = QWidget()
    window.setWindowTitle("superqt widgets")
    layout = QVBoxLayout(window)

    def row(title, widget):
        layout.addWidget(QLabel(title, window))
        layout.addWidget(widget)
        return widget

    plain = row("Recording window", QRangeSlider(Qt.Horizontal))
    plain.setRange(0, 120)
    plain.setValue((25, 90))
    labeled = row("Playback window", QLabeledRangeSlider(Qt.Horizontal))
    labeled.setRange(0, 120)
    labeled.setValue((15, 75))
    search = row("Filter recording sites", QSearchableComboBox())
    search.addItems(["North station", "East station", "South station", "West station"])
    enum = row("Sample interval", QEnumComboBox())
    enum.setEnumClass(Interval)
    count = row("Total samples", QLargeIntSpinBox())
    count.setValue(2**40)
    long_label = row("Recording label", QElidingLabel(
        "River observations from the North station collected during the spring sampling period"
    ))
    long_label.setElideMode(Qt.ElideRight)
    style = QApplication.style()
    section = QCollapsible("Recording details",
                           expandedIcon=style.standardIcon(QStyle.SP_ArrowDown, widget=window),
                           collapsedIcon=style.standardIcon(QStyle.SP_ArrowUp, widget=window))
    section.addWidget(QLabel("Five-minute measurements · UTC"))
    section.expand(animate=False)
    layout.addWidget(section)
    font = next(files("qtawesome").joinpath("fonts").glob("fontawesome5-solid-*.ttf"))
    fonticon.addFont(str(font), "ecosystem", {"flag": "\uf024"})
    ink = window.palette().buttonText().color().name()
    mark = QPushButton(fonticon.icon("ecosystem.flag", color=ink), "Flag recording")
    layout.addWidget(mark)
    window.resize(450, 520)
    return window


def magicgui_form(callback):
    """Build a form whose typed fields call back with the selected values."""
    from magicgui import magicgui

    @magicgui(auto_call=True, call_button="Apply", layout="vertical")
    def form(samples: int = 5, gain: float = 1.25, site: str = "North",
             enabled: bool = True, interval: Interval = Interval.Weekly,
             output: Path = Path("recording.txt"), start: date = date(2025, 4, 6)):
        return callback(samples, gain, site, enabled, interval, output, start)

    return form


def build_scenario(name, app, theme):
    """Build and show the selected ecosystem sample."""
    if name == "superqt":
        window = superqt_showcase()
    elif name == "magicgui":
        form = magicgui_form(lambda *values: values)
        form.native.setWindowTitle("magicgui recording form")
        form.native.resize(500, 360)
        form.show(run=False)
        return form.native
    else:
        import qdarktheme
        from examples.theme_switcher import build_showcase

        window, selector = build_showcase(app)
        selector.currentTextChanged.disconnect()
        selector.clear()
        selector.addItem(f"PyQtDarkTheme {theme.capitalize()}")
        selector.setEnabled(False)
        qdarktheme.setup_theme(theme)
    window.show()
    return window


def main():
    """Run interactively or process a limited number of offscreen frames."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=("superqt", "magicgui", "qdarktheme"))
    parser.add_argument("--theme", choices=("light", "dark"), default="dark")
    parser.add_argument("--frames", type=int, default=0)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    install_alias()
    app = QApplication([])
    if args.theme == "dark":
        app.setPalette(kestrelDarkPalette())
    window = build_scenario(args.scenario, app, args.theme)
    if args.frames:
        for _ in range(args.frames):
            QTest.qWait(16)
        if args.capture and not window.grab().save(str(args.capture)):
            raise RuntimeError(f"Could not save {args.capture}")
        return 0
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
