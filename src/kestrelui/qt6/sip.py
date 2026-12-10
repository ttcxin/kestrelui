"""SIP compatibility helpers for Qt 6-style imports."""

from kestrelui.sip import *  # noqa: F403
from kestrelui.sip import __all__ as _sip_names


class wrappertype(type):
    """Type of a native SIP wrapper, which KestrelUI does not instantiate."""


__all__ = [*_sip_names, "wrappertype"]
