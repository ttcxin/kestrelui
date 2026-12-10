"""A traffic light with a pause/resume history state and animated geometry."""

import argparse
import sys

from kestrelui.QtCore import QHistoryState, QPropertyAnimation, QRect, QState, QStateMachine, QTimer, Qt
from kestrelui.QtWidgets import QApplication, QLabel, QPushButton, QWidget
from kestrelui.gui import QPalette
from kestrelui.gui.tokens import tokenColor


PHASES = (("Stop", "danger"), ("Caution", "warning"), ("Go", "success"))


def build_traffic_light():
    """Build the window and chart, exposing the controls for the gallery."""
    window = QWidget()
    window.resize(340, 224)
    window.setWindowTitle("Traffic light")
    captions = []
    for index, (name, _) in enumerate(PHASES):
        label = QLabel(name, window)
        label.setGeometry(76, 16 + index * 48, 220, 36)
        captions.append(label)
    light = QLabel("●", window)
    light.setAlignment(Qt.AlignCenter)
    light.setGeometry(16, 16, 52, 36)
    font = light.font()
    font.setPixelSize(30)
    light.setFont(font)
    pause = QPushButton("&Pause", window)
    pause.setGeometry(16, 176, 148, 32)
    advance = QPushButton("&Advance", window)
    advance.setGeometry(172, 176, 152, 32)

    machine = QStateMachine(window)
    cycling = QState(machine)
    paused = QState(machine)
    history = QHistoryState(cycling)
    phases = [QState(cycling) for _ in PHASES]
    cycling.setInitialState(phases[0])
    history.setDefaultState(phases[0])
    machine.setInitialState(cycling)
    cycling.addTransition(pause.clicked, paused)
    paused.addTransition(pause.clicked, history)
    cycling.assignProperty(pause, "text", "&Pause")
    cycling.assignProperty(advance, "enabled", True)
    paused.assignProperty(pause, "text", "&Resume")
    paused.assignProperty(advance, "enabled", False)

    timer = QTimer(window)
    timer.setInterval(1800)
    cycling.entered.connect(timer.start)
    cycling.exited.connect(timer.stop)
    dark = window.palette().color(QPalette.Window).lightness() < 128
    for index, (state, (_, token)) in enumerate(zip(phases, PHASES, strict=True)):
        state.assignProperty(light, "geometry", QRect(16, 16 + index * 48, 52, 36))
        state.assignProperty(light, "text", f'<span style="color:{tokenColor(token, dark).name()}">●</span>')
        state.assignProperty(captions[index], "text", f"{PHASES[index][0]}   •")
        state.exited.connect(lambda index=index: captions[index].setText(PHASES[index][0]))
        following = phases[(index + 1) % len(phases)]
        state.addTransition(timer.timeout, following)
        state.addTransition(advance.clicked, following)

    motion = QPropertyAnimation(light, b"geometry", machine)
    motion.setDuration(120)
    machine.addDefaultAnimation(motion)
    return window, machine, pause, advance, timer


def main(argv=None):
    """Run interactively or exit after a requested number of 16 ms frames."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int)
    args = parser.parse_args(argv)
    app = QApplication(sys.argv[:1])
    window, machine, _, advance, _ = build_traffic_light()
    window.show()
    machine.start()
    if args.frames is not None:
        if args.frames >= 12:
            QTimer.singleShot(96, advance.click)
        QTimer.singleShot(max(args.frames, 0) * 16, app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
