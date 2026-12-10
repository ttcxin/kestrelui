"""Read the system locale without constructing a QLocale."""

import os


def _system_locale_name():
    name = os.environ.get("LC_ALL") or os.environ.get("LC_NUMERIC") or os.environ.get("LANG")
    if name:
        return name
    import locale

    return locale.getlocale()[0] or "C"
