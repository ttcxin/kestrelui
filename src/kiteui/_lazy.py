"""Resolve package exports without replacing their defining modules."""

from importlib import import_module
import sys
from types import ModuleType


def exports(namespace, groups, submodules, *, aliases=None, wildcard=False):
    """Create lookup and directory functions from a package's export groups."""
    package = namespace["__name__"]
    members = {name: (module, name) for module, names in groups.items() for name in names}
    members.update({name: ("." + name, None) for name in submodules})
    if aliases:
        members.update(aliases)

    def lookup(name):
        entry = members.get(name)
        if entry is None:
            raise AttributeError(f"module {package!r} has no attribute {name!r}")
        module, member = entry
        source = import_module(module, package)
        value = source if member is None else getattr(source, member)
        namespace[name] = value
        return value

    def directory():
        return sorted(set(namespace) | members.keys())

    if wildcard:
        # This package historically has no __all__. Python's wildcard
        # import reads its dictionary, so materialize public values on
        # dictionary access and keep ordinary named imports lazy.
        class ImplicitExports(ModuleType):
            def __dir__(self):
                return directory()

            @property
            def __dict__(self):
                for name in members:
                    if not name.startswith("_") and name not in namespace:
                        lookup(name)
                return namespace

        sys.modules[package].__class__ = ImplicitExports

    return lookup, directory
