"""Construction of built-in widget styles."""


class QStyleFactory:
    """Discover and create the available built-in styles."""

    @staticmethod
    def keys():
        """Return the names accepted by the style factory."""
        return ["Kite"]

    @staticmethod
    def create(name):
        """Create a named style using case-insensitive matching."""
        if str(name).casefold() == "kite":
            from .kite import KiteStyle
            return KiteStyle()
        return None
