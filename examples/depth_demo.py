"""Preview nested graphics layouts and an application-managed progress dialog."""

import argparse
from pathlib import Path

from kestrelui.core import QRectF, Qt
from kestrelui.gui import QPalette, kestrelDarkPalette
from kestrelui.test import QTest
from kestrelui.widgets import (
    QApplication, QGraphicsGridLayout, QGraphicsLinearLayout, QGraphicsScene,
    QGraphicsView, QGraphicsWidget, QLabel, QProgressBar, QProgressDialog,
    QPushButton, QSizePolicy, QStackedWidget, QStyle, QVBoxLayout, QWidget,
)


class StageTile(QGraphicsWidget):
    """A stretchable graphics item that labels a processing stage."""

    def __init__(self, name, palette):
        super().__init__()
        self._name = name
        self._palette = palette
        self.setMinimumSize(100, 35)
        self.setPreferredSize(180, 48)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def paint(self, painter, option, widget=None):
        """Draw the stage on a tinted tile in scene coordinates."""
        painter.setRenderHint(painter.Antialiasing)
        painter.setPen(Qt.NoPen)
        color = self._palette.color(QPalette.Highlight)
        color.setAlpha(38)
        painter.setBrush(color)
        painter.drawRoundedRect(self.rect(), 6, 6)
        painter.setPen(self._palette.color(QPalette.Text))
        painter.drawText(self.rect(), Qt.AlignCenter, self._name)


def build_demo():
    """Return the progress dialog and the button that switches its preview."""
    dialog = QProgressDialog("Processing recording", "Cancel", 0, 100)
    dialog.setWindowTitle("Recording progress")
    dialog.setAutoReset(False)
    dialog.setMinimumDuration(60000)
    root = QVBoxLayout(dialog)
    root.addWidget(dialog.findChild(QLabel))
    root.addWidget(dialog.findChild(QProgressBar))
    extra = QProgressBar(dialog)
    extra.setFormat("Indexing · %p%")
    extra.setValue(38)
    root.addWidget(extra)

    pages = QStackedWidget(dialog)
    root.addWidget(pages, 1)
    overview = QWidget()
    QVBoxLayout(overview).addWidget(QLabel("Two stages running · North station"))
    pages.addWidget(overview)

    scene = QGraphicsScene(QRectF(0, 0, 390, 140), pages)
    plan = QGraphicsWidget()
    rows = QGraphicsLinearLayout(Qt.Vertical, plan)
    work = QGraphicsGridLayout()
    rows.addItem(work)
    work.addItem(StageTile("Read samples", dialog.palette()), 0, 0)
    work.addItem(StageTile("Build index", dialog.palette()), 0, 1)
    work.addItem(StageTile("Publish recording", dialog.palette()), 1, 0, 1, 2)
    rows.setStretchFactor(work, 1)
    plan.setGeometry(QRectF(0, 0, 390, 140))
    scene.addItem(plan)
    view = QGraphicsView(scene)
    view.setMinimumHeight(160)
    view.setBackgroundBrush(dialog.palette().window())
    pages.addWidget(view)
    pages.setCurrentIndex(1)

    style = dialog.style()
    toggle = QPushButton(style.standardIcon(QStyle.SP_ArrowDown, widget=dialog), "Stage details")
    toggle.setCheckable(True)
    toggle.setChecked(True)
    toggle.toggled.connect(lambda expanded: pages.setCurrentIndex(int(expanded)))
    toggle.toggled.connect(lambda expanded: toggle.setIcon(style.standardIcon(
        QStyle.SP_ArrowDown if expanded else QStyle.SP_ArrowUp, widget=dialog)))
    root.addWidget(toggle)
    root.addWidget(dialog.findChild(QPushButton), alignment=Qt.AlignRight)
    dialog.setValue(64)
    dialog.resize(470, 350)
    return dialog, toggle


def main():
    """Show the preview interactively or capture after a bounded frame count."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    parser.add_argument("--theme", choices=("light", "dark"), default="light")
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()

    app = QApplication([])
    if args.theme == "dark":
        app.setPalette(kestrelDarkPalette())
    window, _ = build_demo()
    window.show()
    if args.frames:
        for _ in range(args.frames):
            QTest.qWait(16)
        if args.capture and not window.grab().save(str(args.capture)):
            raise OSError(f"could not save {args.capture}")
        return 0
    window.canceled.connect(app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
