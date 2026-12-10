"""Generated Unicode property tables, loaded separately on demand."""

from kestrelui._lazy import exports as _exports

__getattr__, __dir__ = _exports(
    globals(), submodules=("bidi", "linebreak", "segmentation"), wildcard=True,
)
