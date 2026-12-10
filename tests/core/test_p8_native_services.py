"""Native library, plugin, dispatcher and descriptor integration."""

from contextlib import contextmanager
import ctypes
from ctypes.util import find_library
import gc
import os
import socket
import sys
from threading import Thread, get_ident
from time import monotonic, sleep
from weakref import ref

import pytest

from kestrelui.QtCore import (
    QAbstractEventDispatcher, QAbstractNativeEventFilter, QEventLoop, QLibrary,
    QPluginLoader, QSocketNotifier, QThread, Qt,
)
from kestrelui.core import delete
from kestrelui.platform.sdl2 import _bindings as sdl
from kestrelui.test import QSignalSpy, offscreen
from kestrelui.QtWidgets import QApplication


def math_library():
    if sys.platform == "win32":
        return "msvcrt.dll", "msvcrt"
    if sys.platform == "darwin":
        return "/usr/lib/libSystem.B.dylib", "/usr/lib/libSystem.B.dylib"
    return find_library("m") or find_library("c"), "m"


@pytest.mark.parametrize("symbol", ["cos", b"cos", "sin", b"sin"])
@pytest.mark.parametrize("input_value", [0, 0.5, -1.0, 3.141592653589793])
@pytest.mark.parametrize("by_name", [False, True])
def test_library_ctypes_resolution(symbol, input_value, by_name):
    import math

    filename, short = math_library()
    if not filename:
        pytest.skip("no host math library")
    lib = QLibrary(short if by_name else filename)
    assert not lib.isLoaded()
    pointer = lib.resolve(symbol, ctypes.c_double, [ctypes.c_double])
    assert pointer is not None, lib.errorString()
    assert lib.isLoaded()
    name = symbol.decode() if isinstance(symbol, bytes) else symbol
    assert pointer(input_value) == pytest.approx(getattr(math, name)(input_value))
    assert ctypes.cast(pointer, ctypes.c_void_p).value
    assert lib.resolve("kestrelui_missing_symbol_12345") is None
    assert "kestrelui_missing_symbol" in lib.errorString()
    assert lib.unload() and not lib.isLoaded()
    assert not lib.unload()


@pytest.mark.parametrize("hint", [
    QLibrary.LoadHints(0), QLibrary.ResolveAllSymbolsHint, QLibrary.ExportExternalSymbolsHint,
    QLibrary.PreventUnloadHint, QLibrary.DeepBindHint,
    QLibrary.ResolveAllSymbolsHint | QLibrary.ExportExternalSymbolsHint,
])
def test_library_hints_and_replacement(hint):
    filename, second = math_library()
    if not filename:
        pytest.skip("no host math library")
    lib = QLibrary(filename)
    lib.setLoadHints(hint)
    assert lib.loadHints() == hint and lib.load()
    raw = lib.resolve("cos")
    assert isinstance(raw, ctypes._CFuncPtr)
    assert lib.fileName()
    lib.setFileNameAndVersion(second, None)
    assert lib.load()
    assert lib.unload()


def test_static_library_resolution_without_ctypes_prototype():
    filename, _ = math_library()
    if not filename:
        pytest.skip("no host math library")
    assert QLibrary.isLibrary(filename)
    pointer = QLibrary.resolve(filename, "cos")
    assert pointer is not None
    pointer.restype = ctypes.c_double
    pointer.argtypes = [ctypes.c_double]
    assert pointer(0) == 1.0
    assert QLibrary.resolve(filename, "nonexistent_symbol_KESTRELUI_1234") is None


@pytest.mark.parametrize("name", ["", "file.py", "directory/path", "random.so.text", "random.dll.py"])
def test_library_invalid_filename(name):
    assert not QLibrary.isLibrary(name)
    lib = QLibrary(name)
    assert not lib.load() and not lib.isLoaded()
    assert lib.errorString() != "Unknown error"


@pytest.mark.parametrize("module_filename", ["plugin.py", "plugin with spaces.py", "插件.py"])
@pytest.mark.parametrize("body,want", [
    ("return {'name': 'the plugin'}", {"name": "the plugin"}),
    ("return [1, 2, 3]", [1, 2, 3]),
    ("return None", None),
    ("return 42", 42),
])
def test_plugin_path_and_instance_cache(tmp_path, module_filename, body, want):
    path = tmp_path / module_filename
    path.write_text("def kestrel_plugin_instance():\n    " + body + "\n", encoding="utf-8")
    first = QPluginLoader(path)
    second = QPluginLoader()
    second.setFileName(path)
    assert not first.isLoaded()
    try:
        assert first.load(), first.errorString()
        assert first.instance() == want
        assert second.instance() is first.instance()
        assert second.fileName() == str(path)
        assert not first.unload() and not first.isLoaded() and second.isLoaded()
        assert second.unload() and not second.isLoaded()
        assert not second.unload()
    finally:
        delete(first)
        delete(second)


@pytest.mark.parametrize("contents,error", [
    ("raise ValueError('broken import')", "broken import"),
    ("value = 42", "kestrel_plugin_instance"),
    ("kestrel_plugin_instance = False", "kestrel_plugin_instance"),
    ("def kestrel_plugin_instance():\n    raise OSError('bad instance')", "bad instance"),
    ("def kestrel_plugin_instance(:\n    pass", "invalid syntax"),
])
def test_plugin_errors(tmp_path, contents, error):
    path = tmp_path / "broken.py"
    path.write_text(contents, encoding="utf-8")
    plugin = QPluginLoader(path)
    try:
        assert plugin.instance() is None and error in plugin.errorString()
        assert QPluginLoader.staticInstances() == []
    finally:
        delete(plugin)


def wait_for(process, condition, seconds=1):
    deadline = monotonic() + seconds
    while not condition() and monotonic() < deadline:
        process()
        sleep(0.001)
    assert condition()


@contextmanager
def socket_pair():
    left, right = socket.socketpair()
    with left, right:
        yield left, right


@contextmanager
def channels(pipe):
    if pipe:
        reader, writer = os.pipe()
        try:
            yield reader, lambda data: os.read(reader, data), lambda data: os.write(writer, data)
        finally:
            os.close(reader)
            os.close(writer)
    else:
        with socket_pair() as (left, right):
            yield left, left.recv, right.send


@pytest.mark.parametrize("pipe", [False, pytest.param(True, marks=pytest.mark.skipif(os.name == "nt", reason="POSIX pipe"))])
@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("dispatcher_api", [False, True])
def test_readiness_in_gui_thread_and_disable(pipe, enabled, dispatcher_api):
    with offscreen(), channels(pipe) as (reader, receive, send):
        notifier = QSocketNotifier(reader, QSocketNotifier.Read)
        descriptor = reader if pipe else reader.fileno()
        dispatcher = QAbstractEventDispatcher.instance()
        owner_id = get_ident()
        events = []
        notifier.activated.connect(lambda fd: (events.append((fd, get_ident(), receive(1))), notifier.setEnabled(False)))
        set_enabled = lambda value: (notifier.setEnabled(value) if not dispatcher_api else
                                    (dispatcher.registerSocketNotifier if value else dispatcher.unregisterSocketNotifier)(notifier))
        try:
            set_enabled(enabled)
            assert notifier.socket() == descriptor and notifier.type() == notifier.Read
            assert notifier.isEnabled() == enabled
            send(b"K")
            if not enabled:
                for _ in range(4):
                    dispatcher.processEvents()
                assert events == []
                set_enabled(True)
            wait_for(dispatcher.processEvents, lambda: events)
            assert events == [(descriptor, owner_id, b"K")]
            assert not notifier.isEnabled()
            send(b"Z")
            for _ in range(4):
                dispatcher.processEvents()
            assert len(events) == 1
        finally:
            delete(notifier)


@pytest.mark.parametrize("kind", [QSocketNotifier.Read, QSocketNotifier.Write])
@pytest.mark.parametrize("by_fd", [False, True])
def test_dispatcher_excludes_socket_notifications(app, kind, by_fd):
    dispatcher = QAbstractEventDispatcher.instance()
    with socket_pair() as (left, right):
        notifier = QSocketNotifier(left.fileno() if by_fd else left, kind, app)
        hits = []
        notifier.activated.connect(lambda fd: (hits.append(fd), notifier.setEnabled(False)))
        if kind == QSocketNotifier.Read:
            right.send(b"data")
        end = monotonic() + 0.015
        while monotonic() < end:
            dispatcher.processEvents(QEventLoop.ExcludeSocketNotifiers)
            assert not hits
            sleep(0.001)
        wait_for(dispatcher.processEvents, lambda: hits)
        assert hits == [left.fileno()]


def test_worker_thread_affinity_and_move(app):
    dispatcher = QAbstractEventDispatcher.instance()
    worker = QThread()
    foreign_dispatcher = QAbstractEventDispatcher.instance(worker)
    with socket_pair() as (left, right):
        notifier = QSocketNotifier(left, QSocketNotifier.Read)
        seen = []
        notifier.activated.connect(lambda fd: (seen.append((fd, get_ident())), worker.quit()),
                                   type=Qt.DirectConnection)
        notifier.moveToThread(worker)
        worker.finished.connect(notifier.deleteLater)
        worker.start()
        try:
            right.send(b"K")
            assert worker.wait(1000)
        finally:
            if worker.isRunning():
                worker.quit()
                worker.wait(1000)
        assert len(seen) == 1 and seen[0][0] == left.fileno()
        assert seen[0][1] != get_ident()
        assert dispatcher is not foreign_dispatcher


def test_socket_weak_watch_does_not_keep_notifier_alive(app):
    with socket_pair() as (left, _):
        notifier = QSocketNotifier(left, QSocketNotifier.Read)
        pointer = ref(notifier)
        del notifier
        gc.collect()
        assert pointer() is None


@pytest.mark.parametrize("command", ["wakeUp", "interrupt"])
def test_dispatcher_block_and_awake(app, command):
    dispatcher = QAbstractEventDispatcher.instance()
    assert dispatcher is QAbstractEventDispatcher.instance(QThread.currentThread())
    dispatcher.processEvents()
    trace = []
    ids = []

    def block():
        trace.append("block")
        thread = Thread(target=getattr(dispatcher, command))
        ids.append(thread)
        thread.start()

    dispatcher.aboutToBlock.connect(block)
    dispatcher.awake.connect(lambda: trace.append("awake"))
    try:
        assert not dispatcher.processEvents(QEventLoop.WaitForMoreEvents)
        assert trace == ["block", "awake"]
    finally:
        dispatcher.aboutToBlock.disconnect(block)
        dispatcher.awake.disconnect()
        for thread in ids:
            thread.join()


@pytest.mark.parametrize("as_tuple", [True, False])
@pytest.mark.parametrize("through_app", [True, False])
def test_native_filter_sdl_pointer_install_order_and_consumption(as_tuple, through_app):
    try:
        app = QApplication([], platform=None)
    except RuntimeError as error:
        pytest.skip(f"SDL offscreen unavailable: {error}")
    dispatcher = QAbstractEventDispatcher.instance()
    seen = []

    class Filter(QAbstractNativeEventFilter):
        def __init__(self, label, accepts):
            self.label, self.accepts = label, accepts

        def nativeEventFilter(self, eventType, message):
            assert eventType == b"sdl2" and isinstance(message, int)
            native = sdl.SDL_Event.from_address(message)
            if native.type == sdl.SDL_QUIT:
                seen.append(self.label)
                return (self.accepts, 0) if as_tuple else self.accepts
            return False

    last, first = Filter("last", False), Filter("first", True)
    platform = app._platform
    install_on = app if through_app else dispatcher
    try:
        install_on.installNativeEventFilter(last)
        install_on.installNativeEventFilter(first)
        native = sdl.SDL_Event(type=sdl.SDL_QUIT)
        assert platform._sdl.SDL_PushEvent(ctypes.byref(native)) == 1
        assert dispatcher.processEvents()
        assert seen == ["first"]
        install_on.removeNativeEventFilter(first)
        assert platform._sdl.SDL_PushEvent(ctypes.byref(native)) == 1
        dispatcher.processEvents()
        assert seen == ["first", "last"]
    finally:
        install_on.removeNativeEventFilter(last)
        install_on.removeNativeEventFilter(first)
        delete(app)


def test_exception_notifier_detects_urgent_tcp_data(app):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        with socket.create_connection(listener.getsockname(), timeout=1) as sender:
            reader, _ = listener.accept()
            with reader:
                notifier = QSocketNotifier(reader, QSocketNotifier.Exception, app)
                received = []
                notifier.activated.connect(
                    lambda fd: (received.append(reader.recv(1, socket.MSG_OOB)), notifier.setEnabled(False)))
                try:
                    sender.send(b"!", socket.MSG_OOB)
                    wait_for(app.processEvents, lambda: received)
                    assert received == [b"!"]
                finally:
                    delete(notifier)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux soname version")
def test_library_version_overloads():
    filename = find_library("m")
    if filename is None or not filename.startswith("libm.so."):
        pytest.skip("no versioned math soname")
    version = filename.split(".so.", 1)[1]
    lib = QLibrary("m", version)
    try:
        resolved = lib.resolve("cos", ctypes.c_double, [ctypes.c_double])
        assert resolved is not None and resolved(0) == 1.0
        assert lib.fileName().endswith(f".so.{version}")
        resolved = QLibrary.resolve("m", version, "cos", restype=ctypes.c_double, argtypes=[ctypes.c_double])
        assert resolved is not None and resolved(0) == 1.0
    finally:
        lib.unload()
