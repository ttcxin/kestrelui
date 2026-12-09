"""Replaceable desktop integration for opening links."""

import webbrowser

from kiteui.core import QUrl


class QDesktopServices:
    """Delegate URL navigation to the desktop's registered browser."""

    @staticmethod
    def openUrl(url):
        """Open a QUrl or string through the platform browser and report success."""
        if isinstance(url, QUrl):
            if not url.isValid():
                return False
            url = bytes(url.toEncoded()).decode("ascii")
        return webbrowser.open(str(url))
