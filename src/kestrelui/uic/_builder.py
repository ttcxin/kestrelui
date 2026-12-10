"""Build a Designer form using the toolkit's public widget APIs."""

from functools import cache, partial
import logging

from kestrelui import QtCore as C, QtGui as G, QtWidgets as W
from kestrelui.core._dispatch import _signal

from ._items import populate
from ._values import UnsupportedValue, Values, boolean, flags, symbol, text


Qt = C.Qt
_LOG = logging.getLogger("kestrelui.uic")
_MIGRATION = {
    "QWebEngineView": "use QTextBrowser for static rich text or open the page externally",
    "QWebView": "use QTextBrowser for static rich text or open the page externally",
    "QAxWidget": "replace the ActiveX control with a native KestrelUI widget",
    "QQuickWidget": "replace the QML surface with a QWidget-based view",
    "QVideoWidget": "replace the video surface with an application-provided player",
}
_DEFERRED = {"currentIndex", "currentRow", "startId", "sortingEnabled", "currentId",
             "floating", "statusBarVisible", "visible"}
_MARGIN_NAMES = ("leftMargin", "topMargin", "rightMargin", "bottomMargin")
_TRACK_SETTINGS = (
    ("stretch", "setStretch"), ("rowstretch", "setRowStretch"),
    ("columnstretch", "setColumnStretch"), ("rowminimumheight", "setRowMinimumHeight"),
    ("columnminimumwidth", "setColumnMinimumWidth"),
)
_HEADER_NAMES = {"showSortIndicator": "sortIndicatorShown", "sortIndicatorShown": "sortIndicatorShown",
                 "movable": "sectionsMovable", "clickable": "sectionsClickable"}


@cache
def warn(message, *args):
    _LOG.warning(message, *args)


def setter_for(obj, name):
    setter = getattr(obj, "set" + name[:1].upper() + name[1:], None)
    return setter if callable(setter) else None


def attributes(node):
    return {entry.get("name"): entry[0] for entry in node.findall("attribute") if len(entry)}


class Builder:
    def __init__(self, form, root, target):
        self.form = form
        self.root = root
        self.target = target
        self.values = Values(form.directory, form.context, form.source_directory)
        self.objects = {}
        self.translation = []
        self.deferred = []
        self.references = []
        self.sortable = []

    def setup(self, compiled):
        for node in self.form.xml.findall("buttongroups/buttongroup"):
            group = W.QButtonGroup(self.root)
            self.name(group, node)
            self.properties(group, node)
        self.widget(self.form.widget, self.root)
        for callback in self.references:
            callback()
        tabs = self.form.xml.findall("tabstops/tabstop")
        for first, second in zip(tabs, tabs[1:]):
            a, b = self.objects.get(text(first)), self.objects.get(text(second))
            if isinstance(a, W.QWidget) and isinstance(b, W.QWidget):
                W.QWidget.setTabOrder(a, b)
        if compiled:
            retranslate = self.target.retranslateUi
            self.publish_names()
            self.target._kestrelui_uic_translation = self.retranslate
            retranslate(self.root)
        else:
            self.retranslate(self.root)
        for callback in self.deferred:
            callback()
        for connection in self.form.xml.findall("connections/connection"):
            self.connect(connection)
        if boolean(self.form.xml.get("connectslotsbyname", "true")):
            C.QMetaObject.connectSlotsByName(self.root)
        if not compiled:
            self.publish_names()

    def retranslate(self, widget):
        sorting = [(view, view.isSortingEnabled()) for view in self.sortable]
        for view, enabled in sorting:
            if enabled:
                view.setSortingEnabled(False)
        try:
            for setter, node, owner in self.translation:
                setter(self.values.read(node, owner))
        finally:
            for view, enabled in sorting:
                if enabled:
                    view.setSortingEnabled(True)

    def name(self, obj, node):
        name = node.get("name")
        if not name:
            return
        if isinstance(obj, C.QObject):
            type(obj).setObjectName(obj, name)
        self.objects[name] = obj

    def publish_names(self):
        for name, obj in self.objects.items():
            if name.startswith("_kestrelui_uic_") or name.startswith("_") and hasattr(self.target, name):
                warn("Designer object name %r conflicts with a private form attribute", name)
            else:
                setattr(self.target, name, obj)

    @staticmethod
    def unknown(obj, name):
        warn("Ignoring unsupported Designer property %r on %s", name, type(obj).__name__)

    def apply(self, obj, prop, setter=None, *, defer=False, name=None):
        if not len(prop):
            return
        name = name if name is not None else prop.get("name", "")
        if setter is None:
            setter = setter_for(obj, name)
        if setter is None and isinstance(obj, C.QObject) and prop.get("stdset") == "0":
            setter = partial(obj.setProperty, name)
        if setter is None:
            self.unknown(obj, name)
            return
        node = prop[0]
        owner = type(obj)
        if name == "shortcut":
            write_shortcut = setter

            def setter(value):
                write_shortcut(G.QKeySequence(value) if isinstance(value, str) else value)

        def assign():
            try:
                value = self.values.read(node, owner)
            except UnsupportedValue as error:
                warn("Ignoring Designer property %r on %s: %s", name, owner.__name__, str(error))
                return
            setter(value)

        if defer:
            self.deferred.append(assign)
        elif self.values.translated(node):
            self.translation.append((setter, node, owner))
        else:
            assign()

    def properties(self, obj, node, skip=()):
        for prop in node.findall("property"):
            name = prop.get("name")
            if name in skip:
                continue
            if name == "buddy" and hasattr(obj, "setBuddy") and len(prop):
                self.references.append(partial(self.reference, obj.setBuddy, text(prop[0]), "buddy"))
                continue
            setter = None
            if name == "geometry" and obj is self.root:
                setter = lambda rect: obj.resize(rect.size())
            self.apply(obj, prop, setter, defer=name in _DEFERRED)

    def reference(self, setter, name, kind):
        obj = self.objects.get(name)
        if obj is None:
            warn("Designer %s refers to unknown object %r", kind, name)
        else:
            setter(obj)

    def widget(self, node, widget):
        self.name(widget, node)
        if node.get("class") == "Line":
            orientation = node.findtext("property[@name='orientation']/enum", "Qt::Horizontal")
            widget.setFrameShape(W.QFrame.VLine if symbol(orientation) == Qt.Vertical else W.QFrame.HLine)
            widget.setFrameShadow(W.QFrame.Sunken)
            self.properties(widget, node, ("orientation",))
        else:
            self.properties(widget, node)
        if isinstance(widget, (W.QTableWidget, W.QListWidget, W.QTreeWidget)):
            self.sortable.append(widget)
        populate(self, widget, node)
        attrs = attributes(node)
        button_group = attrs.get("buttonGroup")
        if isinstance(widget, W.QAbstractButton) and button_group is not None:
            def add_button(group):
                entry = attrs.get("buttonGroupId")
                type(group).addButton(group, widget, int(text(entry)) if entry is not None else -1)
            self.references.append(partial(self.reference, add_button, text(button_group), "button group"))
        self.headers(widget, node)
        for child in node:
            if child.tag == "layout":
                self.layout(child, widget)
            elif child.tag == "widget":
                instance = self.form.resolve(child.get("class"))(parent=widget)
                self.widget(child, instance)
                self.install(widget, instance, child, node)
            elif child.tag in ("action", "actiongroup"):
                self.action(child, widget)
            elif child.tag == "addaction":
                self.references.append(partial(self.add_action, widget, child.get("name")))
            elif child.tag == "zorder":
                self.references.append(partial(self.reference, lambda item: item.raise_(),
                                               text(child), "zorder"))

    def headers(self, widget, node):
        for prop in node.findall("attribute"):
            name = prop.get("name", "")
            for prefix in ("horizontalHeader", "verticalHeader", "header"):
                if not name.startswith(prefix) or not name[len(prefix):]:
                    continue
                getter = getattr(widget, prefix, None)
                if callable(getter):
                    suffix = name[len(prefix):]
                    key = suffix[:1].lower() + suffix[1:]
                    self.apply(getter(), prop, name=_HEADER_NAMES.get(key, key))
                break

    def install(self, parent, widget, node, parent_node):
        attrs = attributes(node)
        if isinstance(parent, (W.QToolBox, W.QStackedWidget)):
            page_name = attrs.get("pageName", attrs.get("name"))
            if page_name is not None:
                widget.setObjectName(text(page_name))
        if isinstance(parent, W.QMainWindow):
            self.main_window_child(parent, widget, attrs)
        elif isinstance(parent, W.QTabWidget):
            parent.addTab(widget, "")
            self.page_labels(parent, widget, node, "title", "Tab")
        elif isinstance(parent, W.QToolBox):
            parent.addItem(widget, "")
            self.page_labels(parent, widget, node, "label", "Item")
        elif isinstance(parent, W.QWizard) and isinstance(widget, W.QWizardPage):
            page_id = attrs.get("pageId")
            if page_id is None:
                parent.addPage(widget)
            else:
                parent.setPage(int(text(page_id)), widget)
        elif isinstance(parent, W.QStackedWidget):
            parent.addWidget(widget)
        elif isinstance(parent, W.QSplitter):
            parent.addWidget(widget)
        elif isinstance(parent, (W.QScrollArea, W.QDockWidget)):
            parent.setWidget(widget)
        elif isinstance(parent, W.QMdiArea):
            parent.addSubWindow(widget)
        elif method := self.form.page_method(parent_node.get("class")):
            getattr(parent, method)(widget)

    def page_labels(self, parent, page, node, title, api):
        for prop in node.findall("attribute"):
            name = prop.get("name")
            suffix = {title: "Text", "icon": "Icon", "toolTip": "ToolTip"}.get(name)
            if suffix is None:
                continue
            setter = getattr(parent, "set" + api + suffix)

            def set_page(value, setter=setter):
                index = parent.indexOf(page)
                if index >= 0:
                    setter(index, value)

            self.apply(parent, prop, set_page)

    def main_window_child(self, window, widget, attrs):
        if isinstance(widget, W.QMenuBar):
            window.setMenuBar(widget)
        elif isinstance(widget, W.QStatusBar):
            window.setStatusBar(widget)
        elif isinstance(widget, W.QToolBar):
            entry = attrs.get("toolBarArea")
            area = self.values.read(entry) if entry is not None else Qt.TopToolBarArea
            entry = attrs.get("toolBarBreak")
            if entry is not None and self.values.read(entry):
                window.addToolBarBreak(area)
            window.addToolBar(area, widget)
        elif isinstance(widget, W.QDockWidget):
            entry = attrs.get("dockWidgetArea")
            area = self.values.read(entry) if entry is not None else Qt.LeftDockWidgetArea
            window.addDockWidget(area, widget)
        elif not isinstance(widget, W.QMenu) and window.centralWidget() is None:
            window.setCentralWidget(widget)

    def action(self, node, parent):
        if node.tag == "actiongroup":
            group = W.QActionGroup(parent)
            self.name(group, node)
            self.properties(group, node)
            for child in node:
                if child.tag in ("action", "actiongroup"):
                    self.action(child, group)
        else:
            action = W.QAction(parent)
            self.name(action, node)
            self.properties(action, node)
            menu = node.get("menu")
            if menu and menu not in ("true", "false"):
                self.references.append(partial(self.reference, action.setMenu, menu, "action menu"))

    def add_action(self, parent, name):
        item = self.objects.get(name)
        if name == "separator" and hasattr(parent, "addSeparator"):
            parent.addSeparator()
        elif isinstance(item, W.QMenu):
            parent.addAction(item.menuAction())
        elif isinstance(item, W.QActionGroup):
            parent.addActions(item.actions())
        elif isinstance(item, W.QAction):
            parent.addAction(item)
        else:
            warn("Designer addaction refers to unknown action %r", name)

    def layout(self, node, widget, container=None, item=None):
        layout = self.form.resolve(node.get("class"))()
        self.name(layout, node)
        if container is None:
            type(widget).setLayout(widget, layout)
        else:
            self.place(container, layout, item)
        properties = {prop.get("name"): prop for prop in node.findall("property")}
        margins = [self.layout_metric("margin", -1) if container is None else 0] * 4
        if "margin" in properties:
            margins = [self.values.read(properties["margin"][0])] * 4
        for index, key in enumerate(_MARGIN_NAMES):
            if key in properties:
                margins[index] = self.values.read(properties[key][0])
        type(layout).setContentsMargins(layout, *margins)
        if "spacing" not in properties:
            type(layout).setSpacing(layout, self.layout_metric("spacing", -1))
        self.properties(layout, node, ("margin", *_MARGIN_NAMES))
        for entry in node.findall("item"):
            child = next(iter(entry), None)
            if child is None:
                continue
            if child.tag == "layout":
                self.layout(child, widget, layout, entry)
            elif child.tag == "widget":
                instance = self.form.resolve(child.get("class"))(parent=widget)
                self.widget(child, instance)
                self.place(layout, instance, entry)
            elif child.tag == "spacer":
                self.place(layout, self.spacer(child), entry)
        for attribute, method in _TRACK_SETTINGS:
            values = node.get(attribute)
            if values and hasattr(layout, method):
                for index, value in enumerate(values.split(",")):
                    if value.strip():
                        getattr(layout, method)(index, int(value))

    def layout_metric(self, key, fallback):
        function = self.form.layout_functions.get(key)
        if function:
            callback = getattr(self.root, function, None) or getattr(self.target, function, None)
            if callable(callback):
                return int(callback())
            warn("Designer layout function %r is unavailable; using the layout default", function)
        return int(self.form.layout_defaults.get(key, fallback))

    def spacer(self, node):
        props = {prop.get("name"): self.values.read(prop[0], W.QSizePolicy)
                 for prop in node.findall("property") if len(prop)}
        size = props.get("sizeHint", C.QSize(0, 0))
        policy = props.get("sizeType", W.QSizePolicy.Expanding)
        minimum = W.QSizePolicy.Minimum
        horizontal = props.get("orientation", Qt.Horizontal) == Qt.Horizontal
        spacer = W.QSpacerItem(size.width(), size.height(),
                               policy if horizontal else minimum,
                               minimum if horizontal else policy)
        self.name(spacer, node)
        return spacer

    @staticmethod
    def place(layout, item, node):
        kind = "Widget" if isinstance(item, W.QWidget) else "Layout" if isinstance(item, W.QLayout) else "Item"
        alignment = flags(node.get("alignment", ""))
        row, column = int(node.get("row", "0")), int(node.get("column", "0"))
        rowspan, colspan = int(node.get("rowspan", "1")), int(node.get("colspan", "1"))
        if isinstance(layout, W.QGridLayout):
            getattr(layout, "add" + kind)(item, row, column, rowspan, colspan, alignment)
        elif isinstance(layout, W.QFormLayout):
            role = layout.SpanningRole if colspan > 1 else (layout.FieldRole if column else layout.LabelRole)
            getattr(layout, "set" + kind)(row, role, item)
            if alignment:
                layout.itemAt(row, role).setAlignment(alignment)
        elif isinstance(layout, W.QBoxLayout) and kind == "Widget":
            type(layout).addWidget(layout, item, int(node.get("stretch", "0")), alignment)
        else:
            getattr(layout, "add" + kind)(item)
            if alignment:
                layout.itemAt(layout.count() - 1).setAlignment(alignment)

    def connect(self, node):
        source = node.findtext("sender", "")
        target = node.findtext("receiver", "")
        signal = node.findtext("signal", "")
        slot = node.findtext("slot", "")
        sender, receiver = self.objects.get(source), self.objects.get(target)
        if sender is not None and receiver is not None:
            output = bound_signal(sender, signal)
            slot_name = slot.partition("(")[0].strip()
            method = getattr(receiver, slot_name, None)
            if not callable(method) and not hasattr(method, "connect"):
                declaration = getattr(type(receiver), slot_name, None)
                if hasattr(declaration, "__get__"):
                    method = declaration.__get__(receiver)
            if not callable(method) and not hasattr(method, "connect"):
                meta = receiver.metaObject()
                index = meta.indexOfSlot(slot)
                if index >= 0:
                    method = meta.method(index)._bind(receiver)
            if hasattr(method, "connect"):
                method = bound_signal(receiver, slot)
            if output is not None and (callable(method) or hasattr(method, "connect")):
                output.connect(method)
                return
        warn("Cannot connect Designer signal %s.%s to %s.%s", source, signal, target, slot)


def bound_signal(obj, signature):
    cleaned = "".join(signature.split())
    name, _, parameters = cleaned.partition("(")
    # Designer uses Qt type spellings. Meta-object signatures use the same spellings.
    aliases = {"str": "QString", "float": "double", "qreal": "double", "bytes": "QByteArray"}
    types = [aliases.get(arg.removeprefix("const").rstrip("&"), arg.removeprefix("const").rstrip("&"))
             for arg in parameters.removesuffix(")").split(",") if arg]
    meta = type(obj).metaObject(obj)
    index = meta.indexOfSignal(f"{name}({','.join(types)})")
    if index >= 0:
        method = meta.method(index)
        return _signal(obj, method._attr)[method._types]
    declaration = getattr(type(obj), name, None)
    return declaration.__get__(obj) if not types and isinstance(declaration, C.pyqtSignal) else None
