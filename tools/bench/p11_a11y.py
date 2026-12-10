"""Measure inactive repaint and active accessibility traversal offscreen."""

from statistics import median
from time import perf_counter

from kestrelui.core import delete
from kestrelui.widgets import QApplication, QPushButton, QWidget


def main():
    """Report median batched paint and a full accessibility walk."""
    app = QApplication([])
    window = QWidget()
    window.resize(800, 600)
    for i in range(500):
        button = QPushButton(str(i), window)
        button.setGeometry(i % 25 * 32, i // 25 * 30, 32, 30)
    window.show()
    app.processEvents()
    samples = []
    for _ in range(15):
        start = perf_counter()
        for _ in range(5):
            window.repaint()
        samples.append((perf_counter() - start) * 200)
    print(f"500-widget paint median {median(samples):.2f} ms")
    try:
        from kestrelui.test.accessibility import AccessibilityObserver
    except ImportError:
        delete(app)
        return
    with AccessibilityObserver() as observer:
        start = perf_counter()
        count = sum(1 for node in observer.walk(window) if node.text(node.Name) or node.isValid())
        print(f"Active walk of {count} nodes {(perf_counter() - start) * 1000:.2f} ms")
    delete(app)


if __name__ == "__main__":
    main()
