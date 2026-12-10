"""Switch an OpenGL preview between saved viewpoints."""

from argparse import ArgumentParser

from examples.opengl_cube import Cube
from kestrelui.QtCore import QAbstractListModel, QModelIndex, Qt, QTimer
from kestrelui.QtWidgets import QApplication, QDockWidget, QListView, QMainWindow


class Viewpoints(QAbstractListModel):
    """List labels for four viewing angles."""

    angles = (32, 112, 202, 292)
    names = ("Front", "Right", "Back", "Left")

    def rowCount(self, parent=QModelIndex()):
        """Return the number of viewpoints at the model root."""
        return 0 if parent.isValid() else len(self.names)

    def data(self, index, role=Qt.DisplayRole):
        """Return the text for a viewpoint row."""
        if index.isValid() and role == Qt.DisplayRole:
            return self.names[index.row()]
        return None


def build():
    """Create the GL view, docked viewpoints, and frame information action."""
    window = QMainWindow()
    window.setWindowTitle("OpenGL viewpoints")
    cube = Cube()
    window.setCentralWidget(cube)
    viewpoints = QListView()
    model = Viewpoints(viewpoints)
    viewpoints.setModel(model)
    dock = QDockWidget("Viewpoints", window)
    dock.setWidget(viewpoints)
    window.addDockWidget(Qt.LeftDockWidgetArea, dock)
    viewpoints.selectionModel().currentChanged.connect(
        lambda current, _: cube.setAngle(model.angles[current.row()]) if current.isValid() else None
    )
    viewpoints.setCurrentIndex(model.index(0))
    status = window.statusBar()

    def frame_info():
        frame = cube.grabFramebuffer()
        pixels = frame.constBits()
        pixels.setsize(frame.sizeInBytes())
        status.showMessage(f"{frame.width()} × {frame.height()} pixels · {pixels.getsize():,} bytes")

    menu = window.menuBar().addMenu("&View")
    menu.addAction("Frame information", frame_info)
    window.resize(620, 410)
    return window, viewpoints, menu


def main():
    """Run the example interactively or until a fixed number of timer ticks."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int)
    args = parser.parse_args()
    if args.frames is not None and args.frames < 1:
        parser.error("--frames must be positive")

    app = QApplication([])
    window, viewpoints, _ = build()
    window.show()
    timer = QTimer(window)
    count = 0

    def advance():
        nonlocal count
        count += 1
        if args.frames and count >= args.frames:
            app.quit()
        else:
            row = (viewpoints.currentIndex().row() + 1) % viewpoints.model().rowCount()
            viewpoints.setCurrentIndex(viewpoints.model().index(row))

    if args.frames is not None:
        timer.timeout.connect(advance)
        timer.start(16)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
