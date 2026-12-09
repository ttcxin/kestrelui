"""Runtime catalogs for Qt Linguist TS and Kite JSON translations."""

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


def _locale_name(path):
    suffix = os.path.splitext(os.path.basename(path))[0]
    match = re.search(r"(?:^|_)([a-z]{2,3}(?:[_-][A-Z]{2})?)$", suffix)
    return match.group(1) if match else ""


class QTranslator(QObject):
    """Load text-based translation catalogs and look up individual messages."""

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
            if data.lstrip().startswith(b"{") or path.lower().endswith(".json"):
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
