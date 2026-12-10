from time import perf_counter
import sys

from kestrelui.core import QPoint, Qt
from kestrelui.gui import QColor, QIcon, QPixmap
from kestrelui.test import QTest, grabWindow, offscreen
from kestrelui.widgets import (
    QButtonGroup, QCheckBox, QGridLayout, QLabel, QPushButton, QRadioButton,
    QToolButton, QToolTip, QWidget,
)


def record(obj, *names):
    output = []
    for name in names:
        getattr(obj, name).connect(lambda *args, tag=name: output.append((tag, *args)))
    return output


def report(item, ok, *details):
    print(item, "PASS" if ok else "FAIL", *details)


def rgb(image, x, y):
    return image.pixelColor(x, y).getRgb()[:3]


def behavior(app, host, now):
    def place(widget, x, y, width=120, height=32):
        widget.setGeometry(x, y, width, height)
        widget.show()
        app.processEvents()
        return widget

    button = place(QPushButton("&Save", host), 20, 20)
    events = record(button, "pressed", "released", "clicked", "toggled")
    QTest.mouseClick(button)
    inside, events[:] = events[:], []
    QTest.mousePress(button)
    QTest.mouseRelease(host, pos=QPoint(2, 2))
    outside, events[:] = events[:], []
    button.setFocus()
    QTest.keyPress(button, Qt.Key_Space)
    space_press = events[:]
    QTest.keyRelease(button, Qt.Key_Space)
    space, events[:] = events[:], []
    QTest.keyClick(host, Qt.Key_S, Qt.AltModifier)
    alt, events[:] = events[:], []
    nominal = [("pressed",), ("released",), ("clicked", False)]
    height = button.sizeHint().height()
    report("A2", inside == space == alt == nominal and outside == nominal[:2]
           and space_press == nominal[:1] and height == 32,
           f"inside={inside}, outside={outside}, Space={space}, Alt+S={alt}, height={height}")
    QTest.keyClick(button, Qt.Key_Return)
    QTest.keyClick(button, Qt.Key_Enter)
    report("S1", not events, f"Return/Enter signals={events}")

    button.setCheckable(True)
    button.setChecked(True)
    programmatic, events[:] = events[:], []
    QTest.mouseClick(button)
    report("A3", programmatic == [("toggled", True)]
           and events == nominal[:2] + [("toggled", False), ("clicked", False)],
           f"setChecked={programmatic}, click={events}")

    radios = [place(QRadioButton(str(i), host), 170, 20 + 34 * i) for i in range(3)]
    radio_states = []
    for radio in radios:
        radio.setChecked(True)
        radio_states.append(tuple(r.isChecked() for r in radios))
    QTest.mouseClick(radios[2])
    retained = tuple(r.isChecked() for r in radios)
    group = QButtonGroup()
    grouped = [place(QPushButton(str(i), host), 310, 20 + 34 * i) for i in range(3)]
    for i, member in enumerate(grouped, 1):
        member.setCheckable(True)
        group.addButton(member, i)
    group_events = record(group, "idClicked", "buttonClicked")
    ids_overload = []
    group.buttonClicked[int].connect(ids_overload.append)
    QTest.mouseClick(grouped[1])
    by_id = [entry[1] for entry in group_events if entry[0] == "idClicked"]
    by_button = [entry[1] for entry in group_events if entry[0] == "buttonClicked"]
    checked_id = group.checkedId()
    group.setExclusive(False)
    for member in grouped:
        member.setChecked(True)
    all_checked = all(m.isChecked() for m in grouped)
    for member in grouped:
        QTest.mouseClick(member)
    all_clear = not any(m.isChecked() for m in grouped)
    report("A4", radio_states == [(True, False, False), (False, True, False), (False, False, True)]
           and retained == radio_states[-1] and by_id == [2] and by_button == [grouped[1]]
           and checked_id == 2 and all_checked and all_clear,
           f"radios={radio_states}, retained={retained}, ids={by_id}, "
           f"button2={by_button == [grouped[1]]}, checkedId={checked_id}, cleared={all_clear}")
    another_group = QButtonGroup()
    for member in grouped:
        another_group.addButton(member)
    auto_ids = [another_group.id(m) for m in grouped]
    report("S2", auto_ids == [-2, -3, -4] and ids_overload == [2, 1, 2, 3],
           f"auto IDs={auto_ids}, int overload={ids_overload}")

    box = place(QCheckBox("Tri", host), 20, 75)
    box.setTristate(True)
    states = record(box, "stateChanged")
    observed = []
    for _ in range(3):
        QTest.mouseClick(box, pos=QPoint(8, 16))
        observed.append(int(box.checkState()))
    report("A5", states == [("stateChanged", n) for n in (1, 2, 0)] and observed == [1, 2, 0],
           f"signals={states}, states={observed}")

    repeat = place(QPushButton("Repeat", host), 20, 115)
    repeat.setAutoRepeat(True)
    ticks = []
    repeat.clicked.connect(lambda checked: ticks.append(round(now[0] * 1000)))
    QTest.mousePress(repeat)
    for ms in (299, 300, 399, 400, 499, 500, 599, 600, 650):
        now[0] = ms / 1000
        app.processEvents()
    QTest.mouseRelease(repeat)
    timing = repeat.autoRepeatDelay(), repeat.autoRepeatInterval()
    report("A6", timing == (300, 100) and ticks == [300, 400, 500, 600, 650],
           f"delay/interval={timing}, click times={ticks}")

    label = place(QLabel("A sentence with several words for wrapping. " * 4, host), 20, 175)
    label.setWordWrap(True)
    narrow, wide = label.heightForWidth(100), label.heightForWidth(400)
    label.setText('<a href="x">go</a>')
    links = record(label, "linkActivated")
    QTest.mouseClick(label, pos=QPoint(5, 16))
    buddy = place(QWidget(host), 20, 215)
    buddy.setFocusPolicy(Qt.StrongFocus)
    label.setText("&Name")
    label.setBuddy(buddy)
    QTest.keyClick(host, Qt.Key_N, Qt.AltModifier)
    has_focus = buddy.hasFocus()
    label.setBuddy(None)
    label.setWordWrap(False)
    label.setTextFormat(Qt.PlainText)
    label.setText("<b>")
    plain = label.grab().toImage()
    label.setTextFormat(Qt.RichText)
    rich = label.grab().toImage()
    literal_ink = sum(rgb(plain, x, y) != rgb(plain, 119, 0)
                      for y in range(32) for x in range(45))
    rich_ink = sum(rgb(rich, x, y) != rgb(rich, 119, 0)
                   for y in range(32) for x in range(45))
    report("A7", narrow > wide and links == [("linkActivated", "x")] and has_focus
           and literal_ink > 0 and rich_ink == 0,
           f"hfw={narrow}/{wide}, link={links}, buddy focus={has_focus}, ink={literal_ink}/{rich_ink}")
    label.setTextFormat(Qt.PlainText)
    label.setText("Saffron")
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    app.clipboard().setText("prior")
    QTest.mousePress(label, pos=QPoint(0, 16))
    QTest.mouseMove(label, QPoint(105, 16))
    QTest.mouseRelease(label, pos=QPoint(105, 16))
    QTest.keyClick(label, Qt.Key_C, Qt.ControlModifier)
    selected, copied = label.selectedText(), app.clipboard().text()
    report("S3", label.hasSelectedText() and selected == copied == "Saffron",
           f"selected={selected!r}, clipboard={copied!r}")

    tool = place(QToolButton(host), 180, 170, 32, 32)
    tool.setAutoRaise(True)
    frame = grabWindow(host)
    edge, background = rgb(frame, 181, 186), rgb(frame, 176, 186)
    icon = QPixmap(16, 16)
    icon.fill(QColor("#345678"))
    tool.setIcon(QIcon(icon))
    tool.setText("Export")
    tool.setToolButtonStyle(Qt.ToolButtonIconOnly)
    icon_width = tool.sizeHint().width()
    tool.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
    beside_width = tool.sizeHint().width()
    tool.setToolButtonStyle(Qt.ToolButtonIconOnly)
    tool.setIcon(QIcon())
    tool.setArrowType(Qt.DownArrow)
    app.processEvents()
    arrow_frame = grabWindow(host)
    arrow = sum(rgb(arrow_frame, x, y) != background
                for y in range(178, 194) for x in range(188, 204))
    report("A8", edge == background == (245, 246, 248) and beside_width > icon_width and arrow > 0,
           f"edge={edge}, parent={background}, widths={icon_width}/{beside_width}, arrow pixels={arrow}")

    tip_target = place(QWidget(host), 220, 170)
    tip_target.setToolTip("hi")
    QTest.mouseMove(tip_target)
    start = now[0]
    now[0] = start + .699
    app.processEvents()
    before = QToolTip.isVisible()
    now[0] = start + .700
    app.processEvents()
    visible = QToolTip.isVisible()
    content = QToolTip.text()
    types = [w.windowType() for w in app.topLevelWidgets() if w.isVisible()]
    QTest.mouseMove(host, QPoint(5, 250))
    after_move = QToolTip.isVisible()
    QToolTip.showText(host.mapToGlobal(QPoint(8, 8)), "x")
    shown = QToolTip.isVisible() and QToolTip.text() == "x"
    QToolTip.hideText()
    hidden = not QToolTip.isVisible()
    report("A9", not before and visible and content == "hi" and Qt.ToolTip in types
           and not after_move and shown and hidden,
           f"699 ms={before}, 700 ms={visible}/{content!r}, types={[t.name for t in types]}, "
           f"after move={after_move}, manual show/hide={shown}/{hidden}")
    QToolTip.showText(host.mapToGlobal(QPoint(8, 8)), "timeout")
    start = now[0]
    now[0] = start + 9.999
    app.processEvents()
    persists = QToolTip.isVisible()
    now[0] = start + 30
    app.processEvents()
    expires = not QToolTip.isVisible()
    report("S4", persists and expires, f"visible at 9.999 s={persists}, expired by 30 s={expires}")

    class MenuProbe:
        def __init__(self):
            self.positions = []

        def popup(self, position):
            self.positions.append(position)

    menu = MenuProbe()
    button.setMenu(menu)
    button.showMenu()
    QTest.mouseClick(button)
    expected = button.mapToGlobal(QPoint(0, button.height()))
    report("S5", button.menu() is menu and menu.positions == [expected, expected],
           f"menu hook positions={menu.positions}, expected={expected}")


def visual(app, host):
    push = QPushButton(host)
    primary = QPushButton(host)
    primary.setDefault(True)
    label = QLabel("MMMM", host)
    label.setDisabled(True)
    check = QCheckBox("Check", host)
    check.setChecked(True)
    for widget, x, y in [(push, 30, 30), (primary, 160, 30),
                         (label, 30, 95), (check, 160, 95)]:
        widget.setGeometry(x, y, 100, 32)
        widget.show()
    app.processEvents()
    push.clearFocus()
    primary.clearFocus()
    check.clearFocus()
    app.processEvents()
    unfocused = grabWindow(host)
    rest = rgb(unfocused, 80, 46)
    default = rgb(unfocused, 210, 46)
    darkest = min((rgb(unfocused, x, y) for y in range(95, 127) for x in range(30, 130)), key=sum)
    box_left = rgb(unfocused, 161, 111)
    check_ink = sum(rgb(unfocused, x, y) == (255, 255, 255)
                    for y in range(105, 117) for x in range(162, 174))
    push.setFocus(Qt.TabFocusReason)
    app.processEvents()
    focused = grabWindow(host)
    push.clearFocus()
    app.processEvents()
    cleared = grabWindow(host)
    top = [(x, y) for x in range(40, 120) for y in range(26, 30)]
    # Approximate 45% accent over the opaque window background.
    ring = (156, 180, 237)
    def ring_count(image):
        return sum(max(abs(p - e) for p, e in zip(rgb(image, x, y), ring)) <= 2
                   for x, y in top)
    counts = [ring_count(image) for image in (unfocused, focused, cleared)]
    report("A10", rest == (255, 255, 255) and default == box_left == (47, 100, 224)
           and max(abs(a - b) for a, b in zip(darkest, (166, 172, 182))) <= 8
           and check_ink > 0 and counts[0] == counts[2] == 0 and counts[1] > 0,
           f"rest={rest}, default={default}, disabled={darkest}, box={box_left}, "
           f"white check pixels={check_ink}, ring before/during/after={counts}, "
           f"ring sample={rgb(focused, 80, 28)}")


def perf(serpentine=False, compact=False):
    runs = []
    for _ in range(3):
        with offscreen() as app:
            host = QWidget()
            host.setGeometry(0, 0, 1860, 1030)
            grid = QGridLayout(host)
            buttons = []
            for index in range(500):
                button = QPushButton(str(index) if compact else f"Item {index}", host)
                grid.addWidget(button, index // 25, index % 25)
                buttons.append(button)
            start = perf_counter()
            host.show()
            app.processEvents()
            painted = perf_counter()
            window = host._platform_window
            before = window.flushCount
            assert before and window.grab() is not None and all(b.isVisible() for b in buttons)
            route = buttons[:100]
            if serpentine:
                route = (buttons[:25] + buttons[25:50][::-1]
                         + buttons[50:75] + buttons[75:100][::-1])
            if not runs:
                print(f"grid size={host.size()}, button={buttons[0].geometry()}, "
                      f"route={'adjacent serpentine' if serpentine else 'row-major'}")
            start_moves = perf_counter()
            for button in route:
                QTest.mouseMove(button)
            app.processEvents()
            finish = perf_counter()
            assert route[-1].underMouse() and window.flushCount > before
            runs.append((1000 * (painted - start), 1000 * (finish - start_moves)))
    best = tuple(map(min, zip(*runs)))
    report("A11", best[0] <= 300 and best[1] <= 100,
           f"runs (show, move) ms={[(round(a, 2), round(b, 2)) for a, b in runs]}, "
           f"best=({best[0]:.2f}, {best[1]:.2f})")


if __name__ == "__main__":
    if "--perf" in sys.argv:
        perf(serpentine="--serpentine" in sys.argv, compact="--compact" in sys.argv)
    else:
        time = [0.0]
        for check in (behavior, visual):
            with offscreen(clock=lambda: time[0]) as app:
                scene = QWidget()
                scene.setGeometry(60, 60, 480, 320)
                scene.show()
                app.processEvents()
                if check is behavior:
                    check(app, scene, time)
                else:
                    check(app, scene)
