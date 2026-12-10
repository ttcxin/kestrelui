"""Check Win32 process launch and signaling without importing Win32 on Linux."""

import subprocess
from types import SimpleNamespace

import pytest

from kestrelui.QtCore import QProcess, QProcessEnvironment
from kestrelui.core import process


# Distinct CRT edge cases around quotes, empty arguments and slash runs.
VECTORS = [
    [], [""], ["", ""], [" "], ["\t"], ["a b"], ["a\tb"], ['"'], ['""'], ['a"b'],
    ["\\"], ["\\\\"], ["C:\\a b\\"], ["C:\\a b\\\\"], ["C:\\a b\\\\\\"],
    ['a\\"b'], ['a\\\\"b'], ['a\\\\\\"b'], ['"leading'], ['trailing"'],
    [" x", "y "], ["a", "", "b"], ["unicode 日本", "café"], ["%PATH%", "!x!"],
    [";", "&", "|", ">", "<", "^"], [r"\\server\share\foo", ""],
    ["a\nb", "c\rd"], ["-c", 'print("a")'], [' \\" ', "next"], ["--flag=one two", "end"],
    [r"\name", "quote " + "\\" * 8], ["-=x", "a\t ", "\\"],
]


@pytest.mark.parametrize("argv", VECTORS)
def test_win_create_process_quoting(monkeypatch, argv):
    monkeypatch.setattr(process, "_os_name", "nt")
    argv = list(argv)
    actual = []
    monkeypatch.setattr(process.subprocess, "Popen", lambda cmd, **kw: actual.append((cmd, kw)))
    executable = r"C:\Program Files\Kestrel\writer.exe"
    QProcess()._spawn([executable, *argv])
    assert actual[0][0] == subprocess.list2cmdline([executable, *argv])
    assert actual[0][1]["creationflags"] == 0


@pytest.mark.parametrize("program,expected", [
    ("writer", "writer"), ("writer.exe", "writer.exe"), ("writer.cmd", "writer.cmd"),
    (r".\writer", r".\writer.exe"), (r"\\server\share\writer", r"\\server\share\writer.exe"),
    (r"C:\Program Files\writer", r"C:\Program Files\writer.exe"),
    (r"D:\Tools\Writer.EXE", r"D:\Tools\Writer.EXE"),
    (r"D:\Tools\Writer.", r"D:\Tools\Writer."),
    (r"C:writer", r"C:writer.exe"),
])
def test_win_executable_suffix(program, expected):
    assert process._windows_command([program, "one two"]) == subprocess.list2cmdline([expected, "one two"])


@pytest.mark.parametrize("platform", ["nt", "posix"])
@pytest.mark.parametrize("method", ["configured", "static"])
def test_detached_process_flags(monkeypatch, platform, method):
    monkeypatch.setattr(process, "_os_name", platform)
    cwd = r"C:\Kestrel Files" if platform == "nt" else "/tmp/Kestrel Files"
    program, arguments = "writer", ["a b", ""]
    calls = []
    monkeypatch.setattr(process.subprocess, "Popen", lambda cmd, **kw: (
        calls.append((cmd, kw)) or SimpleNamespace(pid=47, wait=lambda: 0)))
    proc = QProcess()
    proc.setWorkingDirectory(cwd)
    proc.setProgram(program)
    proc.setArguments(arguments)
    result = proc.startDetached() if method == "configured" else QProcess.startDetached(program, arguments, cwd)
    assert result == (True, 47)
    cmd, options = calls[0]
    assert cmd == (subprocess.list2cmdline([program, *arguments]) if platform == "nt" else [program, *arguments])
    assert options["cwd"] == cwd
    assert options["start_new_session"] is (platform == "posix")
    assert options["creationflags"] == (0x208 if platform == "nt" else 0)
    assert options["stdin"] is options["stdout"] is options["stderr"] is None


@pytest.mark.parametrize("name", ["Path", "PATH", "pAtH", "SystemRoot", "userProfile", "TEMP", "ä"])
def test_environment_windows_case_insensitivity(monkeypatch, name):
    monkeypatch.setattr(process, "_os_name", "nt")
    variables = QProcessEnvironment()
    variables.insert(name, "path=a b")
    other = QProcessEnvironment(variables)
    assert other.contains(name.upper())
    assert other.value(name.lower()) == "path=a b"
    assert other.toStringList() == [name.upper() + "=path=a b"]
    other.insert(name.lower(), "new")
    assert other.keys() == [name.upper()]
    assert other.value(name) == "new"
    other.remove(name.swapcase())
    assert other.isEmpty()


@pytest.mark.parametrize("platform,kill,expected", [
    ("nt", False, ("close", 47)), ("nt", True, ("kill", 47)),
    ("posix", False, ("terminate", 47)), ("posix", True, ("kill", 47)),
])
def test_process_signals(monkeypatch, platform, kill, expected):
    monkeypatch.setattr(process, "_os_name", platform)
    actions = []
    monkeypatch.setattr(process, "_close_windows", lambda pid: actions.append(("close", pid)))
    child = SimpleNamespace(pid=47, poll=lambda: None, kill=lambda: actions.append(("kill", 47)),
                            terminate=lambda: actions.append(("terminate", 47)))
    context = QProcess()
    run = process._ProcessRun(child, context, context._deliver)
    run.stop(kill)
    assert actions == [expected]
    assert run.killed is kill


@pytest.mark.parametrize("code,killed,crashed", [
    (0, False, False), (2, False, False), (1, True, True), (0x7FFFFFFF, False, False),
    (0x80000000, False, True), (0xC0000005, False, True), (-9, False, True),
])
def test_win_exit_status(monkeypatch, code, killed, crashed):
    monkeypatch.setattr(process, "_os_name", "nt")
    proc = QProcess()
    proc._run = SimpleNamespace(returncode=code, killed=killed)
    assert proc.exitStatus() == (proc.CrashExit if crashed else proc.NormalExit)


@pytest.mark.parametrize("primary", [None, 200])
def test_win_close_sends_message_only_to_child_windows_and_thread(monkeypatch, primary):
    import ctypes as C

    class Function:
        def __init__(self, run):
            self.run = run

        def __call__(self, *args):
            return self.run(*args)

    def enum(callback, arg):
        for item in (100, 101, 102):
            assert callback(item, arg)

    def pid(hwnd, pointer):
        pointer._obj.value = 47 if hwnd != 101 else 48

    posted = []
    user32 = SimpleNamespace(EnumWindows=Function(enum), GetWindowThreadProcessId=Function(pid),
                             PostMessageW=Function(lambda *args: posted.append(("window", *args))),
                             PostThreadMessageW=Function(lambda *args: posted.append(("thread", *args))))
    monkeypatch.setattr(C, "WinDLL", lambda *_args, **_kw: user32, raising=False)
    monkeypatch.setattr(C, "WINFUNCTYPE", C.CFUNCTYPE, raising=False)
    monkeypatch.setattr(process, "_oldest_windows_thread", lambda pid: primary if pid == 47 else None)
    process._close_windows(47)
    assert posted == [("window", 100, 0x10, 0, 0), ("window", 102, 0x10, 0, 0)] + (
        [("thread", primary, 0x10, 0, 0)] if primary else [])


@pytest.mark.parametrize("unavailable", [(), (300,), (300, 200)])
def test_win_main_thread_uses_creation_time_and_releases_handles(monkeypatch, unavailable):
    import ctypes as C

    class Function:
        def __init__(self, run):
            self.run = run

        def __call__(self, *args):
            return self.run(*args)

    entries = iter([(200, 47), (210, 48), (300, 47), (400, 47)])
    opened, closed = [], []

    def advance(_, pointer):
        try:
            pointer._obj.thread, pointer._obj.owner = next(entries)
        except StopIteration:
            return False
        return True

    def open_thread(access, inherit, thread):
        assert access == 0x0800 and not inherit
        if thread not in unavailable:
            opened.append(thread)
            return thread
        return None

    def times(thread, created, *_):
        created._obj.dwLowDateTime = {200: 2, 300: 1, 400: 3}[thread]
        return True

    kernel = SimpleNamespace(
        CreateToolhelp32Snapshot=Function(lambda *_: 100),
        Thread32First=Function(advance), Thread32Next=Function(advance),
        OpenThread=Function(open_thread), GetThreadTimes=Function(times), CloseHandle=Function(closed.append),
    )
    monkeypatch.setattr(C, "WinDLL", lambda *_args, **_kw: kernel, raising=False)
    assert process._oldest_windows_thread(47) == next(thread for thread in (300, 200, 400)
                                                     if thread not in unavailable)
    assert closed == [*opened, 100]
