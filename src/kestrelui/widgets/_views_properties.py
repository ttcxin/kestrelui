"""Shared accessors for item-view configuration."""

from copy import copy


def view_property(name, storage, convert=None, changed=None):
    """Build a documented getter and setter for an item-view setting."""
    def get(self):
        value = getattr(self, storage)
        return copy(value) if type(value).__module__ == "kestrelui.core.geometry" else value

    def set_(self, value):
        value = convert(value) if convert is not None else value
        if value != getattr(self, storage):
            setattr(self, storage, value)
            if changed is not None:
                getattr(self, changed)()

    get.__name__ = name
    get.__doc__ = f"Return the {name} setting."
    set_.__name__ = "set" + name[0].upper() + name[1:]
    set_.__doc__ = f"Set the {name} setting."
    return get, set_
