"""Discover and render the public API of KestrelUI's compatibility modules."""

from collections import defaultdict
from enum import Enum
from html import escape
from importlib import import_module
import inspect
import re
from types import GetSetDescriptorType, MemberDescriptorType
from typing import get_overloads

from kestrelui.core import QObject, Property, Signal

from .markup import code_html, inline, markdown


MODULES = ("QtCore", "QtGui", "QtWidgets", "QtSvg", "QtPrintSupport", "test")


def exports(module):
    """Yield public export names and objects, retaining names of aliases."""
    names = getattr(module, "__all__", vars(module))
    for name in sorted(set(names), key=str.casefold):
        if not name.startswith("_"):
            yield name, getattr(module, name)


def modules():
    """Yield the documented modules and their public names."""
    for name in MODULES:
        yield name, list(exports(import_module(f"kestrelui.{name}")))


def coverage_rows(source):
    """Index coverage rows by compatibility module and exported name."""
    rows, module = {}, ""
    for line in source.splitlines():
        if line.startswith("## "):
            module = line[3:].strip()
        match = re.match(r"^\| `(\w+)` \| (implemented|partial|missing) \|\s*(.*?)\s*\|$", line)
        if match:
            name, status, notes = match.groups()
            rows[module, name] = status, notes
    return rows


def migration_bullets(source):
    """Return complete top-level bullets, retaining their nested content."""
    bullets = []
    current = []
    for line in source.splitlines():
        if line.startswith("- ") or line and not line[0].isspace():
            if current:
                bullets.append("\n".join(current).rstrip())
            current = [line[2:]] if line.startswith("- ") else []
        elif current:
            current.append(line)
    if current:
        bullets.append("\n".join(current).rstrip())
    return bullets


def differences(bullets, names):
    """Return migration bullets that explicitly mention one of the class names."""
    pattern = re.compile(r"\b(?:" + "|".join(map(re.escape, names)) + r")\b")
    return [bullet for bullet in bullets if pattern.search(bullet)]


def summary(obj):
    """Return the first nonempty docstring paragraph."""
    doc = inspect.getdoc(obj) or ""
    return doc.partition("\n\n")[0]


def _type_name(value):
    """Format Python types and string-declared types as they appear in an API."""
    return getattr(value, "__qualname__", str(value))


def signature(obj, *, drop_receiver=False):
    """Inspect a signature, handling built-ins and address-bearing default reprs."""
    try:
        params = inspect.signature(obj)
    except (TypeError, ValueError):
        return "(…)"
    if drop_receiver:
        params = params.replace(parameters=list(params.parameters.values())[1:])
    return re.sub(r" at 0x[0-9a-fA-F]+(?=>)", "", str(params))


def constructors(name, cls):
    """Read constructor overloads from typing metadata or signature docstring lines."""
    init = cls.__init__
    registered = get_overloads(init) if inspect.isfunction(init) else ()
    if registered:
        return [name + signature(overload, drop_receiver=True) for overload in registered]
    documented = []
    for doc in (cls.__doc__, getattr(init, "__doc__", None)):
        for line in inspect.cleandoc(doc or "").splitlines():
            match = re.fullmatch(
                rf"(?:{re.escape(cls.__name__)}|{re.escape(name)}|__init__)(\(.*\))(?:\s*->.*)?",
                line.strip().removeprefix("`").removesuffix("`"),
            )
            if match:
                params = re.sub(r"^\(self(?:,\s*|(?=\)))", "(", match[1])
                documented.append(name + params)
    return list(dict.fromkeys(documented)) or [name + signature(cls)]


def _registered_properties(cls, declared):
    """Describe QObject properties exposed through named getters and setters."""
    readers = getattr(cls, "_property_readers", {})
    for name, reader in readers.items():
        if name in declared or name.startswith("_"):
            continue
        getter = getattr(cls, reader or name)
        setter = getattr(cls, "set" + name[0].upper() + name[1:], None)
        owner = next(
            base for base in reversed(cls.__mro__)
            if name in vars(base).get("_property_readers", {})
        )
        yield name, getter, property(getter, setter), owner
    if issubclass(cls, QObject) and "objectName" not in declared and "objectName" not in readers:
        # QObject declares this in its metadata and routes it through its methods.
        descriptor = Property(str, cls.objectName, cls.setObjectName, notify=QObject.objectNameChanged)
        yield "objectName", cls.objectName, descriptor, QObject


def members(cls):
    """Group discovered public methods, signals, properties and scoped enums."""
    result = defaultdict(list)
    for name, value in inspect.getmembers(cls):
        if name.startswith("_"):
            continue
        raw = inspect.getattr_static(cls, name)
        if isinstance(raw, Signal):
            kind = "Signals"
        elif isinstance(raw, (property, GetSetDescriptorType, MemberDescriptorType)):
            kind = "Properties"
        elif inspect.isclass(value) and issubclass(value, Enum):
            kind = "Enums"
        elif callable(value):
            kind = "Methods"
        else:
            continue
        owner = next((base for base in cls.__mro__ if name in vars(base)), cls)
        result[kind].append((name, value, raw, owner))
    properties = result["Properties"]
    properties.extend(_registered_properties(cls, {name for name, *_ in properties}))
    properties.sort(key=lambda member: member[0])
    return result


def class_path(module, name):
    """Return the site route of a class export."""
    return f"api/{module}/{name}.html"


def module_path(module):
    """Return the site route of a compatibility module."""
    return f"api/{module}/index.html"


def _enum_table(cls):
    """Render the declared names and values, including aliases, of an enum."""
    rows = [
        f"<tr><td><code>{escape(name)}</code></td><td><code>{escape(repr(member.value))}</code></td></tr>"
        for name, member in cls.__members__.items()
    ]
    return (
        '<div class="table"><table><thead><tr><th scope="col">Member</th>'
        '<th scope="col">Value</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>"
    )


def _declarations(kind, name, value, raw):
    """Render member signatures and metadata by member kind."""
    if kind == "Enums":
        return _enum_table(value)
    if kind == "Signals":
        declarations = []
        for types in raw._overloads:
            arguments = ", ".join(
                f"{raw.arguments[index]}: {_type_name(arg)}" if index < len(raw.arguments) else _type_name(arg)
                for index, arg in enumerate(types)
            )
            declarations.append(f"{name}({arguments})")
        return code_html("\n".join(declarations))
    if kind == "Properties":
        if isinstance(raw, Property):
            type_label = f": {_type_name(raw.type)}"
        else:
            annotation = getattr(getattr(raw, "fget", None), "__annotations__", {}).get("return")
            type_label = f": {_type_name(annotation)}" if annotation is not None else ""
        access = "read-only" if isinstance(raw, property) and raw.fset is None else "read/write"
        notify = getattr(raw, "notify", None)
        notification = f" · notifies {escape(notify.name)}" if isinstance(notify, Signal) and notify.name else ""
        return f"<p><code>{escape(name + type_label)}</code> · {access}{notification}</p>"
    function = raw.__func__ if isinstance(raw, (staticmethod, classmethod)) else value
    overloads = get_overloads(function) if inspect.isfunction(function) else ()
    if overloads:
        drop = isinstance(raw, classmethod) or inspect.isfunction(raw) and not isinstance(raw, staticmethod)
        return code_html("\n".join(name + signature(method, drop_receiver=drop) for method in overloads))
    return code_html(name + signature(value))


def class_body(module, name, cls, grouped, routes, coverage, bullets, link):
    """Render a class overview and locally anchored inherited and declared members."""
    introduction = inspect.getdoc(cls) or ""
    out = [f'<p class="context"><a href="{link(module_path(module))}">kestrelui.{module}</a></p>']
    if introduction:
        out.append(markdown(introduction))
    status, notes = coverage.get((module, name), ("Not listed", ""))
    out.append(f'<p class="status"><strong>PyQt5 coverage</strong> · {escape(status.capitalize())}')
    if notes:
        out.append(f" · {inline(notes)}")
    out.append("</p>")
    changes = differences(bullets, {name, cls.__name__})
    if changes:
        out.append(
            '<aside class="callout"><h2 id="pyqt5-differences">PyQt5 differences</h2>'
            + markdown("\n".join("- " + bullet for bullet in changes),
                       lambda url: link(url, source="docs/MIGRATING_FROM_PYQT5.md"))
            + "</aside>"
        )
    out.extend(('<h2 id="constructor">Constructor</h2>', code_html("\n".join(constructors(name, cls)))))
    if issubclass(cls, Enum):
        out.extend(('<h2 id="values">Values</h2>', _enum_table(cls)))
    sections = [kind for kind in ("Enums", "Signals", "Properties", "Methods") if grouped[kind]]
    if sections:
        links = " · ".join(f'<a href="#{kind.lower()}">{kind}</a>' for kind in sections)
        out.insert(1, f'<p>On this page · {links}</p>')
    for kind in sections:
        out.append(f'<h2 id="{kind.lower()}">{kind}</h2>')
        for member, value, raw, owner in grouped[kind]:
            anchor = f"property-{member}" if kind == "Properties" else member
            out.append(f'<section class="member" id="{anchor}"><h3>{escape(member)}</h3>')
            if owner is not cls:
                owner_name = escape(owner.__name__)
                href = link(f"{routes[owner]}#{anchor}") if owner in routes else ""
                label = f'<a href="{href}">{owner_name}</a>' if href else owner_name
                out.append(f'<p class="context">Inherited from {label}</p>')
            out.append(_declarations(kind, member, value, raw))
            detail = summary(value)
            if detail and kind in {"Methods", "Properties"}:
                out.append(f"<p>{inline(detail)}</p>")
            out.append("</section>")
    return "\n".join(out)
