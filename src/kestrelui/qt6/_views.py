"""Route the Qt 6 public layout to the shared KestrelUI implementations."""

from importlib import import_module

from . import PYQT_VERSION, PYSIDE_VERSION, QT_VERSION


MODULES = frozenset({
    "QtCore", "QtGui", "QtWidgets", "QtNetwork", "QtOpenGL", "QtOpenGLWidgets",
    "QtPrintSupport", "QtSql", "QtStateMachine", "QtSvg", "QtSvgWidgets", "QtTest",
})
BINDING_MODULES = {
    "PyQt6": MODULES | {"sip", "uic"},
    "PySide6": MODULES | {"QtUiTools"},
}
MOVED = {
    "QtGui": {
        "QtWidgets": ("QAction", "QActionGroup", "QFileSystemModel", "QShortcut",
                      "QUndoCommand", "QUndoGroup", "QUndoStack"),
    },
    "QtOpenGL": {
        "QtGui": (
            "QOpenGLBuffer", "QOpenGLDebugLogger", "QOpenGLDebugMessage",
            "QOpenGLFramebufferObject", "QOpenGLFramebufferObjectFormat", "QOpenGLShader",
            "QOpenGLShaderProgram", "QOpenGLTexture", "QOpenGLTextureBlitter",
            "QOpenGLVersionProfile", "QOpenGLVertexArrayObject", "QOpenGLWindow",
        ),
    },
    "QtOpenGLWidgets": {"QtWidgets": ("QOpenGLWidget",)},
    "QtStateMachine": {
        "QtCore": ("QAbstractState", "QAbstractTransition", "QEventTransition", "QFinalState",
                   "QHistoryState", "QSignalTransition", "QState", "QStateMachine"),
        "QtWidgets": ("QKeyEventTransition", "QMouseEventTransition"),
    },
    "QtSvgWidgets": {"QtSvg": ("QGraphicsSvgItem", "QSvgWidget")},
}
# Qt 5 compatibility exports with no public Qt 6 name in these modules.
REMOVED = {
    "QtCore": {
        "AbstractEventDispatcher", "QRegExp", "QTextCodec", "QTextDecoder", "QTextEncoder",
        "QCborNegativeInteger", "QWinEventNotifier", "Q_ENUM", "QtSystemMsg", "QtCriticalMsg",
        "QtDebugMsg", "QtFatalMsg", "QtInfoMsg", "QtWarningMsg", "SimpleEventDispatcher",
        "delete", "isDeleted", "registerInterpolator", "setAnimationsEnabled",
        "dec", "endl", "fixed", "flush", "hex", "scientific",
    } | set(MOVED["QtStateMachine"]["QtCore"]),
    "QtGui": {
        "QRegExpValidator", "QTouchDevice", "QPictureIO", "QTextDocumentLayout",
        "QTextDocumentLite", "kestrelDarkPalette", "kestrelLightPalette",
    } | set(MOVED["QtOpenGL"]["QtGui"]),
    "QtWidgets": {
        "KestrelStyle", "QDesktopWidget", "QDirModel", "QMacCocoaViewContainer",
        "QStandardItemEditorCreator", "QStyleOptionTabV4", "setDefaultLayoutMetrics",
    } | set(MOVED["QtGui"]["QtWidgets"]) | set(MOVED["QtOpenGLWidgets"]["QtWidgets"])
      | set(MOVED["QtStateMachine"]["QtWidgets"]),
    "QtSvg": set(MOVED["QtSvgWidgets"]["QtSvg"]),
}
_BINDING_OMISSIONS = {
    "PyQt6": {
        "QtCore": {"QCborArray", "QCborMap", "QCborParserError", "QCborTag", "QCborValue",
                   "Signal", "Slot", "Property", "SignalInstance", "ClassInfo", "QEnum", "QFlag"},
        "QtGui": {"QOpenGLFunctions"},
        "QtWidgets": {"QAccessibleWidget"},
    },
    "PySide6": {
        "QtCore": {"QEventLoopLocker", "QMessageLogger", "QObjectCleanupHandler", "QVariant",
                   "pyqtSignal", "pyqtSlot", "pyqtProperty", "pyqtBoundSignal", "pyqtClassInfo", "pyqtEnum"},
        "QtGui": {"QAccessibleTableInterface", "QFileSystemModel"},
    },
}
_EXTRA = {
    "QtCore": {
        "QKeyCombination": ("core", "QKeyCombination"),
        "SignalInstance": ("QtCore", "pyqtBoundSignal"),
        "QEnum": ("QtCore", "Q_ENUM"),
        "QFlag": ("QtCore", "Q_ENUM"),
        "ClassInfo": ("core.metaobject", "ClassInfo"),
        "pyqtEnum": ("QtCore", "Q_ENUM"),
    },
    "QtGui": {
        "QPointerEvent": ("gui", "QPointerEvent"),
        "QSinglePointEvent": ("gui", "QSinglePointEvent"),
    },
    "QtSvg": {"QtSvg": ("gui.svg", "QtSvg")},
}


def _packed(version):
    major, minor, patch = map(int, version.split("."))
    return major << 16 | minor << 8 | patch


def configure(namespace, module, binding=None, qtpy=False):
    """Install lazy module exports and the binding-specific version metadata."""
    sources = {}
    if module not in {"QtOpenGLWidgets", "QtSvgWidgets", "QtStateMachine"}:
        original = import_module(f"kestrelui.{module}")
        sources.update({name: (f".{module}", name) for name in original.__all__
                        if name not in REMOVED.get(module, ())})
    for old, names in MOVED.get(module, {}).items():
        sources.update({name: (f".{old}", name) for name in names})
    sources.update({name: (f".{part}", attr)
                    for name, (part, attr) in _EXTRA.get(module, {}).items()})

    for name in _BINDING_OMISSIONS.get(binding, {}).get(module, ()):
        sources.pop(name, None)
    if binding == "PyQt6" and module == "QtGui":
        from kestrelui.gui.accessible import __all__ as accessible_names

        for name in accessible_names:
            sources.pop(name, None)
    if binding == "PySide6":
        if module == "QtCore":
            sources["QTextStreamManipulator"] = (".core.textstream", "QTextStreamManipulator")
        elif module == "QtWidgets":
            sources["QFileSystemModel"] = (".QtWidgets", "QFileSystemModel")
        elif module == "QtGui":
            sources["Qt"] = (".QtCore", "Qt")

    if qtpy and module == "QtCore" and binding == "PyQt6":
        names = {"Signal", "Slot", "Property", "SignalInstance", "QEnum"}
        for name in names:
            part, attribute = _EXTRA[module].get(name, ("QtCore", name))
            sources[name] = (f".{part}", attribute)

    if qtpy and module == "QtWidgets":
        sources.update({name: (".QtWidgets", name) for name in MOVED["QtGui"]["QtWidgets"]})
        sources["QOpenGLWidget"] = (".QtWidgets", "QOpenGLWidget")
    if qtpy and module == "QtGui":
        sources.update({name: (".QtGui", name) for name in MOVED["QtOpenGL"]["QtGui"]})

    version = PYSIDE_VERSION if binding == "PySide6" else QT_VERSION
    if module == "QtCore":
        def qVersion():
            """Return the targeted Qt 6 runtime version."""
            return version

        versions = {"QT_VERSION_STR": version, "QT_VERSION": _packed(version),
                    "PYQT_VERSION_STR": PYQT_VERSION, "PYQT_VERSION": _packed(PYQT_VERSION),
                    "qVersion": qVersion}
        namespace.update(versions, __version__=version)
        sources.update({name: (None, name) for name in versions})

    def get(name):
        if name not in sources:
            raise AttributeError(f"module {namespace['__name__']!r} has no attribute {name!r}")
        source, attribute = sources[name]
        value = getattr(import_module(source, "kestrelui"), attribute)
        namespace[name] = value
        return value

    namespace.update(__all__=sorted(sources), __getattr__=get,
                     __dir__=lambda: sorted(set(namespace) | sources.keys()))
