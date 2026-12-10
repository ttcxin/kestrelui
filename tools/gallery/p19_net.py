"""Capture the network fetcher in light and dark at DPR 1 and 2."""

import argparse
from html import escape
from pathlib import Path
from time import monotonic

from examples.network_fetch import FetchWindow, echo_server
from kestrelui.QtCore import QPoint, Qt
from kestrelui.QtGui import QImage, QPainter, QPalette, kestrelDarkPalette
from kestrelui.test import QTest, offscreen


def save(image, path):
    """Write a PNG and check that the encoder succeeded."""
    if not image.save(str(path)):
        raise OSError(path)


def contact_sheet(shots, palette, dpr):
    """Arrange labeled fetcher states in two columns."""
    width, height = 700, 412
    sheet = QImage(width * 2 * dpr, height * ((len(shots) + 1) // 2) * dpr, QImage.Format_RGB32)
    sheet.setDevicePixelRatio(dpr)
    sheet.fill(palette.color(QPalette.Window))
    with QPainter(sheet) as painter:
        painter.setPen(palette.color(QPalette.WindowText))
        for index, (label, image) in enumerate(shots):
            row, column = divmod(index, 2)
            point = QPoint(column * width + 10, row * height)
            painter.drawText(point + QPoint(0, 20), label)
            painter.drawPixmap(point + QPoint(0, 29), image)
    return sheet


def until(predicate):
    """Pump actual events until the requested visual state is reached."""
    deadline = monotonic() + 3
    while not predicate() and monotonic() < deadline:
        QTest.qWait(5)
    assert predicate(), "Fetcher did not reach the expected state"


def capture(url, theme, dpr):
    """Drive the fetcher through success, cancellation and error states."""
    with offscreen(dpr=dpr) as app:
        if theme == "dark":
            app.setPalette(kestrelDarkPalette())
        window = FetchWindow(url + "/kestrel")
        window.show()
        window.address.setFocus()
        app.processEvents()
        shots = []

        def shot(label):
            app.processEvents()
            image = window.grab()
            assert (image.width(), image.height()) == (680 * dpr, 370 * dpr)
            raster = image.toImage()
            assert raster.pixelColor(2 * dpr, 2 * dpr) == window.palette().color(QPalette.Window)
            if label in ("Downloading", "Complete", "HTTP error"):
                viewport = window.headers.viewport()
                origin = viewport.mapTo(window, QPoint(0, 0))
                pixels = {raster.pixelColor(x * dpr, y * dpr).rgba()
                          for x in range(origin.x() + 4, origin.x() + 180)
                          for y in range(origin.y() + 3, origin.y() + 20)}
                assert len(pixels) > 3
            shots.append((label, image))

        shot("Ready")
        QTest.mouseMove(window.fetch_button, window.fetch_button.rect().center())
        shot("Fetch hover")
        QTest.mousePress(window.fetch_button, pos=window.fetch_button.rect().center())
        shot("Fetch pressed")
        QTest.mouseRelease(window.fetch_button, pos=window.fetch_button.rect().center())
        until(lambda: 0 < window.progress.value() < 100)
        shot("Downloading")
        until(lambda: window.status.text().startswith("Downloaded"))
        assert "X-Echo-Server: KestrelUI" in window.headers.toPlainText()
        shot("Complete")

        QTest.mouseClick(window.fetch_button)
        until(lambda: window.cancel_button.isEnabled())
        QTest.mouseClick(window.cancel_button)
        assert window.status.text() == "Operation canceled"
        shot("Canceled")

        window.address.setText(url + "/missing")
        window.address.setFocus()
        QTest.keyClick(window.address, Qt.Key_Return)
        until(lambda: window.status.text().startswith("HTTP 404"))
        shot("HTTP error")

        window.address.clear()
        window.address.setLayoutDirection(Qt.RightToLeft)
        window.setLayoutDirection(Qt.RightToLeft)
        window.address.setFocus()
        shot("RTL placeholder")
        return shots, app.palette()


def main():
    """Generate the four contact sheets and their individual captures."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=Path(__file__).resolve().parents[2] / "tmp/gallery/p19_net")
    options = parser.parse_args()
    output = options.output
    output.mkdir(parents=True, exist_ok=True)
    links = []
    with echo_server() as url:
        for theme in ("light", "dark"):
            for dpr in (1, 2):
                suffix = f"{theme}_{dpr}x"
                shots, palette = capture(url, theme, dpr)
                for label, image in shots:
                    name = f'{label.lower().replace(" ", "_")}_{suffix}.png'
                    save(image, output / name)
                    links.append((f"{label} {suffix}", name))
                name = f"sheet_{suffix}.png"
                save(contact_sheet(shots, palette, dpr), output / name)
                links.append((f"Contact sheet {suffix}", name))
    entries = "\n".join(f'<li><a href="{file}">{escape(label)}</a></li>' for label, file in links)
    (output / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Network fetch gallery</title>'
        f"<h1>Network fetch gallery</h1><ul>{entries}</ul>\n", encoding="utf-8",
    )


if __name__ == "__main__":
    main()
