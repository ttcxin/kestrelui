"""Local and resource files, atomic saves, and temporary paths."""

import errno
from enum import IntEnum, IntFlag
import io
import os
import re
import secrets
import shutil
import stat
import tempfile
from weakref import finalize

from kestrelui.core._dispatch import _virtual

from ._compat_bytes import _bytearray
from .iodevice import QIODevice
from .object import QObject
from .resource import QResource


class QFileDevice(QIODevice):
    """Common operations on filesystem-backed byte devices."""

    class FileError(IntEnum):
        """Categories of filesystem failure."""
        NoError = 0
        ReadError = 1
        WriteError = 2
        FatalError = 3
        ResourceError = 4
        OpenError = 5
        AbortError = 6
        TimeOutError = 7
        UnspecifiedError = 8
        RemoveError = 9
        RenameError = 10
        PositionError = 11
        ResizeError = 12
        PermissionsError = 13
        CopyError = 14

    class Permission(IntFlag):
        """Access flags for owner, user, group and other."""
        ReadOwner = 0x4000
        WriteOwner = 0x2000
        ExeOwner = 0x1000
        ReadUser = 0x0400
        WriteUser = 0x0200
        ExeUser = 0x0100
        ReadGroup = 0x0040
        WriteGroup = 0x0020
        ExeGroup = 0x0010
        ReadOther = 0x0004
        WriteOther = 0x0002
        ExeOther = 0x0001

    Permissions = Permission
    locals().update(FileError.__members__)
    locals().update(Permission.__members__)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._file = None
        self._file_error = self.NoError

    def _fail(self, code, error):
        self._file_error = code
        type(self).setErrorString(self, error)
        return False

    def error(self):
        """Return the last file error code."""
        return self._file_error

    def unsetError(self):
        """Clear the recorded file error."""
        self._file_error = self.NoError
        self._error_string = ""

    def fileName(self):
        """Return the associated filename."""
        return ""

    def close(self):
        """Close the underlying stream and record any flush failure."""
        if self._file is not None and not self._closing_device:
            super().close()
            try:
                self._file.close()
            except OSError as error:
                self._fail(self.WriteError, error)
            finally:
                self._file = None

    def _destroy(self):
        _virtual(self, "close")()
        super()._destroy()

    def flush(self):
        """Flush pending file writes."""
        if self._file is None:
            return False
        try:
            self._file.flush()
            return True
        except OSError as error:
            return self._fail(self.WriteError, error)

    def handle(self):
        """Return the operating system file descriptor, or -1."""
        try:
            return self._file.fileno()
        except (AttributeError, OSError, ValueError):
            return -1

    def pos(self):
        """Return the logical byte position."""
        return max(0, self._file.tell() - len(self._pending)) if self._file is not None else 0

    def seek(self, pos):
        """Move the file cursor to a nonnegative byte position."""
        if self._file is None or pos < 0:
            return False
        try:
            self._file.seek(pos)
        except OSError as error:
            return self._fail(self.PositionError, error)
        self._pending.clear()
        return True

    def size(self):
        """Return the size of the file in bytes."""
        try:
            if type(self).handle(self) >= 0:
                return os.fstat(type(self).handle(self)).st_size
            if isinstance(self._file, io.BytesIO):
                return len(self._file.getbuffer())
            name = type(self).fileName(self)
            return QResource(name).size() if name.startswith(":") else os.path.getsize(name)
        except OSError:
            return 0

    def readData(self, maxlen):
        """Read raw file bytes."""
        try:
            return self._file.read(maxlen)
        except OSError as error:
            self._fail(self.ReadError, error)
            return b""

    def writeData(self, data):
        """Write raw file bytes."""
        try:
            count = self._file.write(data)
            if count != len(data):
                self._fail(self.WriteError, "Incomplete file write")
            return count
        except OSError as error:
            self._fail(self.WriteError, error)
            return -1

    def resize(self, size):
        """Truncate or zero-extend the file to the given byte size."""
        device = self if isinstance(self, QFileDevice) else None
        try:
            if device is not None and device._file is not None:
                device._file.truncate(size)
                if device.pos() > size:
                    device.seek(size)
            else:
                os.truncate(device.fileName() if device is not None else self, size)
            return True
        except (OSError, ValueError) as error:
            return device._fail(device.ResizeError, error) if device is not None else False

    def permissions(self):
        """Return filesystem permissions for the instance or supplied path."""
        path = type(self).fileName(self) if isinstance(self, QFileDevice) else os.fsdecode(self)
        if path.startswith(":"):
            return (QFileDevice.ReadOwner | QFileDevice.ReadUser | QFileDevice.ReadGroup
                    | QFileDevice.ReadOther) if QResource(path).isValid() else QFileDevice.Permission(0)
        try:
            mode = stat.S_IMODE(os.stat(path).st_mode) & 0o777
        except OSError:
            return QFileDevice.Permission(0)
        return QFileDevice.Permission(((mode & 0o700) << 6) | ((mode & 0o070) << 1)
                                      | (mode & 7) | ((mode >> 6) << 8))

    def setPermissions(self, permissions):
        """Set owner, group and other Unix access bits."""
        device = self if isinstance(self, QFileDevice) else None
        path = device.fileName() if device is not None else self
        mode = (((permissions >> 12) | (permissions >> 8)) & 7) << 6
        mode |= ((permissions >> 4) & 7) << 3 | permissions & 7
        try:
            os.chmod(path, mode)
            return True
        except OSError as error:
            return device._fail(device.PermissionsError, error) if device is not None else False


class QFile(QFileDevice):
    """Open local files and read-only colon-prefixed resources."""

    def __init__(self, name="", parent=None):
        if isinstance(name, QObject):
            parent, name = name, ""
        super().__init__(parent)
        self._filename = os.fsdecode(name)

    def fileName(self):
        """Return the current filename."""
        return self._filename

    def setFileName(self, name):
        """Close any open stream and select a new filename."""
        _virtual(self, "close")()
        self._filename = os.fsdecode(name)

    def open(self, mode):
        """Open the file using the requested access and creation flags."""
        mode = self.OpenMode(mode)
        if mode & (self.Append | self.NewOnly):
            mode |= self.WriteOnly
        if type(self).isOpen(self) or not mode & self.ReadWrite:
            return False
        type(self).unsetError(self)
        try:
            if self._filename.startswith(":"):
                if mode & self.WriteOnly:
                    raise PermissionError("resources are read-only")
                self._file = io.BytesIO(QResource._read(self._filename))
            else:
                from .paths import QDir

                self._file = self._open_file(QDir._resolve_search_path(self._filename), mode)
            if mode & self.Append:
                self._file.seek(0, os.SEEK_END)
        except OSError as error:
            if self._file is not None:
                self._file.close()
                self._file = None
            return self._fail(self.OpenError, error)
        return super().open(mode)

    @classmethod
    def _open_file(cls, path, mode):
        access = mode & cls.ReadWrite
        flags, file_mode = {cls.ReadOnly: (os.O_RDONLY, "rb"),
                            cls.WriteOnly: (os.O_WRONLY, "wb"),
                            cls.ReadWrite: (os.O_RDWR, "r+b")}[access]
        if (mode & cls.NewOnly and mode & cls.ExistingOnly
                or mode & cls.Truncate and access == cls.ReadOnly):
            raise OSError(errno.EINVAL, "incompatible open flags")
        if access != cls.ReadOnly and not mode & cls.ExistingOnly:
            flags |= os.O_CREAT
        if mode & cls.NewOnly:
            flags |= os.O_EXCL
        if mode & cls.Append:
            flags |= os.O_APPEND
        if mode & cls.Truncate or (access == cls.WriteOnly and not mode & cls.Append):
            flags |= os.O_TRUNC
        descriptor = os.open(path, flags | getattr(os, "O_BINARY", 0), 0o666)
        try:
            return os.fdopen(descriptor, file_mode, buffering=0)
        except BaseException:
            # fdopen may already have closed an invalid descriptor.
            try:
                os.close(descriptor)
            except OSError:
                pass
            raise

    @staticmethod
    def encodeName(name):
        """Encode a filename using the platform filesystem encoding."""
        return _bytearray(os.fsencode(name))

    @staticmethod
    def decodeName(name):
        """Decode a filename using the platform filesystem encoding."""
        return os.fsdecode(name if isinstance(name, (str, os.PathLike)) else bytes(name))

    def exists(self):
        """Return whether the instance path or supplied path exists."""
        path = type(self).fileName(self) if isinstance(self, QFile) else os.fsdecode(self)
        if path.startswith(":"):
            return QResource(path).isValid()
        from .paths import QDir

        return os.path.exists(QDir._resolve_search_path(path))

    def remove(self):
        """Close and remove the instance file, or remove the supplied path."""
        return QFile._operation(self, QFile.RemoveError, os.unlink, close=True)

    def rename(self, newName):
        """Move to a new name without overwriting an existing file."""
        def move(path):
            if os.name == "nt":
                os.rename(path, newName)
                return
            try:
                os.link(path, newName, follow_symlinks=False)
            except OSError as error:
                if error.errno != errno.EXDEV or not stat.S_ISREG(os.lstat(path).st_mode):
                    raise
                if not QFile.copy(path, newName):
                    raise OSError("Could not copy file to the destination") from error
            try:
                os.unlink(path)
            except OSError:
                os.unlink(newName)
                raise

        if not QFile._operation(self, QFile.RenameError, move, close=True):
            return False
        if isinstance(self, QFile):
            self._filename = os.fsdecode(newName)
        return True

    def copy(self, newName):
        """Copy contents to a new file with the same permissions."""
        def copy_to(path):
            source = QFile(path)
            if not source.open(QFile.ReadOnly):
                raise OSError(source.errorString())
            try:
                with open(newName, "xb") as output:
                    try:
                        shutil.copyfileobj(source._file, output)
                        if not path.startswith(":"):
                            shutil.copymode(path, newName)
                    except OSError:
                        output.close()
                        os.unlink(newName)
                        raise
            finally:
                source.close()
        return QFile._operation(self, QFile.CopyError, copy_to)

    def link(self, linkName):
        """Create a symbolic link to the instance file or supplied path."""
        return QFile._operation(self, QFile.RenameError,
                                lambda path: os.symlink(os.path.abspath(path), linkName))

    @staticmethod
    def _operation(source, code, operation, *, close=False):
        device = source if isinstance(source, QFile) else None
        if device is not None:
            if close:
                device.close()
            device.unsetError()
        try:
            operation(device.fileName() if device is not None else os.fsdecode(source))
            return True
        except OSError as error:
            return device._fail(code, error) if device is not None else False


def _cleanup_path(state):
    path, auto, directory, stream = state
    if stream is not None and not stream.closed:
        try:
            stream.close()
        except OSError:
            pass
    if path and auto:
        try:
            shutil.rmtree(path) if directory else os.unlink(path)
        except OSError:
            pass


def _temp_path(template, *, directory):
    matches = list(re.finditer(r"X{6,}", os.path.basename(template)))
    if not matches:
        template += ".XXXXXX"
        matches = list(re.finditer(r"X{6,}", os.path.basename(template)))
    match = matches[-1]
    folder, pattern = os.path.split(os.path.abspath(template))
    for _ in range(100):
        token = "".join(secrets.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in match.group())
        path = os.path.join(folder, pattern[:match.start()] + token + pattern[match.end():])
        try:
            if directory:
                os.mkdir(path, 0o700)
                return path, None
            return path, os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
        except FileExistsError:
            continue
    raise FileExistsError(template)


class _PathCleanup:
    """Track a pending save path independently of the device lifetime."""

    def _init_cleanup(self, directory=False):
        self._cleanup_state = ["", True, directory, None]
        self._cleanup = finalize(self, _cleanup_path, self._cleanup_state)


class QSaveFile(QFileDevice, _PathCleanup):
    """Write a replacement file and publish its contents with atomic commit."""

    def __init__(self, filename="", parent=None):
        if isinstance(filename, QObject):
            parent, filename = filename, ""
        super().__init__(parent)
        self._filename = os.fsdecode(filename)
        self._init_cleanup()

    def fileName(self):
        """Return the destination filename."""
        return self._filename

    def setFileName(self, name):
        """Set the destination while no save is open."""
        if not type(self).isOpen(self):
            self._filename = os.fsdecode(name)

    def open(self, mode):
        """Create a temporary file next to the resolved destination."""
        if type(self).isOpen(self) or mode & self.ReadWrite != self.WriteOnly or mode & self.Append:
            return False
        type(self).unsetError(self)
        self._target = os.path.realpath(self._filename)
        try:
            if not self._filename or self._filename.startswith(":") or os.path.isdir(self._target):
                raise OSError("invalid save destination")
            fd, path = tempfile.mkstemp(prefix=".kestrel-save-", dir=os.path.dirname(self._target))
            self._cleanup_state[0] = path
            self._cleanup_state[3] = self._file = os.fdopen(fd, "wb", buffering=0)
            if os.path.exists(self._target):
                shutil.copymode(self._target, path)
        except OSError as error:
            _virtual(self, "close")()
            return self._fail(self.OpenError, error)
        return super().open(mode)

    def close(self):
        """Discard any uncommitted temporary file."""
        if self._closing_device:
            return
        super().close()
        _cleanup_path(self._cleanup_state)
        self._cleanup_state[0] = ""
        self._cleanup_state[3] = None

    def cancelWriting(self):
        """Make the current save ineligible for commit."""
        if type(self).isOpen(self):
            self._fail(self.WriteError, "Writing canceled")

    def writeData(self, data):
        """Write only while the save has no recorded error."""
        return super().writeData(data) if type(self).error(self) == self.NoError else -1

    def commit(self):
        """Close and atomically replace the destination if writing succeeded."""
        if not type(self).isOpen(self):
            return False
        path = self._cleanup_state[0]
        try:
            if type(self).error(self) != self.NoError:
                return False
            self._file.flush()
            os.fsync(type(self).handle(self))
            super().close()
            if type(self).error(self) != self.NoError:
                return False
            os.replace(path, self._target)
            return True
        except OSError as error:
            return self._fail(self.RenameError, error)
        finally:
            _virtual(self, "close")()


class QTemporaryFile(QFile, _PathCleanup):
    """Own a unique temporary file created on the first open."""

    def __init__(self, templateName=None, parent=None):
        if isinstance(templateName, QObject):
            parent, templateName = templateName, None
        super().__init__("", parent)
        self._template = (os.fsdecode(templateName) if templateName is not None
                          else os.path.join(tempfile.gettempdir(), "kestrelui.XXXXXX"))
        self._init_cleanup()

    def autoRemove(self):
        """Return whether destruction removes the file."""
        return self._cleanup_state[1]

    def setAutoRemove(self, remove):
        """Choose whether destruction removes the file."""
        self._cleanup_state[1] = bool(remove)

    def fileTemplate(self):
        """Return the template for the generated filename."""
        return self._template

    def setFileTemplate(self, name):
        """Change the template used on first open."""
        self._template = os.fsdecode(name)

    def open(self, mode=QIODevice.ReadWrite):
        """Create a private file or reopen the file previously created."""
        if type(self).isOpen(self):
            return False
        base_mode = self.OpenMode(mode)
        if base_mode & self.Append:
            base_mode |= self.WriteOnly
        if not base_mode & self.ReadWrite:
            return False
        if type(self).fileName(self):
            if not super().open(base_mode | self.ExistingOnly):
                return False
            self._cleanup_state[3] = self._file
            return True
        try:
            path, fd = _temp_path(self._template, directory=False)
            self._cleanup_state[0] = self._filename = path
            self._cleanup_state[3] = self._file = os.fdopen(fd, "r+b", buffering=0)
            return QIODevice.open(self, base_mode)
        except OSError as error:
            return self._fail(self.OpenError, error)

    def rename(self, newName):
        """Rename the temporary file and update its cleanup path."""
        if not super().rename(newName):
            return False
        self._cleanup_state[0] = type(self).fileName(self)
        return True

    def _destroy(self):
        super()._destroy()
        self._cleanup()


class QTemporaryDir(_PathCleanup):
    """Own a unique directory whose contents are removed on destruction."""

    def __init__(self, templateName=None):
        self._init_cleanup(directory=True)
        self._error_string = ""
        template = (os.fsdecode(templateName) if templateName is not None
                    else os.path.join(tempfile.gettempdir(), "kestrelui.XXXXXX"))
        try:
            self._cleanup_state[0], _ = _temp_path(template, directory=True)
        except OSError as error:
            self._error_string = str(error)

    def path(self):
        """Return the generated directory path."""
        return self._cleanup_state[0]

    def filePath(self, fileName):
        """Return a path relative to the temporary directory."""
        return os.path.join(self.path(), fileName) if self.isValid() else ""

    def isValid(self):
        """Return whether a temporary directory was created."""
        return bool(self.path())

    def errorString(self):
        """Return the directory creation or removal error."""
        return self._error_string

    def autoRemove(self):
        """Return whether destruction removes the directory."""
        return self._cleanup_state[1]

    def setAutoRemove(self, remove):
        """Choose whether destruction removes the directory."""
        self._cleanup_state[1] = bool(remove)

    def remove(self):
        """Recursively remove the temporary directory immediately."""
        if not self.isValid():
            return False
        try:
            shutil.rmtree(self.path())
        except OSError as error:
            self._error_string = str(error)
            return False
        self._cleanup_state[0] = ""
        return True
