"""Test the public easing presets, parameterized families, and splines."""

import pytest

from kestrelui.core import QEasingCurve, QPointF


@pytest.mark.parametrize("kind", [kind for kind in QEasingCurve.Type if kind != QEasingCurve.NCurveTypes])
@pytest.mark.parametrize("progress", [0.0, 1.0])
def test_preset_endpoints(kind, progress):
    curve = QEasingCurve(kind)
    expected = {curve.SineCurve: 0.0, curve.CosineCurve: 0.5}.get(kind, progress)
    assert curve.valueForProgress(progress) == pytest.approx(expected, abs=1e-9)


@pytest.mark.parametrize(("kind", "progress", "expected"), [
    ("OutCubic", .5, .875),
    ("InOutQuad", .25, .125),
    ("OutInQuad", .25, .375),
    ("InCubic", .5, .125),
    ("InQuart", .5, .0625),
    ("InQuint", .5, .03125),
    ("OutBounce", .5, .765625),
    ("InSine", .5, 1 - 2**-.5),
    ("InExpo", .5, .03125),
    ("InCirc", .5, 1 - .75**.5),
    ("SineCurve", .5, 1.0),
    ("CosineCurve", .25, 1.0),
])
def test_sample(kind, progress, expected):
    assert QEasingCurve(QEasingCurve.Type[kind]).valueForProgress(progress) == pytest.approx(expected)


@pytest.mark.parametrize(("kind", "setter", "parameter"), [
    ("OutBounce", "setAmplitude", 0.5),
    ("OutElastic", "setAmplitude", 1.5),
    ("OutElastic", "setPeriod", 0.7),
    ("OutBack", "setOvershoot", 0.0),
])
def test_parameter_and_copy(kind, setter, parameter):
    curve = QEasingCurve(QEasingCurve.Type[kind])
    copy = QEasingCurve(curve)
    assert curve == copy
    getattr(copy, setter)(parameter)
    assert curve != copy
    assert curve.valueForProgress(.5) != copy.valueForProgress(.5)


def test_spline_uses_progress_as_x_and_copies_points():
    curve = QEasingCurve(QEasingCurve.BezierSpline)
    control = QPointF(0, 1)
    curve.addCubicBezierSegment(control, QPointF(1, 1), QPointF(1, 1))
    control.setY(0)
    assert curve.valueForProgress(.5) == pytest.approx(.875)
    assert curve.toCubicSpline()[0] == QPointF(0, 1)


def test_tcb_spline_hits_interior_knot():
    curve = QEasingCurve(QEasingCurve.TCBSpline)
    for x, y in [(0, 0), (.4, .8), (1, 1)]:
        curve.addTCBSegment(QPointF(x, y), 0, 0, 0)
    assert curve.valueForProgress(.4) == pytest.approx(.8)
    assert len(curve.toCubicSpline()) == 6


def test_custom_receives_clamped_progress_but_can_overshoot():
    curve = QEasingCurve()
    curve.setCustomType(lambda t: 2 * t)
    assert curve.type() == QEasingCurve.Custom
    assert curve.valueForProgress(-.1) == 0
    assert curve.valueForProgress(1.1) == 2
