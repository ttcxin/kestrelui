"""Replaceable desktop integration for opening links."""

import webbrowser


class QDesktopServices:
    """Delegate URL navigation to the desktop's registered browser."""

    @staticmethod
    def openUrl(url):
        """Open the URL through the platform browser and report dispatch success."""
        return webbrowser.open(str(url))
