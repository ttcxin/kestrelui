"""PyQt5-style QtWidgets imports for KestrelUI."""

__all__ = [
    "KestrelStyle",
    "QAbstractButton",
    "QAbstractItemDelegate",
    "QAbstractItemView",
    "QAbstractScrollArea",
    "QAbstractSlider",
    "QAbstractSpinBox",
    "QAction",
    "QActionGroup",
    "QApplication",
    "QBoxLayout",
    "QButtonGroup",
    "QCalendarWidget",
    "QCheckBox",
    "QColorDialog",
    "QColumnView",
    "QComboBox",
    "QCommandLinkButton",
    "QCommonStyle",
    "QCompleter",
    "QDataWidgetMapper",
    "QDateEdit",
    "QDateTimeEdit",
    "QDesktopWidget",
    "QDial",
    "QDialog",
    "QDialogButtonBox",
    "QDockWidget",
    "QDoubleSpinBox",
    "QErrorMessage",
    "QFileDialog",
    "QFileIconProvider",
    "QFileSystemModel",
    "QFocusFrame",
    "QFontComboBox",
    "QFontDialog",
    "QFormLayout",
    "QFrame",
    "QGridLayout",
    "QGroupBox",
    "QHBoxLayout",
    "QHeaderView",
    "QInputDialog",
    "QItemDelegate",
    "QItemEditorCreatorBase",
    "QItemEditorFactory",
    "QKeySequenceEdit",
    "QLCDNumber",
    "QLabel",
    "QLayout",
    "QLayoutItem",
    "QLineEdit",
    "QListView",
    "QListWidget",
    "QListWidgetItem",
    "QMainWindow",
    "QMdiArea",
    "QMdiSubWindow",
    "QMenu",
    "QMenuBar",
    "QMessageBox",
    "QPlainTextEdit",
    "QProgressBar",
    "QProgressDialog",
    "QProxyStyle",
    "QPushButton",
    "QRadioButton",
    "QRubberBand",
    "QScrollArea",
    "QScrollBar",
    "QShortcut",
    "QSizeGrip",
    "QSizePolicy",
    "QSlider",
    "QSpacerItem",
    "QSpinBox",
    "QSplashScreen",
    "QSplitter",
    "QSplitterHandle",
    "QStackedLayout",
    "QStackedWidget",
    "QStandardItemEditorCreator",
    "QStatusBar",
    "QStyle",
    "QStyleFactory",
    "QStyleOption",
    "QStyleOptionButton",
    "QStyleOptionComboBox",
    "QStyleOptionComplex",
    "QStyleOptionDockWidget",
    "QStyleOptionFocusRect",
    "QStyleOptionFrame",
    "QStyleOptionGraphicsItem",
    "QStyleOptionGroupBox",
    "QStyleOptionHeader",
    "QStyleOptionMenuItem",
    "QStyleOptionProgressBar",
    "QStyleOptionRubberBand",
    "QStyleOptionSizeGrip",
    "QStyleOptionSlider",
    "QStyleOptionSpinBox",
    "QStyleOptionTab",
    "QStyleOptionTabBarBase",
    "QStyleOptionTabWidgetFrame",
    "QStyleOptionTitleBar",
    "QStyleOptionToolBar",
    "QStyleOptionToolButton",
    "QStyleOptionViewItem",
    "QStylePainter",
    "QStyledItemDelegate",
    "QSystemTrayIcon",
    "QTabBar",
    "QTabWidget",
    "QTableView",
    "QTableWidget",
    "QTableWidgetItem",
    "QTableWidgetSelectionRange",
    "QTextBrowser",
    "QTextEdit",
    "QTimeEdit",
    "QToolBar",
    "QToolBox",
    "QToolButton",
    "QToolTip",
    "QTreeView",
    "QTreeWidget",
    "QTreeWidgetItem",
    "QTreeWidgetItemIterator",
    "QUndoCommand",
    "QUndoGroup",
    "QUndoStack",
    "QUndoView",
    "QVBoxLayout",
    "QWhatsThis",
    "QWidget",
    "QWidgetAction",
    "QWidgetItem",
    "setDefaultLayoutMetrics",
    "QWizard",
    "QWizardPage",
]

# --- p7_graphics exports ---

__all__ += [
    "QAbstractGraphicsShapeItem",
    "QGraphicsAnchor",
    "QGraphicsAnchorLayout",
    "QGraphicsBlurEffect",
    "QGraphicsColorizeEffect",
    "QGraphicsDropShadowEffect",
    "QGraphicsEffect",
    "QGraphicsEllipseItem",
    "QGraphicsGridLayout",
    "QGraphicsItem",
    "QGraphicsItemGroup",
    "QGraphicsLayout",
    "QGraphicsLayoutItem",
    "QGraphicsLineItem",
    "QGraphicsLinearLayout",
    "QGraphicsObject",
    "QGraphicsOpacityEffect",
    "QGraphicsPathItem",
    "QGraphicsPixmapItem",
    "QGraphicsPolygonItem",
    "QGraphicsProxyWidget",
    "QGraphicsRectItem",
    "QGraphicsScene",
    "QGraphicsSceneContextMenuEvent",
    "QGraphicsSceneEvent",
    "QGraphicsSceneHoverEvent",
    "QGraphicsSceneMouseEvent",
    "QGraphicsSceneMoveEvent",
    "QGraphicsSceneResizeEvent",
    "QGraphicsSceneWheelEvent",
    "QGraphicsSimpleTextItem",
    "QGraphicsTextItem",
    "QGraphicsView",
    "QGraphicsWidget",
]

# --- p8_core_d exports ---

__all__ += [
    "QKeyEventTransition",
    "QMouseEventTransition",
]


# --- p8_richtext exports ---

__all__ += ["QPlainTextDocumentLayout"]

# --- p9_gui_b exports ---

__all__ += [
    "QGesture", "QGestureEvent", "QGestureRecognizer", "QGraphicsRotation", "QGraphicsScale",
    "QGraphicsSceneDragDropEvent", "QGraphicsSceneHelpEvent", "QGraphicsTransform", "QPanGesture",
    "QPinchGesture", "QScroller", "QScrollerProperties", "QSwipeGesture", "QTapAndHoldGesture", "QTapGesture",
]

# --- p9_misc exports ---

__all__ += [
    "QDirModel", "QMacCocoaViewContainer", "QStyleHintReturn", "QStyleHintReturnMask",
    "QStyleHintReturnVariant", "QStyleOptionTabV4", "QStyleOptionToolBox",
]

# --- p11_a11y exports ---
__all__ += ["QAccessibleWidget"]

# --- p13_eco exports ---
__all__ += ["QOpenGLWidget"]

_EXPORTS = frozenset(__all__)


def __getattr__(name):
    """Resolve and cache compatibility exports when they are first requested."""
    if name not in _EXPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from . import widgets

    value = getattr(widgets, name)
    globals()[name] = value
    return value


def __dir__():
    """List compatibility names before their implementations load."""
    return sorted(set(globals()) | _EXPORTS)
