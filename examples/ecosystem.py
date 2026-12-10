"""Display an ecosystem showcase through KestrelUI's PyQt5 runtime alias."""

import argparse
import os
from pathlib import Path


SCENARIOS = ("matplotlib", "pyqtgraph", "qdarkstyle", "qtawesome")


def install_alias():
    """Route PyQt5 imports to KestrelUI while using the installed QtPy package."""
    from kestrelui.compat import install

    os.environ["QT_API"] = "pyqt5"
    os.environ["PYQTGRAPH_QT_LIB"] = "PyQt5"
    install(qtpy=False)


def _matplotlib(dark):
    from matplotlib import style
    import numpy as np
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
    from matplotlib.figure import Figure
    from PyQt5.QtWidgets import QMainWindow

    with style.context("dark_background" if dark else "default"):
        figure = Figure(layout="constrained")
        canvas = FigureCanvasQTAgg(figure)
        x = np.linspace(0, 6, 400)
        amplitude, field = figure.subplots(1, 2, width_ratios=(3, 2))
        amplitude.plot(x, np.exp(-x / 3) * np.sin(5 * x), color="#32a4d9", linewidth=2.2)
        amplitude.set(title="Damped oscillation", xlabel="Time (s)", ylabel="Amplitude")
        amplitude.grid(alpha=.25)
        y, x = np.mgrid[-2:2:110j, -2:2:110j]
        field.imshow(np.cos(8 * np.hypot(x, y)) * np.exp(-(x*x + y*y) / 2), cmap="viridis",
                     extent=(-2, 2, -2, 2), origin="lower")
        field.set(title="Radial field", xlabel="x", ylabel="y")

    window = QMainWindow()
    window.setCentralWidget(canvas)
    window.addToolBar(NavigationToolbar2QT(canvas, window))
    window.resize(900, 470)
    return window


def _pyqtgraph(dark):
    import numpy as np
    import pyqtgraph as pg

    pg.setConfigOptions(background="#101923" if dark else "#f6f9fc",
                        foreground="#d8e7f6" if dark else "#23405e")
    window = pg.GraphicsLayoutWidget()
    window.resize(880, 560)
    window.ci.setContentsMargins(12, 10, 12, 18)
    window.ci.layout.setSpacing(20)
    x = np.linspace(0, 10, 1500)
    signals = (
        ("Oscillation", np.sin(3 * x), "#008bce"),
        ("Modulated signal", np.sin(5 * x) * np.cos(x), "#e26a25"),
        ("Decay", np.exp(-x / 2) * np.cos(8 * x), "#9671dc"),
        ("Envelope", np.sqrt(x) * np.exp(-x / 4), "#17a176"),
    )
    for i, (title, y, color) in enumerate(signals):
        plot = window.addPlot(row=i // 2, col=i % 2, title=title)
        plot.plot(x, y, pen=color)
        plot.getAxis("left").setWidth(48)
        plot.getAxis("bottom").setHeight(40)
        plot.showGrid(x=True, y=True, alpha=.25)
        if i >= 2:
            plot.setLabel("bottom", "Time", units="s")
    return window


def _qdarkstyle(app, dark):
    import qdarkstyle
    if __package__:
        from .theme_switcher import build_showcase
    else:
        from theme_switcher import build_showcase

    theme = "Kestrel Dark" if dark else "Kestrel Light"
    window, selector = build_showcase(app, theme)
    # Keep the theme selector functional in the stock widget showcase, but
    # describe the actual stylesheet while displaying this fixed theme.
    selector.currentTextChanged.disconnect()
    selector.clear()
    selector.addItem("QDarkStyle Dark" if dark else "QDarkStyle Light")
    selector.setEnabled(False)
    palette = qdarkstyle.DarkPalette if dark else qdarkstyle.LightPalette
    app.setStyleSheet(qdarkstyle.load_stylesheet(qt_api="pyqt5", palette=palette))
    return window


def _qtawesome(dark):
    import qtawesome as qta
    from PyQt5.QtCore import QSize, Qt
    from PyQt5.QtWidgets import QGridLayout, QLabel, QVBoxLayout, QWidget

    window = QWidget()
    window.resize(570, 330)
    layout = QGridLayout(window)
    layout.setSpacing(16)
    names = ("flag", "satellite", "compass", "heart", "leaf", "camera", "sun", "bell",
             "anchor", "paper-plane", "moon", "music")
    colors = ("#43b6ed", "#f0ae58", "#64dca9", "#ee87af") if dark else (
        "#00639b", "#a54d12", "#087654", "#a92f67"
    )
    for i, name in enumerate(names):
        tile = QVBoxLayout()
        glyph = qta.IconWidget("fa5s." + name, size=QSize(36, 36), color=colors[i % 4])
        glyph.setAlignment(Qt.AlignCenter)
        caption = QLabel(name.replace("-", " ").capitalize())
        caption.setAlignment(Qt.AlignCenter)
        tile.addWidget(glyph)
        tile.addWidget(caption)
        layout.addLayout(tile, i // 4, i % 4)
    return window


def build(app, scenario, theme):
    """Build the selected showcase on an application with the alias enabled."""
    from kestrelui.gui import kestrelDarkPalette, kestrelLightPalette

    dark = theme == "dark"
    app.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
    if scenario == "qdarkstyle":
        window = _qdarkstyle(app, dark)
    else:
        factory = {"matplotlib": _matplotlib, "pyqtgraph": _pyqtgraph, "qtawesome": _qtawesome}
        window = factory[scenario](dark)
    window.setWindowTitle(scenario)
    return window


def main():
    """Run a showcase, optionally capturing it during a bounded event loop."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", nargs="?", default="matplotlib", choices=SCENARIOS)
    parser.add_argument("--theme", choices=("light", "dark"), default="light")
    parser.add_argument("--frames", type=int, default=0)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if args.frames < 0 or args.capture is not None and not args.frames:
        parser.error("capture requires a positive frame count")
    install_alias()
    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QApplication

    app = QApplication([])
    window = build(app, args.scenario, args.theme)
    window.show()
    if args.frames:
        timer = QTimer(window)
        remaining = args.frames

        def paint():
            nonlocal remaining
            remaining -= 1
            window.update()
            if remaining == 0:
                timer.stop()
                if args.capture is not None and not window.grab().save(str(args.capture)):
                    app.exit(1)
                else:
                    app.quit()

        timer.timeout.connect(paint)
        timer.start(16)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
