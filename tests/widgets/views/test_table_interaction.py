"""Drive table interactions through the offscreen input queue."""

from kestrelui.core import Qt
from kestrelui.gui import QStandardItem, QStandardItemModel
from kestrelui.test import QTest, offscreen
from kestrelui.widgets.tableview import QTableView


def test_double_click_editor_commits():
    with offscreen() as app:
        view = QTableView()
        model = QStandardItemModel(4, 3)
        model.setItem(0, 0, QStandardItem("original"))
        view.setModel(model)
        view.resize(320, 200)
        view.show()
        app.processEvents()
        index = model.index(0, 0)
        QTest.mouseDClick(view.viewport(), pos=view.visualRect(index).center())
        assert view.currentIndex() == index
        QTest.keyClicks(view, "edited")
        QTest.keyClick(view, Qt.Key_Return)
        assert index.data() == "edited"
