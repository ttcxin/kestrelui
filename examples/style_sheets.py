"""Theme a profile form with gradients, subcontrols and a severity property."""

import argparse

from kestrelui.QtCore import QTimer, Qt
from kestrelui.QtGui import kestrelDarkPalette, kestrelLightPalette
from kestrelui.QtWidgets import (
    QApplication, QFormLayout, QGroupBox, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)


THEMES = {
    "light": dict(top="#ffffff", bottom="#deebf8", text="#152a40", surface="#ffffff",
                  border="#8ca8c4", accent="#285d93", button="#e8f2ff", hover="#d0e7ff",
                  pressed="#a9d2ff", error="#b32638", muted="#65798b"),
    "dark": dict(top="#1f354b", bottom="#111f2d", text="#edf5ff", surface="#172a3c",
                 border="#58738e", accent="#83c5ff", button="#294761", hover="#355c7e",
                 pressed="#1c344a", error="#ff8890", muted="#a6b7c9"),
}

FORM_SHEET = """
QWidget#profile {{
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {top},stop:1 {bottom});
    color:{text}; padding:10px;
}}
QLabel {{ color:{text}; }}
QLabel#intro {{ font: bold 16pt sans-serif; }}
QLabel#notice {{ color:{muted}; }}
QGroupBox {{ margin-top:10px; border:1px solid {border}; border-radius:8px; padding:12px; }}
QGroupBox::title {{
    subcontrol-origin: margin; subcontrol-position: top left; left:14px;
    color:{accent}; font-weight:bold; padding:1px 5px;
}}
QLineEdit {{
    background:{surface}; color:{text}; border:1px solid {border}; border-radius:6px; padding:4px 8px;
    selection-background-color:{accent}; selection-color:{surface};
}}
QLineEdit:focus {{ border-color:{accent}; }}
QLineEdit[severity="error"] {{ border-color:{error}; color:{error}; }}
QLabel#notice[severity="error"] {{ color:{error}; }}
QPushButton, QToolButton {{
    background:{button}; color:{text}; border:1px solid {border}; border-radius:6px; padding:4px 10px;
}}
QPushButton:hover, QToolButton:hover {{ background:{hover}; }}
QPushButton:pressed, QToolButton:pressed {{ background:{pressed}; }}
QPushButton:default {{ border-color:{accent}; font-weight:bold; }}
QPushButton:disabled, QLineEdit:read-only {{ color:{muted}; }}
"""


def build_form(theme="dark"):
    """Build the themed profile form and return its window and state controls."""
    window = QWidget()
    window.setObjectName("profile")
    window.setWindowTitle("Profile settings")
    window.setAttribute(Qt.WA_StyledBackground)
    layout = QVBoxLayout(window)

    heading = QLabel("Profile settings")
    heading.setObjectName("intro")
    layout.addWidget(heading)
    group = QGroupBox("Contact details")
    form = QFormLayout(group)
    name = QLineEdit("Jordan Lee")
    mail = QLineEdit()
    mail.setPlaceholderText("name@example.com")
    form.addRow("&Name", name)
    form.addRow("&Email", mail)
    layout.addWidget(group)
    notice = QLabel("Add an email address for project updates.")
    notice.setObjectName("notice")
    notice.setWordWrap(True)
    layout.addWidget(notice)
    toggle = QPushButton("Toggle email validation")
    layout.addWidget(toggle)

    def toggle_error():
        invalid = mail.property("severity") != "error"
        severity = "error" if invalid else ""
        mail.setProperty("severity", severity)
        notice.setProperty("severity", severity)
        style = mail.style()
        style.unpolish(mail)
        style.polish(mail)
        notice.setText("Enter a valid email address." if invalid else "Add an email address for project updates.")

    toggle.clicked.connect(toggle_error)
    window.setStyleSheet(FORM_SHEET.format(**THEMES[theme]))
    window.resize(440, 298)
    return window, mail, toggle


def main():
    """Show the profile form and optionally stop after a fixed frame count."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    parser.add_argument("--theme", choices=tuple(THEMES), default="dark")
    args = parser.parse_args()
    if args.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([])
    app.setPalette(kestrelDarkPalette() if args.theme == "dark" else kestrelLightPalette())
    window, _, _ = build_form(args.theme)
    window.show()
    if args.frames:
        timer = QTimer(window)
        frames = args.frames

        def paint():
            nonlocal frames
            window.repaint()
            frames -= 1
            if frames == 0:
                app.quit()

        timer.timeout.connect(paint)
        timer.start(16)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
