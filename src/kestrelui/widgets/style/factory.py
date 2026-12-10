"""Construction of built-in widget styles."""


class QStyleFactory:
    """Discover and create the available built-in styles."""

    @staticmethod
    def keys():
        """Return the names accepted by the style factory."""
        return ["Kestrel"]

    @staticmethod
    def create(name):
        """Create a named style using case-insensitive matching."""
        if str(name).casefold() == "kestrel":
            from .kestrel import KestrelStyle
            return KestrelStyle()
        return None
