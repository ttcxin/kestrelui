"""Runtime catalogs for Qt Linguist TS and QM, and Kestrel JSON."""

import json
import os
import re
from xml.etree import ElementTree

from .object import QObject
from .resource import QResource


def _forms(language, n):
    language = re.split("[-_]", language.lower(), maxsplit=1)[0]
    n = abs(n)
    tail, last_two = n % 10, n % 100
    if language in {"ja", "ko", "zh", "th", "vi", "id", "ms", "tr"}:
        return 0
    if language in {"fr", "hi", "fa"}:
        return int(n > 1)
    if language == "ar":
        if n <= 2:
            return n
        return 3 if 3 <= last_two <= 10 else 4 if 11 <= last_two <= 99 else 5
    if language in {"ru", "uk", "be", "sr", "hr"}:
        return 0 if tail == 1 and last_two != 11 else 1 if 2 <= tail <= 4 and not 12 <= last_two <= 14 else 2
    if language == "pl":
        return 0 if n == 1 else 1 if 2 <= tail <= 4 and not 12 <= last_two <= 14 else 2
    if language in {"cs", "sk"}:
        return 0 if n == 1 else 1 if 2 <= n <= 4 else 2
    if language == "sl":
        return {1: 0, 2: 1, 3: 2, 4: 2}.get(last_two, 3)
    if language == "ro":
        return 0 if n == 1 else 1 if n == 0 or 1 <= last_two <= 19 else 2
    return int(n != 1)


def _ts_catalog(data):
    root = ElementTree.fromstring(data)
    if root.tag != "TS":
        raise ValueError("not a TS catalog")
    messages = {}
    for context in root.findall("context"):
        name = context.findtext("name", "")
        for message in context.findall("message"):
            translation = message.find("translation")
            source = message.findtext("source")
            if translation is None or source is None or translation.get("type") in {
                    "unfinished", "vanished", "obsolete"}:
                continue
            forms = translation.findall("numerusform")
            text = (["".join(form.itertext()) for form in forms] if forms
                    else "".join(translation.itertext()))
            if text:
                messages[name, source, message.findtext("comment", "")] = text
    return root.get("language", ""), messages


def _json_catalog(data):
    parsed = json.loads(data)
    if not isinstance(parsed, dict):
        raise ValueError("catalog must map contexts to messages")
    messages = {}
    language = parsed.get("_language", "")
    for context, translations in parsed.items():
        if context == "_language" and isinstance(translations, str):
            continue
        if not isinstance(translations, dict):
            raise ValueError("context must map sources to translations")
        for source, text in translations.items():
            if isinstance(text, str) or (isinstance(text, list) and all(isinstance(form, str) for form in text)):
                if text:
                    messages[context, source, ""] = text
            else:
                raise ValueError("translation must be a string or a list of plural forms")
    return language if isinstance(language, str) else "", messages


_QM_MAGIC = bytes.fromhex("3cb86418caef9c95cd211cbf60a1bddd")


def _qm_field(data, offset):
    if offset + 5 > len(data):
        raise ValueError("truncated QM field header")
    size = int.from_bytes(data[offset + 1:offset + 5], "big")
    start = offset + 5
    end = start + size
    if end > len(data):
        raise ValueError("truncated QM field")
    return data[offset], data[start:end], end


def _qm_catalog(data):
    # The hash section identifies complete messages by byte offset. Catalogs
    # retaining context and source can use the same lookup as TS and JSON.
    sections = {}
    offset = len(_QM_MAGIC)
    while offset < len(data) and data[offset]:
        tag, field, offset = _qm_field(data, offset)
        sections[tag] = field
    hashes = sections.get(0x42, b"")
    records = sections.get(0x69, b"")
    if len(hashes) % 8:
        raise ValueError("invalid QM hash table")
    messages = {}
    for index in range(4, len(hashes), 8):
        cursor = int.from_bytes(hashes[index:index + 4], "big")
        forms = []
        names = {}
        while cursor < len(records) and records[cursor] != 1:
            tag, field, cursor = _qm_field(records, cursor)
            if tag == 3:
                forms.append(field.decode("utf-16-be"))
            elif tag in (6, 7, 8):
                names[tag] = field.rstrip(b"\0").decode("utf-8")
            else:
                raise ValueError("unsupported QM message field")
        if cursor >= len(records):
            raise ValueError("missing QM message terminator")
        if 6 not in names or 7 not in names:
            raise ValueError("QM message has no source or context")
        if forms:
            messages[names[7], names[6], names.get(8, "")] = forms
    return sections.get(0xA7, b"").decode("utf-8"), messages


def _locale_name(path):
    suffix = os.path.splitext(os.path.basename(path))[0]
    match = re.search(r"(?:^|_)([a-z]{2,3}(?:[_-][A-Z]{2})?)$", suffix)
    return match.group(1) if match else ""


class QTranslator(QObject):
    """Load translation catalogs and look up individual messages."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._messages, self._language, self._path = {}, "", ""

    def load(self, *args, **kwargs):
        """Load a catalog by name, optionally with a QLocale and prefix."""
        locale = args[0] if args and callable(getattr(args[0], "name", None)) else kwargs.pop("locale", None)
        if locale is not None:
            if args and args[0] is locale:
                args = args[1:]
            defaults = {"prefix": "", "directory": "", "suffix": ".qm"}
            locale_name = locale.name()
            delimiters = "_-"
        else:
            defaults = {"directory": "", "search_delimiters": "_", "suffix": ".qm"}
            locale_name = ""
            if "searchDelimiters" in kwargs:
                kwargs["search_delimiters"] = kwargs.pop("searchDelimiters")
        names = ("filename", *defaults)
        if len(args) > len(names):
            raise TypeError("too many translator load arguments")
        for name, value in zip(names, args):
            if name in kwargs:
                raise TypeError(f"multiple values for {name}")
            kwargs[name] = value
        if "filename" not in kwargs or kwargs.keys() - set(names):
            raise TypeError("invalid translator load arguments")
        options = defaults | kwargs
        filename = os.fsdecode(options["filename"])
        if not filename:
            self._messages, self._language, self._path = {}, "", ""
            return False
        if locale is not None:
            localized = filename + options["prefix"] + locale_name
            return (self._load_candidates(localized, options["directory"], delimiters, options["suffix"], locale_name)
                    or self._load_candidates(filename, options["directory"], "", options["suffix"], locale_name))
        delimiters = options["search_delimiters"]
        return self._load_candidates(filename, options["directory"], delimiters, options["suffix"], locale_name)

    def _load_candidates(self, filename, directory, delimiters, suffix, locale_name):
        self._messages, self._language, self._path = {}, "", ""
        root = filename if filename.startswith(":/") or os.path.isabs(filename) else os.path.join(directory, filename)
        suffix = ".qm" if suffix is None else suffix
        extensions = tuple(dict.fromkeys((suffix, "", ".ts", ".json") if suffix == ".qm" else (suffix, "")))
        delimiters = delimiters if delimiters is not None else "_"
        seen = set()
        while root:
            for extension in extensions:
                candidate = root + extension
                if candidate not in seen:
                    seen.add(candidate)
                    if self._load_path(candidate, locale_name):
                        return True
            head, name = os.path.split(root)
            split_at = max((name.rfind(char) for char in delimiters), default=-1)
            if split_at <= 0:
                break
            root = os.path.join(head, name[:split_at])
        return False

    def _load_path(self, path, locale_name):
        try:
            if path.startswith(":/"):
                data = QResource._read(path)
            else:
                with open(path, "rb") as file:
                    data = file.read()
            if data.startswith(_QM_MAGIC):
                language, messages = _qm_catalog(data)
            elif data.lstrip().startswith(b"{") or path.lower().endswith(".json"):
                language, messages = _json_catalog(data)
            else:
                language, messages = _ts_catalog(data)
        except (OSError, ValueError, UnicodeError, ElementTree.ParseError):
            return False
        self._language = language or _locale_name(path) or locale_name
        self._messages = messages
        self._path = path if path.startswith(":/") else os.path.abspath(path)
        return True

    def _translate(self, context, sourceText, disambiguation, n):
        entry = self._messages.get((context, sourceText, disambiguation or ""))
        if entry is None and disambiguation:
            entry = self._messages.get((context, sourceText, ""))
        if isinstance(entry, list):
            index = 0 if n < 0 else min(len(entry) - 1, _forms(self._language, n))
            return entry[index]
        return entry

    def translate(self, context, sourceText, disambiguation=None, n=-1):
        """Return a matching message, selecting a plural form when requested."""
        return self._translate(context, sourceText, disambiguation, n) or ""

    def isEmpty(self):
        """Return whether the catalog has any translations."""
        return not self._messages

    def language(self):
        """Return the catalog's target language tag."""
        return self._language

    def filePath(self):
        """Return the loaded catalog's path."""
        return self._path
