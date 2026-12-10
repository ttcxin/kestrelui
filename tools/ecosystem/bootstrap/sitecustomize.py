"""Install the alias in interpreter children started by pyqtgraph examples."""

import os

from kestrelui.compat import install

os.environ.update(QT_API="pyqt5", PYQTGRAPH_QT_LIB="PyQt5")
install(qtpy=False)
