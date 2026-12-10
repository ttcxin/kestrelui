"""Desktop accessibility bridge lifecycle."""

import logging
import os
import sys


class AccessibilityBridge:
    """Receive model changes and provide a desktop-specific query transport."""

    def start(self):
        """Start the transport and return whether it accepts queries."""
        return False

    def notify(self, event):
        """Publish an accessibility change on the application thread."""

    def root_changed(self):
        """Refresh the root exported to assistive technology."""

    def close(self):
        """Release transport resources and stop receiving events."""


class NullBridge(AccessibilityBridge):
    """Leave accessibility inactive when no desktop bridge is available."""


_logged_failure = False


def _start_bridge(app, model):
    global _logged_failure
    if sys.platform != "linux" or os.environ.get("KESTRELUI_ACCESSIBILITY") == "0":
        return None
    forced = os.environ.get("KESTRELUI_ACCESSIBILITY") == "1"
    if not (forced or os.environ.get("DBUS_SESSION_BUS_ADDRESS") or os.environ.get("AT_SPI_BUS_ADDRESS")):
        return None
    try:
        import jeepney
    except ImportError:
        return None
    from .atspi import AtSpiBridge

    bridge = AtSpiBridge(app, model)
    try:
        if bridge.start():
            return bridge
    except (OSError, EOFError, KeyError, StopIteration, ValueError, RuntimeError,
            jeepney.wrappers.DBusErrorResponse) as error:
        bridge.close()
        if not _logged_failure:
            logging.getLogger(__name__).info("AT-SPI accessibility bus unavailable: %s", error)
            _logged_failure = True
    return None
