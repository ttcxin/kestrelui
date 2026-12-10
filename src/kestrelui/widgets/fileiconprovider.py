"""File metadata labels and themed vector icons."""

import os
from enum import IntEnum, IntFlag

from kestrelui.core import QFileInfo
from kestrelui.gui import QIcon, QPalette, kestrelLightPalette

from .application import QApplication
from .style.kestrel._extras import file_glyph_icon


class QFileIconProvider:
    """Provide Kestrel icons for filesystem entries and common locations."""

    class IconType(IntEnum):
        """Recognized classes of filesystem icons."""

        Computer, Desktop, Trashcan, Network, Drive, Folder, File = range(7)

    Computer, Desktop, Trashcan, Network, Drive, Folder, File = IconType

    class Option(IntFlag):
        """Control whether platform custom directory icons are requested."""

        DontUseCustomDirectoryIcons = 1

    Options = Option
    DontUseCustomDirectoryIcons = Option.DontUseCustomDirectoryIcons

    def __init__(self):
        self._options = self.Option(0)
        self._icons = {}

    def icon(self, type):
        """Return an icon for an IconType or a QFileInfo object."""
        if isinstance(type, QFileInfo):
            path = type.absoluteFilePath()
            if path == os.path.expanduser("~"):
                name = "home"
            elif path and path == os.path.dirname(path):
                name = "computer"
            else:
                name = "folder" if type.isDir() else "file"
        else:
            kind = self.IconType(type)
            name = ("computer", "home", "folder", "computer", "computer", "folder", "file")[kind]
        app = QApplication.instance()
        palette = app.__class__.palette() if app else kestrelLightPalette()
        key = name, palette.color(QPalette.Text).rgba(), palette.color(QPalette.Disabled, QPalette.Text).rgba()
        if key not in self._icons:
            self._icons[key] = file_glyph_icon(name, palette)
        return QIcon(self._icons[key])

    def type(self, info):
        """Describe a filesystem entry as a folder or a file type."""
        if info.isDir():
            return "File Folder"
        if not info.filePath():
            return ""
        suffix = info.suffix()
        return f"{suffix.upper()} File" if suffix else "File"

    def options(self):
        """Return the current provider options."""
        return self._options

    def setOptions(self, options):
        """Store the requested provider options."""
        self._options = self.Option(options)
