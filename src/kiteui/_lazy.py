"""Resolve package exports without replacing their defining modules."""

from importlib import import_module
import sys
from types import ModuleType


def exports(namespace, groups=None, submodules=(), *, aliases=None, wildcard=False):
    """Create lookup and directory functions for deferred module attributes."""
    module_name = namespace["__name__"]
    package = namespace["__package__"]
    members = {name: (module, name) for module, names in (groups or {}).items() for name in names}
    members.update({name: ("." + name, None) for name in submodules})
    if aliases:
        members.update(aliases)

    def lookup(name):
        entry = members.get(name)
        if entry is None:
            raise AttributeError(f"module {module_name!r} has no attribute {name!r}")
        module, member = entry
        source = import_module(module, package)
        value = source if member is None else getattr(source, member)
        namespace[name] = value
        return value

    def directory():
        return sorted(set(namespace) | members.keys())

    if wildcard:
        # These modules historically have no __all__. Python's wildcard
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

        sys.modules[module_name].__class__ = ImplicitExports

    return lookup, directory
