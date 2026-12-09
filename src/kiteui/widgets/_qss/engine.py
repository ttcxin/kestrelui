"""Per-application cascade, widget lifecycle, and property polishing."""

from collections import OrderedDict
from dataclasses import dataclass
from enum import IntEnum, IntFlag
from functools import lru_cache
import re

from kiteui.core import QEvent, QRect, QRectF, QSize, QSizeF, Qt
from kiteui.gui import QColor, QFont, QIcon

from .computed import Computed, EMPTY, resolve_brush
from .matching import get_property, matches, names, subject
from .parser import parse
from .values import alignment, color, declarations, length, number, unquote, url


@lru_cache(maxsize=128)
def _parse(text, inline=False):
    return parse(text, inline=inline)


@dataclass(slots=True)
class _Plan:
    groups: dict
    properties: tuple
    states: tuple
    hover: bool
    ancestor_sensitive: bool
    has_ids: bool


def _plan(sheets, cls):
    exact, types = names(cls)
    groups = {}
    properties, states = set(), set()
    ancestors = ids = False
    for depth, sheet in enumerate(sheets):
        for rule in sheet.rules:
            selector = rule.selector
            tail = selector.compounds[-1]
            if (tail.type_name and tail.type_name not in types
                    or any(name != exact for name in tail.classes)):
                continue
            groups.setdefault(selector.subcontrol, []).append((depth, rule))
            ancestors |= bool(selector.combinators)
            for part in selector.compounds:
                properties.update(name for name, _, _ in part.attributes)
                states.update(name for name, _ in part.states)
                ids |= bool(part.ids)
    for group in groups.values():
        group.sort(key=lambda item: (item[0], item[1].selector.specificity, item[1].order))
    return _Plan(groups, tuple(sorted(properties)), tuple(sorted(states)), "hover" in states, ancestors, ids)


class Context:
    """Retain a widget's cascade plan and its last notified state."""

    __slots__ = ("engine", "plan", "sheets", "rule", "busy", "suspended", "added_hover", "parts")

    def __init__(self, engine, sheets, plan):
        self.engine = engine
        self.sheets = sheets
        self.plan = plan
        self.rule = EMPTY
        self.busy = self.suspended = self.added_hover = False
        self.parts = {}

    def resolve(self, widget, part="", overrides=None):
        """Return the cascade result for this widget or one of its parts."""
        if self.suspended or part not in self.plan.groups:
            return EMPTY
        if self.busy and not part:
            return self.rule
        plan = self.plan
        chain = ()
        if plan.states or plan.properties or plan.has_ids or plan.ancestor_sensitive:
            busy, self.busy = self.busy, True
            try:
                chain = tuple(subject(node, plan.properties, plan.states, plan.has_ids,
                                      overrides if node is widget else None)
                              for node in (widget._ancestors() if plan.ancestor_sensitive else (widget,)))
            finally:
                self.busy = busy
        old = self.parts.get(part)
        if old is not None and old[0] == chain:
            return old[1]
        key = id(plan), part, chain
        computed = self.engine.cached(key, self, chain, part)
        self.parts[part] = chain, computed
        return computed

    def cascade(self, chain, part):
        """Combine matched declarations in sheet, specificity, and source order."""
        result = {}
        focused_edges = set()
        for _, rule in self.plan.groups[part]:
            selector = rule.selector
            if chain and not matches(selector, chain):
                continue
            focus = ("focus", False) in selector.compounds[-1].states
            static = not any(compound.states for compound in selector.compounds)
            for name, value in rule.values:
                if name.startswith("qproperty-") and not static:
                    continue
                result[name] = value
                if name.startswith("border-") and name.endswith(("-width", "-color", "-style")):
                    if focus:
                        focused_edges.add(name)
                    else:
                        focused_edges.discard(name)
        return Computed(result, focus_border=bool(focused_edges)) if result else EMPTY


class Engine:
    """Manage the stylesheet sources and bounded cascade cache for one application."""

    def __init__(self, app):
        self.app = app
        self.application = None
        self._plans = OrderedDict()
        self._cache = OrderedDict()
        self._proxies = {}
        self._properties = set()
        self.ancestor_states = False

    def cached(self, key, context, chain, part):
        """Reuse a cascade result across widgets with identical selector inputs."""
        computed = self._cache.get(key)
        if computed is None:
            computed = context.cascade(chain, part)
            # Keep the plan alive for the lifetime of its identity-based key.
            self._cache[key] = context.plan, computed
            if len(self._cache) > 4096:
                self._cache.popitem(last=False)
            return computed
        self._cache.move_to_end(key)
        return computed[1]

    def uses_property(self, name):
        """Return whether a loaded selector may be affected by the property."""
        return name in self._properties

    def state_subtree(self, widget):
        """Refresh rules which depend on the state of an ancestor."""
        pending = list(widget._widget_children())
        while pending:
            node = pending.pop()
            context = node._qss_context
            if context is not None and context.plan.ancestor_sensitive and context.plan.states:
                self.refresh(node, force=False)
            pending.extend(node._widget_children())

    def _remember_dependencies(self, sheet):
        if sheet is not None:
            self._properties.update(sheet.properties)
            self.ancestor_states |= any(any(part.states for part in rule.selector.compounds[:-1])
                                        for rule in sheet.rules)

    def _sources(self, widget):
        local = [node._qss_sheet for node in widget._ancestors() if node._qss_sheet is not None]
        if self.application is not None:
            local.append(self.application)
        return tuple(reversed(local))

    def attach(self, widget):
        """Install or remove the widget context according to its sheet sources."""
        sources = self._sources(widget)
        previous = widget._qss_context
        if not sources:
            widget._qss_context = None
        elif previous is None or tuple(map(id, previous.sheets)) != tuple(map(id, sources)):
            key = tuple(map(id, sources)), type(widget)
            plan = self._plans.get(key)
            if plan is None:
                plan = sources, _plan(sources, type(widget))
                self._plans[key] = plan
                if len(self._plans) > 512:
                    self._plans.popitem(last=False)
            widget._qss_context = Context(self, sources, plan[1])
        current = widget._qss_context
        if current is not previous:
            if previous is not None and previous.added_hover:
                widget._set_attr(Qt.WA_Hover, False)
            if current is not None and current.plan.hover and not widget.testAttribute(Qt.WA_Hover):
                widget._set_attr(Qt.WA_Hover, True)
                current.added_hover = True
        return current

    def proxy(self, base):
        """Wrap the base style without changing its ownership."""
        from .proxy import StyleSheetStyle

        if base not in self._proxies:
            self._proxies[base] = StyleSheetStyle(base, self)
        return self._proxies[base]

    def set_application_sheet(self, text):
        """Replace the application source and refresh all widgets that use it."""
        from .render import clear_images

        clear_images()
        self.application = _parse(text) if text else None
        self._remember_dependencies(self.application)
        for widget in tuple(self.app._widgets):
            if not widget._deleted:
                self.refresh(widget, reattach=True)

    def set_widget_sheet(self, widget, text):
        """Replace a local source and refresh its descendants."""
        from .render import clear_images

        clear_images()
        widget._qss_sheet = _parse(text, True) if text else None
        self._remember_dependencies(widget._qss_sheet)
        self.subtree(widget, reattach=True)

    def subtree(self, widget, *, reattach=False):
        """Refresh descendants, including child windows owned by the widget."""
        from ..widget import QWidget

        pending = [widget]
        while pending:
            current = pending.pop()
            if current._deleted:
                continue
            self.refresh(current, reattach=reattach)
            pending.extend(child for child in reversed(tuple(current._children)) if isinstance(child, QWidget))

    def refresh(self, widget, *, reattach=False, force=True):
        """Apply polish-time properties and deliver invalidations for changes."""
        previous = widget._qss_context
        if previous is not None and previous.busy:
            return
        old = previous.rule if previous is not None else EMPTY
        context = self.attach(widget) if reattach else previous
        new = context.resolve(widget) if context is not None else EMPTY
        if not force and old is new:
            return
        if context is not None:
            context.rule = new
            context.busy = True
        try:
            if force and new.properties:
                for name, value in new.properties:
                    if widget._deleted:
                        return
                    _set_property(widget, name, value)
            if widget._deleted:
                return
            if old.font or new.font:
                widget._appearance_event("font")
            if old.palette or new.palette:
                widget._appearance_event("palette")
            if force and (previous is not None or context is not None):
                widget._send(QEvent.StyleChange)
            if force or old.geometry != new.geometry or old.font or new.font:
                if old.geometry or new.geometry:
                    widget._size_bounds_changed()
                else:
                    widget.updateGeometry()
            if old is not new or force and (previous is not None or context is not None):
                widget._request_update()
        finally:
            if context is not None:
                context.busy = False

    def polish(self, widget):
        """Resume stylesheet values and recompute the widget subtree."""
        context = self.attach(widget)
        if context is not None:
            context.suspended = False
            self.refresh(widget)

    def unpolish(self, widget):
        """Release visual overrides until the next polish."""
        context = widget._qss_context
        if context is not None and not context.busy:
            context.suspended = True
            self.refresh(widget)


def _convert(widget, raw, kind):
    if kind is bool:
        if raw.lower() in ("0", "1", "true", "false"):
            return raw.lower() in ("1", "true")
        raise ValueError("invalid boolean")
    if isinstance(kind, type) and issubclass(kind, (IntEnum, IntFlag)):
        try:
            return kind(int(raw, 0))
        except ValueError:
            if kind is Qt.AlignmentFlag:
                try:
                    return alignment(raw)
                except ValueError:
                    pass
            result = 0
            for name in raw.split("|"):
                result |= kind[name.strip().split("::")[-1]]
            return kind(result)
    if kind is int:
        try:
            return int(raw, 0)
        except ValueError:
            return int(number(raw))
    if kind is float:
        return number(raw)
    if kind is str:
        return unquote(raw)
    if kind is QColor:
        return resolve_brush(color(raw), type(widget).palette(widget)).color()
    if kind in (QSize, QSizeF, QRect, QRectF):
        fields = re.sub(r"^(?:q?size|q?rect)\((.*)\)$", r"\1", raw, flags=re.I)
        fields = re.sub(r"(?<=\d)\s*[xX]\s*(?=[+-]?(?:\d|\.))", " ", fields)
        values = tuple(length(field, negative=True) for field in re.split(r"[\s,]+", fields.strip()))
        if len(values) != (2 if kind in (QSize, QSizeF) else 4):
            raise ValueError("invalid geometry")
        em = type(widget).font(widget)._spec().pixel_size
        ex = widget.fontMetrics().xHeight() if any(value.unit == "ex" for value in values) else em / 2
        return kind(*(value.pixels(em, ex) for value in values))
    if kind is QFont:
        parts = dict(declarations("font", raw))
        if parts:
            return Computed(parts).apply_font(type(widget).font(widget))
        font = QFont()
        if font.fromString(unquote(raw)):
            return font
        raise ValueError("invalid font")
    if kind is QIcon:
        path = url(raw)
        return QIcon(path) if path else QIcon()
    raise ValueError("unsupported property type")


def _set_property(widget, name, raw):
    meta = widget.metaObject()
    index = meta.indexOfProperty(name)
    try:
        if index >= 0:
            prop = meta.property(index)
            if prop.isWritable():
                prop.write(widget, _convert(widget, raw, prop._descriptor.type))
            return
        setter = widget._property_setter_aliases.get(name, "set" + name[0].upper() + name[1:])
        method = getattr(widget, setter, None) if setter else None
        if method is not None:
            previous = get_property(widget, name)
            if previous is not None:
                value = _convert(widget, raw, type(previous))
                if value != previous:
                    method(value)
    except (ValueError, IndexError, KeyError, TypeError, OverflowError):
        # Invalid conversions do not change the property or other declarations.
        return
