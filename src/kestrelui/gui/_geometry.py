"""Conversions between core geometry and Skia geometry."""

import skia

from kestrelui.core import QPoint, QPointF, QRect, QRectF, Qt


def _xy(args):
    return (args[0].x(), args[0].y()) if len(args) == 1 else tuple(args)


def _rect(args):
    return args[0] if len(args) == 1 else QRectF(*args)


def _sk_rect(rect):
    return skia.Rect.MakeXYWH(*rect.getRect())


def _sk_irect(rect):
    return skia.IRect.MakeXYWH(*rect.getRect())


def _from_rect(rect, integer=False):
    return (QRect if integer else QRectF)(rect.x(), rect.y(), rect.width(), rect.height())


def _fill_type(rule):
    return skia.PathFillType.kWinding if rule == Qt.WindingFill else skia.PathFillType.kEvenOdd


def _rounded(rect, x_radius, y_radius, mode):
    width, height = abs(rect.width()), abs(rect.height())
    if mode == Qt.RelativeSize:
        x_radius *= width / 200
        y_radius *= height / 200
    return max(0, min(x_radius, width/2)), max(0, min(y_radius, height/2))


_POINTS = QPoint, QPointF
_RECTS = QRect, QRectF
