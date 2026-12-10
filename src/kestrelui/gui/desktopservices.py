"""Replaceable desktop integration for opening links."""

from kestrelui._lazy import exports as _exports

__getattr__, __dir__ = _exports(
    globals(), aliases={"QUrl": ("kestrelui.core.url", "QUrl"), "webbrowser": ("webbrowser", None)},
    wildcard=True,
)


class QDesktopServices:
    """Delegate URL navigation to the desktop's registered browser."""

    @staticmethod
    def openUrl(url):
        """Open a QUrl or string through the platform browser and report success."""
        from kestrelui.core import QUrl

        if isinstance(url, QUrl):
            if not url.isValid():
                return False
            url = bytes(url.toEncoded()).decode("ascii")
        import webbrowser

        return webbrowser.open(str(url))
