"""Exercise model ownership and original binary translation records."""

from struct import pack

import pytest

from kestrelui.QtCore import QAbstractItemModel, QModelIndex, QObject, QThread, QTranslator, Qt
from kestrelui.sip import delete, isdeleted


class Hierarchy(QAbstractItemModel):
    """Use the model parent virtual with its required index argument."""

    def parent(self, index):
        return QModelIndex()


def test_model_parent_override_does_not_intercept_qobject_ownership():
    owner = QObject()
    second = QObject()
    model = Hierarchy(owner)
    assert QObject.parent(model) is owner
    model.setParent(second)
    assert owner.children() == []
    assert second.children() == [model]
    delete(second)
    assert isdeleted(model)
    delete(owner)


def test_model_parent_override_does_not_intercept_thread_migration():
    thread = QThread()
    model = Hierarchy()
    original = model.thread()
    model.moveToThread(thread)
    assert model.thread() is thread
    assert original is not thread
    thread.started.connect(model.deleteLater)
    thread.started.connect(thread.quit, Qt.DirectConnection)
    thread.start()
    assert thread.wait(1000)
    assert isdeleted(model)
    delete(thread)


def record(tag, payload):
    return pack(">BI", tag, len(payload)) + payload


@pytest.mark.parametrize("disambiguation", ["", "animal", "transport"])
@pytest.mark.parametrize("translation", ["Hase", "Elch 🫎"])
def test_qm_load_decodes_utf16_and_preserves_disambiguation(tmp_path, disambiguation, translation):
    catalog = tmp_path / "labels_de.qm"
    message = (record(3, translation.encode("utf-16-be")) + record(6, b"hare") + record(7, b"Labels")
               + record(8, disambiguation.encode()) + b"\x01")
    magic = bytes.fromhex("3cb86418caef9c95cd211cbf60a1bddd")
    catalog.write_bytes(magic + record(0x42, pack(">II", 0x6E885, 0)) + record(0x69, message))
    translator = QTranslator()
    assert translator.load(str(catalog))
    assert translator.language() == "de"
    assert translator.translate("Labels", "hare", disambiguation) == translation
    assert translator.translate("Other", "hare", disambiguation) == ""
    assert translator.translate("Labels", "wrong", disambiguation) == ""
    catalog.write_bytes(catalog.read_bytes()[:-2])
    assert not translator.load(str(catalog))
    assert translator.isEmpty()
