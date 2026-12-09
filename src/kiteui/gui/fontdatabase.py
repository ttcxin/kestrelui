"""System font discovery and process-local application font registration."""

from enum import IntEnum
from pathlib import Path

import skia

from .font import QFont
from .text import FontResolver


class _SystemFont(IntEnum):
    GeneralFont = 0
    FixedFont = 1
    TitleFont = 2
    SmallestReadableFont = 3


def _face_count(header, size):
    if header[:4] != b"ttcf":
        return 1
    count = int.from_bytes(header[8:12], "big")
    return count if count <= (size - 12) // 4 else 0


def _face_style(face):
    style = face.fontStyle()
    weight = style.weight()
    name = {
        100: "Thin", 200: "Extra Light", 300: "Light", 400: "Regular", 500: "Medium",
        600: "Semi Bold", 700: "Bold", 800: "Extra Bold", 900: "Black",
    }.get(weight, str(weight))
    slant = int(style.slant())
    if slant:
        return ("Italic" if slant == 1 else "Oblique") if weight == 400 else (
            name + (" Italic" if slant == 1 else " Oblique")
        )
    return name


class QFontDatabase:
    """Enumerate typefaces visible to KiteUI and register fonts for this process."""

    SystemFont = _SystemFont
    GeneralFont = _SystemFont.GeneralFont
    FixedFont = _SystemFont.FixedFont
    TitleFont = _SystemFont.TitleFont
    SmallestReadableFont = _SystemFont.SmallestReadableFont

    @staticmethod
    def families():
        """Return installed and registered family names in alphabetical order."""
        resolver = FontResolver()
        names = {name.casefold(): name for name in resolver._manager}
        for _, face in resolver._registered_faces():
            name = face.getFamilyName()
            names[name.casefold()] = name
        return [names[name] for name in sorted(names)]

    @staticmethod
    def styles(family):
        """Return style names available for the family."""
        resolver = FontResolver()
        face_set = resolver._manager.matchFamily(family)
        names = set()
        for index in range(face_set.count()):
            _, name = face_set.getStyle(index)
            names.add(name or _face_style(face_set.createTypeface(index)))
        for _, face in resolver._registered_faces():
            if face.getFamilyName().casefold() == family.casefold():
                names.add(_face_style(face))
        return sorted(names)

    @staticmethod
    def isFixedPitch(family, style=""):
        """Return whether the named family and optional style have fixed pitch."""
        resolver = FontResolver()
        if style:
            for _, face in resolver._registered_faces():
                if family.casefold() == face.getFamilyName().casefold() and style.casefold() == _face_style(face).casefold():
                    return face.isFixedPitch()
            face_set = resolver._manager.matchFamily(family)
            for index in range(face_set.count()):
                _, name = face_set.getStyle(index)
                if name.casefold() == style.casefold():
                    return face_set.createTypeface(index).isFixedPitch()
        with resolver._lock:
            face = resolver._named(family, 400, False, 100)
        return face is not None and face.isFixedPitch()

    @staticmethod
    def addApplicationFont(path):
        """Load a file-backed font or collection and return its id, or -1 on failure."""
        path = Path(path)
        try:
            with path.open("rb") as stream:
                header = stream.read(12)
                count = _face_count(header, path.stat().st_size)
            faces = [skia.Typeface.MakeFromFile(str(path), index) for index in range(count)]
        except (OSError, ValueError, RuntimeError):
            return -1
        return FontResolver()._register_application_faces(faces)

    @staticmethod
    def addApplicationFontFromData(data):
        """Load a font or collection from bytes and return its id, or -1 on failure."""
        try:
            raw = memoryview(data).tobytes()
            payload = skia.Data.MakeWithCopy(raw)
            count = _face_count(raw[:12], len(raw))
            faces = [skia.Typeface.MakeFromData(payload, index) for index in range(count)]
        except (TypeError, ValueError, RuntimeError):
            return -1
        return FontResolver()._register_application_faces(faces)

    @staticmethod
    def applicationFontFamilies(font_id):
        """Return the families belonging to a registered font id."""
        return list(dict.fromkeys(
            face.getFamilyName() for index, face in FontResolver()._registered_faces() if index == font_id
        ))

    @staticmethod
    def removeApplicationFont(font_id):
        """Remove a registered font and return whether its id existed."""
        return FontResolver()._unregister_application_face(font_id)

    @staticmethod
    def systemFont(role):
        """Return the style's general, fixed-width, title or caption font."""
        role = _SystemFont(role)
        font = QFont()
        font.setPixelSize({
            _SystemFont.TitleFont: 15, _SystemFont.SmallestReadableFont: 12,
        }.get(role, 13))
        if role == _SystemFont.FixedFont:
            font.setStyleHint(QFont.Monospace)
            font.setFixedPitch(True)
        elif role == _SystemFont.TitleFont:
            font.setWeight(QFont.DemiBold)
        return font
