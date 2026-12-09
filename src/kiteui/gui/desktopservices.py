"""Replaceable desktop integration for opening links."""

class QDesktopServices:
    """Delegate URL navigation to the desktop's registered browser."""

    @staticmethod
    def openUrl(url):
        """Open a QUrl or string through the platform browser and report success."""
        from kiteui.core import QUrl

        if isinstance(url, QUrl):
            if not url.isValid():
                return False
            url = bytes(url.toEncoded()).decode("ascii")
        import webbrowser

        return webbrowser.open(str(url))


def __getattr__(name):
    if name == "webbrowser":
        import webbrowser

        globals()[name] = webbrowser
        return webbrowser
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
