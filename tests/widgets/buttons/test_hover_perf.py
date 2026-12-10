"""Keep offscreen pointer repaint time and pixel transfers local to the damage."""

from time import perf_counter, process_time

import pytest
import skia

from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import QGridLayout, QPushButton, QWidget


def _show_grid(app, columns):
    host = QWidget()
    host.setGeometry(0, 0, 600 if columns == 6 else 1860, 1030)
    layout = QGridLayout(host)
    buttons = []
    for index in range(20 * columns):
        button = QPushButton(f"Item {index}", host)
        layout.addWidget(button, index // columns, index % columns)
        buttons.append(button)
    host.show()
    app.processEvents()
    return host, buttons


def _sweep(dpr, columns, clock):
    with offscreen(dpr=dpr) as app:
        host, buttons = _show_grid(app, columns)
        if columns == 6:
            assert host.width() == 600
        else:
            assert host.width() >= 2200
        window = host._platform_window
        assert window.grab() is not None
        start = clock()
        for button in buttons[:100]:
            QTest.mouseMove(button)
        app.processEvents()
        elapsed = (clock() - start) * 10  # milliseconds per move
        assert buttons[99].underMouse()
        return elapsed


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.perf
def test_hover_time_scales_with_damage(dpr, pytestconfig, perf_budget):
    # Use CPU time with cache-contention headroom when other workers are active.
    parallel = hasattr(pytestconfig, "workerinput")
    clock = process_time if parallel else perf_counter
    runs = [(_sweep(dpr, 6, clock), _sweep(dpr, 25, clock)) for _ in range(3)]
    small = min(small for small, _ in runs)
    large = min(large for _, large in runs)
    print(f"DPR {dpr}: 600 px {small:.3f} ms, large {large:.3f} ms, ratio {large / small:.2f}")
    assert large <= 1.5 * small * perf_budget


@pytest.mark.parametrize("dpr", [1, 2])
def test_hover_presents_only_button_and_ring_pixels(dpr, monkeypatch):
    writes = []
    write_pixels = skia.Surface.writePixels

    def count_pixels(surface, subset, x, y):
        writes.append(subset.width() * subset.height())
        return write_pixels(surface, subset, x, y)

    def unexpected_snapshot(*args):
        pytest.fail("hover presentation took a Skia surface snapshot")

    with offscreen(dpr=dpr) as app:
        host, buttons = _show_grid(app, 25)
        window = host._platform_window
        before = window.grab()
        assert before is not None and app.focusWidget() is buttons[0]
        monkeypatch.setattr(skia.Surface, "writePixels", count_pixels)
        monkeypatch.setattr(skia.Surface, "makeImageSnapshot", unexpected_snapshot)
        previous = None
        # Include initial enter and the long jump across a row boundary.
        for button in buttons[:27]:
            writes.clear()
            count = window.flushCount
            QTest.mouseMove(button)
            app.processEvents()
            area = button.width() * button.height()
            if previous is not None:
                area += previous.width() * previous.height()
            focus = buttons[0]
            if focus in (button, previous):
                # Kestrel's ring extends at most three logical pixels beyond each edge.
                area += (focus.width() + 6) * (focus.height() + 6) - focus.width() * focus.height()
            assert window.flushCount == count + 1
            assert 0 < sum(writes) <= area * dpr**2
            assert button.underMouse()
            previous = button
        x, y = (button.x() + 8) * dpr, (button.y() + 16) * dpr
        pixels = skia.Pixmap()
        assert before.peekPixels(pixels)
        assert pixels.getColor(x, y) == tokenColor("surface").rgba()
        after = window.grab()
        assert after.peekPixels(pixels)
        assert pixels.getColor(x, y) == tokenColor("hover").rgba()
