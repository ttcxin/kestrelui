"""Normalized easing functions for animation timelines."""

from enum import IntEnum
from math import asin, cos, pi, sin, sqrt

from .geometry import QPointF

_FAMILIES = ("Quad", "Cubic", "Quart", "Quint", "Sine", "Expo", "Circ", "Elastic", "Back", "Bounce")
_DIRECTIONS = ("In", "Out", "InOut", "OutIn")
_Type = IntEnum("Type", [
    "Linear",
    *(direction + family for family in _FAMILIES for direction in _DIRECTIONS),
    "InCurve", "OutCurve", "SineCurve", "CosineCurve",
    "BezierSpline", "TCBSpline", "Custom", "NCurveTypes",
], start=0, qualname="QEasingCurve.Type")


def _bounce_out(t, amplitude):
    # Each bounce is a parabola between successive contacts with y=1.
    edge = 1 / 2.75
    if t < edge:
        return (t / edge) ** 2
    left = edge
    width = edge
    while left + width < t:
        left += width
        width *= 0.5
    parabola = ((2 * (t - left) - width) / edge) ** 2
    return 1 - amplitude * ((width / edge) ** 2 - parabola) / 4


def _cubic(a, b, c, d, t):
    s = 1 - t
    return a * s**3 + 3 * b * s**2 * t + 3 * c * s * t**2 + d * t**3


class QEasingCurve:
    """Map normalized time to progress using a preset, spline, or callable."""

    Type = _Type
    locals().update(Type.__members__)

    def __init__(self, type=Type.Linear):
        if isinstance(type, QEasingCurve):
            self.__dict__.update(type.__dict__)
            return
        self._type = self.Type.Linear
        self._amplitude = 1.0
        self._period = 0.3
        self._overshoot = 1.70158
        self._custom = None
        self._bezier = ()
        self._tcb = ()
        self.setType(type)

    def type(self):
        """Return the selected curve type."""
        return self._type

    def setType(self, type):
        """Select a preset or spline type."""
        type = self.Type(type)
        if type == self.NCurveTypes:
            raise ValueError("NCurveTypes is a count")
        self._type = type
        self._custom = None

    def amplitude(self):
        """Return the bounce or elastic amplitude."""
        return self._amplitude

    def setAmplitude(self, amplitude):
        """Set the bounce or elastic amplitude."""
        self._amplitude = float(amplitude)

    def period(self):
        """Return the elastic oscillation period."""
        return self._period

    def setPeriod(self, period):
        """Set the elastic oscillation period in normalized time."""
        self._period = float(period)

    def overshoot(self):
        """Return the overshoot coefficient for back curves."""
        return self._overshoot

    def setOvershoot(self, overshoot):
        """Set the overshoot coefficient for back curves."""
        self._overshoot = float(overshoot)

    def setCustomType(self, func):
        """Use a callable taking one normalized progress argument."""
        if not callable(func):
            raise TypeError("custom easing must be callable")
        self._type = self.Custom
        self._custom = func

    def customType(self):
        """Return the custom callable, if one is installed."""
        return self._custom

    def addCubicBezierSegment(self, c1, c2, endPoint):
        """Append two control points and an endpoint to the Bézier spline."""
        self._bezier += (tuple((p.x(), p.y()) for p in (c1, c2, endPoint)),)

    def addTCBSegment(self, nextPoint, t, c, b):
        """Append a spline knot with tension, continuity, and bias."""
        self._tcb += (((nextPoint.x(), nextPoint.y()), float(t), float(c), float(b)),)

    def _spline(self):
        if self._type == self.BezierSpline:
            return self._bezier
        if self._type != self.TCBSpline or len(self._tcb) < 2:
            return ()

        points = self._tcb
        if points[0][0] != (0, 0):
            return ()
        tangents = []
        for i, (point, tension, continuity, bias) in enumerate(points):
            before = points[max(0, i - 1)][0]
            after = points[min(i + 1, len(points) - 1)][0]
            if i == 0:
                bias = -1
            elif i == len(points) - 1:
                bias = 1
            pair = []
            for sign in (1, -1):  # outgoing, incoming
                left = (1 + sign * continuity) * (1 + bias)
                right = (1 - sign * continuity) * (1 - bias)
                pair.append(tuple(
                    (1 - tension) * (left * (p - a) + right * (b - p)) / 2
                    for a, p, b in zip(before, point, after)
                ))
            tangents.append(pair)

        return tuple(
            (tuple(p + m / 3 for p, m in zip(left[0], outgoing)),
             tuple(p - m / 3 for p, m in zip(right[0], incoming)),
             right[0])
            for left, right, (outgoing, _), (_, incoming)
            in zip(points, points[1:], tangents, tangents[1:])
        )

    def toCubicSpline(self):
        """Return the spline as triples of control points and endpoints."""
        return [QPointF(*point) for segment in self._spline() for point in segment]

    def _spline_value(self, t):
        segments = self._spline()
        if not segments or segments[-1][-1] != (1, 1):
            return t
        start = (0, 0)
        for first, second, end in segments:
            if t <= end[0]:
                xs, ys = zip(start, first, second, end)
                low, high = 0.0, 1.0
                for _ in range(48):
                    middle = (low + high) / 2
                    if _cubic(*xs, middle) < t:
                        low = middle
                    else:
                        high = middle
                return _cubic(*ys, (low + high) / 2)
            start = end
        return t

    def _ease_in(self, family, t, direction):
        if t in (0, 1):
            return t
        if family < 4:
            return t ** (family + 2)
        if family == 4:
            return 1 - cos(pi * t / 2)
        if family == 5:
            return 2 ** (10 * (t - 1))
        if family == 6:
            return 1 - sqrt(1 - t * t)
        if family == 7:
            period = self._period if self._period > 0 else 0.3
            if direction == 2:
                period *= 1.5
            amplitude = max(1.0, self._amplitude)
            phase = asin(1 / amplitude)
            offset = t - 1
            return amplitude * 2 ** (10 * offset) * sin(phase - 2 * pi * offset / period)
        if family == 8:
            overshoot = self._overshoot * (1.525 if direction == 2 else 1)
            return t * t * (t + overshoot * (t - 1))
        return 1 - _bounce_out(1 - t, max(0.0, self._amplitude))

    def valueForProgress(self, progress):
        """Evaluate at a normalized input, allowing the output to overshoot."""
        t = min(1.0, max(0.0, float(progress)))
        kind = self._type
        if kind == self.Custom and self._custom is not None:
            return float(self._custom(t))
        if kind == self.SineCurve:
            return (1 - cos(2 * pi * t)) / 2
        if kind == self.CosineCurve:
            return (1 + sin(2 * pi * t)) / 2
        if t in (0, 1):
            return t
        if self.InQuad <= kind <= self.OutInBounce:
            family, direction = divmod(kind - 1, 4)
            if direction == 0:
                return self._ease_in(family, t, direction)
            if direction == 1:
                return 1 - self._ease_in(family, 1 - t, direction)
            if direction == 2:
                if t < 0.5:
                    return self._ease_in(family, 2 * t, direction) / 2
                return 1 - self._ease_in(family, 2 * (1 - t), direction) / 2
            if t < 0.5:
                return (1 - self._ease_in(family, 1 - 2 * t, direction)) / 2
            return (1 + self._ease_in(family, 2 * t - 1, direction)) / 2
        if kind in (self.InCurve, self.OutCurve):
            sine = (1 - cos(pi * t)) / 2
            blend = 1 - min(1, max(0, 2 * t - 0.5))
            if kind == self.OutCurve:
                blend = 1 - blend
            return t + (sine - t) * blend
        if kind in (self.BezierSpline, self.TCBSpline):
            return self._spline_value(t)
        return t

    def __eq__(self, other):
        if not isinstance(other, QEasingCurve):
            return NotImplemented
        return self.__dict__ == other.__dict__
