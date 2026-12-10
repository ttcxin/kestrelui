"""Internal dispatch for API methods and signals with Python-visible names."""


def _class_method(obj, name):
    """Bind a class implementation when the receiver is an expression or callback."""
    cls = type(obj)
    return getattr(cls, name).__get__(obj, cls)


def _virtual(obj, name):
    """Resolve a virtual hook, ignoring non-callable instance attributes."""
    method = object.__getattribute__(obj, name)
    if callable(method):
        return method

    # Bind the first descriptor in the MRO, including static and class methods.
    cls = type(obj)
    for base in cls.__mro__:
        if name in base.__dict__:
            descriptor = base.__dict__[name]
            return descriptor.__get__(obj, cls)
    raise AttributeError(name)


def _signal(obj, name):
    """Bind the original class signal even when the instance name is shadowed."""
    cls = type(obj)
    return getattr(cls, name).__get__(obj, cls)
