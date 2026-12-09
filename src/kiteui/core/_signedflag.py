"""Integer flag combinations for Qt enums with signed bit patterns."""

from enum import IntFlag


class _SignedFlag(IntFlag):
    """Keep the sign bit in compositions using SIP's signed integer values."""

    @classmethod
    def _missing_(cls, value):
        if not isinstance(value, int) or value >= 0:
            return super()._missing_(value)
        # IntFlag normally fills negative values using its positive member mask.
        # A declared negative mask must also work when combined with low bits.
        member = int.__new__(cls, value)
        member._name_ = None
        member._value_ = value
        return cls._value2member_map_.setdefault(value, member)

    def __invert__(self):
        return type(self)(~int(self))
