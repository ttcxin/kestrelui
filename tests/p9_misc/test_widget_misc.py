"""Synchronous directory operations and public style dispatch."""

import sys
from pathlib import Path

import pytest

from kestrelui.QtCore import QDir, QModelIndex, QPersistentModelIndex, QPoint, QRect, QVariant, Qt
from kestrelui.QtWidgets import (
    QLabel, QDirModel, QMacCocoaViewContainer, QProxyStyle, QPushButton, QStyle, QStyleHintReturn,
    QStyleHintReturnMask, QStyleHintReturnVariant, QStyleOption, QStyleOptionTab,
    QStyleOptionTabV4, QStyleOptionToolBox, QTabBar, QToolBox,
)
from kestrelui.test import QTest, offscreen


@pytest.mark.parametrize(("sorting", "expected"), [
    (QDir.Name, ["B.txt", "Z", "a.txt", "m.bin"]),
    (QDir.Name | QDir.IgnoreCase, ["a.txt", "B.txt", "m.bin", "Z"]),
    (QDir.Name | QDir.Reversed, ["m.bin", "a.txt", "Z", "B.txt"]),
    (QDir.DirsFirst | QDir.IgnoreCase, ["Z", "a.txt", "B.txt", "m.bin"]),
    (QDir.DirsLast | QDir.IgnoreCase, ["a.txt", "B.txt", "m.bin", "Z"]),
    (QDir.Size | QDir.DirsLast, ["m.bin", "B.txt", "a.txt", "Z"]),
])
def test_directory_model_synchronous_and_sorted(sorting, expected, tmp_path):
    with offscreen():
        for name, text in [("a.txt", "1"), ("B.txt", "22"), ("m.bin", "333")]:
            (tmp_path / name).write_text(text)
        (tmp_path / "Z").mkdir()
        model = QDirModel()
        parent = model.index(tmp_path)
        assert parent.isValid() and model.isDir(parent)
        saved_parent = QPersistentModelIndex(parent)
        model.setSorting(sorting)
        parent = QModelIndex(saved_parent)
        assert model.sorting() == sorting
        assert [model.fileName(model.index(index, 0, parent)) for index in range(model.rowCount(parent))] == expected
        assert model.filePath(model.index(tmp_path / "a.txt")) == (tmp_path / "a.txt").as_posix()
        assert model.parent(model.index(tmp_path / "a.txt")) == parent
        assert not model.index(tmp_path / "no-such-file").isValid()


@pytest.mark.parametrize("remove_dir", ["rmdir", "remove"])
def test_directory_operations_and_rescan(remove_dir, tmp_path):
    with offscreen():
        model = QDirModel()
        root = model.index(tmp_path)
        assert model.rowCount(root) == 0
        child = model.mkdir(root, "new")
        assert child.isValid() and model.isDir(child)
        assert not model.mkdir(root, "new").isValid()
        assert not model.mkdir(root, "../escape").isValid()
        filename = tmp_path / "new" / "item.txt"
        filename.write_text("original")
        child_index = model.index(filename)
        assert child_index.isValid() and not model.isDir(child_index)
        assert not getattr(model, remove_dir)(child)
        assert not model.rmdir(child_index)
        assert model.remove(child_index) and not filename.exists()
        assert getattr(model, remove_dir)(child)
        assert not Path(model.filePath(child)).exists()
        (tmp_path / "fresh.log").write_text("fresh")
        model.refresh(root)
        assert model.index(tmp_path / "fresh.log").isValid()
        assert not model.remove(QModelIndex())


def test_filtered_directory_can_be_reloaded_without_events(tmp_path):
    for name in ("a.txt", "b.csv", ".hidden"):
        (tmp_path / name).touch()
    (tmp_path / "sub").mkdir()
    with offscreen():
        model = QDirModel()
        model.setFilter(QDir.Files | QDir.AllDirs | QDir.NoDotAndDotDot)
        model.setNameFilters(["*.txt"])
        root = model.index(tmp_path)
        assert model.rowCount(root) == 2 and model.fileName(model.index(1, 0, root)) == "a.txt"
        model.setNameFilters(["*.csv"])
        root = model.index(tmp_path)
        assert model.rowCount(root) == 2 and model.fileName(model.index(1, 0, root)) == "b.csv"


@pytest.mark.parametrize("rect", [QRect(0, 0, 40, 21), QRect(22, 7, 50, 32), QRect(-8, 3, 21, 12)])
@pytest.mark.parametrize("hint", [QStyle.SH_ToolTip_Mask, QStyle.SH_RubberBand_Mask, QStyle.SH_WindowFrame_Mask])
def test_public_mask_results(hint, rect):
    with offscreen() as app:
        option = QStyleOption()
        option.rect = rect
        result = QStyleHintReturnMask()
        assert result.type == QStyleHintReturn.SH_Mask
        assert app.style().styleHint(hint, option, None, result) == 1
        assert result.region.boundingRect() == rect and result.region.contains(rect.center())
        assert result.region.contains(rect.topLeft()) == (hint != QStyle.SH_ToolTip_Mask)
        assert app.style().styleHint(hint, option, None, QStyleHintReturn()) == 0


@pytest.mark.parametrize("ratio", [1, 2])
def test_toolbox_passes_public_option_and_changes_selected_page_with_input(ratio):
    seen = []

    class SpyStyle(QProxyStyle):
        def drawControl(self, element, option, painter, widget=None):
            if element == QStyle.CE_ToolBoxTab:
                assert isinstance(option, QStyleOptionToolBox)
                seen.append((option.text, option.position, option.selectedPosition,
                             bool(option.state & QStyle.State_Selected)))
            super().drawControl(element, option, painter, widget)

    with offscreen(ratio) as app:
        app.setStyle(SpyStyle("Kestrel"))
        box = QToolBox()
        box.addItem(QLabel("First page"), "First")
        box.addItem(QLabel("Second page"), "Second")
        box.resize(180, 160)
        box.show()
        app.processEvents()
        image = box.grab()
        assert image.width() == 180 * ratio
        option = QStyleOptionToolBox
        assert ("First", option.Beginning, option.NotAdjacent, True) in seen
        assert ("Second", option.End, option.PreviousIsSelected, False) in seen
        seen.clear()
        header, = [button for button in box.findChildren(QPushButton) if button.text() == "Second"]
        QTest.mouseClick(header, Qt.LeftButton, pos=QPoint(45, 20))
        app.processEvents()
        box.grab()
        assert box.currentIndex() == 1
        assert ("First", option.Beginning, option.NextIsSelected, False) in seen
        assert ("Second", option.End, option.NotAdjacent, True) in seen


def test_style_tab_alias_and_native_variant_payload():
    with offscreen():
        assert QStyleOptionTabV4 is QStyleOptionTab
        bar = QTabBar()
        bar.addTab("First")
        bar.addTab("Second")
        option = QStyleOptionTabV4()
        assert option.tabIndex == -1
        bar.initStyleOption(option, 1)
        assert option.tabIndex == 1 and option.text == "Second"
        result = QStyleHintReturnVariant()
        result.variant = QVariant({"open": QVariant(True)})
        assert result.variant == {"open": True} and result.type == QStyleHintReturn.SH_Variant


@pytest.mark.skipif(sys.platform == "darwin", reason="off-platform behavior")
def test_mac_container_requires_macos():
    with pytest.raises(NotImplementedError, match="macOS"):
        QMacCocoaViewContainer()
