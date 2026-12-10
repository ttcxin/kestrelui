"""Subprocess I/O with blocking waits and affinity-thread signal delivery."""

from collections import deque
from enum import IntEnum
import ntpath
import os
from os import name as _os_name
import selectors
import subprocess
import threading
from time import monotonic
import warnings
import weakref

from kestrelui.core._dispatch import _signal

from ._compat_bytes import _bytearray
from ._posted_call import _post_call
from .eventloop import _current_data
from .iodevice import QIODevice, _WINDOWS_NEWLINES
from .object import QObject
from .signals import Signal


def _windows_command(command):
    # CreateProcess searches for bare names in the native order and appends
    # .exe, but a qualified name needs the extension supplied explicitly.
    program, *arguments = command
    program = os.fsdecode(program)
    if ntpath.dirname(program) and not ntpath.splitext(program)[1]:
        program += ".exe"
    return subprocess.list2cmdline([program, *arguments])


def _close_windows(pid):
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = (callback_type, wintypes.LPARAM)
    user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    @callback_type
    def close(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid:
            user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
        return True

    user32.EnumWindows(close, 0)
    if thread := _oldest_windows_thread(pid):
        post = user32.PostThreadMessageW
        post.argtypes = (wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        post(thread, 0x0010, 0, 0)


def _oldest_windows_thread(pid):
    import ctypes
    from ctypes import wintypes

    class ThreadEntry(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD), ("usage", wintypes.DWORD),
            ("thread", wintypes.DWORD), ("owner", wintypes.DWORD),
            ("priority", wintypes.LONG), ("priority_delta", wintypes.LONG), ("flags", wintypes.DWORD),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    snapshot = kernel.CreateToolhelp32Snapshot
    snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    snapshot.restype = wintypes.HANDLE
    handle = snapshot(0x00000004, 0)  # TH32CS_SNAPTHREAD
    if handle in (None, ctypes.c_void_p(-1).value):
        return None
    first, advance = kernel.Thread32First, kernel.Thread32Next
    first.argtypes = advance.argtypes = (wintypes.HANDLE, ctypes.POINTER(ThreadEntry))
    open_thread = kernel.OpenThread
    open_thread.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    open_thread.restype = wintypes.HANDLE
    get_times = kernel.GetThreadTimes
    get_times.argtypes = (wintypes.HANDLE, *([ctypes.POINTER(wintypes.FILETIME)] * 4))
    close = kernel.CloseHandle
    close.argtypes = (wintypes.HANDLE,)
    earliest = None
    try:
        entry = ThreadEntry()
        entry.size = ctypes.sizeof(entry)
        has_entry = first(handle, ctypes.byref(entry))
        while has_entry:
            if entry.owner == pid:
                thread = open_thread(0x0800, False, entry.thread)  # THREAD_QUERY_LIMITED_INFORMATION
                if thread:
                    try:
                        times = [wintypes.FILETIME() for _ in range(4)]
                        if get_times(thread, *(ctypes.byref(stamp) for stamp in times)):
                            created = times[0]
                            start = (created.dwHighDateTime << 32) | created.dwLowDateTime
                            candidate = start, entry.thread
                            if earliest is None or candidate < earliest:
                                earliest = candidate
                    finally:
                        close(thread)
            entry.size = ctypes.sizeof(entry)
            has_entry = advance(handle, ctypes.byref(entry))
    finally:
        close(handle)
    return earliest[1] if earliest else None



class QProcessEnvironment:
    """A copyable process environment mapping."""

    def __init__(self, other=None):
        self._values = {} if other is None else other._values.copy()

    @staticmethod
    def systemEnvironment():
        """Take a snapshot of the current process environment."""
        env = QProcessEnvironment()
        for key, value in os.environ.items():
            env.insert(key, value)
        return env

    @staticmethod
    def _key(name):
        return name.upper() if _os_name == "nt" else name

    def insert(self, name, value=None):
        """Insert one variable or merge another process environment."""
        if isinstance(name, QProcessEnvironment):
            self._values.update(name._values)
        else:
            self._values[self._key(name)] = str(value)

    def remove(self, name):
        """Remove a variable if it exists."""
        self._values.pop(self._key(name), None)

    def value(self, name, defaultValue=""):
        """Return a variable or its fallback value."""
        return self._values.get(self._key(name), defaultValue)

    def contains(self, name):
        """Return whether a variable is present."""
        return self._key(name) in self._values

    def keys(self):
        """Return the environment's variable names."""
        return sorted(self._values)

    def toStringList(self):
        """Return variables in NAME=value form."""
        return [f"{name}={self._values[name]}" for name in self.keys()]

    def clear(self):
        """Remove all variables."""
        self._values.clear()

    def isEmpty(self):
        """Return whether the environment is empty."""
        return not self._values

    def __eq__(self, other):
        if not isinstance(other, QProcessEnvironment):
            return NotImplemented
        return self._values == other._values


class _ProcessRun:
    def __init__(self, child, relay, callback):
        self.child = child
        self.condition = threading.Condition()
        self.output = [bytearray(), bytearray()]
        self.events = deque()
        self.writes = deque()
        self.write_size = self.written = 0
        self.close_input = self.finished = self.killed = False
        self.returncode = 0
        self.relay = weakref.ref(relay)
        self.callback = weakref.WeakMethod(callback)

    def _enqueue(self, event, *args):
        should_post = not self.events
        self.events.append((event, args))
        self.condition.notify_all()
        return should_post

    def _notify(self, should_post):
        relay = self.relay()
        if should_post and relay is not None:
            _post_call(relay, self._deliver)

    def _deliver(self):
        callback = self.callback()
        if callback is not None:
            callback(self)

    def _read_chunks(self, stream):
        if _os_name == "nt":
            import ctypes
            from msvcrt import get_osfhandle

            kernel = ctypes.windll.kernel32
            handle = ctypes.c_void_p(get_osfhandle(stream.fileno()))
            available = ctypes.c_ulong()
            while kernel.PeekNamedPipe(handle, None, 0, None, ctypes.byref(available), None):
                if available.value:
                    chunk = stream.read(min(65536, available.value))
                    if not chunk:
                        return
                    yield chunk
                elif self.child.poll() is not None:
                    return
                else:
                    with self.condition:
                        self.condition.wait(0.01)
        else:
            # A descendant may inherit the pipe and keep it open after our child exits.
            # Poll for data and finish once the direct child has exited and the pipe is drained.
            with selectors.DefaultSelector() as selector:
                selector.register(stream, selectors.EVENT_READ)
                while True:
                    exited = self.child.poll() is not None
                    if selector.select(0 if exited else 0.05):
                        chunk = stream.read(65536)
                        if not chunk:
                            return
                        yield chunk
                    elif exited:
                        return

    def _read(self, stream, index):
        with stream:
            try:
                for data in self._read_chunks(stream):
                    with self.condition:
                        self.output[index].extend(data)
                        should_post = self._enqueue("read", index)
                    self._notify(should_post)
            except (OSError, ValueError) as error:
                with self.condition:
                    should_post = self._enqueue("error", QProcess.ReadError, str(error))
                self._notify(should_post)

    def _write(self):
        from contextlib import ExitStack

        stream = self.child.stdin
        with stream, ExitStack() as stack:
            selector = None
            if _os_name != "nt":
                selector = stack.enter_context(selectors.DefaultSelector())
                selector.register(stream, selectors.EVENT_WRITE)
            while True:
                with self.condition:
                    self.condition.wait_for(lambda: self.writes or self.close_input or self.finished)
                    if self.finished or not self.writes:
                        return
                    data = memoryview(self.writes.popleft())
                try:
                    while data:
                        if selector is not None:
                            if self.child.poll() is not None:
                                return
                            if not selector.select(0.05):
                                continue
                        # Stay within the POSIX minimum PIPE_BUF after a writable
                        # notification, so inherited pipes cannot stall this writer.
                        nbytes = stream.write(data[:512] if selector is not None else data[:4096])
                        data = data[nbytes:]
                        with self.condition:
                            if self.finished:
                                return
                            self.write_size -= nbytes
                            self.written += nbytes
                            should_post = self._enqueue("written", nbytes)
                        self._notify(should_post)
                except (OSError, ValueError) as error:
                    with self.condition:
                        self.close_input = True
                        self.writes.clear()
                        self.write_size = 0
                        if self.finished:
                            return
                        should_post = self._enqueue("error", QProcess.WriteError, str(error))
                    self._notify(should_post)
                    return

    def start(self):
        readers = [threading.Thread(target=self._read, args=(stream, index), daemon=True)
                   for index, stream in enumerate((self.child.stdout, self.child.stderr))
                   if stream is not None]
        for reader in readers:
            reader.start()
        if self.child.stdin is not None:
            threading.Thread(target=self._write, daemon=True).start()
        threading.Thread(target=self._wait, args=(readers,), daemon=True).start()

    def _wait(self, readers):
        code = self.child.wait()
        for reader in readers:
            reader.join()
        with self.condition:
            self.returncode = code
            self.finished = True
            self.writes.clear()
            self.write_size = 0
            should_post = self._enqueue("finished")
        self._notify(should_post)

    def stop(self, kill, wait=False):
        with self.condition:
            if self.child.poll() is None:
                try:
                    if kill:
                        self.child.kill()
                        self.killed = True
                    elif _os_name == "nt":
                        _close_windows(self.child.pid)
                    else:
                        self.child.terminate()
                except OSError:
                    pass
        if wait:
            self.child.wait()


def _dispose_process(run):
    if run.child.poll() is None:
        # Reap the child even if warnings are configured as errors.
        run.stop(kill=True, wait=True)
        warnings.warn("QProcess destroyed while its child was still running", RuntimeWarning, stacklevel=2)


class QProcess(QIODevice):
    """Start a child process and exchange bytes over its standard channels."""

    class ProcessState(IntEnum):
        """Lifecycle states emitted by stateChanged."""
        NotRunning = 0
        Starting = 1
        Running = 2

    class ProcessError(IntEnum):
        """Categories of subprocess errors."""
        FailedToStart = 0
        Crashed = 1
        Timedout = 2
        WriteError = 4
        ReadError = 3
        UnknownError = 5

    class ExitStatus(IntEnum):
        """Distinguish normal termination from a crash."""
        NormalExit = 0
        CrashExit = 1

    class ProcessChannel(IntEnum):
        """The standard stream read by QIODevice methods."""
        StandardOutput = 0
        StandardError = 1

    class ProcessChannelMode(IntEnum):
        """Control how the child's output streams are routed."""
        SeparateChannels = 0
        MergedChannels = 1
        ForwardedChannels = 2
        ForwardedOutputChannel = 3
        ForwardedErrorChannel = 4

    class InputChannelMode(IntEnum):
        """Choose a managed input pipe or inherited standard input."""
        ManagedInputChannel = 0
        ForwardedInputChannel = 1

    for _enum in (ProcessState, ProcessError, ExitStatus, ProcessChannel, ProcessChannelMode, InputChannelMode):
        locals().update(_enum.__members__)
    del _enum

    stateChanged = Signal(ProcessState)
    started = Signal()
    finished = Signal([int, ExitStatus], [int])
    errorOccurred = Signal(ProcessError)
    readyReadStandardOutput = Signal()
    readyReadStandardError = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = self.NotRunning
        self._error = self.UnknownError
        self._program = ""
        self._arguments = []
        self._directory = ""
        self._environment = None
        self._channel_mode = self.SeparateChannels
        self._input_mode = self.ManagedInputChannel
        self._channel = self.StandardOutput
        self._read_buffers = [self._pending, bytearray()]
        self._redirect = [None, None, None]
        self._run = None
        self._cleanup = None
        self._closing = False
        self._write_observed = 0
        self._relay = QObject(self)

    @staticmethod
    def splitCommand(command):
        """Split a Qt-style command, with double quotes grouping arguments."""
        result, word = [], []
        quoted = active = False
        index = 0
        while index < len(command):
            char = command[index]
            if command.startswith('"""', index):
                word.append('"')
                active = True
                index += 3
                continue
            if char == '"':
                quoted = not quoted
                active = True
            elif char.isspace() and not quoted:
                if active:
                    result.append("".join(word))
                    word.clear()
                    active = False
            else:
                word.append(char)
                active = True
            index += 1
        if active:
            result.append("".join(word))
        return result

    def _command(self, program, arguments, *, split):
        if program is None:
            return [self._program, *self._arguments]
        if arguments is None and split:
            return type(self).splitCommand(os.fsdecode(program))
        return [os.fsdecode(program), *(arguments or ())]

    def _set_state(self, state):
        if self._state != state:
            self._state = state
            _signal(self, "stateChanged").emit(state)

    def _set_error(self, code, error):
        self._error = code
        type(self).setErrorString(self, error)
        _signal(self, "errorOccurred").emit(code)

    def _spawn(self, command, detached=False):
        from contextlib import ExitStack

        mode = self._channel_mode
        with ExitStack() as stack:
            streams = []
            for index, redirect in enumerate(self._redirect):
                if redirect is not None and not (index == 2 and mode == self.MergedChannels):
                    streams.append(stack.enter_context(open(*redirect)))
                elif index == 0:
                    streams.append(None if detached or self._input_mode == self.ForwardedInputChannel
                                   else subprocess.PIPE)
                elif index == 2 and mode == self.MergedChannels:
                    streams.append(subprocess.STDOUT)
                elif detached or mode in (self.ForwardedChannels,
                                          self.ForwardedOutputChannel if index == 1 else self.ForwardedErrorChannel):
                    streams.append(None)
                else:
                    streams.append(subprocess.PIPE)
            if _os_name == "nt":
                command = _windows_command(command)
            return subprocess.Popen(command, stdin=streams[0], stdout=streams[1], stderr=streams[2],
                                    cwd=self._directory or None, env=self._environment, bufsize=0,
                                    start_new_session=detached and _os_name != "nt",
                                    creationflags=(0x00000008 | 0x00000200) if detached and _os_name == "nt" else 0)

    def start(self, program=None, arguments=None, mode=QIODevice.ReadWrite):
        """Start the configured program or a supplied program and arguments."""
        self._check_alive()
        if self._state != self.NotRunning or self._closing:
            return
        if isinstance(program, (int, QIODevice.OpenMode)):
            mode, program = program, None
        elif isinstance(arguments, (int, QIODevice.OpenMode)):
            mode, arguments = arguments, None
        command = self._command(program, arguments, split=True)
        if command:
            self._program, self._arguments = command[0], command[1:]
        for buffer in self._read_buffers:
            buffer.clear()
        if self._cleanup is not None:
            self._cleanup.detach()
        self._run = None
        self._write_observed = 0
        self._error, self._error_string = self.UnknownError, ""
        self._set_state(self.Starting)
        if self._deleted or self._closing or self._state != self.Starting:
            return
        try:
            child = self._spawn(command)
        except (OSError, ValueError, IndexError) as error:
            self._set_state(self.NotRunning)
            self._set_error(self.FailedToStart, str(error))
            return
        run = self._run = _ProcessRun(child, self._relay, self._deliver)
        self._cleanup = weakref.finalize(self, _dispose_process, run)
        super().open(mode)
        run.start()
        self._set_state(self.Running)
        if self._run is run and not self._deleted:
            _signal(self, "started").emit()

    def startDetached(self=None, arguments=None, workingDirectory="", *, program=None):
        """Launch independently and return a success flag and process ID."""
        process = self if isinstance(self, QProcess) else QProcess()
        command = process._command(program if program is not None else
                                   (None if isinstance(self, QProcess) else self), arguments, split=True)
        if workingDirectory:
            process.setWorkingDirectory(workingDirectory)
        try:
            child = process._spawn(command, detached=True)
        except (OSError, ValueError, IndexError):
            return False, 0
        threading.Thread(target=child.wait, daemon=True).start()
        return True, child.pid

    @staticmethod
    def execute(program, arguments=None):
        """Run with inherited standard streams and return the exit code."""
        command = QProcess.splitCommand(os.fsdecode(program)) if arguments is None else [program, *arguments]
        try:
            code = subprocess.call(_windows_command(command) if _os_name == "nt" else command)
        except (OSError, ValueError, IndexError):
            return -2
        return -1 if code < 0 or (_os_name == "nt" and code >= 0x80000000) else code

    def _deliver(self, run):
        while self._run is run and not self._deleted:
            with run.condition:
                if not run.events:
                    return
                event, args = run.events.popleft()
            if event == "read":
                channel, = args
                if channel == self._channel:
                    _signal(self, "readyRead").emit()
                if self._run is run and not self._deleted:
                    (_signal(self, 'readyReadStandardOutput') if channel == 0 else _signal(self, "readyReadStandardError")).emit()
            elif event == "written":
                _signal(self, "bytesWritten").emit(*args)
            elif event == "error":
                self._set_error(*args)
            else:
                self._set_state(self.NotRunning)
                if self._run is not run or self._deleted:
                    return
                code, status = type(self).exitCode(self), type(self).exitStatus(self)
                if status == self.CrashExit:
                    self._set_error(self.Crashed, "Process crashed")
                if not self._deleted:
                    _signal(self, "readChannelFinished").emit()
                if not self._deleted:
                    _signal(self, "finished").emit(code, status)
                if not self._deleted:
                    _signal(self, 'finished')[int].emit(code)

    def _wait(self, msecs, predicate):
        run = self._run
        if run is None:
            return False
        deadline = None if msecs < 0 else monotonic() + msecs / 1000
        with run.condition:
            while not predicate(run) and not run.finished:
                remaining = None if deadline is None else deadline - monotonic()
                if remaining is not None and remaining <= 0:
                    self._error = self.Timedout
                    type(self).setErrorString(self, "Process operation timed out")
                    break
                run.condition.wait(remaining)
            ok = bool(predicate(run))
        if _current_data() is self._thread_data:
            self._deliver(run)
        return ok

    def waitForStarted(self, msecs=30000):
        """Return whether the child successfully started."""
        return self._run is not None and self._state == self.Running

    def waitForFinished(self, msecs=30000):
        """Wait for child exit and for the captured output to be collected."""
        return self._wait(msecs, lambda run: run.finished)

    def waitForReadyRead(self, msecs=30000):
        """Wait for readable bytes on the selected channel."""
        if self._run is None:
            return False
        index = self._channel
        return self._wait(msecs, lambda run: self._pending or run.output[index])

    def waitForBytesWritten(self, msecs=30000):
        """Wait until at least one pending byte is written to the child."""
        run = self._run
        if run is None:
            return False
        with run.condition:
            before = self._write_observed
            if not run.write_size and run.written == before:
                return False
        ok = self._wait(msecs, lambda current: current.written > before)
        if ok and self._run is run:
            self._write_observed = run.written
        return ok

    def readData(self, maxlen):
        """Consume raw stdout or stderr data from the selected channel."""
        run = self._run
        if run is None:
            return b""
        with run.condition:
            source = run.output[self._channel]
            data = bytes(source[:maxlen])
            del source[:maxlen]
            return data

    def _read_channel(self, channel):
        previous = self._channel
        type(self).setReadChannel(self, channel)
        try:
            return type(self).readAll(self)
        finally:
            type(self).setReadChannel(self, previous)

    def readAllStandardOutput(self):
        """Consume all available stdout bytes."""
        return self._read_channel(self.StandardOutput)

    def readAllStandardError(self):
        """Consume all available stderr bytes."""
        return self._read_channel(self.StandardError)

    def bytesAvailable(self):
        """Return the number of currently buffered bytes on this channel."""
        run = self._run
        if run is None:
            return 0
        with run.condition:
            return len(self._pending) + len(run.output[self._channel])

    def isSequential(self):
        """Return True because a process stream cannot seek."""
        return True

    def write(self, data):
        """Queue bytes to the managed input channel."""
        if not type(self).isWritable(self):
            return -1
        data = bytes(data)
        raw = data.replace(b"\n", b"\r\n") if type(self).isTextModeEnabled(self) and _WINDOWS_NEWLINES else data
        return len(data) if type(self).writeData(self, raw) >= 0 else -1

    def writeData(self, data):
        """Queue raw bytes for the input writer thread."""
        run = self._run
        if run is None:
            return -1
        with run.condition:
            if run.close_input or run.finished or run.child.stdin is None:
                return -1
            if data:
                run.writes.append(bytes(data))
                run.write_size += len(data)
                run.condition.notify_all()
        return len(data)

    def bytesToWrite(self):
        """Return bytes still waiting to be written to stdin."""
        return self._run.write_size if self._run is not None else 0

    def closeWriteChannel(self):
        """Close stdin after any queued writes have completed."""
        run = self._run
        if run is not None:
            with run.condition:
                run.close_input = True
                run.condition.notify_all()

    def close(self):
        """Stop the running child, collect it, and close the I/O device."""
        if self._closing:
            return
        self._closing = True
        try:
            if self._state == self.Starting:
                self._set_state(self.NotRunning)
            if self._run is not None:
                type(self).kill(self)
                type(self).waitForFinished(self, -1)
            super().close()
        finally:
            self._closing = False

    def _destroy(self):
        try:
            if self._cleanup is not None:
                self._cleanup()
        finally:
            super()._destroy()

    def terminate(self):
        """Ask the child to terminate."""
        if self._run is not None:
            self._run.stop(kill=False)

    def kill(self):
        """Force the child to terminate."""
        if self._run is not None:
            self._run.stop(kill=True)

    def processId(self):
        """Return the running child PID, or zero when it is not running."""
        return self._run.child.pid if self._state == self.Running and self._run is not None else 0

    pid = processId

    def state(self):
        """Return the current process state."""
        return self._state

    def error(self):
        """Return the last process error."""
        return self._error

    def exitCode(self):
        """Return the child's most recent exit code."""
        return self._run.returncode if self._run is not None else 0

    def exitStatus(self):
        """Return whether the child exited normally or crashed."""
        run = self._run
        return self.CrashExit if run is not None and (run.returncode < 0 or run.killed
                     or _os_name == "nt" and run.returncode >= 0x80000000) else self.NormalExit

    def setReadChannel(self, channel):
        """Select which captured stream QIODevice methods read."""
        self._channel = self.ProcessChannel(channel)
        self._pending = self._read_buffers[self._channel]

    def readChannel(self):
        """Return the currently selected channel."""
        return self._channel

    def setProcessChannelMode(self, mode):
        """Configure the routing of stdout and stderr for the next start."""
        self._channel_mode = self.ProcessChannelMode(mode)

    def processChannelMode(self):
        """Return the configured output routing mode."""
        return self._channel_mode

    def setInputChannelMode(self, mode):
        """Configure managed or inherited standard input."""
        self._input_mode = self.InputChannelMode(mode)

    def inputChannelMode(self):
        """Return the configured input routing mode."""
        return self._input_mode

    def setWorkingDirectory(self, directory):
        """Set the child's working directory."""
        self._directory = os.fsdecode(directory)

    def workingDirectory(self):
        """Return the configured working directory."""
        return self._directory

    def setProgram(self, program):
        """Set the executable for a subsequent start."""
        self._program = os.fsdecode(program)

    def program(self):
        """Return the configured executable."""
        return self._program

    def setArguments(self, arguments):
        """Set the argument list for a subsequent start."""
        self._arguments = list(arguments)

    def arguments(self):
        """Return a copy of the configured argument list."""
        return self._arguments.copy()

    def setProcessEnvironment(self, environment):
        """Replace the child's environment with a snapshot."""
        self._environment = environment._values.copy()

    def processEnvironment(self):
        """Return the explicitly configured environment snapshot."""
        env = QProcessEnvironment()
        if self._environment is not None:
            env._values.update(self._environment)
        return env

    def setStandardInputFile(self, fileName):
        """Read the child's standard input from a file."""
        self._redirect[0] = (fileName, "rb") if fileName else None

    def setStandardOutputFile(self, fileName, mode=QIODevice.Truncate):
        """Redirect stdout to a file, optionally appending."""
        self._redirect[1] = (fileName, "ab" if mode & self.Append else "wb") if fileName else None

    def setStandardErrorFile(self, fileName, mode=QIODevice.Truncate):
        """Redirect stderr to a file, optionally appending."""
        self._redirect[2] = (fileName, "ab" if mode & self.Append else "wb") if fileName else None

    @staticmethod
    def nullDevice():
        """Return the platform's null device path."""
        return os.devnull
