"""Show a rich Jupyter console with a local in-process IPython kernel."""

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from kestrelui.core import Qt
from kestrelui.gui import kestrelDarkPalette
from kestrelui.test import QTest
from kestrelui.widgets import QApplication

from tools.ecosystem.examples import ROOT, install_alias


COMMANDS = (
    ("1+1", "Out[1]: 2"),
    ("print('Hello from KestrelUI')", "\nHello from KestrelUI\n"),
    ("raise ValueError('Example error')", "ValueError: Example error"),
)


def wait_until(predicate, description, timeout=5):
    """Process GUI events until the observed console state is ready."""
    deadline = monotonic() + timeout
    while not predicate():
        if monotonic() >= deadline:
            raise RuntimeError(f"Timed out waiting for {description}")
        QTest.qWait(10)


@contextmanager
def console_session(theme="light"):
    """Start the console and release its client and kernel on exit."""
    from qtconsole.inprocess import QtInProcessKernelManager
    from qtconsole.rich_jupyter_widget import RichJupyterWidget
    from traitlets.config import Config

    config = Config()
    config.HistoryManager.hist_file = ":memory:"
    manager = QtInProcessKernelManager(config=config)
    manager.start_kernel()
    try:
        client = manager.client()
        console = RichJupyterWidget(gui_completion="droplist", banner="Jupyter QtConsole · In-process IPython\n")
        console.set_default_style(colors="linux" if theme == "dark" else "lightbg")
        console.setWindowTitle("Jupyter QtConsole")
        console.resize(700, 435)
        console.kernel_manager = manager
        console.kernel_client = client
        client.start_channels()
        try:
            console.show()
            console._control.setFocus()
            wait_until(lambda: "In [1]:" in console._control.toPlainText(), "the first input prompt")
            yield console
        finally:
            client.stop_channels()
            console.close()
    finally:
        manager.shutdown_kernel()


def run_commands(console):
    """Enter the examples through the editor and wait for their output."""
    control = console._control
    for index, (code, output) in enumerate(COMMANDS, start=1):
        QTest.keyClicks(control, code)
        QTest.keyClick(control, Qt.Key_Return)
        prompt = f"In [{index + 1}]:"
        wait_until(lambda: output in control.toPlainText() and prompt in control.toPlainText(), prompt)


def main():
    """Run the console or capture the sample transcript after bounded frames."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--theme", choices=("light", "dark"), default="light")
    parser.add_argument("--frames", type=int, default=0)
    parser.add_argument("--capture", type=Path)
    args = parser.parse_args()
    if args.frames < 0 or (args.capture and not args.frames):
        parser.error("a capture needs a positive frame count")

    install_alias()
    app = QApplication([])
    if args.theme == "dark":
        app.setPalette(kestrelDarkPalette())
    scratch = ROOT / "tmp"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch, prefix="console-profile-") as profile:
        os.environ["IPYTHONDIR"] = profile
        with console_session(args.theme) as console:
            run_commands(console)
            if not args.frames:
                return app.exec()
            for _ in range(args.frames):
                QTest.qWait(16)
            if args.capture and not console.grab().save(str(args.capture)):
                raise RuntimeError(f"Could not save {args.capture}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
