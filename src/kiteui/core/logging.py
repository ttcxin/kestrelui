"""Qt-style message handlers and category filtering."""

from enum import IntEnum
import inspect
import os
import re
import sys
from threading import RLock


class QtMsgType(IntEnum):
    """Severity codes passed to message handlers."""

    QtDebugMsg = 0
    QtWarningMsg = 1
    QtCriticalMsg = 2
    QtFatalMsg = 3
    QtInfoMsg = 4
    QtSystemMsg = 2


QtDebugMsg = QtMsgType.QtDebugMsg
QtWarningMsg = QtMsgType.QtWarningMsg
QtCriticalMsg = QtMsgType.QtCriticalMsg
QtFatalMsg = QtMsgType.QtFatalMsg
QtInfoMsg = QtMsgType.QtInfoMsg
QtSystemMsg = QtMsgType.QtSystemMsg

_LEVELS = {QtDebugMsg: ("debug", 0), QtInfoMsg: ("info", 1), QtWarningMsg: ("warning", 2),
           QtCriticalMsg: ("critical", 3), QtFatalMsg: ("fatal", 4)}
_lock = RLock()
_handler = None
_pattern = "%{message}"
_rules = ()


class QMessageLogContext:
    """Source and category metadata supplied with a log message."""

    def __init__(self, file=None, line=0, function=None, category=None):
        self.file, self.line, self.function, self.category = file, line, function, category
        self.version = 2


class QLoggingCategory:
    """A named log channel with severity and rule-based filtering."""

    def __init__(self, category, enableForLevel=QtDebugMsg):
        self._name = str(category)
        self._minimum = _LEVELS[QtMsgType(enableForLevel)][1]
        self._override = {}

    def categoryName(self):
        """Return the category identifier."""
        return self._name

    def isEnabled(self, type):
        """Return whether the category emits the selected severity."""
        type = QtMsgType(type)
        if type == QtFatalMsg:
            return True
        name, severity = _LEVELS[type]
        if type in self._override:
            return self._override[type]
        enabled = severity >= self._minimum
        for pattern, level, result in _rules:
            if (level is None or level == name) and pattern.fullmatch(self._name):
                enabled = result
        return enabled

    def setEnabled(self, type, enable):
        """Explicitly toggle one severity for this category."""
        type = QtMsgType(type)
        if type != QtFatalMsg:
            self._override[type] = bool(enable)

    def isDebugEnabled(self):
        """Return whether debug messages are enabled."""
        return self.isEnabled(QtDebugMsg)

    def isInfoEnabled(self):
        """Return whether informational messages are enabled."""
        return self.isEnabled(QtInfoMsg)

    def isWarningEnabled(self):
        """Return whether warnings are enabled."""
        return self.isEnabled(QtWarningMsg)

    def isCriticalEnabled(self):
        """Return whether critical messages are enabled."""
        return self.isEnabled(QtCriticalMsg)

    @staticmethod
    def defaultCategory():
        """Return the category used by uncategorized messages."""
        return _default_category

    @staticmethod
    def setFilterRules(rules):
        """Replace category rules, applying matching rules in their supplied order."""
        global _rules
        parsed = []
        for line in rules.splitlines():
            rule, sep, value = line.strip().partition("=")
            rule, value = rule.strip(), value.strip()
            if not sep or not rule or rule.startswith(("#", ";")) or value not in ("true", "false"):
                continue
            category, dot, suffix = rule.rpartition(".")
            level = suffix if dot and suffix in ("debug", "info", "warning", "critical") else None
            pattern = category if level else rule
            parsed.append((re.compile(re.escape(pattern).replace(r"\*", ".*")), level, value == "true"))
        with _lock:
            _rules = tuple(parsed)


_default_category = QLoggingCategory("default")


def qInstallMessageHandler(handler):
    """Install a callable accepting type, context, and text, returning the old handler."""
    global _handler
    if handler is not None and not callable(handler):
        raise TypeError("message handler must be callable or None")
    with _lock:
        previous, _handler = _handler, handler
    return previous


def qSetMessagePattern(pattern):
    """Set the default output pattern with type, message and category fields."""
    global _pattern
    with _lock:
        _pattern = str(pattern)


def _emit(type, message, category, location=None):
    if isinstance(message, QLoggingCategory):
        message, category = category, message
    if not isinstance(category, QLoggingCategory):
        category = _default_category if category is None else QLoggingCategory(category)
    if not category.isEnabled(type):
        return
    message = str(message)
    if location is None:
        source = inspect.currentframe().f_back.f_back
        location = (source.f_code.co_filename, source.f_lineno, source.f_code.co_name)
    context = QMessageLogContext(*location, category.categoryName())
    with _lock:
        handler, pattern = _handler, _pattern
    if handler is not None:
        handler(type, context, message)
    else:
        pieces = {"type": _LEVELS[type][0], "message": message, "category": context.category,
                  "file": context.file or "", "line": str(context.line), "function": context.function or ""}
        print(re.sub(r"%\{(type|message|category|file|line|function)\}", lambda match: pieces[match[1]], pattern), file=sys.stderr)


def qDebug(message, category=None):
    """Emit a debug message through the active handler."""
    _emit(QtDebugMsg, message, category)


def qInfo(message, category=None):
    """Emit an informational message through the active handler."""
    _emit(QtInfoMsg, message, category)


def qWarning(message, category=None):
    """Emit a warning through the active handler."""
    _emit(QtWarningMsg, message, category)


def qCritical(message, category=None):
    """Emit a critical message through the active handler."""
    _emit(QtCriticalMsg, message, category)


def qFatal(message, category=None):
    """Emit a fatal message and terminate the process."""
    try:
        _emit(QtFatalMsg, message, category)
    finally:
        os.abort()


class QMessageLogger:
    """Issue messages that carry caller-supplied source and category metadata."""

    def __init__(self, file=None, line=0, function=None, category="default"):
        self._source = file, int(line), function
        self._category = category

    def _log(self, type_, message, args):
        category = self._category
        if isinstance(message, QLoggingCategory):
            category, message, *args = message, *args
        _emit(type_, message % tuple(args) if args else message, category, self._source)

    def debug(self, message, *args):
        """Log at debug severity."""
        self._log(QtDebugMsg, message, args)

    def info(self, message, *args):
        """Log at informational severity."""
        self._log(QtInfoMsg, message, args)

    def warning(self, message, *args):
        """Log at warning severity."""
        self._log(QtWarningMsg, message, args)

    def critical(self, message, *args):
        """Log at critical severity."""
        self._log(QtCriticalMsg, message, args)

    def fatal(self, message, *args):
        """Log at fatal severity and terminate the process."""
        try:
            self._log(QtFatalMsg, message, args)
        finally:
            os.abort()
