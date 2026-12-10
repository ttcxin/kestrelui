"""Exercise print settings and picture preview through the offscreen widget kernel."""

import pytest

from kestrelui import QtPrintSupport
from kestrelui.QtCore import QPoint, QRectF, QTimer, Qt
from kestrelui.QtGui import QColor, QPageLayout, QPainter, QTextDocument, kestrelDarkPalette, kestrelLightPalette
from kestrelui.QtPrintSupport import QPageSetupDialog, QPrintDialog, QPrinter, QPrintPreviewDialog, QPrintPreviewWidget
from kestrelui.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
    QGraphicsScene, QGraphicsView, QLabel, QLineEdit, QPlainTextEdit, QSpinBox, QTextEdit,
    QToolButton, QWidget,
)
from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QSignalSpy, QTest, offscreen

from .test_printer import media_boxes, put_command


def _combo(dialog, name, direction, steps=1):
    combo = dialog.findChild(QComboBox, name)
    QTest.mouseClick(combo)
    for _ in range(steps):
        QTest.keyClick(combo, direction)
    QTest.keyClick(combo, Qt.Key_Return)
    return combo


def _spin(dialog, name):
    return dialog.findChild(QSpinBox, name)


def _step_up(dialog, name, count=1):
    spin = _spin(dialog, name)
    QTest.mouseClick(spin, pos=QPoint(12, spin.height() // 2))
    for _ in range(count):
        QTest.keyClick(spin, Qt.Key_Up)


def _button(dialog, role):
    return dialog.findChild(QDialogButtonBox, "buttonBox").button(role)


def _printer_settings(printer):
    return (printer.outputFileName(), printer.outputFormat(), printer.printerName(), printer.copyCount(),
            printer.collateCopies(), printer.fromPage(), printer.toPage(), printer.printRange(),
            printer.pageLayout(), printer.colorMode(), printer.duplex())


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("use_exec", [False, True])
@pytest.mark.parametrize("accept", [False, True])
def test_print_dialog_choices_and_signals(monkeypatch, tmp_path, dpr, use_exec, accept):
    monkeypatch.setenv("PATH", str(tmp_path))
    put_command(tmp_path, "lp", "exit 0\n")
    put_command(tmp_path, "lpstat", "printf 'printer workshop is idle.\nsystem default destination: workshop\n'\n")
    with offscreen(dpr) as app:
        printer = QPrinter()
        initial = _printer_settings(printer)
        dialog = QPrintDialog(printer)
        signals = []
        dialog.accepted[QPrinter].connect(lambda value: signals.append(("printer", value)))
        dialog.accepted[()].connect(lambda: signals.append(("plain",)))
        QDialog.accepted.__get__(dialog).connect(lambda: signals.append(("base",)))
        dialog.finished.connect(lambda result: signals.append(("finished", result)))
        actual_save = QFileDialog.getSaveFileName

        def save(parent, *args):
            def choose():
                picker = app.activeModalWidget()
                assert isinstance(picker, QFileDialog)
                assert QTest.qWaitForWindowActive(picker, 500)
                picker.setDirectory(str(tmp_path))
                filename = picker.findChild(QLineEdit, "fileNameEdit")
                QTest.mouseClick(filename)
                QTest.keyClick(filename, Qt.Key_A, Qt.ControlModifier)
                QTest.keyClicks(filename, "job")
                QTest.mouseClick(picker.findChild(QDialogButtonBox, "buttonBox").button(QDialogButtonBox.Save))
            QTimer.singleShot(0, choose)
            timer = QTimer(dialog)
            timer.setSingleShot(True)
            timer.timeout.connect(lambda: app.activeModalWidget().reject()
                                  if isinstance(app.activeModalWidget(), QFileDialog) else None)
            timer.start(1500)
            try:
                return actual_save(parent, *args)
            finally:
                timer.stop()

        monkeypatch.setattr(QFileDialog, "getSaveFileName", save)

        def configure():
            assert QTest.qWaitForWindowActive(dialog, 500)
            assert _combo(dialog, "printerCombo", Qt.Key_End).currentText() == "Save as PDF"
            _step_up(dialog, "copiesSpin")
            QTest.mouseClick(dialog.findChild(QCheckBox, "collateCheck"))
            assert _combo(dialog, "rangeCombo", Qt.Key_Down).currentData() == QPrinter.PageRange
            _step_up(dialog, "toPageSpin", 2)
            _step_up(dialog, "fromPageSpin")
            _combo(dialog, "orientationCombo", Qt.Key_Down)
            _combo(dialog, "colorCombo", Qt.Key_Down)
            assert _printer_settings(printer) == initial
            QTest.mouseClick(_button(dialog, QDialogButtonBox.Ok if accept else QDialogButtonBox.Cancel))

        if use_exec:
            QTimer.singleShot(0, configure)
            timer = QTimer(dialog)
            timer.setSingleShot(True)
            timer.timeout.connect(dialog.reject)
            timer.start(4000)
            try:
                result = dialog.exec_()
            finally:
                timer.stop()
        else:
            dialog.open()
            app.processEvents()
            configure()
            result = dialog.result()
        if accept:
            assert result == dialog.Accepted
            assert printer.outputFileName() == str(tmp_path / "job.pdf")
            assert printer.outputFormat() == QPrinter.PdfFormat
            assert printer.copyCount() == 2 and printer.collateCopies()
            assert (printer.fromPage(), printer.toPage(), printer.printRange()) == (2, 3, QPrinter.PageRange)
            assert printer.orientation() == QPageLayout.Landscape
            assert printer.colorMode() == QPrinter.GrayScale
            assert signals == [("base",), ("plain",), ("printer", printer), ("finished", int(dialog.Accepted))]
        else:
            assert result == dialog.Rejected
            assert _printer_settings(printer) == initial
            assert signals == [("finished", int(dialog.Rejected))]
        assert not dialog.isVisible()


@pytest.mark.parametrize("theme", [kestrelLightPalette, kestrelDarkPalette])
@pytest.mark.parametrize("option", list(QPrintDialog.PrintDialogOption))
@pytest.mark.parametrize("dpr", [1, 2])
def test_dialog_option_flags_control_visibility(monkeypatch, option, dpr, theme):
    monkeypatch.setenv("PATH", "")
    with offscreen(dpr) as app:
        app.setPalette(theme())
        dialog = QPrintDialog()
        dialog.setOptions(option)
        dialog.show()
        assert dialog.options() == option
        assert dialog.testOption(option)
        assert dialog.findChild(QComboBox, "printerCombo").count() == int(option == dialog.PrintToFile)
        assert dialog.findChild(QComboBox, "pageSizeCombo").isVisible() == (option == dialog.PrintShowPageSize)
        assert dialog.findChild(QDoubleSpinBox, "leftMargin").isVisible() == (option == dialog.PrintShowPageSize)
        assert dialog.findChild(QCheckBox, "collateCheck").isVisible() == (option == dialog.PrintCollateCopies)
        range_combo = dialog.findChild(QComboBox, "rangeCombo")
        expected = {dialog.PrintPageRange: dialog.PageRange, dialog.PrintCurrentPage: dialog.CurrentPage,
                    dialog.PrintSelection: dialog.Selection}
        assert range_combo.count() == 1 + (option in expected)
        if option in expected:
            assert range_combo.itemData(1) == expected[option]
        dialog.setOption(option, False)
        assert not dialog.testOption(option)


def test_cancel_file_picker_keeps_dialog_and_open_slot(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", "")
    with offscreen() as app:
        printer = QPrinter()
        initial = _printer_settings(printer)
        dialog = QPrintDialog(printer)
        called = []
        dialog.open(called.append)
        app.processEvents()
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: ("", ""))
        QTest.mouseClick(_button(dialog, QDialogButtonBox.Ok))
        assert dialog.isVisible() and called == []
        assert _printer_settings(printer) == initial
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(tmp_path / "ok.pdf"), ""))
        QTest.mouseClick(_button(dialog, QDialogButtonBox.Ok))
        assert called == [printer]
        dialog.open()
        QTest.mouseClick(_button(dialog, QDialogButtonBox.Ok))
        assert called == [printer]


def test_print_range_bounds_and_validation(monkeypatch):
    monkeypatch.setenv("PATH", "")
    with offscreen():
        printer = QPrinter()
        dialog = QPrintDialog(printer)
        dialog.setMinMax(2, 5)
        dialog.setFromTo(3, 4)
        assert (dialog.minPage(), dialog.maxPage(), dialog.fromPage(), dialog.toPage()) == (2, 5, 3, 4)
        assert printer.fromPage() == printer.toPage() == 0
        dialog.show()
        _spin(dialog, "fromPageSpin").setValue(5)
        assert not _button(dialog, QDialogButtonBox.Ok).isEnabled()
        _spin(dialog, "toPageSpin").setValue(5)
        assert _button(dialog, QDialogButtonBox.Ok).isEnabled()


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("accept", [False, True])
def test_page_setup_live_preview_and_commit(monkeypatch, dpr, accept):
    monkeypatch.setenv("PATH", "")
    with offscreen(dpr) as app:
        printer = QPrinter()
        initial = printer.pageLayout()
        dialog = QPageSetupDialog(printer)
        dialog.open()
        app.processEvents()
        preview = dialog.findChild(QWidget, "pageSetupPreview")
        before = preview.grab().toImage()
        _combo(dialog, "orientationCombo", Qt.Key_Down)
        margin = dialog.findChild(QDoubleSpinBox, "leftMargin")
        margin.setValue(22)
        assert before != preview.grab().toImage()
        assert printer.pageLayout() == initial
        QTest.mouseClick(_button(dialog, QDialogButtonBox.Ok if accept else QDialogButtonBox.Cancel))
        if accept:
            assert printer.orientation() == QPageLayout.Landscape
            assert printer.getPageMargins(QPrinter.Millimeter)[0] == pytest.approx(22)
        else:
            assert printer.pageLayout() == initial


def _colored_pages(printer, count=4):
    with QPainter(printer) as painter:
        for index in range(count):
            if index:
                printer.newPage()
            painter.fillRect(QRectF(10, 10, printer.width() - 20, 64), [Qt.red, Qt.blue, Qt.green, Qt.yellow][index])
            painter.drawText(20, 110, f"Page {index + 1}")


@pytest.mark.parametrize("view_mode", list(QPrintPreviewWidget.ViewMode))
@pytest.mark.parametrize("zoom_mode", list(QPrintPreviewWidget.ZoomMode))
@pytest.mark.parametrize("theme,dark", [(kestrelLightPalette, False), (kestrelDarkPalette, True)])
@pytest.mark.parametrize("dpr", [1, 2])
def test_picture_preview_geometry_and_pixels(monkeypatch, view_mode, zoom_mode, theme, dark, dpr):
    monkeypatch.setenv("PATH", "")
    with offscreen(dpr) as app:
        app.setPalette(theme())
        printer = QPrinter()
        widget = QPrintPreviewWidget(printer)
        widget.paintRequested.connect(_colored_pages)
        spy = QSignalSpy(widget.previewChanged)
        widget.resize(620, 440)
        widget.setViewMode(view_mode)
        if zoom_mode == widget.CustomZoom:
            widget.setZoomFactor(.15)
        else:
            widget.setZoomMode(zoom_mode)
        widget.show()
        app.processEvents()
        assert widget.pageCount() == 4 and widget.currentPage() == 1
        assert widget.zoomMode() == zoom_mode and widget.viewMode() == view_mode
        area = widget.findChild(QWidget, "printPreviewViewport")
        image = area.grab().toImage()
        background = app.palette().color(app.palette().Window).darker(108)
        assert image.pixelColor(0, 0).rgba() == background.rgba()
        row = widget._area._rows[0]
        assert len(row) == int(view_mode) + 1
        for rect in row:
            assert image.pixelColor(rect.x() * dpr, rect.y() * dpr).rgba() == tokenColor("divider", dark).rgba()
            assert image.pixelColor((rect.x() + 4) * dpr, (rect.y() + 3) * dpr).rgba() == QColor(Qt.white).rgba()
        for first, second in zip(row, row[1:]):
            assert second.x() - first.right() - 1 == 24
            assert image.pixelColor((first.right() + 5) * dpr, (first.y() + 4) * dpr).rgba() == background.rgba()
        for index, rect in enumerate(row):
            color = [Qt.red, Qt.blue, Qt.green][index]
            y = rect.y() + round(rect.height() * .05)
            assert image.pixelColor(rect.center().x() * dpr, y * dpr).rgba() == QColor(color).rgba()
        first_zoom = widget.zoomFactor()
        widget.resize(780, 440)
        app.processEvents()
        if zoom_mode == widget.FitToWidth:
            assert widget.zoomFactor() > first_zoom
        if zoom_mode == widget.CustomZoom:
            assert widget.zoomFactor() == first_zoom
        widget.setCurrentPage(4)
        assert widget.currentPage() == 4
        assert len(spy) >= 2
        widget.setCurrentPage(99)
        assert widget.currentPage() == 4


@pytest.mark.parametrize("dpr", [1, 2])
def test_preview_toolbar_navigation_and_real_print(monkeypatch, tmp_path, dpr):
    monkeypatch.setenv("PATH", "")
    with offscreen(dpr) as app:
        printer = QPrinter()
        path = tmp_path / "preview.pdf"
        printer.setOutputFileName(path)
        dialog = QPrintPreviewDialog(printer)
        preview = dialog.findChild(QPrintPreviewWidget)
        spy = QSignalSpy(dialog.paintRequested)
        document = QTextDocument("\n".join(f"Line {i}" for i in range(160)))
        dialog.paintRequested.connect(document.print_)
        dialog.open()
        app.processEvents()
        assert preview.pageCount() == 3
        click = lambda name: QTest.mouseClick(dialog.findChild(QToolButton, name))
        click("nextPage")
        assert preview.currentPage() == 2 and _spin(dialog, "pageSpin").value() == 2
        click("lastPage")
        assert preview.currentPage() == 3 and _spin(dialog, "pageSpin").value() == 3
        assert not dialog.findChild(QToolButton, "nextPage").isEnabled()
        click("firstPage")
        assert preview.currentPage() == 1
        click("facingPages")
        assert preview.viewMode() == preview.FacingPagesView
        click("fitWidth")
        assert preview.zoomMode() == preview.FitToWidth
        old = preview.zoomFactor()
        click("zoomIn")
        assert preview.zoomMode() == preview.CustomZoom and preview.zoomFactor() > old
        assert spy[0][0] is not printer and isinstance(spy[0][0], QPrinter)
        assert not path.exists()
        preview.print_()
        assert spy[-1] == [printer]
        assert media_boxes(path) == [(595, 842)] * 3
        printer.setPrintRange(printer.CurrentPage)
        preview.setCurrentPage(3)
        preview.print_()
        assert media_boxes(path) == [(595, 842)]
        assert printer.printRange() == printer.CurrentPage
        assert printer._preview_page == 0


@pytest.mark.parametrize("target", ["scene", "view", "widget"])
@pytest.mark.parametrize("active", [False, True])
@pytest.mark.parametrize("orientation", list(QPageLayout.Orientation))
def test_render_to_printer(monkeypatch, tmp_path, target, active, orientation):
    monkeypatch.setenv("PATH", "")
    with offscreen():
        printer = QPrinter()
        path = tmp_path / "rendered.pdf"
        printer.setOutputFileName(path)
        printer.setPageOrientation(orientation)
        scene = QGraphicsScene(0, 0, 160, 100)
        scene.addSimpleText("Printable scene label")
        view = QGraphicsView(scene)
        view.resize(180, 120)
        view.show()
        widget = QLabel("Printable widget label")
        widget.resize(180, 40)
        selected = {"scene": scene, "view": view, "widget": widget}[target]
        if active:
            with QPainter(printer) as painter:
                selected.render(painter)
                assert printer.newPage()
                selected.render(painter)
        else:
            selected.render(printer)
        dimensions = (595, 842) if orientation == QPageLayout.Portrait else (842, 595)
        assert media_boxes(path) == [dimensions] * (2 if active else 1)
        assert b"/ToUnicode" in path.read_bytes()


@pytest.mark.parametrize("editor_cls", [QPlainTextEdit, QTextEdit])
@pytest.mark.parametrize("mode", [QPrinter.AllPages, QPrinter.Selection, QPrinter.CurrentPage])
def test_text_editors_print_with_range_without_changing_live_state(monkeypatch, tmp_path, editor_cls, mode):
    monkeypatch.setenv("PATH", "")
    with offscreen():
        printer = QPrinter()
        path = tmp_path / "editor.pdf"
        printer.setOutputFileName(path)
        printer.setPrintRange(mode)
        editor = editor_cls()
        editor.setPlainText("\n".join(f"Line {i}" for i in range(160)))
        cursor = editor.textCursor()
        cursor.setPosition(850)
        cursor.setPosition(872, cursor.KeepAnchor)
        editor.setTextCursor(cursor)
        original = editor.toPlainText(), editor.document().textWidth()
        editor.print_(printer)
        assert media_boxes(path) == [(595, 842)] * (3 if mode == QPrinter.AllPages else 1)
        assert (editor.toPlainText(), editor.document().textWidth()) == original
        assert (editor.textCursor().selectionStart(), editor.textCursor().selectionEnd()) == (850, 872)


def test_editor_print_range_repeats_table_headers_with_paper_ink(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", "")
    with offscreen() as app:
        app.setPalette(kestrelDarkPalette())
        printer = QPrinter()
        printer.setPaperSize(QPrinter.A5)
        printer.setFromTo(2, 3)
        printer.setCopyCount(2)
        printer.setCollateCopies(True)
        path = tmp_path / "table.pdf"
        printer.setOutputFileName(path)
        editor = QTextEdit()
        editor.setHtml("<table cellpadding='2'><thead><tr><th>Header</th></tr></thead><tbody>"
                       + "".join(f"<tr><td>Body {i}</td></tr>" for i in range(160)) + "</tbody></table>")
        document = editor.document()
        layout = document.documentLayout()
        original = document.pageSize(), document.textWidth()
        drawn = {}
        draw = layout._draw_placement

        def record(painter, placement, ink, context):
            page = int(context.clip.top() / printer.height()) + 1
            drawn.setdefault(page, []).append((placement.geometry.engine.text, ink))
            draw(painter, placement, ink, context)

        monkeypatch.setattr(layout, "_draw_placement", record)
        editor.print_(printer)
        assert media_boxes(path) == [(420, 595)] * 2
        assert set(drawn) == {2, 3}
        assert (document.pageSize(), document.textWidth()) == original
        black = QColor(Qt.black).rgba()
        for rows in drawn.values():
            assert rows.count(("Header", black)) == 1
            assert any(text.startswith("Body ") for text, _ in rows)
            assert all(ink == black for _, ink in rows)


@pytest.mark.parametrize("name", QtPrintSupport.__all__)
def test_print_public_module_exports_layer_classes(name):
    from kestrelui import gui, widgets

    public = getattr(QtPrintSupport, name)
    assert getattr(gui if name.startswith("QPrinter") else widgets, name) is public
    assert public.__doc__


def test_port_scanner_rewrites_print_support_and_keeps_missing_names(tmp_path, capsys):
    from kestrelui.port import main

    script = tmp_path / "print_job.py"
    script.write_text("from PyQt5 import QtPrintSupport as P\nfrom PyQt5.QtPrintSupport import QPrinter\n"
                      "P.QPrintDialog()\nP.QPrintEngine()\n", encoding="utf-8")
    main([str(script)])
    output = capsys.readouterr().out
    assert "from kestrelui import QtPrintSupport as P" in output
    assert "from kestrelui.QtPrintSupport import QPrinter" in output
    assert "PyQt5.QtPrintSupport.QPrintEngine" in output
    assert "PyQt5.QtPrintSupport.QPrintDialog" not in output
