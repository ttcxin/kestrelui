"""Designer integration with input, focus, translations, and promoted widgets."""

from io import StringIO
from pathlib import Path
import subprocess
import sys

import pytest

from kestrelui import QtCore as C, QtGui as G, QtWidgets as W, port, uic
from kestrelui.platform.base import WindowEvent, WindowEventKind
from kestrelui.test import QSignalSpy, QTest, grabWindow

from .conftest import CORPUS, compiled


def _xml(content, metadata="", cls="QWidget", name="Form"):
    return StringIO(f'<ui version="4.0"><class>{name}</class>'
                    f'<widget class="{cls}" name="{name}">{content}</widget>{metadata}</ui>')


def _show(root):
    type(root).show(root)
    assert QTest.qWaitForWindowExposed(root, 500)


@pytest.mark.parametrize("decorator", [None, C.pyqtSlot(), C.pyqtSlot(bool)], ids=["plain", "zero", "bool"])
def test_connect_slots_by_name_from_qtest(app, decorator):
    class Form(W.QWidget):
        def __init__(self):
            super().__init__()
            self.calls = 0

    def clicked(self, *args):
        self.calls += 1

    Form.on_okButton_clicked = decorator(clicked) if decorator else clicked
    form = Form()
    assert uic.loadUi(CORPUS / "25_input_workflow.ui", form) is form
    _show(form)
    QTest.mouseClick(form.okButton)
    assert form.calls == 1


@pytest.mark.parametrize("slot_type", [int, str])
def test_explicit_connection_uses_named_overload(app, slot_type):
    class Form(W.QWidget):
        @C.pyqtSlot(slot_type)
        def receive(self, value):
            self.value = value

    signature = "int" if slot_type is int else "QString"
    root = Form()
    source = _xml('<layout class="QVBoxLayout" name="outer"><item>'
                  '<widget class="QComboBox" name="picker">'
                  '<item><property name="text"><string>Blue</string></property></item>'
                  '<item><property name="text"><string>Green</string></property></item>'
                  '</widget></item></layout>',
                  f'<connections><connection><sender>picker</sender><signal>activated({signature})</signal>'
                  '<receiver>Form</receiver><slot>receive(' + signature + ')</slot></connection></connections>')
    uic.loadUi(source, root)
    _show(root)
    root.picker.setFocus()
    QTest.keyClick(root.picker, C.Qt.Key_Down)
    assert root.value == (1 if slot_type is int else "Green")


def test_dialog_button_box_explicit_connection(setup_form):
    dialog, form = setup_form(CORPUS / "03_confirmation_dialog.ui")
    accepted = QSignalSpy(dialog.accepted)
    _show(dialog)
    QTest.mouseClick(form.buttons.button(W.QDialogButtonBox.Ok))
    assert len(accepted) == 1
    assert dialog.result() == W.QDialog.Accepted


def test_buddy_and_tab_order(setup_form):
    root, form = setup_form(CORPUS / "25_input_workflow.ui")
    _show(root)
    form.noteEdit.setFocus()
    assert W.QApplication.focusWidget() is form.noteEdit
    QTest.keyClick(root, C.Qt.Key_N, C.Qt.AltModifier)
    assert W.QApplication.focusWidget() is form.nameEdit
    QTest.keyClick(form.nameEdit, C.Qt.Key_Tab)
    assert W.QApplication.focusWidget() is form.tagEdit
    QTest.keyClick(form.tagEdit, C.Qt.Key_Tab)
    assert W.QApplication.focusWidget() is form.noteEdit


@pytest.mark.parametrize("trigger", ["button", "application", "platform"])
@pytest.mark.parametrize("kind", ["loadUi", "mixedForm"])
def test_public_method_names_can_be_designer_attributes(app, trigger, kind):
    source = CORPUS / "31_method_names.ui"

    class PaintCounter(W.QWidget):
        def __init__(self):
            super().__init__()
            self.paints = 0

        def paintEvent(self, event):
            self.paints += 1
            super().paintEvent(event)

    if kind == "mixedForm":
        Form, _ = uic.loadUiType(source)

        class Window(PaintCounter, Form):
            pass

        root = Window()
        root.setupUi(root)
    else:
        root = uic.loadUi(source, PaintCounter())
    assert type(root.scroll) is W.QLabel
    assert type(root.close) is W.QPushButton
    assert type(root.show) is W.QLabel
    assert type(root.update) is W.QLabel
    assert root.layout is W.QWidget.layout(root)
    root.resize(260, 180)
    root.showNormal()
    assert QTest.qWaitForWindowExposed(root, 500)
    assert root.scroll.geometry().bottom() < root.close.geometry().top()
    assert not grabWindow(root).isNull()
    previous = root.paints
    W.QWidget.update(root)
    app.processEvents()
    assert root.paints > previous
    child = W.QLabel("Added later")
    root.layout.addWidget(child)
    app.processEvents()
    assert child.isVisible()
    other = W.QWidget()
    child.setParent(other)
    assert root.layout.indexOf(child) == -1
    if trigger == "button":
        QTest.mouseClick(root.close)
    elif trigger == "application":
        app.closeAllWindows()
    else:
        app._platform.inject(WindowEvent(root.winId(), WindowEventKind.CLOSE_REQUESTED))
        app.processEvents()
    assert not root.isVisible()


def test_dialog_open_with_show_update_and_close_attributes(app):
    source = (CORPUS / "31_method_names.ui").read_text().replace('class="QWidget"', 'class="QDialog"', 1)
    root = uic.loadUi(StringIO(source))
    root.open()
    assert QTest.qWaitForWindowExposed(root, 500)
    assert root.show.isVisible() and root.update.isVisible()
    QTest.mouseClick(root.close)
    assert not root.isVisible()


def test_retranslate_uses_context_disambiguation_and_preserves_notr(app, monkeypatch):
    source = CORPUS / "16_translation.ui"
    form_type, base = uic.loadUiType(source)
    widget, form = base(), form_type()
    form.setupUi(widget)
    assert form.warehouse.text() == "Stock"
    calls = []

    def translate(context, value, comment=None):
        calls.append((context, value, comment))
        return {"Stock": "Stocks", "Inventory": "Inventaire"}[value]

    monkeypatch.setattr(C.QCoreApplication, "translate", staticmethod(translate))
    form.retranslateUi(widget)
    assert widget.windowTitle() == "Inventaire"
    assert form.warehouse.text() == "Stocks"
    assert form.identifier.text() == "SKU-0001"
    assert calls == [("Translation", "Inventory", "window"), ("Translation", "Stock", "warehouse")]
    direct = uic.loadUi(source)
    assert direct.warehouse.text() == "Stocks"


def test_stringlist_comment_and_notr(app, monkeypatch):
    monkeypatch.setattr(C.QCoreApplication, "translate", staticmethod(
        lambda context, value, comment=None: f"{context}:{comment}:{value}"))
    root = uic.loadUi(_xml('<property name="tags" stdset="0">'
                           '<stringlist comment="all"><string>A</string>'
                           '<string comment="second">B</string><string notr="1">C</string>'
                           '</stringlist></property>'))
    assert root.property("tags") == ["Form:all:A", "Form:second:B", "C"]


def test_promoted_header_dotted_and_slash_paths(tmp_path, monkeypatch, app):
    package = tmp_path / "designer_custom"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "controls.py").write_text(
        "from kestrelui.QtWidgets import QLabel\nclass PromotedLabel(QLabel):\n    pass\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    for header in ("designer_custom/controls.h", "designer_custom.controls"):
        source = _xml('<widget class="PromotedLabel" name="badge"/>',
                      '<customwidgets><customwidget><class>PromotedLabel</class><extends>QLabel</extends>'
                      f'<header>{header}</header></customwidget></customwidgets>')
        assert type(uic.loadUi(source).badge).__name__ == "PromotedLabel"


def test_container_add_page_method(setup_form):
    widget, form = setup_form(CORPUS / "12_promoted_container.ui")
    assert widget.pages == [form.introPage, form.finishPage]


@pytest.mark.parametrize("klass,hint", [("QMadeUpControl", "customwidgets"),
                                      ("QWebEngineView", "QTextBrowser")])
def test_unavailable_widget_errors(app, klass, hint):
    with pytest.raises(TypeError, match=rf"{klass}.*{hint}"):
        uic.loadUi(_xml(f'<widget class="{klass}" name="unavailable"/>'))


def test_missing_promoted_module_names_module_and_class(app):
    source = _xml('<widget class="WidgetFromPlugin" name="plugin"/>',
                  '<customwidgets><customwidget><class>WidgetFromPlugin</class><extends>QLabel</extends>'
                  '<header>missing_plugin/widgets.h</header></customwidget></customwidgets>')
    with pytest.raises(ImportError, match=r"WidgetFromPlugin.*missing_plugin.widgets"):
        uic.loadUi(source)


def test_unknown_property_warning_once_and_dynamic_property(app, caplog):
    source = '<property name="undocumentedDesignerProperty"><string>ignored</string></property>'
    for _ in range(2):
        root = uic.loadUi(_xml(source + '<property name="applicationKey" stdset="0"><number>14</number></property>'))
        assert root.property("undocumentedDesignerProperty") is None
        assert root.property("applicationKey") == 14
    assert caplog.text.count("undocumentedDesignerProperty") == 1


def test_default_layout_and_layout_function_hooks(app):
    class Form(W.QWidget):
        def spacingFromSettings(self):
            return 13

    source = _xml('<layout class="QVBoxLayout" name="designLayout"/>',
                  '<layoutdefault spacing="8" margin="15"/><layoutfunction spacing="spacingFromSettings"/>')
    widget = uic.loadUi(source, Form())
    assert widget.designLayout.spacing() == 13
    assert widget.designLayout.getContentsMargins() == (15, 15, 15, 15)


def test_tab_and_toolbox_attributes(setup_form):
    _, form = setup_form(CORPUS / "06_settings_tabs.ui")
    assert form.sections.currentIndex() == 1
    assert form.sections.tabText(0) == "General"
    assert form.sections.tabToolTip(0) == "Application settings"
    _, form = setup_form(CORPUS / "17_toolbox.ui")
    assert form.tools.currentIndex() == 1
    assert form.tools.itemText(0) == "Brushes"
    assert form.tools.itemToolTip(0) == "Drawing tools"


def test_menu_and_toolbar_installation(setup_form):
    root, form = setup_form(CORPUS / "01_menu_window.ui")
    assert root.centralWidget() is form.workspace
    assert form.fileMenu.actions()[0] is form.actionOpen
    assert form.fileMenu.actions()[1].isSeparator()
    assert form.fileMenu.actions()[2] is form.recentMenu.menuAction()
    assert form.actionOpen.shortcut().toString() == "Ctrl+O"
    root, form = setup_form(CORPUS / "02_tool_dock_window.ui")
    assert root.toolBarArea(form.editingBar) == C.Qt.TopToolBarArea
    assert root.toolBarBreak(form.formattingBar)
    assert root.dockWidgetArea(form.inspector) == C.Qt.RightDockWidgetArea
    assert form.inspector.widget() is form.dockContents
    _, form = setup_form(CORPUS / "20_actions.ui")
    assert form.viewMenu.actions() == form.viewMode.actions()
    assert form.viewMode.checkedAction() is form.dayMode


def test_item_and_header_roles(setup_form):
    _, form = setup_form(CORPUS / "08_list.ui")
    assert form.queue.currentRow() == 1
    assert form.queue.item(0).checkState() == C.Qt.Checked
    assert form.queue.item(0).flags() == C.Qt.ItemIsEnabled | C.Qt.ItemIsUserCheckable
    _, form = setup_form(CORPUS / "09_tree.ui")
    assert form.catalog.headerItem().text(1) == "Type"
    assert form.catalog.header().defaultSectionSize() == 135
    assert not form.catalog.header().stretchLastSection()
    assert form.catalog.topLevelItem(0).child(0).text(1) == "Part"
    _, form = setup_form(CORPUS / "10_table.ui")
    assert form.matrix.horizontalHeaderItem(0).text() == "Item"
    assert form.matrix.verticalHeaderItem(1).text() == "Tomorrow"
    assert form.matrix.item(0, 1).data(C.Qt.TextAlignmentRole) == C.Qt.AlignRight | C.Qt.AlignVCenter
    _, form = setup_form(CORPUS / "24_combo_icons.ui")
    assert form.kind.currentText() == "Folders"
    assert form.kind.itemData(2, C.Qt.ToolTipRole) == "Only folders"


def test_compile_dir_recurse_and_output_map(tmp_path):
    root = tmp_path / "ui"
    nested = root / "nested"
    nested.mkdir(parents=True)
    for directory in (root, nested):
        (directory / "view.ui").write_text(_xml("").getvalue())
    uic.compileUiDir(root)
    assert (root / "view.py").is_file()
    assert not (nested / "view.py").exists()
    uic.compileUiDir(root, recurse=True, map=lambda path, name: (Path(path) / "compiled", "ui_" + name))
    assert (root / "compiled/ui_view.py").is_file()
    assert (nested / "compiled/ui_view.py").is_file()


def test_cli_alias_and_execute_generation(tmp_path):
    source = CORPUS / "01_menu_window.ui"
    target = tmp_path / "compiled.py"
    run = subprocess.run([sys.executable, "-m", "kestrelui.uic", str(source), "-o", str(target),
                          "-x", "--pyqt5-imports", "-i", "2"], capture_output=True, text=True, check=True)
    assert run.returncode == 0
    code = target.read_text()
    assert "from PyQt5 import QtWidgets" in code
    assert "if __name__ == '__main__':\n  app" in code
    compile(code, str(target), "exec")


def test_compiled_output_does_not_reopen_ui(tmp_path, app):
    source = tmp_path / "offline.ui"
    source.write_text(_xml('<widget class="QLabel" name="result"><property name="text">'
                           '<string>Saved in the generated file</string></property></widget>').getvalue())
    stream = StringIO()
    uic.compileUi(source, stream)
    source.unlink()
    namespace = {"__name__": "offline"}
    exec(stream.getvalue(), namespace)
    widget, form = W.QWidget(), namespace["Ui_Form"]()
    form.setupUi(widget)
    assert form.result.text() == "Saved in the generated file"


def test_port_scanner_knows_designer_module_and_members(tmp_path, capsys):
    code = tmp_path / "ported.py"
    code.write_text("from PyQt5 import uic\nfrom PyQt5.uic import loadUiType\n"
                    "uic.compileUiDir('forms')\nuic.imaginaryCompiler()\n")
    assert port.main([str(code)]) == 0
    output = capsys.readouterr().out
    assert "from kestrelui import uic" in output
    assert "from kestrelui.uic import loadUiType" in output
    assert output.split("Unsupported names:")[1].strip() == "PyQt5.uic.imaginaryCompiler"


def test_opengl_widget_form_loads_raster_placeholder(app):
    widget = uic.loadUi(_xml('<widget class="QOpenGLWidget" name="preview"/>')).preview
    assert not widget.isValid()
    assert widget.context() is None
