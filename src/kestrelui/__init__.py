"""KestrelUI: a from-scratch, MIT-licensed GUI toolkit with a PyQt5-style API."""

__version__ = "0.1.0rc2"


def about() -> None:
    """Print a diagnostic report for the current environment to standard output."""
    from ._diagnostics import report

    print(report())
