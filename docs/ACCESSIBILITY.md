# Accessibility

Set `accessibleName` to identify controls without a visible label and
`accessibleDescription` for supplemental instructions. The default name comes
from the explicit name, a buddy label, the control's text, or its tooltip in
that order. Windows also use their titles when needed. Accelerator information
is exposed separately where the control has a shortcut.

```python
from kestrelui.QtWidgets import QLabel, QLineEdit, QWidget

form = QWidget()
email = QLineEdit(form)
label = QLabel("&Email", form)
label.setBuddy(email)
email.setAccessibleDescription("Enter the address where you receive receipts.")
```

## Desktop support

| Platform | Status | Transport |
|---|---|---|
| Linux | Available with `kestrelui[a11y]` | AT-SPI2 on the accessibility D-Bus using jeepney |
| Windows | In-process model available | Planned UI Automation provider using comtypes |
| macOS | In-process model available | Planned NSAccessibility element tree using PyObjC |

On Linux the bridge activates when `org.a11y.Status.IsEnabled` is true.
`KESTRELUI_ACCESSIBILITY=1` forces a connection attempt and
`KESTRELUI_ACCESSIBILITY=0` disables platform activation. The bridge takes the bus
address from `AT_SPI_BUS_ADDRESS` when set, otherwise it calls
`org.a11y.Bus.GetAddress` on the session bus. Failed bus discovery or a
disconnected bus leaves the app usable. The AT-SPI registry and assistive
technology are supplied by the operating system.

A Windows provider can export UI Automation fragments over the same tree and
map capabilities to Invoke, Toggle, Value, RangeValue, Text, Selection and Grid
patterns. COM calls that access widgets must run on the GUI thread. A macOS
provider can expose PyObjC NSAccessibility elements, actions, bounds and
notifications on the main thread. Both backends can share tests of model
identity and event ordering with the Linux bridge.

## Custom controls and testing

`QAccessible.installFactory` registers a callable taking a class name and
QObject. Return a `QAccessibleInterface` for supported objects or `None` to
continue lookup. Subclass `QAccessibleWidget` to retain the default widget
behavior. The `QAccessibleTextInterface`, `QAccessibleValueInterface`,
`QAccessibleActionInterface` and table interfaces advertise specialized
operations. Publish changes with `QAccessible.updateAccessibility` and check
`QAccessible.isActive()` before building events on hot paths.

`kestrelui.test.accessibility.AccessibilityObserver` activates the model in a
context manager, records events in order and can walk the current tree.
`examples/accessible_form.py` demonstrates labels, editing, actions and a table.

## Current scope

- Text uses Python code points. Screen bounds use logical screen coordinates at
  every device pixel ratio. Password values and change events expose masked
  characters, and hidden-echo values expose empty text.
- Tables enumerate visible cells and headers. Direct cell queries can ask for
  any valid model coordinates. Reset invalidates old cells. Tree rows carry a
  level attribute and expansion state.
- A graphics view has the Graphic role. Individual scene items are outside the
  0.x accessibility tree.
- The Linux transport exports the Accessible, Component, Action, Text,
  EditableText, Value, Table, TableCell, Selection and Application interfaces.
  Rich formatting attributes cover the current font and foreground. Legacy text
  end-boundary queries use the corresponding segment type. Coordinate-directed
  scrolling is best effort, and remote component move and resize are unsupported.
  AT-SPI peer sockets and the optional cache interface are outside this release.
- The integration test uses a real registry and independent client on a private
  bus. Screen reader behavior on different Linux desktops can vary.

Protocol references are the public [Qt accessibility API](https://doc.qt.io/qt-6/qaccessible.html)
and [AT-SPI2 D-Bus interface specifications](https://gitlab.gnome.org/GNOME/at-spi2-core/-/tree/main/xml).
