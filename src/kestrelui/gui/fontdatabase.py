"""System font discovery and process-local application font registration."""

from enum import IntEnum
from pathlib import Path

import skia

from kestrelui.core._dispatch import _signal

from .font import QFont
from .text import FontResolver


class _SystemFont(IntEnum):
    GeneralFont = 0
    FixedFont = 1
    TitleFont = 2
    SmallestReadableFont = 3



_SYSTEM_NAMES = (
    "Any Latin Greek Cyrillic Armenian Hebrew Arabic Syriac Thaana Devanagari Bengali "
    "Gurmukhi Gujarati Oriya Tamil Telugu Kannada Malayalam Sinhala Thai Lao Tibetan "
    "Myanmar Georgian Khmer SimplifiedChinese TraditionalChinese Japanese Korean "
    "Vietnamese Symbol Ogham Runic Nko WritingSystemsCount"
).split()
_WritingSystem = IntEnum("WritingSystem", {
    **{name: i for i, name in enumerate(_SYSTEM_NAMES)},
    "Other": _SYSTEM_NAMES.index("Symbol"),
})
_WritingSystem.__doc__ = "Writing systems used when selecting installed fonts."

# Probe characters distinctive to each script. This is independent of the
# font's naming conventions and works for both system and registered faces.
_SCRIPT_SAMPLES = tuple(zip(list(_WritingSystem)[1:-1], (
    "Az", "Αω", "Дя", "Աա", "אב", "ضش", "ܐܒ", "ހށ", "अक", "অক", "ਅਕ", "અક",
    "ଅକ", "அக", "అక", "ಅಕ", "അക", "අක", "กข", "ກຂ", "ཀཁ", "ကခ", "აბ", "កខ",
    "汉语", "漢語", "かな", "한글", "ơệ", "★♠", "ᚁᚂ", "ᚠᚢ", "ߊߋ",
)))


def _family_face(family):
    resolver = FontResolver()
    with resolver._lock:
        return resolver._named(family, 400, False, 100)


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
    """Enumerate typefaces visible to KestrelUI and register fonts for this process."""

    WritingSystem = _WritingSystem
    SystemFont = _SystemFont
    GeneralFont = _SystemFont.GeneralFont
    FixedFont = _SystemFont.FixedFont
    TitleFont = _SystemFont.TitleFont
    SmallestReadableFont = _SystemFont.SmallestReadableFont

    @staticmethod
    def families(writingSystem=_WritingSystem.Any):
        """Return installed and registered family names in alphabetical order."""
        resolver = FontResolver()
        names = {name.casefold(): name for name in resolver._manager}
        for _, face in resolver._registered_faces():
            name = face.getFamilyName()
            names[name.casefold()] = name
        families = [names[name] for name in sorted(names)]
        writingSystem = _WritingSystem(writingSystem)
        if writingSystem == _WritingSystem.Any:
            return families
        return [name for name in families if writingSystem in QFontDatabase.writingSystems(name)]

    @staticmethod
    def writingSystems(family=None):
        """Return the writing systems supported by a family or the installed fonts."""
        if family is None:
            systems = {system for name in QFontDatabase.families()
                       for system in QFontDatabase.writingSystems(name)}
            return sorted(systems)
        face = _family_face(family)
        if face is None:
            return []
        return [system for system, sample in _SCRIPT_SAMPLES
                if all(face.unicharsToGlyphs(list(map(ord, sample))))]

    @staticmethod
    def isScalable(family, style=""):
        """Return whether the family or style supplies vector outlines."""
        if style:
            resolver = FontResolver()
            faces = resolver._manager.matchFamily(family)
            for index in range(faces.count()):
                face = faces.createTypeface(index)
                if style.casefold() in (faces.getStyle(index)[1].casefold(), _face_style(face).casefold()):
                    return any(face.getTableSize(int.from_bytes(tag, "big"))
                               for tag in (b"glyf", b"CFF ", b"CFF2"))
        face = _family_face(family)
        return face is not None and any(face.getTableSize(int.from_bytes(tag, "big"))
                                        for tag in (b"glyf", b"CFF ", b"CFF2"))

    @staticmethod
    def isSmoothlyScalable(family, style=""):
        """Return whether the requested face has scalable vector outlines."""
        return QFontDatabase.isScalable(family, style)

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
        registered = FontResolver()._register_application_faces(faces)
        if registered >= 0:
            _emit_font_database_changed()
        return registered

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
        registered = FontResolver()._register_application_faces(faces)
        if registered >= 0:
            _emit_font_database_changed()
        return registered

    @staticmethod
    def applicationFontFamilies(font_id):
        """Return the families belonging to a registered font id."""
        return list(dict.fromkeys(
            face.getFamilyName() for index, face in FontResolver()._registered_faces() if index == font_id
        ))

    @staticmethod
    def removeApplicationFont(font_id):
        """Remove a registered font and return whether its id existed."""
        removed = FontResolver()._unregister_application_face(font_id)
        if removed:
            _emit_font_database_changed()
        return removed

    @staticmethod
    def removeAllApplicationFonts():
        """Remove all fonts registered through the application font database."""
        resolver = FontResolver()
        with resolver._lock:
            ids = {index for index, _ in resolver._registered_faces()}
            for index in ids:
                resolver._unregister_application_face(index)
        if ids:
            _emit_font_database_changed()
        return True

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


def _emit_font_database_changed():
    from .guiapplication import QGuiApplication

    app = QGuiApplication.instance()
    if isinstance(app, QGuiApplication):
        _signal(app, "fontDatabaseChanged").emit()


for _name, _system in _WritingSystem.__members__.items():
    setattr(QFontDatabase, _name, _system)
