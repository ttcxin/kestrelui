"""Mutable result values returned by style hints."""

from enum import IntEnum

from kestrelui.gui import QRegion


class QStyleHintReturn:
    """Base value for additional data returned by a style hint."""

    class HintReturnType(IntEnum):
        """Identifiers for the available result structures."""

        SH_Default = 0xf000
        SH_Mask = 0xf001
        SH_Variant = 0xf002

    locals().update(HintReturnType.__members__)
    Type = SH_Default
    Version = 1

    def __init__(self, version=None, type=None):
        self.version = self.Version if version is None else int(version)
        self.type = self.Type if type is None else int(type)


class QStyleHintReturnMask(QStyleHintReturn):
    """Style hint output carrying an integer region."""

    Type = QStyleHintReturn.SH_Mask

    def __init__(self):
        super().__init__()
        self.region = QRegion()


class QStyleHintReturnVariant(QStyleHintReturn):
    """Style hint output carrying a native Python value."""

    Type = QStyleHintReturn.SH_Variant

    def __init__(self):
        super().__init__()
        self._variant = None

    @property
    def variant(self):
        """Get or set the unwrapped style hint payload."""
        return self._variant

    @variant.setter
    def variant(self, value):
        """Store a value after unwrapping any QVariant."""
        from kestrelui.core.variant import _unwrap_variant

        self._variant = _unwrap_variant(value)
