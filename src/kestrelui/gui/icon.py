"""Icon variants with size, state and device-pixel-ratio selection."""

from configparser import ConfigParser as _ConfigParser, Error as _ConfigError
from itertools import count as _count
import os
from pathlib import Path as _Path
from weakref import WeakSet as _WeakSet
import re
from enum import IntEnum

from kestrelui._lazy import exports as _exports
from kestrelui.core import QRect, QSize, Qt
from kestrelui.core.geometry import _round

from .image import QImage, QPixmap, _gray


__getattr__, __dir__ = _exports(globals(), aliases={"np": ("numpy", None)}, wildcard=True)


class QIcon:
    """A collection of pixmaps indexed by display mode and state."""

    __slots__ = ("_entries", "_name", "_engine", "_identity", "_is_mask", "__weakref__")

    class Mode(IntEnum):
        """Identify the interaction mode of an icon."""

        Normal, Disabled, Active, Selected = range(4)

    class State(IntEnum):
        """Identify the checked state of an icon."""

        On, Off = range(2)

    ThemeIcon = IntEnum("ThemeIcon", """
        AddressBookNew ApplicationExit AppointmentNew CallStart CallStop ContactNew DocumentNew
        DocumentOpen DocumentOpenRecent DocumentPageSetup DocumentPrint DocumentPrintPreview
        DocumentProperties DocumentRevert DocumentSave DocumentSaveAs DocumentSend EditClear
        EditCopy EditCut EditDelete EditFind EditPaste EditRedo EditSelectAll EditUndo FolderNew
        FormatIndentLess FormatIndentMore FormatJustifyCenter FormatJustifyFill FormatJustifyLeft
        FormatJustifyRight FormatTextDirectionLtr FormatTextDirectionRtl FormatTextBold
        FormatTextItalic FormatTextUnderline FormatTextStrikethrough GoDown GoHome GoNext
        GoPrevious GoUp HelpAbout HelpFaq InsertImage InsertLink InsertText ListAdd ListRemove
        MailForward MailMarkImportant MailMarkRead MailMarkUnread MailMessageNew MailReplyAll
        MailReplySender MailSend MediaEject MediaPlaybackPause MediaPlaybackStart
        MediaPlaybackStop MediaRecord MediaSeekBackward MediaSeekForward MediaSkipBackward
        MediaSkipForward ObjectRotateLeft ObjectRotateRight ProcessStop SystemLockScreen
        SystemLogOut SystemSearch SystemReboot SystemShutdown ToolsCheckSpelling ViewFullscreen
        ViewRefresh ViewRestore WindowClose WindowNew ZoomFitBest ZoomIn ZoomOut AudioCard
        AudioInputMicrophone Battery CameraPhoto CameraVideo CameraWeb Computer DriveHarddisk
        DriveOptical InputGaming InputKeyboard InputMouse InputTablet MediaFlash MediaOptical
        MediaTape MultimediaPlayer NetworkWired NetworkWireless Phone Printer Scanner VideoDisplay
        AppointmentMissed AppointmentSoon AudioVolumeHigh AudioVolumeLow AudioVolumeMedium
        AudioVolumeMuted BatteryCaution BatteryLow DialogError DialogInformation DialogPassword
        DialogQuestion DialogWarning FolderDragAccept FolderOpen FolderVisiting ImageLoading
        ImageMissing MailAttachment MailUnread MailRead MailReplied MediaPlaylistRepeat
        MediaPlaylistShuffle NetworkOffline PrinterPrinting SecurityHigh SecurityLow
        SoftwareUpdateAvailable SoftwareUpdateUrgent SyncError SyncSynchronizing UserAvailable
        UserOffline WeatherClear WeatherClearNight WeatherFewClouds WeatherFewCloudsNight
        WeatherFog WeatherShowers WeatherSnow WeatherStorm
    """, module=__name__, qualname="QIcon.ThemeIcon", start=0)
    ThemeIcon.__doc__ = "Standard icon identifiers in the freedesktop icon naming scheme."

    Normal, Disabled, Active, Selected = Mode
    On, Off = State

    _themes = {}
    _theme_name = ""
    _fallback_theme = ""
    _theme_paths = None
    _fallback_paths = None
    _keys = _count(1)

    def __init__(self, source=None):
        from .iconengine import QIconEngine

        self._entries = {}
        self._engine = None
        self._name = ""
        self._identity = None
        self._is_mask = False
        if isinstance(source, QIcon):
            self._entries = {key: entries.copy() for key, entries in source._entries.items()}
            self._name = source._name
            self._is_mask = source._is_mask
            self._identity = source._identity
            if self._identity is not None:
                self._identity[1].add(self)
            self._engine = source._engine.clone() if source._engine is not None else None
        elif isinstance(source, QIconEngine):
            self._engine = source
            self._modified()
        elif isinstance(source, QPixmap):
            self.addPixmap(source)
        elif source is not None:
            self.addFile(source)


    def _modified(self):
        if self._identity is not None:
            self._identity[1].discard(self)
        self._identity = next(self._keys), _WeakSet((self,))

    def cacheKey(self):
        """Return the key shared by unmodified copies of this icon."""
        return self._identity[0] if self._identity is not None else 0

    def isDetached(self):
        """Return whether this icon has data without any unmodified copies."""
        return self._identity is not None and len(self._identity[1]) == 1

    def setIsMask(self, isMask):
        """Set the mask hint used by clients that tint icon artwork."""
        is_mask = bool(isMask)
        if self._is_mask != is_mask:
            self._is_mask = is_mask
            self._modified()

    def isMask(self):
        """Return whether the icon is marked as a mask."""
        return self._is_mask

    def swap(self, other):
        """Exchange the icon contents and mask hint with another icon."""
        if self is other:
            return
        for icon in (self, other):
            if icon._identity is not None:
                icon._identity[1].discard(icon)
        for name in ("_entries", "_name", "_engine", "_identity", "_is_mask"):
            original = getattr(self, name)
            setattr(self, name, getattr(other, name))
            setattr(other, name, original)
        for icon in (self, other):
            if icon._identity is not None:
                icon._identity[1].add(icon)

    def isNull(self):
        """Return whether the icon has any usable pixmaps."""
        return self._engine.isNull() if self._engine is not None else not self._entries

    def name(self):
        """Return the theme name for a theme-provided icon."""
        return self._engine.iconName() if self._engine is not None else self._name

    def _add(self, pixmap, size, mode, state):
        if type(pixmap).isNull(pixmap):
            return
        dpr = type(pixmap).devicePixelRatio(pixmap)
        if not size.isValid() or size.isEmpty():
            size = QSize(max(1, _round(type(pixmap).width(pixmap) / dpr)),
                         max(1, _round(type(pixmap).height(pixmap) / dpr)))
        variants = self._entries.setdefault((self.Mode(mode), self.State(state)), {})
        variants[size.width(), size.height(), dpr] = QPixmap(pixmap)
        self._modified()

    def addPixmap(self, pixmap, mode=Normal, state=Off):
        """Add or replace a pixmap variant for its size and DPR."""
        if self._engine is not None:
            self._engine.addPixmap(pixmap, mode, state)
            self._modified()
        else:
            self._add(pixmap, QSize(), mode, state)

    def addFile(self, filename, size=None, mode=Normal, state=Off):
        """Load a file and any adjacent high-DPI variants for this icon."""
        filename = os.fspath(filename)
        if self._engine is not None:
            self._engine.addFile(filename, size or QSize(), mode, state)
            self._modified()
            return
        stem, suffix = os.path.splitext(filename)
        if suffix.lower() == ".svg":
            from .svg import QSvgRenderer

            renderer = QSvgRenderer(filename)
            if renderer.isValid():
                size = size if size is not None and not size.isEmpty() else renderer.defaultSize()
                variants = self._entries.setdefault((self.Mode(mode), self.State(state)), {})
                variants[size.width(), size.height(), 0.] = renderer
                self._modified()
            return
        pixmap = QPixmap(filename)
        match = re.search(r"@([2-9])x$", stem)
        if match:
            pixmap.setDevicePixelRatio(int(match[1]))
        self._add(pixmap, size or QSize(), mode, state)
        if not match:
            for ratio in (2, 3):
                candidate = f"{stem}@{ratio}x{suffix}"
                if not candidate.startswith(":/") and not os.path.isfile(candidate):
                    continue
                pixmap = QPixmap(candidate)
                pixmap.setDevicePixelRatio(ratio)
                self._add(pixmap, size or QSize(), mode, state)

    def availableSizes(self, mode=Normal, state=Off):
        """Return the distinct raster sizes stored for a mode and state."""
        if self._engine is not None:
            return self._engine.availableSizes(mode, state)
        entries = self._entries.get((mode, state), {})
        sizes = ((value.width(), value.height()) if isinstance(value, QPixmap) else (w, h)
                 for (w, h, _), value in entries.items())
        return [QSize(w, h) for w, h in dict.fromkeys(sizes)]

    def _best(self, size, mode, state, ratio):
        other_state = self.Off if state == self.On else self.On
        modes = {
            self.Normal: (self.Active, self.Selected, self.Disabled),
            self.Active: (self.Normal, self.Selected, self.Disabled),
            self.Selected: (self.Normal, self.Active, self.Disabled),
            self.Disabled: (self.Normal, self.Active, self.Selected),
        }
        candidates = [(mode, state)]
        if mode in (self.Normal, self.Active):
            candidates.extend((fallback, state) for fallback in modes[mode][:1])
        candidates.append((mode, other_state))
        candidates.extend((fallback, status) for status in (state, other_state) for fallback in modes[mode])
        for key in candidates:
            variants = self._entries.get(key)
            if variants:
                w, h = size.width(), size.height()

                def score(entry):
                    ew, eh, dpr = entry
                    if dpr == 0.:
                        return False, 0, 0, abs(ew-w) + abs(eh-h), 0
                    raw_w, raw_h = ew*dpr, eh*dpr
                    deficit = max(w*ratio-raw_w, 0) + max(h*ratio-raw_h, 0)
                    distance = abs(raw_w-w*ratio) + abs(raw_h-h*ratio)
                    return deficit > 0, deficit, distance, abs(ew-w) + abs(eh-h), abs(dpr-ratio)

                return variants[min(variants, key=score)], key[0]
        return QPixmap(), self.Normal

    def pixmap(self, *args, mode=Normal, state=Off, devicePixelRatio=None):
        """Choose a size, mode and state variant and return a copy."""
        first, *rest = args
        ratio = devicePixelRatio
        if hasattr(first, "devicePixelRatio") and rest and isinstance(rest[0], QSize):
            ratio = first.devicePixelRatio()
            first = rest.pop(0)
        if isinstance(first, QSize):
            size = first
            if rest and isinstance(rest[0], float):
                ratio = rest.pop(0)
        elif rest and type(rest[0]) is int:
            size = QSize(first, rest.pop(0))
        else:
            size = QSize(first, first)
        if rest:
            mode = rest.pop(0)
        if rest:
            state = rest.pop(0)
        if rest:
            raise TypeError("too many icon pixmap arguments")
        if size.isEmpty() or self.isNull():
            return QPixmap()
        if self._engine is not None:
            ratio = float(ratio or 1.)
            return (self._engine.pixmap(size, mode, state) if ratio == 1.
                    else self._engine.scaledPixmap(size, mode, state, ratio))
        pixmap, actual_mode = self._best(size, mode, state, ratio or 1.)
        if not isinstance(pixmap, QPixmap):
            natural = pixmap.defaultSize()
            target = natural.scaled(size, Qt.KeepAspectRatio)
            if target.isEmpty():
                return QPixmap()
            pixmap = QPixmap.fromImage(pixmap._rasterize(target, ratio or 1.))
        ratio = ratio or pixmap.devicePixelRatio()
        w, h = _round(size.width()*ratio), _round(size.height()*ratio)
        if type(pixmap).width(pixmap) > w or type(pixmap).height(pixmap) > h:
            pixmap = pixmap.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        else:
            pixmap = QPixmap(pixmap)
        # A raster fallback may have fewer pixels than the requested rendition.
        # Preserve its natural logical size instead of relabeling it as smaller.
        ratio = min(ratio, max(type(pixmap).devicePixelRatio(pixmap),
                              type(pixmap).width(pixmap) / size.width(), type(pixmap).height(pixmap) / size.height()))
        type(pixmap).setDevicePixelRatio(pixmap, ratio)
        if mode == self.Disabled and actual_mode != self.Disabled and not pixmap.isNull():
            import numpy as np


            rgba = pixmap.toImage()._rgba()
            rgba[..., :3] = _gray(rgba[..., :3])[..., np.newaxis]
            rgba[..., 3] = (rgba[..., 3].astype(np.uint16) * 2 + 2) // 5
            pixmap = QPixmap.fromImage(QImage._from_rgba(rgba, QImage.Format_RGBA8888, ratio))
        return pixmap

    def actualSize(self, size, mode=Normal, state=Off):
        """Return the logical dimensions of the selected rendition."""
        if self._engine is not None:
            return self._engine.actualSize(size, mode, state)
        pixmap = self.pixmap(size, mode, state)
        if pixmap.isNull():
            return QSize()
        ratio = pixmap.devicePixelRatio()
        return QSize(_round(pixmap.width()/ratio), _round(pixmap.height()/ratio))

    def paint(self, painter, *args, alignment=Qt.AlignCenter, mode=Normal, state=Off):
        """Paint an icon aligned within a rectangle or x, y, width and height."""
        if isinstance(args[0], QRect):
            rect, *options = args
        else:
            rect, options = QRect(*args[:4]), args[4:]
        alignment, mode, state = (*options, *(alignment, mode, state)[len(options):])
        if rect.isEmpty() or self.isNull():
            return
        if self._engine is not None:
            size = self.actualSize(rect.size(), mode, state)
        else:
            pixmap = self.pixmap(rect.size(), mode, state,
                                 devicePixelRatio=painter.device().devicePixelRatio())
            ratio = pixmap.devicePixelRatio()
            size = QSize(_round(pixmap.width() / ratio), _round(pixmap.height() / ratio))
        dx, dy = rect.width() - size.width(), rect.height() - size.height()
        x = rect.x() + (dx if alignment & Qt.AlignRight else dx // 2 if alignment & Qt.AlignHCenter else 0)
        y = rect.y() + (dy if alignment & Qt.AlignBottom else dy // 2 if alignment & Qt.AlignVCenter else 0)
        target = QRect(x, y, size.width(), size.height())
        if self._engine is not None:
            self._engine.paint(painter, target, mode, state)
        else:
            self._paint_pixmap(painter, target, pixmap)

    @staticmethod
    def _paint_pixmap(painter, target, pixmap):
        from .painter import QPainter

        painter.save()
        try:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawPixmap(target, pixmap)
        finally:
            painter.restore()

    @classmethod
    def registerTheme(cls, icons):
        """Replace the theme registry with a mapping of icon names to sources."""
        cls._themes = {name: QIcon(icon) for name, icon in icons.items()}


    @classmethod
    def themeName(cls):
        """Return the selected icon theme name."""
        return cls._theme_name

    @classmethod
    def setThemeName(cls, name):
        """Choose the named theme used for icon lookup."""
        cls._theme_name = str(name)

    @classmethod
    def fallbackThemeName(cls):
        """Return the fallback theme name."""
        return cls._fallback_theme

    @classmethod
    def setFallbackThemeName(cls, name):
        """Choose a theme to search when the current theme has no icon."""
        cls._fallback_theme = str(name)

    @classmethod
    def themeSearchPaths(cls):
        """Return search roots for icon themes."""
        if cls._theme_paths is not None:
            return cls._theme_paths.copy()
        home = os.environ.get("XDG_DATA_HOME", str(_Path.home() / ".local/share"))
        sources = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(os.pathsep)
        return [*(str(_Path(root) / "icons") for root in (home, *sources)), ":/icons"]

    @classmethod
    def setThemeSearchPaths(cls, paths):
        """Replace the roots used to resolve named icon themes."""
        cls._theme_paths = [os.fspath(path) for path in paths]

    @classmethod
    def fallbackSearchPaths(cls):
        """Return directories searched for standalone fallback icons."""
        if cls._fallback_paths is not None:
            return cls._fallback_paths.copy()
        sources = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(os.pathsep)
        return [str(_Path(root) / "pixmaps") for root in sources if (_Path(root) / "pixmaps").is_dir()]

    @classmethod
    def setFallbackSearchPaths(cls, paths):
        """Replace directories searched for standalone fallback icons."""
        cls._fallback_paths = [os.fspath(path) for path in paths]

    @classmethod
    def _theme_icon(cls, name, theme, visited):
        if not theme or theme in visited:
            return cls()
        visited.add(theme)
        icon = cls()
        inherited = []
        seen_sizes = set()
        for root in cls.themeSearchPaths():
            directory = f"{root}/{theme}"
            config = _ConfigParser(interpolation=None)
            try:
                if directory.startswith(":/"):
                    from kestrelui.core import QFile

                    data = QFile(directory + "/index.theme")
                    if not data.open(QFile.ReadOnly):
                        continue
                    config.read_string(bytes(data.readAll()).decode("utf-8"))
                elif not config.read(directory + "/index.theme", encoding="utf-8"):
                    continue
                settings = config["Icon Theme"]
                inherited.extend(settings.get("Inherits", "").split(","))
                paths = (settings.get("Directories", "") + "," + settings.get("ScaledDirectories", "")).split(",")
                for path in filter(None, map(str.strip, paths)):
                    size = config.getint(path, "Size", fallback=0)
                    scale = config.getint(path, "Scale", fallback=1)
                    key = size, scale
                    if key in seen_sizes:
                        continue
                    for suffix in ("png", "svg", "xpm"):
                        filename = f"{directory}/{path}/{name}.{suffix}"
                        if not filename.startswith(":/") and not os.path.isfile(filename):
                            continue
                        if scale > 1 and suffix == "png":
                            pixmap = QPixmap(filename)
                            pixmap.setDevicePixelRatio(scale)
                            icon.addPixmap(pixmap)
                        else:
                            icon.addFile(filename, QSize(size, size))
                        if not icon.isNull():
                            seen_sizes.add(key)
                            break
            except (KeyError, ValueError, OSError, _ConfigError):
                continue
        if not icon.isNull():
            return icon
        for parent in inherited:
            icon = cls._theme_icon(name, parent.strip(), visited)
            if not icon.isNull():
                return icon
        return cls()

    @classmethod
    def fromTheme(cls, name, fallback=None):
        """Look up a named icon in the registry, theme inheritance and fallbacks."""
        if isinstance(name, cls.ThemeIcon):
            name = re.sub(r"(?<=[a-z])(?=[A-Z])", "-", name.name).lower()
        if not name or "/" in name or "\\" in name or name in (".", ".."):
            return cls(fallback)
        if name in cls._themes:
            icon = cls(cls._themes[name])
        else:
            visited = set()
            for theme in (cls.themeName(), cls.fallbackThemeName(), "hicolor"):
                icon = cls._theme_icon(name, theme, visited)
                if not icon.isNull():
                    break
            else:
                for directory in cls.fallbackSearchPaths():
                    for suffix in ("png", "svg", "xpm"):
                        filename = f"{directory}/{name}.{suffix}"
                        if filename.startswith(":/") or os.path.isfile(filename):
                            icon.addFile(filename)
                            if not icon.isNull():
                                break
                    if not icon.isNull():
                        break
        if icon.isNull():
            return cls(fallback)
        icon._name = name
        return icon

    @classmethod
    def hasThemeIcon(cls, name):
        """Return whether the registered theme contains a usable icon."""
        return not cls.fromTheme(name).isNull()
