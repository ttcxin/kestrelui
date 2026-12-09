"""Field Notes, a runnable Designer form and compiled dialog example."""

import argparse
import json
from pathlib import Path
import sys

from kiteui import QtCore, QtWidgets, uic

from dialog_form import Ui_AboutDialog


_HERE = Path(__file__).resolve().parent


class FieldNotes(QtWidgets.QMainWindow):
    """Load the main window from XML and show the generated about dialog."""

    def __init__(self):
        super().__init__()
        uic.loadUi(_HERE / "main.ui", self)
        self.statusBar().showMessage("Ready")

    @QtCore.pyqtSlot()
    def on_aboutButton_clicked(self):
        """Open the dialog using Designer's automatic slot naming."""
        self.show_about()

    @QtCore.pyqtSlot()
    def show_about(self):
        """Fill and open the modal dialog."""
        dialog = QtWidgets.QDialog(self)
        form = Ui_AboutDialog()
        form.setupUi(dialog)
        info = json.loads(QtCore.QResource(":/designer/about.json").data())
        form.description.setText(info["description"])
        dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        dialog.open()


def main(argv=None):
    """Run the example, optionally exiting after a bounded number of frames."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int)
    options = parser.parse_args(argv)
    app = QtWidgets.QApplication(sys.argv[:1])
    window = FieldNotes()
    window.show()
    if options.frames is None:
        return app.exec()
    for _ in range(options.frames):
        app.processEvents()
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
