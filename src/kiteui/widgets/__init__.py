# --- layout exports ---
from .layout import (
    QBoxLayout, QFormLayout, QGridLayout, QHBoxLayout, QLayout, QLayoutItem,
    QSizePolicy, QSpacerItem, QStackedLayout, QVBoxLayout, QWidgetItem,
    setDefaultLayoutMetrics,
)
# --- end layout exports ---

# --- kernel exports ---
from .application import QApplication
from .frame import QFrame
from .shortcut import QShortcut
from .widget import QWidget
from .style import (
    KiteStyle, QCommonStyle, QProxyStyle, QStyle, QStyleFactory, QStylePainter,
    QStyleOption, QStyleOptionButton, QStyleOptionComboBox, QStyleOptionComplex,
    QStyleOptionDockWidget, QStyleOptionFocusRect, QStyleOptionFrame,
    QStyleOptionGraphicsItem, QStyleOptionGroupBox, QStyleOptionHeader,
    QStyleOptionMenuItem, QStyleOptionProgressBar, QStyleOptionRubberBand,
    QStyleOptionSizeGrip, QStyleOptionSlider, QStyleOptionSpinBox, QStyleOptionTab,
    QStyleOptionTabBarBase, QStyleOptionTabWidgetFrame, QStyleOptionTitleBar,
    QStyleOptionToolBar, QStyleOptionToolButton, QStyleOptionViewItem,
)
# --- end kernel exports ---

# --- p4-inputs exports ---
from .abstractspinbox import QAbstractSpinBox
from .combobox import QComboBox
from .lineedit import QLineEdit
from .spinbox import QDoubleSpinBox, QSpinBox
# --- end p4-inputs exports ---

# --- p4-ranges exports ---
from .abstractslider import QAbstractSlider
from .abstractscrollarea import QAbstractScrollArea
from .dial import QDial
from .groupbox import QGroupBox
from .progressbar import QProgressBar
from .scrollarea import QScrollArea
from .scrollbar import QScrollBar
from .slider import QSlider
from .splitter import QSplitter, QSplitterHandle
from .stackedwidget import QStackedWidget
from .tabbar import QTabBar
from .tabwidget import QTabWidget
from .style.kite import _ranges, _tabs, _groupbox, _splitter
# --- end p4-ranges exports ---

# --- p4-buttons exports ---
from .abstractbutton import QAbstractButton
from .buttongroup import QButtonGroup
from .checkbox import QCheckBox
from .label import QDesktopServices, QLabel, _form_label
from .pushbutton import QPushButton
from .radiobutton import QRadioButton
from .toolbutton import QToolButton
from .tooltip import QToolTip
from .style.kite import _buttons as _kite_buttons

QFormLayout._labelFactory = staticmethod(_form_label)
# --- end p4-buttons exports ---

# --- p5_text exports ---
from .plaintextedit import QPlainTextEdit
from .textedit import QTextEdit
from .textbrowser import QTextBrowser
# --- end p5_text exports ---

# --- p5_views exports ---
from .abstractitemview import QAbstractItemView
from .completer import QCompleter
from .headerview import QHeaderView
from .itemdelegate import QAbstractItemDelegate
from .listview import QListView
from .listwidget import QListWidget, QListWidgetItem
from .styleditemdelegate import QItemDelegate, QStyledItemDelegate
from .tableview import QTableView
from .tablewidget import QTableWidget, QTableWidgetItem
from .treeview import QTreeView
from .treewidget import QTreeWidget, QTreeWidgetItem
# --- end p5_views exports ---

# --- p5_app exports ---
from .action import QAction
from .actiongroup import QActionGroup
from .widgetaction import QWidgetAction
from .menu import QMenu
from .menubar import QMenuBar
from .toolbar import QToolBar
from .statusbar import QStatusBar
from .mainwindow import QMainWindow
from .dockwidget import QDockWidget
from .dialog import QDialog
from .dialogbuttonbox import QDialogButtonBox
from .messagebox import QMessageBox
from .inputdialog import QInputDialog
from .sizegrip import QSizeGrip
# --- end p5_app exports ---

# --- p5_extras exports ---
from .colordialog import QColorDialog
from .filedialog import QFileDialog
from .filesystemmodel import QFileSystemModel
from .fontdialog import QFontDialog


# --- p7_widgets_a exports ---
from .commandlinkbutton import QCommandLinkButton
from .desktopwidget import QDesktopWidget
from .errormessage import QErrorMessage
from .focusframe import QFocusFrame
from .fontcombobox import QFontComboBox
from .keysequenceedit import QKeySequenceEdit
from .lcdnumber import QLCDNumber
from .progressdialog import QProgressDialog
from .rubberband import QRubberBand
from .splashscreen import QSplashScreen
from .systemtrayicon import QSystemTrayIcon
from .toolbox import QToolBox
from .whatsthis import QWhatsThis
from .wizard import QWizard, QWizardPage
# --- end p7_widgets_a exports ---

# --- p7_graphics exports ---
from .graphics import (
    QAbstractGraphicsShapeItem,
    QGraphicsAnchor,
    QGraphicsAnchorLayout,
    QGraphicsBlurEffect,
    QGraphicsColorizeEffect,
    QGraphicsDropShadowEffect,
    QGraphicsEffect,
    QGraphicsEllipseItem,
    QGraphicsGridLayout,
    QGraphicsItem,
    QGraphicsItemGroup,
    QGraphicsLayout,
    QGraphicsLayoutItem,
    QGraphicsLineItem,
    QGraphicsLinearLayout,
    QGraphicsObject,
    QGraphicsOpacityEffect,
    QGraphicsPathItem,
    QGraphicsPixmapItem,
    QGraphicsPolygonItem,
    QGraphicsProxyWidget,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSceneContextMenuEvent,
    QGraphicsSceneEvent,
    QGraphicsSceneHoverEvent,
    QGraphicsSceneMouseEvent,
    QGraphicsSceneMoveEvent,
    QGraphicsSceneResizeEvent,
    QGraphicsSceneWheelEvent,
    QGraphicsSimpleTextItem,
    QGraphicsTextItem,
    QGraphicsView,
    QGraphicsWidget,
)

# --- p7_widgets_b exports ---
from .calendarwidget import QCalendarWidget
from .columnview import QColumnView
from .datawidgetmapper import QDataWidgetMapper
from .datetimeedit import QDateEdit, QDateTimeEdit, QTimeEdit
from .fileiconprovider import QFileIconProvider
from .itemeditorfactory import QItemEditorCreatorBase, QItemEditorFactory, QStandardItemEditorCreator
from .itemhelpers import QTableWidgetSelectionRange, QTreeWidgetItemIterator
from .mdi import QMdiArea, QMdiSubWindow
from .undo import QUndoCommand, QUndoGroup, QUndoStack, QUndoView
# --- end p7_widgets_b exports ---

# --- p8_print exports ---
from .printdialog import QAbstractPrintDialog, QPageSetupDialog, QPrintDialog
from .printpreview import QPrintPreviewDialog, QPrintPreviewWidget

# --- p8_core_d exports ---
from .eventtransitions import (
    QKeyEventTransition,
    QMouseEventTransition,
)


# --- p8_richtext exports ---
from ..gui.textdocumentlayout import QPlainTextDocumentLayout

# --- p9_gui_b exports ---
from .gestures import (
    QGesture, QGestureEvent, QGestureRecognizer, QPanGesture, QPinchGesture,
    QSwipeGesture, QTapAndHoldGesture, QTapGesture,
)
from .graphics.events import QGraphicsSceneDragDropEvent, QGraphicsSceneHelpEvent
from .graphics.transforms import QGraphicsRotation, QGraphicsScale, QGraphicsTransform
from .scroller import QScroller, QScrollerProperties

# --- p9_misc exports ---
from .dirmodel import QDirModel
from .maccompat import QMacCocoaViewContainer
from .style import (
    QStyleHintReturn, QStyleHintReturnMask, QStyleHintReturnVariant,
    QStyleOptionTabV4, QStyleOptionToolBox,
)

# --- p11_a11y exports ---
from ._accessible import QAccessibleWidget


# --- p13_eco exports ---

# --- p16_gl exports ---
from .opengl import QOpenGLWidget
