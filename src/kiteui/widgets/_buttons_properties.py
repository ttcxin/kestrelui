"""Expose method-based widget properties through QObject's property API."""


class _ButtonProperties:
    _property_readers = {}

    def property(self, name):
        """Read the widget property using its public getter."""
        self._check_alive()
        name = name.decode() if isinstance(name, bytes) else name
        if name in self._property_readers:
            return getattr(self, self._property_readers[name] or name)()
        return super().property(name)

    def setProperty(self, name, value):
        """Write the widget property using its public setter."""
        self._check_alive()
        name = name.decode() if isinstance(name, bytes) else name
        if name in self._property_readers:
            setter = getattr(self, "set" + name[0].upper() + name[1:], None)
            if setter is None:
                return False
            setter(value)
            return True
        return super().setProperty(name, value)
