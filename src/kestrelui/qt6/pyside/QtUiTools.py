"""Load widget forms through PySide6's QtUiTools spelling."""

from pathlib import Path
from io import BytesIO

from kestrelui.core import QDir, QIODevice, QObject
from kestrelui.uic import _load_ui, loadUiType

__all__ = ["QUiLoader", "loadUiType"]


class QUiLoader(QObject):
    """Build Designer widget forms from a filename or an open device."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._working_directory = QDir.current()

    def workingDirectory(self):
        """Return the directory used to resolve relative form filenames."""
        return QDir(self._working_directory)

    def setWorkingDirectory(self, directory):
        """Set the directory used to resolve relative form filenames."""
        self._working_directory = QDir(directory)

    def load(self, device, parentWidget=None):
        """Create the form's root widget and optionally give it a parent."""
        if isinstance(device, QIODevice):
            if not type(device).isReadable(device):
                raise ValueError("QUiLoader requires an open readable device")
            source = BytesIO(bytes(type(device).readAll(device)))
            source.name = str(Path(self._working_directory.absolutePath()) / "form.ui")
        else:
            source = Path(self._working_directory.absolutePath()) / device
        return _load_ui(source, parent=parentWidget)
