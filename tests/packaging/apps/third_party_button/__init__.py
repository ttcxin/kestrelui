"""A dependency which discovers its widgets through qtpy."""

from qtpy.QtWidgets import QPushButton


def make_button():
    return QPushButton("Button through qtpy")
