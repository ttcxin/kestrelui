"""Exercise real child processes without a shell or native windows."""

import gc
import os
import sys
import threading
import time
from weakref import ref

import pytest

from kestrelui.QtCore import QIODevice, QProcess, QProcessEnvironment, QThread, delete
from kestrelui.QtWidgets import QApplication
from kestrelui.platform.offscreen import OffscreenPlatform


def _until(app, predicate, timeout=2):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.005)
    assert predicate()


@pytest.fixture
def gui_app():
    app = QApplication(["test"], platform=OffscreenPlatform())
    yield app
    delete(app)


@pytest.mark.parametrize("lines", [(b"one",), (b"a", b"bb"), (b"", b"two"), ("α".encode(), b"last")])
def test_echo_ready_read_and_completion(gui_app, lines):
    process = QProcess(gui_app)
    affinity, readback, finished, states = [], [], [], []
    process.stateChanged.connect(states.append)
    process.finished.connect(lambda code, status: finished.append((code, status)))

    def collect():
        affinity.append(QThread.currentThread())
        while process.canReadLine():
            readback.append(bytes(process.readLine()))

    process.readyReadStandardOutput.connect(collect)
    process.start(sys.executable, ["-u", "-c", "import sys; [sys.stdout.buffer.write(line) for line in sys.stdin.buffer]"])
    assert process.waitForStarted(1000)
    for line in lines:
        assert process.write(line + b"\n") == len(line) + 1
    process.closeWriteChannel()
    _until(gui_app, lambda: bool(finished))
    assert readback == [line + b"\n" for line in lines]
    assert affinity and all(thread is gui_app.thread() for thread in affinity)
    assert states == [process.Starting, process.Running, process.NotRunning]
    assert finished == [(0, process.NormalExit)]
    assert process.waitForFinished(1000)


@pytest.mark.parametrize("mode", [QProcess.SeparateChannels, QProcess.MergedChannels,
                                 QProcess.ForwardedChannels, QProcess.ForwardedOutputChannel,
                                 QProcess.ForwardedErrorChannel])
@pytest.mark.parametrize("exit_code", [0, 4, 17])
def test_channels_and_exit_status(mode, exit_code, capfd):
    process = QProcess()
    process.setProcessChannelMode(mode)
    process.start(sys.executable, ["-c", f"import os; os.write(1,b'out'); os.write(2,b'err'); raise SystemExit({exit_code})"])
    assert process.waitForFinished(5000)
    out, err = capfd.readouterr()
    expected_out = {process.SeparateChannels: b"out", process.MergedChannels: b"outerr",
                    process.ForwardedErrorChannel: b"out"}.get(mode, b"")
    expected_err = b"err" if mode in (process.SeparateChannels, process.ForwardedOutputChannel) else b""
    assert bytes(process.readAllStandardOutput()) == expected_out
    assert bytes(process.readAllStandardError()) == expected_err
    assert out == ("out" if mode in (process.ForwardedChannels, process.ForwardedOutputChannel) else "")
    assert err == ("err" if mode in (process.ForwardedChannels, process.ForwardedErrorChannel) else "")
    assert process.exitCode() == exit_code
    assert process.exitStatus() == process.NormalExit


def test_read_channel_retains_peeked_bytes():
    process = QProcess()
    process.start(sys.executable, ["-c", "import os; os.write(1,b'out\\n'); os.write(2,b'err\\n')"])
    assert process.waitForFinished(5000)
    assert bytes(process.peek(1)) == b"o"
    process.setReadChannel(process.StandardError)
    assert process.canReadLine()
    assert bytes(process.readLine()) == b"err\n"
    process.setReadChannel(process.StandardOutput)
    assert bytes(process.readAll()) == b"out\n"


@pytest.mark.parametrize("method", ["kill", "terminate", "delete", "gc"])
def test_process_is_reaped(gui_app, method):
    process = QProcess()
    process.start(sys.executable, ["-c", "import time; time.sleep(30)"])
    pid = process.processId()
    assert pid > 0
    if method == "delete":
        with pytest.warns(RuntimeWarning, match="still running"):
            delete(process)
    elif method == "gc":
        reference = ref(process)
        with pytest.warns(RuntimeWarning, match="still running"):
            del process
            gc.collect()
        assert reference() is None
    else:
        finished = []
        process.finished.connect(lambda *args: finished.append(args))
        getattr(process, method)()
        if os.name == "nt" and method == "terminate":
            # A console child has no window to receive WM_CLOSE.
            assert not process.waitForFinished(50)
            process.kill()
        _until(gui_app, lambda: bool(finished))
        assert finished[0][1] == QProcess.CrashExit
    if os.name != "nt":
        with pytest.raises(ChildProcessError):
            os.waitpid(pid, os.WNOHANG)


@pytest.mark.parametrize("command,expected", [
    ("", []), ("  python\t-c  script ", ["python", "-c", "script"]),
    ('"my program" ""', ["my program", ""]), ('one" two"three', ["one twothree"]),
    ('a """quoted""" b', ["a", '"quoted"', "b"]),
    ('"a b" c d', ["a b", "c", "d"]),
])
def test_split_command(command, expected):
    assert QProcess.splitCommand(command) == expected


@pytest.mark.parametrize("value", ["", "space separated", "a=b", "ä", "42", "\nline"])
def test_process_environment(value):
    env = QProcessEnvironment()
    env.insert("A", value)
    assert env.contains("A")
    assert env.keys() == ["A"]
    assert env.toStringList() == ["A=" + value]
    separate = QProcessEnvironment(env)
    separate.remove("A")
    assert separate.isEmpty()
    assert env.value("A") == value
    assert separate.value("A", "fallback") == "fallback"
    separate.insert(env)
    assert separate == env


@pytest.mark.parametrize("append", [False, True])
def test_process_redirections_and_working_directory(tmp_path, append):
    input_file, output_file, error_file = (tmp_path / name for name in ("in", "out", "errors"))
    input_file.write_bytes(b"data")
    output_file.write_bytes(b"prefix")
    process = QProcess()
    process.setWorkingDirectory(tmp_path)
    process.setProgram(sys.executable)
    process.setArguments(["-c", "import os,sys; sys.stdout.buffer.write(sys.stdin.buffer.read()); "
                               "print(os.getcwd(), file=sys.stderr); print(os.environ['KESTREL_P7_VALUE'], file=sys.stderr)"])
    environment = QProcessEnvironment.systemEnvironment()
    environment.insert("KESTREL_P7_VALUE", "child only")
    process.setProcessEnvironment(environment)
    environment.remove("KESTREL_P7_VALUE")
    process.setStandardInputFile(input_file)
    process.setStandardOutputFile(output_file, QIODevice.Append if append else QIODevice.Truncate)
    process.setStandardErrorFile(error_file)
    process.start()
    assert process.waitForFinished(5000)
    assert process.exitCode() == 0
    assert output_file.read_bytes() == (b"prefixdata" if append else b"data")
    assert error_file.read_text().splitlines() == [str(tmp_path), "child only"]


def test_process_failing_start_and_timeout(tmp_path):
    process = QProcess()
    errors = []
    process.errorOccurred.connect(errors.append)
    process.start(str(tmp_path / "no executable"), [])
    assert errors == [process.FailedToStart]
    assert not process.waitForStarted(0)
    assert not process.waitForFinished(0)
    process.start(sys.executable, ["-c", "import time; time.sleep(10)"])
    assert not process.waitForReadyRead(10)
    assert process.error() == process.Timedout
    process.kill()
    assert process.waitForFinished(5000)


def test_detached_and_execute(tmp_path):
    marker = tmp_path / "child"
    process = QProcess()
    process.setProgram(sys.executable)
    process.setArguments(["-c", f"from pathlib import Path; Path({str(marker)!r}).touch()"])
    ok, pid = process.startDetached()
    assert ok and pid > 0
    deadline = time.monotonic() + 2
    while not marker.exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert marker.is_file()
    assert QProcess.execute(sys.executable, ["-c", "raise SystemExit(7)"]) == 7
    assert QProcess.startDetached(str(tmp_path / "missing"), []) == (False, 0)


def test_wait_for_written_and_ready_read_without_pumping_other_events(gui_app):
    from kestrelui.QtCore import QTimer

    unrelated = []
    QTimer.singleShot(0, lambda: unrelated.append(True))
    process = QProcess()
    process.start(sys.executable, ["-u", "-c", "import sys; print(sys.stdin.readline().strip())"])
    assert process.write(b"handshake\n") == 10
    assert process.waitForBytesWritten(1000)
    assert process.waitForReadyRead(1000)
    # Unbuffered print may arrive as two writes; readiness means "some data", as in Qt.
    while not process.canReadLine():
        assert process.waitForReadyRead(1000)
    assert bytes(process.readLine()) == b"handshake\n"
    assert process.waitForFinished(1000)
    assert unrelated == []
    gui_app.processEvents()
    assert unrelated == [True]


def test_wait_finishes_when_grandchild_holds_output_pipe():
    process = QProcess()
    script = ("import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
              "'import time; time.sleep(1.5)']); print('done')")
    process.start(sys.executable, ["-c", script])
    assert process.waitForFinished(1000)
    assert bytes(process.readAllStandardOutput()).strip() == b"done"
