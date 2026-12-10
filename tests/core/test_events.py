"""Object event dispatch, event loop nesting, and application integration."""

import gc
import re
import weakref

import pytest

from kestrelui.core import (
    AbstractEventDispatcher, QChildEvent, QCoreApplication, QDynamicPropertyChangeEvent,
    QEvent, QEventLoop, QObject, QTimer, QTimerEvent, Qt, delete, isDeleted,
)


class Recorder(QObject):
    def __init__(self, parent=None):
        self.events = []
        super().__init__(parent)

    def event(self, event):
        self.events.append(event)
        return super().event(event)


class TaggedEvent(QEvent):
    def __init__(self, label, kind=QEvent.User):
        super().__init__(kind)
        self.label = label


def test_event_acceptance_and_ignore():
    event = QEvent(QEvent.Close)
    assert event.isAccepted()
    event.ignore()
    assert not event.isAccepted()
    event.accept()
    assert event.isAccepted()
    event.setAccepted(False)
    assert not event.isAccepted()


def test_event_type_is_scoped_and_flat():
    assert QEvent.KeyPress is QEvent.Type.KeyPress
    assert QEvent(QEvent.KeyPress).type() == 6


def test_constructed_event_is_not_spontaneous():
    assert not QEvent(QEvent.User).spontaneous()


def test_custom_event_type_registration_honors_free_hint():
    hint = int(QEvent.User) + 42
    assert QEvent.registerEventType(hint) == hint
    other = QEvent.registerEventType(hint)
    assert other != hint
    assert QEvent.User <= other <= QEvent.MaxUser


def test_custom_event_type_is_preserved():
    custom = QEvent.registerEventType()
    assert isinstance(QEvent(custom).type(), QEvent.Type)
    assert QEvent(custom).type() == custom


def test_timer_event_payload():
    event = QTimerEvent(110)
    assert event.type() == QEvent.Timer and event.timerId() == 110


def test_child_event_payload():
    child = QObject()
    added = QChildEvent(QEvent.ChildAdded, child)
    polished = QChildEvent(QEvent.ChildPolished, child)
    removed = QChildEvent(QEvent.ChildRemoved, child)
    assert added.child() is child
    assert added.added() and not added.removed()
    assert polished.polished() and not polished.added()
    assert removed.removed() and not removed.polished()


def test_dynamic_property_event_payload():
    event = QDynamicPropertyChangeEvent("café")
    assert event.type() == QEvent.DynamicPropertyChange
    assert event.propertyName() == b"caf\xc3\xa9"


def test_send_event_calls_custom_event_synchronously(app):
    class Receiver(QObject):
        seen = None

        def customEvent(self, event):
            self.seen = event

    receiver, event = Receiver(), QEvent(QEvent.User)
    assert app.sendEvent(receiver, event)
    assert receiver.seen is event


def test_send_event_works_without_application():
    receiver = Recorder()
    assert QCoreApplication.sendEvent(receiver, QEvent(QEvent.User))
    assert len(receiver.events) == 1


def test_event_filters_global_then_reverse_local_order(app):
    calls = []

    class Filter(QObject):
        def eventFilter(self, watched, event):
            calls.append(self.objectName())
            return False

    receiver = Recorder()
    filters = [Filter() for _ in range(4)]
    for index, obj in enumerate(filters):
        obj.setObjectName(str(index))
        (app if index < 2 else receiver).installEventFilter(obj)
    app.sendEvent(receiver, QEvent(QEvent.User))
    assert calls == ["1", "0", "3", "2"]
    assert len(receiver.events) == 1


def test_global_filter_consumes_event_before_receiver_filter(app):
    class Filter(QObject):
        def eventFilter(self, watched, event):
            return True

    receiver, handler = Recorder(), Filter()
    app.installEventFilter(handler)
    assert app.sendEvent(receiver, QEvent(QEvent.User))
    assert receiver.events == []


def test_local_filter_consumes_event_and_can_be_removed(app):
    class Filter(QObject):
        def eventFilter(self, watched, event):
            return True

    receiver, handler = Recorder(), Filter()
    receiver.installEventFilter(handler)
    app.sendEvent(receiver, QEvent(QEvent.User))
    assert receiver.events == []
    receiver.removeEventFilter(handler)
    app.sendEvent(receiver, QEvent(QEvent.User))
    assert len(receiver.events) == 1


def test_filter_reinstallation_changes_priority(app):
    seen = []

    class Filter(QObject):
        def eventFilter(self, watched, event):
            seen.append(self)
            return False

    receiver, first, second = Recorder(), Filter(), Filter()
    receiver.installEventFilter(first)
    receiver.installEventFilter(second)
    receiver.installEventFilter(first)
    app.sendEvent(receiver, QEvent(QEvent.User))
    assert seen == [first, second]


def test_posted_events_sorted_by_priority_then_fifo(app):
    receiver = Recorder()
    for label, priority in [("one", 0), ("two", 2), ("three", -5), ("four", 2), ("five", 0)]:
        app.postEvent(receiver, TaggedEvent(label), priority)
    app.sendPostedEvents()
    assert [event.label for event in receiver.events] == ["two", "four", "one", "five", "three"]


def test_posts_during_delivery_wait_for_next_iteration(app):
    class Reposter(Recorder):
        def customEvent(self, event):
            if event.label == "first":
                app.postEvent(self, TaggedEvent("later"), 100)

    receiver = Reposter()
    app.postEvent(receiver, TaggedEvent("first"))
    app.postEvent(receiver, TaggedEvent("second"))
    app.processEvents()
    assert [event.label for event in receiver.events] == ["first", "second"]
    app.processEvents()
    assert [event.label for event in receiver.events] == ["first", "second", "later"]


def test_bounded_explicit_pump_can_run_multiple_iterations(app):
    class Reposter(Recorder):
        def customEvent(self, event):
            if event.label == "initial":
                app.postEvent(self, TaggedEvent("follow-up"))

    receiver = Reposter()
    app.postEvent(receiver, TaggedEvent("initial"))
    app.processEvents(QEventLoop.AllEvents, 100)
    assert [event.label for event in receiver.events] == ["initial", "follow-up"]


def test_send_posted_events_can_filter_receiver_and_type(app):
    first, second = Recorder(), Recorder()
    app.postEvent(first, TaggedEvent("first"))
    app.postEvent(second, TaggedEvent("second"))
    app.postEvent(first, TaggedEvent("paint", QEvent.Paint))
    app.sendPostedEvents(first, QEvent.Paint)
    assert [event.label for event in first.events] == ["paint"]
    assert not second.events
    app.sendPostedEvents()
    assert [event.label for event in first.events] == ["paint", "first"]
    assert [event.label for event in second.events] == ["second"]


def test_remove_posted_events_by_receiver_and_type(app):
    first, second = Recorder(), Recorder()
    app.postEvent(first, TaggedEvent("removed"))
    app.postEvent(second, TaggedEvent("retained"))
    app.postEvent(first, TaggedEvent("paint", QEvent.Paint))
    app.removePostedEvents(first, QEvent.User)
    app.sendPostedEvents()
    assert [event.label for event in first.events] == ["paint"]
    assert [event.label for event in second.events] == ["retained"]


def test_remove_posted_events_cancels_undelivered_snapshot_entries(app):
    class Canceller(Recorder):
        def customEvent(self, event):
            app.removePostedEvents(self)

    receiver = Canceller()
    app.postEvent(receiver, TaggedEvent("first"))
    app.postEvent(receiver, TaggedEvent("cancelled"))
    app.sendPostedEvents()
    assert [event.label for event in receiver.events] == ["first"]


def test_excluded_posted_input_waits_for_normal_pump(app):
    receiver = Recorder()
    app.postEvent(receiver, QEvent(QEvent.KeyPress))
    app.postEvent(receiver, QEvent(QEvent.LayoutRequest))
    app.processEvents(QEventLoop.ExcludeUserInputEvents)
    assert [event.type() for event in receiver.events] == [QEvent.LayoutRequest]
    app.processEvents()
    assert [event.type() for event in receiver.events] == [QEvent.LayoutRequest, QEvent.KeyPress]


def test_application_metadata_and_argument_copy(app):
    app.setApplicationName("Sample")
    app.setOrganizationName("Organization")
    app.setApplicationVersion("1.2.3")
    try:
        assert app.applicationName() == "Sample"
        assert app.organizationName() == "Organization"
        assert app.applicationVersion() == "1.2.3"
        args = app.arguments()
        args.append("external")
        assert app.arguments() == ["/example/program", "--flag"]
    finally:
        app.setApplicationName("program")
        app.setOrganizationName("")
        app.setApplicationVersion("")


def test_application_singleton_and_closing_state(app):
    assert QCoreApplication.instance() is app
    assert not app.closingDown()
    with pytest.raises(RuntimeError, match="already exists"):
        QCoreApplication([])
    app.deleteLater()
    app.sendPostedEvents()
    assert app.closingDown()
    assert QCoreApplication.instance() is None


def test_application_exec_returns_exit_code_and_emits_about_to_quit(app):
    seen = []
    app.aboutToQuit.connect(lambda: seen.append("quit"))
    QTimer.singleShot(0, lambda: app.exit(91))
    assert app.exec_() == 91
    assert seen == ["quit"]


def test_application_quit_before_exec_is_consumed_once(app):
    app.quit()
    assert app.exec() == 0
    QTimer.singleShot(0, lambda: app.exit(7))
    assert app.exec() == 7


def test_application_quit_event_exits_loop(app):
    app.postEvent(app, QEvent(QEvent.Quit))
    assert app.exec() == 0


def test_application_shutdown_drains_deferred_deletes(app):
    obj = QObject()
    app.aboutToQuit.connect(obj.deleteLater)
    QTimer.singleShot(0, app.quit)
    app.exec()
    assert isDeleted(obj)


def test_nested_event_loop_exit_codes(app):
    outer, inner = QEventLoop(), QEventLoop()
    seen = []

    def nest():
        assert outer.isRunning()
        QTimer.singleShot(0, lambda: inner.exit(14))
        seen.append(inner.exec_())
        outer.exit(23)

    QTimer.singleShot(0, nest)
    assert outer.exec() == 23
    assert seen == [14]


def test_event_loop_does_not_reenter_itself(app):
    loop = QEventLoop()
    result = []

    def reenter():
        try:
            loop.exec()
        except RuntimeError:
            result.append("rejected")
        finally:
            loop.quit()

    QTimer.singleShot(0, reenter)
    assert loop.exec() == 0
    assert result == ["rejected"]


def test_deferred_delete_waits_until_outer_loop_resumes(app):
    obj = QObject()
    inner = QEventLoop()
    seen = []

    def nested():
        obj.deleteLater()
        app.processEvents()
        seen.append(isDeleted(obj))

        def exit_inner():
            seen.append(isDeleted(obj))
            inner.quit()

        QTimer.singleShot(0, exit_inner)
        inner.exec()
        seen.append(isDeleted(obj))
        QTimer.singleShot(0, app.quit)

    QTimer.singleShot(0, nested)
    assert app.exec() == 0
    assert seen == [False, False, False]
    assert isDeleted(obj)


def test_deferred_delete_created_in_nested_loop_is_delivered_there(app):
    inner, obj = QEventLoop(), QObject()
    obj.destroyed.connect(inner.quit)
    QTimer.singleShot(0, obj.deleteLater)
    assert inner.exec() == 0
    assert isDeleted(obj)


def test_removed_deferred_delete_can_be_rescheduled(app):
    obj = QObject()
    obj.deleteLater()
    app.removePostedEvents(obj, QEvent.DeferredDelete)
    app.processEvents()
    assert not isDeleted(obj)
    obj.deleteLater()
    app.processEvents()
    assert isDeleted(obj)


def test_platform_dispatcher_hook_and_notify_override(app):
    class Dispatcher(AbstractEventDispatcher):
        def __init__(self):
            self.polls = []
            self.wakeups = 0

        def processNative(self, timeout):
            self.polls.append(timeout)
            return False

        def wakeUp(self):
            self.wakeups += 1

    class Application(QCoreApplication):
        def notify(self, receiver, event):
            notifications.append((receiver, event))
            return super().notify(receiver, event)

    app.deleteLater()
    app.sendPostedEvents()
    application = Application([])
    notifications = []
    dispatcher = Dispatcher()
    try:
        application._install_dispatcher(dispatcher)
        receiver, event = Recorder(), QEvent(QEvent.User)
        application.postEvent(receiver, event)
        application.processEvents()
        assert notifications == [(receiver, event)]
        assert dispatcher.wakeups == 1
        assert dispatcher.polls == [0]
    finally:
        application.deleteLater()
        application.sendPostedEvents()


def test_parent_child_events_follow_reparenting():
    one, two, obj = Recorder(), Recorder(), QObject()
    obj.setParent(one)
    obj.setParent(two)
    assert [event.type() for event in one.events] == [QEvent.ChildAdded, QEvent.ChildRemoved]
    assert [event.type() for event in two.events] == [QEvent.ChildAdded]
    assert all(event.child() is obj for event in one.events + two.events)
    assert obj.parent() is two
    assert one.children() == []


def test_children_are_ordered_and_list_is_a_copy():
    parent = QObject()
    first, second = QObject(parent), QObject(parent)
    parent.children().reverse()
    assert parent.children() == [first, second]
    first.setParent(None)
    first.setParent(parent)
    assert parent.children() == [second, first]


def test_find_child_prefers_direct_and_matches_type():
    root = QObject()
    branch = QObject(root)
    nested = Recorder(branch)
    direct = Recorder(root)
    nested.setObjectName("hit")
    direct.setObjectName("hit")
    assert root.findChild(Recorder, "hit") is direct
    assert root.findChild(QTimer, "hit") is None


def test_find_children_match_name_regex_and_recursive_option():
    root = QObject()
    first = Recorder(root)
    branch = QObject(root)
    nested = Recorder(branch)
    last = Recorder(root)
    for obj, name in [(first, "pane1"), (nested, "pane2"), (last, "other")]:
        obj.setObjectName(name)
    assert root.findChildren(Recorder, re.compile(r"pane\d")) == [first, nested]
    assert root.findChildren(Recorder, options=Qt.FindDirectChildrenOnly) == [first, last]
    assert root.findChild(Recorder, "pane2", Qt.FindDirectChildrenOnly) is None


def test_find_child_distinguishes_empty_name_from_no_filter():
    root = QObject()
    named, unnamed = QObject(root), QObject(root)
    named.setObjectName("something")
    assert root.findChild(QObject) is named
    assert root.findChild(QObject, "") is unnamed


def test_parent_cycles_are_rejected():
    parent = QObject()
    child = QObject(parent)
    with pytest.raises(ValueError):
        parent.setParent(child)


def test_destroyed_signal_emits_once_even_when_blocked(app):
    obj, seen = QObject(), []
    obj.destroyed.connect(seen.append)
    obj.blockSignals(True)
    obj.deleteLater()
    obj.deleteLater()
    app.sendPostedEvents()
    app.sendPostedEvents()
    assert seen == [obj]


def test_destroying_parent_destroys_children_and_detaches_from_grandparent(app):
    grandparent = QObject()
    parent = QObject(grandparent)
    child = QObject(parent)
    parent.deleteLater()
    app.processEvents()
    assert isDeleted(parent) and isDeleted(child)
    assert grandparent.children() == []


def test_garbage_collecting_parent_does_not_destroy_surviving_child():
    parent = QObject()
    child = QObject(parent)
    seen = []
    parent.destroyed.connect(seen.append)
    child.destroyed.connect(seen.append)
    del parent
    gc.collect()
    assert child.parent() is None
    assert not isDeleted(child)
    assert not seen


def test_explicit_delete_cascades_and_delivers_destroyed(app):
    parent = QObject()
    child = QObject(parent)
    seen = []
    parent.destroyed.connect(seen.append)
    child.destroyed.connect(seen.append)
    delete(parent)
    assert seen == [parent, child]
    assert isDeleted(parent) and isDeleted(child)


def test_pending_posted_event_keeps_receiver_alive(app):
    received = []

    class Receiver(QObject):
        def customEvent(self, event):
            received.append(event)

    obj = Receiver()
    ref = weakref.ref(obj)
    event = QEvent(QEvent.User)
    app.postEvent(obj, event)
    del obj
    gc.collect()
    assert ref() is not None
    app.sendPostedEvents()
    gc.collect()
    assert ref() is None
    assert received == [event]


def test_methods_on_deleted_object_raise(app):
    obj = QObject()
    obj.deleteLater()
    app.sendPostedEvents()
    assert isDeleted(obj)
    with pytest.raises(RuntimeError, match="wrapped object has been deleted"):
        obj.setObjectName("late")
    with pytest.raises(RuntimeError, match="wrapped object has been deleted"):
        obj.children()
    with pytest.raises(RuntimeError, match="wrapped object has been deleted"):
        obj.deleteLater()


def test_dynamic_properties_notify_on_change_and_removal():
    obj = Recorder()
    assert obj.setProperty("value", 1) is False
    assert obj.property("value") == 1
    assert obj.dynamicPropertyNames() == [b"value"]
    obj.setProperty("value", 1)
    obj.setProperty("value", None)
    assert obj.property("value") is None
    assert obj.dynamicPropertyNames() == []
    assert [event.propertyName() for event in obj.events] == [b"value", b"value"]


def test_object_name_changed_only_when_value_changes():
    obj, seen = QObject(), []
    obj.objectNameChanged.connect(seen.append)
    assert obj.setProperty("objectName", "new") is True
    obj.setObjectName("new")
    assert obj.property("objectName") == "new"
    assert seen == ["new"]


def test_delete_removes_other_posted_events(app):
    obj = Recorder()
    obj.deleteLater()
    app.postEvent(obj, TaggedEvent("should not be delivered"))
    app.sendPostedEvents()
    assert [event.type() for event in obj.events] == [QEvent.DeferredDelete]
