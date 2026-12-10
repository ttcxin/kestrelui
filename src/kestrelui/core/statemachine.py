"""Hierarchical, event-driven state charts and their transition objects."""

from collections import deque
from copy import copy
from enum import IntEnum
from itertools import count
from threading import RLock
from weakref import WeakKeyDictionary, ref

from kestrelui.core._dispatch import _class_method, _signal

from .animation import QAnimationGroup, QPropertyAnimation
from .application import QCoreApplication
from .events import QEvent
from .metaobject import _signature
from .object import QObject, _read_named_property, _write_named_property
from .qt import Qt
from .signals import Signal, _BoundSignal


class QAbstractState(QObject):
    """A state with entry and exit callbacks and an active configuration flag."""

    entered = Signal()
    exited = Signal()
    activeChanged = Signal(bool)

    def __init__(self, parent=None):
        self._active = False
        super().__init__(parent)

    def active(self):
        """Return whether the state is in the current configuration."""
        return self._active

    def parentState(self):
        """Return the immediate enclosing state."""
        parent = type(self).parent(self)
        return parent if isinstance(parent, QState) else None

    def machine(self):
        """Return the nearest enclosing state machine."""
        return next((state for state in _ancestors(self)
                     if isinstance(state, QStateMachine)), None)

    def onEntry(self, event):
        """Handle the event that caused this state to be entered."""

    def onExit(self, event):
        """Handle the event that caused this state to be exited."""


class QState(QAbstractState):
    """A state that can own transitions, assignments and nested states."""

    class ChildMode(IntEnum):
        """Choose one child or activate every region."""
        ExclusiveStates = 0
        ParallelStates = 1

    class RestorePolicy(IntEnum):
        """Control whether state assignments are restored when they end."""
        DontRestoreProperties = 0
        RestoreProperties = 1

    ExclusiveStates = ChildMode.ExclusiveStates
    ParallelStates = ChildMode.ParallelStates
    DontRestoreProperties = RestorePolicy.DontRestoreProperties
    RestoreProperties = RestorePolicy.RestoreProperties

    finished = Signal()
    propertiesAssigned = Signal()
    childModeChanged = Signal()
    initialStateChanged = Signal()
    errorStateChanged = Signal()

    def __init__(self, childMode=ExclusiveStates, parent=None):
        if isinstance(childMode, QState) or childMode is None:
            parent, childMode = childMode, self.ExclusiveStates
        self._child_mode = self.ChildMode(childMode)
        self._initial = self._error_state = None
        self._assignments = {}
        super().__init__(parent)

    def childMode(self):
        """Return the activation mode for this state's children."""
        return self._child_mode

    def setChildMode(self, mode):
        """Set whether this state's children are exclusive or parallel."""
        mode = self.ChildMode(mode)
        if mode != self._child_mode:
            self._child_mode = mode
            _signal(self, "childModeChanged").emit()

    def initialState(self):
        """Return the initial child of an exclusive state."""
        return _live(self._initial)

    def setInitialState(self, state):
        """Set the child to enter by default."""
        if state is not None and state.parentState() is not self:
            return
        if type(self).initialState(self) is not state:
            self._initial = ref(state) if state is not None else None
            _signal(self, "initialStateChanged").emit()

    def errorState(self):
        """Return the local recovery state."""
        return _live(self._error_state)

    def setErrorState(self, state):
        """Set the recovery state for errors in this part of the machine."""
        if type(self).errorState(self) is not state:
            self._error_state = ref(state) if state is not None else None
            _signal(self, "errorStateChanged").emit()

    def transitions(self):
        """Return outgoing transitions in insertion order."""
        return [child for child in type(self).children(self) if isinstance(child, QAbstractTransition)]

    def addTransition(self, *args):
        """Add a transition object, bound signal and target, or eventless target."""
        if len(args) == 1 and isinstance(args[0], QAbstractTransition):
            transition = args[0]
            old_machine = transition.machine()
            transition.setParent(self)
            if old_machine is not None:
                old_machine._refresh_inputs()
            transition._refresh()
            return None
        if len(args) == 1 and isinstance(args[0], QAbstractState):
            transition = _EventlessTransition(self)
        elif len(args) in (2, 3):
            transition = QSignalTransition(*args[:-1], sourceState=self)
        else:
            raise TypeError("expected a transition, a target, or a signal and target")
        transition.setTargetState(args[-1])
        return transition

    def removeTransition(self, transition):
        """Detach an outgoing transition without deleting it."""
        if transition.sourceState() is self:
            transition.setParent(None)
            machine = self if isinstance(self, QStateMachine) else type(self).machine(self)
            if machine is not None:
                machine._refresh_inputs()

    def assignProperty(self, obj, name, value):
        """Set a QObject property to value each time this state is entered."""
        name = name.decode() if isinstance(name, bytes) else str(name)
        self._assignments[ref(obj), name] = value


class QFinalState(QAbstractState):
    """A terminal child that reports completion to its enclosing state."""


class QHistoryState(QAbstractState):
    """A pseudostate that recalls the last configuration of its parent."""

    class HistoryType(IntEnum):
        """Specify the depth of the configuration to remember."""
        ShallowHistory = 0
        DeepHistory = 1

    ShallowHistory = HistoryType.ShallowHistory
    DeepHistory = HistoryType.DeepHistory
    defaultStateChanged = Signal()
    defaultTransitionChanged = Signal()
    historyTypeChanged = Signal()

    def __init__(self, historyType=ShallowHistory, parent=None):
        if isinstance(historyType, QState) or historyType is None:
            parent, historyType = historyType, self.ShallowHistory
        self._history_type = self.HistoryType(historyType)
        self._default = None
        super().__init__(parent)

    def historyType(self):
        """Return the configured history depth."""
        return self._history_type

    def setHistoryType(self, historyType):
        """Choose shallow child history or deep leaf history."""
        historyType = self.HistoryType(historyType)
        if historyType != self._history_type:
            self._history_type = historyType
            _signal(self, "historyTypeChanged").emit()

    def defaultState(self):
        """Return the single fallback target of the default transition."""
        return self._default.targetState() if self._default is not None else None

    def setDefaultState(self, state):
        """Set a fallback state for entry before any history is recorded."""
        if type(self).defaultState(self) is not state:
            transition = _EventlessTransition()
            transition.setTargetState(state)
            type(self).setDefaultTransition(self, transition if state is not None else None)

    def defaultTransition(self):
        """Return the fallback transition executed on first entry."""
        return self._default

    def setDefaultTransition(self, transition):
        """Install a first-entry transition, including any custom action."""
        if transition is self._default:
            return
        previous = type(self).defaultState(self)
        if self._default is not None and self._default.parent() is self:
            self._default.setParent(None)
        self._default = transition
        if transition is not None:
            transition.setParent(self)
        _signal(self, "defaultTransitionChanged").emit()
        if previous is not type(self).defaultState(self):
            _signal(self, "defaultStateChanged").emit()


class QAbstractTransition(QObject):
    """An outgoing transition, with optional targets and animations."""

    class TransitionType(IntEnum):
        """Control whether descendant transitions reenter their source."""
        ExternalTransition = 0
        InternalTransition = 1

    ExternalTransition = TransitionType.ExternalTransition
    InternalTransition = TransitionType.InternalTransition
    triggered = Signal()
    targetStateChanged = Signal()
    targetStatesChanged = Signal()

    def __init__(self, sourceState=None):
        self._targets = []
        self._animations = []
        self._transition_type = self.ExternalTransition
        super().__init__(sourceState)
        self._refresh()

    def sourceState(self):
        """Return the state that owns this outgoing transition."""
        parent = type(self).parent(self)
        return parent if isinstance(parent, QState) else None

    def machine(self):
        """Return the machine containing the source state."""
        source = type(self).sourceState(self)
        return source if isinstance(source, QStateMachine) else source.machine() if source else None

    def targetState(self):
        """Return the first target, if any."""
        return next(iter(type(self).targetStates(self)), None)

    def setTargetState(self, target):
        """Set one target or make this transition targetless."""
        type(self).setTargetStates(self, [] if target is None else [target])

    def targetStates(self):
        """Return the live transition targets in insertion order."""
        return [target for pointer in self._targets if (target := _live(pointer)) is not None]

    def setTargetStates(self, targets):
        """Set the destination states of this transition."""
        targets = list(targets)
        previous = type(self).targetStates(self)
        if previous != targets:
            self._targets = [ref(target) for target in targets]
            if previous[:1] != targets[:1]:
                _signal(self, "targetStateChanged").emit()
            _signal(self, "targetStatesChanged").emit()

    def transitionType(self):
        """Return the current transition type."""
        return self._transition_type

    def setTransitionType(self, transitionType):
        """Set the transition's external or internal activation semantics."""
        self._transition_type = self.TransitionType(transitionType)

    def addAnimation(self, animation):
        """Add an animation to use when this transition assigns properties."""
        if animation not in self._animations:
            self._animations.append(animation)

    def removeAnimation(self, animation):
        """Remove an animation from the transition."""
        if animation in self._animations:
            self._animations.remove(animation)

    def animations(self):
        """Return this transition's animations in insertion order."""
        return [animation for animation in self._animations if not animation._deleted]

    def eventTest(self, event):
        """Return whether this event enables the transition."""
        raise NotImplementedError

    def onTransition(self, event):
        """Run the transition's action after exit and before entry."""

    def _fire(self, event):
        type(self).onTransition(self, event)
        _signal(self, "triggered").emit()

    def _refresh(self):
        machine = type(self).machine(self)
        if machine is not None:
            machine._refresh_inputs()


class _EventlessTransition(QAbstractTransition):
    def eventTest(self, event):
        return event.type() == QEvent.None_


def _signal_signature(signal):
    descriptor, overload = signal._key
    return _signature(descriptor.name, descriptor._overloads[overload])


def _signal_index(sender, bound):
    return sender.metaObject().indexOfSignal(_signal_signature(bound))


class QSignalTransition(QAbstractTransition):
    """Match one overload of a QObject signal and expose its arguments."""

    senderObjectChanged = Signal()
    signalChanged = Signal()

    def __init__(self, sender=None, signal=None, sourceState=None):
        if isinstance(sender, _BoundSignal):
            if signal is not None:
                sourceState = signal
            signal, sender = sender, sender._source()
        elif sender is None and isinstance(signal, _BoundSignal):
            sender = signal._source()
        elif isinstance(sender, QState) and signal is None and sourceState is None:
            sender, sourceState = None, sender
        self._sender = ref(sender) if sender is not None else None
        self._bound = signal if isinstance(signal, _BoundSignal) else None
        self._signal = self._normalize(signal)
        super().__init__(sourceState)

    @staticmethod
    def _normalize(signal):
        if isinstance(signal, _BoundSignal):
            return _signal_signature(signal)
        if signal is None:
            return b""
        if isinstance(signal, str):
            signal = signal.encode()
        return bytes(signal).lstrip(b"2").replace(b" ", b"")

    def senderObject(self):
        """Return the observed signal's sender."""
        return _live(self._sender)

    def setSenderObject(self, sender):
        """Replace the sender while retaining the signal signature."""
        if sender is not type(self).senderObject(self):
            self._sender = ref(sender) if sender is not None else None
            self._bound = None
            self._refresh()
            _signal(self, "senderObjectChanged").emit()

    def signal(self):
        """Return the normalized signal signature as bytes."""
        return self._signal

    def setSignal(self, signal):
        """Set the observed signal signature or bound overload."""
        signature = self._normalize(signal)
        if signature != self._signal or isinstance(signal, _BoundSignal):
            self._signal = signature
            self._bound = signal if isinstance(signal, _BoundSignal) else None
            if self._bound is not None:
                sender = self._bound._source()
                if sender is not type(self).senderObject(self):
                    self._sender = ref(sender)
                    _signal(self, "senderObjectChanged").emit()
            self._refresh()
            _signal(self, "signalChanged").emit()

    def _bound_signal(self):
        sender = type(self).senderObject(self)
        if sender is None or not self._signal:
            return None
        if self._bound is not None:
            return self._bound
        name = self._signal.partition(b"(")[0].decode()
        bound = getattr(sender, name, None)
        if not isinstance(bound, _BoundSignal):
            return None
        if b"(" not in self._signal:
            return bound
        for index in range(len(bound._signal._overloads)):
            candidate = _BoundSignal(sender, bound._signal, index)
            if _signal_signature(candidate) == self._signal:
                return candidate
        return None

    def eventTest(self, event):
        """Match a signal event against the configured sender and overload."""
        if not isinstance(event, QStateMachine.SignalEvent) or event.sender() is not type(self).senderObject(self):
            return False
        bound = self._bound_signal()
        if bound is None:
            return False
        return (event._key == bound._key if event._key is not None
                else event.signalIndex() == _signal_index(event.sender(), bound))


class QEventTransition(QAbstractTransition):
    """Observe a QObject event without consuming it."""

    def __init__(self, object=None, type=None, sourceState=None):
        if isinstance(object, QState) and type is None:
            object, sourceState = None, object
        self._event_source = ref(object) if object is not None else None
        self._event_type = QEvent.None_ if type is None else int(type)
        super().__init__(sourceState)

    def eventSource(self):
        """Return the object whose events are observed."""
        return _live(self._event_source)

    def setEventSource(self, object):
        """Watch events on a different QObject."""
        self._event_source = ref(object) if object is not None else None
        self._refresh()

    def eventType(self):
        """Return the observed QEvent type."""
        return self._event_type

    def setEventType(self, type):
        """Change the event type that enables this transition."""
        self._event_type = int(type)
        self._refresh()

    def eventTest(self, event):
        """Match a wrapped event by source object and event type."""
        return (isinstance(event, QStateMachine.WrappedEvent)
                and event.object() is type(self).eventSource(self)
                and event.event().type() == self._event_type)


def _live(pointer):
    obj = pointer() if pointer is not None else None
    return obj if obj is not None and not obj._deleted else None


def _ancestors(state):
    while (state := state.parentState()) is not None:
        yield state


def _within(state, ancestor):
    return state is ancestor or ancestor in _ancestors(state)


def _children(state):
    return [child for child in state.children()
            if isinstance(child, QAbstractState) and not isinstance(child, QHistoryState)]


def _order(state):
    path = []
    for parent in _ancestors(state):
        path.append(parent.children().index(state))
        state = parent
    return tuple(reversed(path))


def _leaf(state):
    return not isinstance(state, QState) or isinstance(state, QStateMachine) or not _children(state)


class _StateError(Exception):
    def __init__(self, code, state, message):
        super().__init__(message)
        self.code, self.state = code, state


class QStateMachine(QState):
    """Execute a hierarchical state chart on the owning thread's event loop."""

    class Error(IntEnum):
        """Describe a configuration error encountered at runtime."""
        NoError = 0
        NoInitialStateError = 1
        NoDefaultStateInHistoryStateError = 2
        NoCommonAncestorForTransitionError = 3
        StateMachineChildModeSetToParallelError = 4

    class EventPriority(IntEnum):
        """Choose the external event queue."""
        NormalPriority = 0
        HighPriority = 1

    NoError = Error.NoError
    NoInitialStateError = Error.NoInitialStateError
    NoDefaultStateInHistoryStateError = Error.NoDefaultStateInHistoryStateError
    NoCommonAncestorForTransitionError = Error.NoCommonAncestorForTransitionError
    StateMachineChildModeSetToParallelError = Error.StateMachineChildModeSetToParallelError
    NormalPriority = EventPriority.NormalPriority
    HighPriority = EventPriority.HighPriority

    started = Signal()
    stopped = Signal()
    runningChanged = Signal(bool)

    class SignalEvent(QEvent):
        """Carry a sender, signal index and snapshot of the emitted arguments."""

        def __init__(self, sender, signalIndex, arguments):
            super().__init__(QEvent.StateMachineSignal)
            self._sender = ref(sender) if sender is not None else None
            self._index = int(signalIndex)
            self._arguments = tuple(arguments)
            self._key = None

        def sender(self):
            """Return the signal sender if still alive."""
            return _live(self._sender)

        def signalIndex(self):
            """Return the sender's meta-object method index."""
            return self._index

        def arguments(self):
            """Return a list of the signal's arguments."""
            return list(self._arguments)

    class WrappedEvent(QEvent):
        """Carry an event observed on a QObject."""

        def __init__(self, object, event):
            super().__init__(QEvent.StateMachineWrapped)
            self._object = ref(object) if object is not None else None
            self._event = event

        def object(self):
            """Return the object that received the original event."""
            return _live(self._object)

        def event(self):
            """Return the observed event."""
            return self._event

    _work_event = QEvent.registerEventType()

    def __init__(self, childMode=QState.ExclusiveStates, parent=None):
        if isinstance(childMode, QObject) or childMode is None:
            parent, childMode = childMode, self.ExclusiveStates
        super().__init__(childMode)
        if parent is not None:
            type(self).setParent(self, parent)
        self._running = self._starting = self._stopping = False
        self._processing = self._scheduled = False
        self._lock = RLock()
        self._queues = (deque(), deque(), deque())  # normal, high, internal
        self._delayed = {}
        self._event_ids = count()
        self._configuration = set()
        self._completed = set()
        self._history = {}
        self._error = self.NoError
        self._error_string = ""
        self._restore = self.DontRestoreProperties
        self._saved = {}
        self._animated = True
        self._default_animations = []
        self._jobs = {}
        self._pending_assignments = {}
        self._signal_links = {}
        self._event_sources = WeakKeyDictionary()

    def addState(self, state):
        """Add a state at the top level of this machine."""
        state.setParent(self)

    def removeState(self, state):
        """Detach a top-level state without deleting it."""
        if state.parentState() is self:
            state.setParent(None)

    def configuration(self):
        """Return a copy of the active state set."""
        return self._configuration.copy()

    def isRunning(self):
        """Return whether the machine is processing its state chart."""
        return self._running

    def setRunning(self, running):
        """Request an asynchronous start or stop."""
        (_class_method(self, 'start') if running else _class_method(self, "stop"))()

    def start(self):
        """Queue entry into the initial configuration."""
        with self._lock:
            if not self._running and not self._starting:
                self._starting = True
                self._schedule()

    def stop(self):
        """Request a stop after the current microstep."""
        with self._lock:
            if self._running or self._starting:
                self._stopping = True
                self._schedule()

    def isAnimated(self):
        """Return whether transitions may animate property assignments."""
        return self._animated

    def setAnimated(self, enabled):
        """Enable or disable animation of property assignments."""
        self._animated = bool(enabled)

    def addDefaultAnimation(self, animation):
        """Register a fallback animation for matching assignments."""
        if animation not in self._default_animations:
            self._default_animations.append(animation)

    def removeDefaultAnimation(self, animation):
        """Remove a fallback animation."""
        if animation in self._default_animations:
            self._default_animations.remove(animation)

    def defaultAnimations(self):
        """Return the machine's live fallback animations."""
        return [animation for animation in self._default_animations if not animation._deleted]

    def globalRestorePolicy(self):
        """Return the policy for properties after their assigning states exit."""
        return self._restore

    def setGlobalRestorePolicy(self, policy):
        """Choose whether to restore property values after an assignment ends."""
        self._restore = self.RestorePolicy(policy)

    def error(self):
        """Return the latest state chart error code."""
        return self._error

    def errorString(self):
        """Return a description of the latest state chart error."""
        return self._error_string

    def clearError(self):
        """Clear the error code and description."""
        self._error, self._error_string = self.NoError, ""

    def postEvent(self, event, priority=NormalPriority):
        """Queue an external event in normal or high priority order."""
        self._enqueue(event, self.EventPriority(priority))

    def postDelayedEvent(self, event, delay):
        """Queue an event after delay milliseconds and return its cancellation ID."""
        delay = int(delay)
        with self._lock:
            if not self._running or delay < 0:
                return -1
            event_id = next(self._event_ids)
            machine = ref(self)

            def deliver():
                receiver = _live(machine)
                if receiver is not None:
                    receiver._deliver_delayed(event_id)

            timer = self._thread_data._add_timer(self, delay, deliver)
            self._delayed[event_id] = (timer, event)
            return event_id

    def cancelDelayedEvent(self, id):
        """Cancel a delayed event that has not reached the event queue."""
        with self._lock:
            record = self._delayed.pop(id, None)
            if record is None:
                return False
            self._thread_data._remove_timer(record[0])
            return True

    def _deliver_delayed(self, event_id):
        with self._lock:
            record = self._delayed.pop(event_id, None)
            if record is not None:
                type(self).postEvent(self, record[1])

    def _schedule(self):
        if not self._scheduled and not self._processing and not self._destroying:
            self._scheduled = True
            QCoreApplication.postEvent(self, QEvent(self._work_event))

    def _enqueue(self, event, queue):
        with self._lock:
            if (self._running or self._starting) and not self._destroying:
                self._queues[queue].append(event)
                self._schedule()

    def _refresh_inputs(self):
        if not self._running:
            return
        signals, sources = {}, {}
        for state in (*self._configuration, self):
            if not isinstance(state, QState) or (isinstance(state, QStateMachine) and state is not self):
                continue
            for transition in state.transitions():
                if isinstance(transition, QSignalTransition):
                    bound = transition._bound_signal()
                    if bound is not None:
                        signals[bound._owner, bound._key] = bound
                elif isinstance(transition, QEventTransition):
                    source = transition.eventSource()
                    if source is not None and source is not self:
                        sources.setdefault(source, set()).add(transition.eventType())
        for key in self._signal_links.keys() - signals.keys():
            bound, connection = self._signal_links.pop(key)
            if _live(bound._owner) is not None and connection._active:
                bound.disconnect(connection)
        for key in signals.keys() - self._signal_links.keys():
            bound = signals[key]
            index = _signal_index(bound._source(), bound)

            def collect(*args, bound=bound, index=index, machine=ref(self)):
                receiver, sender = _live(machine), _live(bound._owner)
                if receiver is not None and sender is not None:
                    event = QStateMachine.SignalEvent(sender, index, args)
                    event._key = bound._key
                    receiver._enqueue(event, 2)

            self._signal_links[key] = bound, bound.connect(collect, Qt.DirectConnection)
        for source in self._event_sources.keys() - sources.keys():
            if not source._deleted:
                source.removeEventFilter(self)
        for source in sources.keys() - self._event_sources.keys():
            source.installEventFilter(self)
        self._event_sources = WeakKeyDictionary(sources)

    def eventFilter(self, watched, event):
        """Queue relevant observed events while letting delivery continue."""
        if event.type() in self._event_sources.get(watched, ()):
            self._enqueue(self.WrappedEvent(watched, copy(event)), 2)
        return False

    def event(self, event):
        """Run queued work in the machine's affinity thread."""
        if event.type() != self._work_event:
            return super().event(event)
        with self._lock:
            self._scheduled = False
            if self._processing:
                return True
            self._processing = True
        try:
            self._run()
        finally:
            with self._lock:
                self._processing = False
                if self._starting or self._stopping or (self._running and any(self._queues)):
                    self._schedule()
        return True

    def _run(self):
        empty = QEvent(QEvent.None_)
        if self._starting:
            self._starting = False
            self._reset_configuration(empty)
            self._history.clear()
            type(self).clearError(self)
            self._running = True
            self._refresh_inputs()
            try:
                if type(self).childMode(self) == self.ParallelStates:
                    raise _StateError(self.StateMachineChildModeSetToParallelError, self,
                                      "the machine itself cannot be a parallel state")
                self._step([], empty, initial=self._initial_child(self))
            except _StateError as error:
                self._recover(error, empty)
            if self._running:
                _signal(self, "runningChanged").emit(True)
                _signal(self, "started").emit()
        while self._running:
            if self._stopping:
                self._halt(_signal(self, "stopped"))
                break
            if self in self._completed:
                self._halt(_signal(self, "finished"))
                break
            event = empty
            try:
                transitions = self._select(event)
                if not transitions:
                    with self._lock:
                        queue = next((q for q in reversed(self._queues) if q), None)
                        if queue is None:
                            break
                        event = queue.popleft()
                    transitions = self._select(event)
                if transitions:
                    self._step(transitions, event)
            except _StateError as error:
                self._recover(error, event)

    def _reset_configuration(self, event):
        self._configuration.difference_update(state for state in tuple(self._configuration) if state._deleted)
        for state in sorted(self._configuration, key=_order, reverse=True):
            self._exit(state, event)
        self._completed.clear()
        for key, value in self._saved.items():
            self._write(key, value)
        self._saved.clear()

    def _halt(self, signal=None):
        with self._lock:
            self._running = self._stopping = False
            for queue in self._queues:
                queue.clear()
            for event_id in tuple(self._delayed):
                type(self).cancelDelayedEvent(self, event_id)
        for bound, connection in self._signal_links.values():
            if _live(bound._owner) is not None and connection._active:
                bound.disconnect(connection)
        self._signal_links.clear()
        for source in self._event_sources:
            if not source._deleted:
                source.removeEventFilter(self)
        self._event_sources.clear()
        for animation in tuple(self._jobs):
            self._finish_animation(animation, notify=False)
        if signal is not None:
            _signal(self, "runningChanged").emit(False)
            signal.emit()

    def _destroy(self):
        if not self._deleted and not self._destroying:
            self._starting = False
            self._halt()
        super()._destroy()

    def onEntry(self, event):
        """Start this machine when it is used as a state in another machine."""
        type(self).start(self)

    def onExit(self, event):
        """Stop this machine when its containing chart leaves it."""
        type(self).stop(self)

    def _initial_child(self, state):
        initial = state.initialState()
        if initial is None or initial.parentState() is not state:
            raise _StateError(self.NoInitialStateError, state,
                              f"no initial state for {state.objectName() or type(state).__name__}")
        return initial

    def _resolve(self, targets, history=None, visiting=frozenset()):
        resolved, defaults = [], []
        for target in targets:
            if not isinstance(target, QHistoryState):
                resolved.append(target)
                continue
            if target in visiting:
                raise _StateError(self.NoDefaultStateInHistoryStateError, target, "cyclic history defaults")
            remembered = (self._history if history is None else history).get(target, ())
            candidates = [state for pointer in remembered if (state := _live(pointer)) is not None
                          and _within(state, target.parentState())]
            if not candidates:
                transition = target.defaultTransition()
                if transition is None or not transition.targetStates():
                    raise _StateError(self.NoDefaultStateInHistoryStateError, target,
                                      "history state has no default target")
                defaults.append(transition)
                candidates = transition.targetStates()
            states, actions = self._resolve(candidates, history, visiting | {target})
            resolved.extend(states)
            defaults.extend(actions)
        return resolved, defaults

    def _domain(self, transition):
        source = transition.sourceState()
        targets = transition.targetStates()
        if not targets:
            return None
        if source is self or (transition.transitionType() == transition.InternalTransition
                              and all(target is not source and _within(target, source) for target in targets)):
            if all(target is not self and target.machine() is self for target in targets):
                return source
        else:
            for candidate in _ancestors(source):
                if candidate.childMode() == QState.ExclusiveStates and all(
                        target is not candidate and _within(target, candidate)
                        and target.machine() is self for target in targets):
                    return candidate
                if candidate is self:
                    break
        raise _StateError(self.NoCommonAncestorForTransitionError, source,
                          "transition targets have no common enclosing compound state")

    def _exits(self, domain):
        if domain is None:
            return set()
        return {state for state in self._configuration if state is not domain and _within(state, domain)}

    def _select(self, event):
        candidates = {}
        tested = {}
        for leaf in sorted(self._configuration, key=_order):
            if not _leaf(leaf):
                continue
            for state in (leaf, *_ancestors(leaf)):
                match = None
                if isinstance(state, QState) and not (isinstance(state, QStateMachine) and state is not self):
                    if state not in tested:
                        tested[state] = next((t for t in state.transitions() if t.eventTest(event)), None)
                    match = tested[state]
                if match is not None:
                    if match not in candidates:
                        domain = self._domain(match)
                        candidates[match] = domain, self._exits(domain)
                    break
                if state is self:
                    break
        selected = {}
        for transition, (domain, exits) in candidates.items():
            conflicts = [other for other, (_, previous) in selected.items() if exits & previous]
            if all(other.sourceState() is not transition.sourceState()
                   and _within(transition.sourceState(), other.sourceState()) for other in conflicts):
                for other in conflicts:
                    del selected[other]
                selected[transition] = domain, exits
        return [(transition, domain, exits) for transition, (domain, exits) in selected.items()]

    def _remember(self, exits):
        history = self._history.copy()
        for parent in exits:
            if not isinstance(parent, QState):
                continue
            for child in parent.children():
                if isinstance(child, QHistoryState):
                    states = (state for state in self._configuration if state is not parent and
                              (state.parentState() is parent if child.historyType() == child.ShallowHistory
                               else _leaf(state) and _within(state, parent)))
                    history[child] = tuple(ref(state) for state in sorted(states, key=_order))
        return history

    def _entry_plan(self, targets, remaining, history):
        entering, defaults = set(), {}

        def add(target):
            if target in entering or target in remaining:
                return
            if isinstance(target, QHistoryState):
                states, actions = self._resolve([target], history)
                defaults.setdefault(target.parentState(), []).extend(actions)
                for state in states:
                    add(state)
                return
            if target.machine() is not self:
                raise _StateError(self.NoCommonAncestorForTransitionError, target,
                                  "entry target is outside this machine")
            for state in (target, *_ancestors(target)):
                if state is self or state in remaining:
                    break
                entering.add(state)

        for target in targets:
            add(target)
        checked = set()
        fill = {state for state in remaining if isinstance(state, QState)
                and state.childMode() == QState.ParallelStates}
        while unchecked := (entering | fill) - checked:
            for state in sorted(unchecked, key=_order):
                checked.add(state)
                if _leaf(state):
                    continue
                children = _children(state)
                if state.childMode() == self.ParallelStates:
                    for child in children:
                        add(child)
                else:
                    selected = sum(child in entering or child in remaining for child in children)
                    if not selected:
                        add(self._initial_child(state))
                    elif selected > 1:
                        raise _StateError(self.NoCommonAncestorForTransitionError, state,
                                          "multiple targets require separate parallel regions")
        roots = sum(state.parentState() is self for state in entering | remaining)
        if roots > 1:
            raise _StateError(self.NoCommonAncestorForTransitionError, self,
                              "multiple targets require separate parallel regions")
        return sorted(entering, key=_order), defaults

    def _step(self, transitions, event, *, initial=None, forced_exits=()):
        exits = set(forced_exits)
        targets = [] if initial is None else [initial]
        animations = []
        for transition, _, departing in transitions:
            exits.update(departing)
            targets.extend(transition.targetStates())
            animations.extend(transition.animations())
        history = self._remember(exits)
        remaining = self._configuration - exits
        entering, defaults = self._entry_plan(targets, remaining, history)
        self._history = history
        previous = self._effective_assignments(self._configuration)
        incoming = {key for state in entering if isinstance(state, QState) for key in state._assignments}
        for state in sorted(exits, key=_order, reverse=True):
            self._exit(state, event, incoming)
        for transition, _, _ in transitions:
            transition._fire(event)
        for actions in defaults.values():
            for transition in actions:
                animations.extend(transition.animations())
        current = self._effective_assignments(remaining | set(entering))
        changes = {}
        if self._restore == self.RestoreProperties:
            for key, (state, _) in previous.items():
                if state in exits and key not in current and key in self._saved:
                    changes[key] = None, self._saved.pop(key)
                elif state in exits and key in current:
                    changes[key] = current[key]
        for key, (state, value) in current.items():
            if state in entering:
                if self._restore == self.RestoreProperties and key not in self._saved:
                    self._saved[key] = self._read(key)
                changes[key] = state, value
        plans = self._plan_animations(changes, [*animations, *type(self).defaultAnimations(self)])
        by_state, jobs = {}, {}
        for key, (state, value) in changes.items():
            if key in plans:
                animation, records = plans[key]
                jobs[animation] = records
                if state in entering:
                    self._pending_assignments.setdefault(state, set()).add(animation)
            elif state in entering:
                by_state.setdefault(state, []).append((key, value))
            else:
                self._write(key, value)
        # A parent sees its own assignment in its entry hook even if a child overrides it.
        for state in entering:
            if isinstance(state, QState):
                for key, value in state._assignments.items():
                    if key in current and current[key][0] is not state:
                        by_state.setdefault(state, []).append((key, value))
        for parent in tuple(defaults):
            if parent not in entering:
                for transition in defaults.pop(parent):
                    transition._fire(event)
        for state in entering:
            self._configuration.add(state)
            self._refresh_inputs()
            for key, value in by_state.get(state, ()):
                self._write(key, value)
            state.onEntry(event)
            state._active = True
            _signal(state, "activeChanged").emit(True)
            _signal(state, "entered").emit()
            if isinstance(state, QState) and state not in self._pending_assignments:
                _signal(state, "propertiesAssigned").emit()
            for transition in defaults.pop(state, ()):
                transition._fire(event)
            self._check_completion(state)
        for animation, records in jobs.items():
            self._start_animation(animation, records)

    def _exit(self, state, event, incoming=frozenset()):
        self._pending_assignments.pop(state, None)
        for animation, (_, records) in tuple(self._jobs.items()):
            if any(owner is state for _, _, owner, _, _ in records):
                self._finish_animation(animation, superseded=incoming)
        state.onExit(event)
        state._active = False
        _signal(state, "activeChanged").emit(False)
        _signal(state, "exited").emit()
        self._configuration.discard(state)
        self._refresh_inputs()
        self._completed.difference_update((state, *_ancestors(state)))

    def _check_completion(self, state):
        if not isinstance(state, QFinalState):
            return
        for parent in _ancestors(state):
            if parent in self._completed:
                break
            children = _children(parent)
            if parent.childMode() == self.ParallelStates:
                complete = all(child in self._completed or
                               (isinstance(child, QFinalState) and child in self._configuration)
                               for child in children)
            else:
                complete = any(isinstance(child, QFinalState) and child in self._configuration
                               for child in children)
            if not complete:
                break
            self._completed.add(parent)
            if parent is not self:
                _signal(parent, "finished").emit()
            else:
                break

    def _recover(self, error, event):
        self._error, self._error_string = error.code, str(error)
        for context in (error.state, *_ancestors(error.state)):
            if isinstance(context, QState) and (target := context.errorState()) is not None:
                boundary = next((ancestor for ancestor in (context, *_ancestors(context))
                                 if (ancestor is self or ancestor in self._configuration)
                                 and target is not ancestor and _within(target, ancestor)), self)
                try:
                    self._step([], event, initial=target, forced_exits=self._exits(boundary))
                    return
                except _StateError as second:
                    self._error, self._error_string = second.code, str(second)
                break
        self._halt(_signal(self, "stopped"))

    @staticmethod
    def _effective_assignments(states):
        result = {}
        for state in sorted(states, key=_order):
            if isinstance(state, QState):
                result.update((key, (state, value)) for key, value in state._assignments.items() if _live(key[0]))
        return result

    @staticmethod
    def _read(key):
        pointer, name = key
        obj = _live(pointer)
        if obj is not None:
            return _read_named_property(obj, name)

    @staticmethod
    def _write(key, value):
        pointer, name = key
        obj = _live(pointer)
        if obj is not None:
            _write_named_property(obj, name, value)

    @staticmethod
    def _property_animations(animation):
        if isinstance(animation, QPropertyAnimation):
            yield animation
        elif isinstance(animation, QAnimationGroup):
            for index in range(animation.animationCount()):
                yield from QStateMachine._property_animations(animation.animationAt(index))

    def _plan_animations(self, changes, candidates):
        plans = {}
        if not self._animated:
            return plans
        for animation in dict.fromkeys(candidates):
            records = []
            for child in self._property_animations(animation):
                obj = child.targetObject()
                if obj is None:
                    continue
                key = ref(obj), child.propertyName().decode()
                if key in changes and key not in plans:
                    state, value = changes[key]
                    records.append((child, key, state, value, child.endValue()))
                    plans[key] = animation, records
        return plans

    def _start_animation(self, animation, records):
        if animation in self._jobs:
            self._finish_animation(animation)
        animation.stop()
        for child, _, state, value, _ in records:
            if state is not None:
                self._pending_assignments.setdefault(state, set()).add(animation)
            child.setEndValue(value)
        connection = animation.finished.connect(lambda: self._finish_animation(animation))
        self._jobs[animation] = connection, records
        animation.start()
        if animation.state() == animation.Stopped:
            self._finish_animation(animation)

    def _finish_animation(self, animation, *, notify=True, superseded=frozenset()):
        job = self._jobs.pop(animation, None)
        if job is None:
            return
        connection, records = job
        if not animation._deleted:
            animation.finished.disconnect(connection)
            animation.stop()
        owners = set()
        for child, key, state, value, original_end in records:
            if key not in superseded:
                self._write(key, value)
            if not child._deleted:
                child.setEndValue(original_end)
            if state is not None:
                owners.add(state)
        for state in sorted(owners, key=_order):
            pending = self._pending_assignments.get(state)
            if pending is not None:
                pending.discard(animation)
                if not pending:
                    del self._pending_assignments[state]
                    if notify and state.active():
                        _signal(state, "propertiesAssigned").emit()
