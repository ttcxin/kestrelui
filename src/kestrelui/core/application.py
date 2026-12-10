"""Application singleton and application-wide event delivery."""

import os
from threading import RLock
import weakref

from kestrelui.core._dispatch import _class_method, _signal, _virtual

from .qt import Qt
from .eventloop import QEventLoop, _current_data, _routing_lock
from .events import QEvent
from .object import QObject
from .signals import Signal


class QCoreApplication(QObject):
    """Manage the application event loop, metadata, and event delivery."""

    _instance_ref = None
    _instance_lock = RLock()
    _closing = False
    _name = None
    _organization = ""
    _organization_domain = ""
    _version = ""
    _library_paths = None
    _setuid_allowed = False

    aboutToQuit = Signal()

    def __init__(self, argv):
        import os

        if hasattr(os, "geteuid") and os.getuid() != os.geteuid() and not type(self).isSetuidAllowed():
            raise RuntimeError("setuid applications require explicit opt-in")
        with QCoreApplication._instance_lock:
            if type(self).instance() is not None:
                raise RuntimeError("a QCoreApplication already exists")
            super().__init__()
            self._arguments = list(argv)
            self._translators = []
            self._quit_lock_enabled = True
            self._loop = QEventLoop()
            self._shutting_down = False
            self._default_dispatcher = self._thread_data.dispatcher
            QCoreApplication._closing = False
            QCoreApplication._instance_ref = weakref.ref(self)


    @staticmethod
    def isSetuidAllowed():
        """Return whether startup with a different effective user is permitted."""
        return QCoreApplication._setuid_allowed

    @staticmethod
    def setSetuidAllowed(allow):
        """Opt in to constructing an application from a setuid process."""
        QCoreApplication._setuid_allowed = bool(allow)

    @staticmethod
    def instance():
        """Return the live application singleton, if one exists."""
        ref = QCoreApplication._instance_ref
        instance = ref() if ref is not None else None
        return instance if instance is not None and not instance._deleted else None

    @staticmethod
    def startingUp():
        """Return whether the application singleton is absent."""
        return QCoreApplication.instance() is None

    @staticmethod
    def closingDown():
        """Return whether the application has begun destruction."""
        return QCoreApplication._closing

    @staticmethod
    def arguments():
        """Return a copy of the arguments provided to the application."""
        app = QCoreApplication.instance()
        return list(app._arguments) if app is not None else []

    @staticmethod
    def applicationFilePath():
        """Return the canonical path of the running executable."""
        import sys

        return os.path.realpath(sys.executable) if QCoreApplication.instance() and sys.executable else ""

    @staticmethod
    def applicationDirPath():
        """Return the directory containing the executable."""
        return os.path.dirname(QCoreApplication.applicationFilePath())

    @staticmethod
    def applicationPid():
        """Return this process's operating-system identifier."""
        return os.getpid()

    @staticmethod
    def libraryPaths():
        """Return the configured application plugin search directories."""
        if QCoreApplication._library_paths is not None:
            return QCoreApplication._library_paths.copy()
        paths = os.environ.get("QT_PLUGIN_PATH", "").split(os.pathsep)
        paths.append(QCoreApplication.applicationDirPath())
        return list(dict.fromkeys(os.path.realpath(path) for path in paths
                                  if path and os.path.isdir(path)))

    @staticmethod
    def setLibraryPaths(paths):
        """Replace the application plugin search directory list."""
        QCoreApplication._library_paths = list(dict.fromkeys(os.fspath(path) for path in paths))

    @staticmethod
    def addLibraryPath(path):
        """Prepend an existing directory to the plugin search path."""
        if path and os.path.isdir(path):
            path = os.path.realpath(path)
            paths = QCoreApplication.libraryPaths()
            if path not in paths:
                QCoreApplication.setLibraryPaths([path, *paths])

    @staticmethod
    def removeLibraryPath(path):
        """Remove the matching plugin search directory."""
        if path:
            target = os.path.realpath(path)
            QCoreApplication.setLibraryPaths(path for path in QCoreApplication.libraryPaths()
                                             if os.path.realpath(path) != target)

    @staticmethod
    def eventDispatcher():
        """Return the application's public event dispatcher."""
        from .eventdispatcher import QAbstractEventDispatcher

        app = QCoreApplication.instance()
        return QAbstractEventDispatcher.instance(app.thread()) if app is not None else None

    @staticmethod
    def setEventDispatcher(dispatcher):
        """Install the public event dispatcher for the current application thread."""
        from .eventdispatcher import QAbstractEventDispatcher

        if not isinstance(dispatcher, QAbstractEventDispatcher):
            raise TypeError("expected a QAbstractEventDispatcher")
        data = _current_data()
        with _routing_lock:
            if data._public_dispatcher is not None or data.depth:
                return
            if dispatcher._thread_data is not data:
                raise ValueError("dispatcher belongs to another thread")
            data._public_dispatcher = dispatcher

    @staticmethod
    def hasPendingEvents():
        """Return whether the calling thread has undelivered posted events."""
        data = _current_data()
        with data._lock:
            return bool(data._pending)

    @staticmethod
    def flush():
        """Dispatch posted events on the calling thread."""
        QCoreApplication.sendPostedEvents()

    @staticmethod
    def setApplicationName(name):
        """Set the application name."""
        QCoreApplication._name = str(name)

    @staticmethod
    def applicationName():
        """Return the application name or use the program basename."""
        if QCoreApplication._name is not None:
            return QCoreApplication._name
        args = QCoreApplication.arguments()
        return os.path.basename(args[0]) if args else ""

    @staticmethod
    def setOrganizationName(name):
        """Set the organization name."""
        QCoreApplication._organization = str(name)

    @staticmethod
    def organizationName():
        """Return the organization name."""
        return QCoreApplication._organization

    @staticmethod
    def setOrganizationDomain(domain):
        """Set the Internet domain used to identify the organization."""
        QCoreApplication._organization_domain = str(domain)

    @staticmethod
    def organizationDomain():
        """Return the Internet domain used for native application preferences."""
        return QCoreApplication._organization_domain

    @staticmethod
    def setApplicationVersion(version):
        """Set the application version."""
        QCoreApplication._version = str(version)

    @staticmethod
    def applicationVersion():
        """Return the application version."""
        return QCoreApplication._version

    @staticmethod
    def installTranslator(translator):
        """Install a catalog and notify the application that its language changed."""
        app = QCoreApplication.instance()
        if app is None or translator is None:
            return False
        with QCoreApplication._instance_lock:
            app._translators.insert(0, weakref.ref(translator))
        if not translator.isEmpty():
            app._notify_language_change()
        return True

    @staticmethod
    def removeTranslator(translator):
        """Remove an installed catalog and notify the application."""
        app = QCoreApplication.instance()
        if app is None or translator is None:
            return False
        with QCoreApplication._instance_lock:
            found = any(entry() is translator for entry in app._translators)
            app._translators[:] = [entry for entry in app._translators
                                  if entry() is not None and entry() is not translator]
        if found:
            app._notify_language_change()
        return found

    @staticmethod
    def translate(context, sourceText, disambiguation=None, n=-1):
        """Look up a message in newest-first order and expand the plural count."""
        app = QCoreApplication.instance()
        text = sourceText
        if app is not None:
            with QCoreApplication._instance_lock:
                catalogs = tuple(app._translators)
            for entry in catalogs:
                translator = entry()
                if translator is not None and not translator._deleted:
                    translated = translator.translate(context, sourceText, disambiguation, n)
                    if translated:
                        text = translated
                        break
        return text.replace("%Ln", str(n)).replace("%n", str(n)) if n >= 0 else text

    def _notify_language_change(self):
        event = QEvent(QEvent.LanguageChange)
        if self._thread_data is _current_data():
            type(self).sendEvent(self, event)
        else:
            type(self).postEvent(self, event)

    @staticmethod
    def isQuitLockEnabled():
        """Return whether the last application locker requests an automatic quit."""
        app = QCoreApplication.instance()
        return app is None or app._quit_lock_enabled

    @staticmethod
    def setQuitLockEnabled(enabled):
        """Control automatic quitting when the last application locker leaves."""
        app = QCoreApplication.instance()
        if app is not None:
            app._quit_lock_enabled = bool(enabled)

    def _install_dispatcher(self, dispatcher):
        """Install the main-thread dispatcher from a subclass before entering exec.

        The dispatcher implements AbstractEventDispatcher's processNative and
        wakeUp methods. Call this hook in the application thread after the
        QCoreApplication constructor and outside event processing.
        """
        self._check_alive()
        data = self._thread_data
        if _current_data() is not data or data.depth:
            raise RuntimeError("install the dispatcher outside the application event loop")
        with _routing_lock:
            data.dispatcher = dispatcher

    def installNativeEventFilter(self, filterObj):
        """Install a filter on the application's native event dispatcher."""
        from .eventdispatcher import QAbstractEventDispatcher

        QAbstractEventDispatcher.instance(type(self).thread(self)).installNativeEventFilter(filterObj)

    def removeNativeEventFilter(self, filterObj):
        """Remove a filter from the application's native event dispatcher."""
        from .eventdispatcher import QAbstractEventDispatcher

        QAbstractEventDispatcher.instance(type(self).thread(self)).removeNativeEventFilter(filterObj)

    @staticmethod
    def exec():
        """Run the main loop and emit aboutToQuit before returning its exit code.

        An exit or quit request made before exec supplies the next return code.
        """
        app = QCoreApplication.instance()
        if app is None:
            raise RuntimeError("create a QCoreApplication before entering exec")
        code = app._loop.exec()
        if not app._deleted:
            app._shutting_down = True
            try:
                _signal(app, "aboutToQuit").emit()
                app.sendPostedEvents(event_type=QEvent.DeferredDelete)
            finally:
                app._shutting_down = False
        return code

    exec_ = exec

    @staticmethod
    def exit(returnCode=0):
        """Request the main loop to exit with the specified code."""
        app = QCoreApplication.instance()
        if app is not None and not app._shutting_down:
            app._loop.exit(returnCode)

    @staticmethod
    def quit():
        """Request that the main loop exit with code zero."""
        QCoreApplication.exit()

    @staticmethod
    def processEvents(flags=QEventLoop.AllEvents, maximumTime=None):
        """Process pending work in the calling thread, with an optional time limit."""
        _class_method(QEventLoop(), "processEvents")(flags, maximumTime)

    _attributes = {Qt.AA_SynthesizeMouseForUnhandledTouchEvents}

    @staticmethod
    def setAttribute(attribute, on=True):
        """Enable or disable an application-wide preference."""
        attributes = QCoreApplication._attributes
        (attributes.add if on else attributes.discard)(int(attribute))

    @staticmethod
    def testAttribute(attribute):
        """Return whether this application preference is enabled."""
        return int(attribute) in QCoreApplication._attributes

    @staticmethod
    def sendEvent(receiver, event):
        """Deliver an event synchronously through the application notify hook."""
        receiver._check_alive()
        app = QCoreApplication.instance()
        if app is not None:
            return _virtual(app, "notify")(receiver, event)
        return QCoreApplication._deliver(receiver, event)

    def notify(self, receiver, event):
        """Dispatch an event synchronously. Subclasses can override this hook."""
        self._check_alive()
        if self._filter_event(receiver, event, application=True):
            return True
        return self._deliver(receiver, event, skip_filters=receiver is self)

    @staticmethod
    def _deliver(receiver, event, *, skip_filters=False):
        if not skip_filters and receiver._filter_event(receiver, event):
            return True
        return _virtual(receiver, "event")(event)

    @staticmethod
    def postEvent(receiver, event, priority=0):
        """Queue an event for delivery in the receiver's affinity thread."""
        with _routing_lock:
            receiver._check_alive()
            receiver._thread_data._post(receiver, event, int(priority))

    @staticmethod
    def sendPostedEvents(receiver=None, event_type=0):
        """Deliver a snapshot of matching posted events from the calling thread."""
        data = _current_data()
        if receiver is not None and receiver._thread_data is not data:
            return
        data.depth += 1
        try:
            data._send_posted(receiver, event_type)
        finally:
            data.depth -= 1

    @staticmethod
    def removePostedEvents(receiver, eventType=0):
        """Remove matching posted events, using the current thread for a None receiver."""
        with _routing_lock:
            data = _current_data() if receiver is None else receiver._thread_data
            data._remove(receiver, eventType)

    def event(self, event):
        """Handle application quit events and dispatch other core events."""
        self._check_alive()
        if event.type() == QEvent.Quit:
            type(self).quit()
            return True
        return super().event(event)

    def _destroy(self):
        with QCoreApplication._instance_lock:
            if self._deleted or self._destroying:
                return
            registered = type(self).instance() is self
            if registered:
                QCoreApplication._closing = True
                type(self._loop).exit(self._loop)
        super()._destroy()
        if registered:
            with QCoreApplication._instance_lock, _routing_lock:
                ref = QCoreApplication._instance_ref
                if ref is not None and ref() is self:
                    self._thread_data.dispatcher = self._default_dispatcher
                    QCoreApplication._instance_ref = None
                    QCoreApplication._library_paths = None
