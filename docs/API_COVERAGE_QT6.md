# Qt 6 API coverage

This audit compares public names on Linux and signature shapes where the
binding exposes them. Implemented means all surveyed public member names
are present. Partial includes shared classes with missing member names or
known compatibility limits. Counts measure API shape, not behavioral parity.
The ranking counts export name occurrences and member accesses with a resolved
receiver across the original examples, 28 pinned third-party programs and their
Python support files, and the PyQtGraph 0.14.0 wheel. A dash means the corpus
did not provide a ranked match.

## PyQt6 6.8.1 with Qt 6.8.2

| Module | Implemented | Partial | Missing | Most frequent missing names (uses) |
| --- | ---: | ---: | ---: | --- |
| QtCore | 59 | 113 | 52 | — |
| QtGui | 51 | 110 | 26 | `QOpenGLContext.openGLModuleType` (1) |
| QtNetwork | 4 | 27 | 27 | — |
| QtOpenGL | 2 | 10 | 9 | — |
| QtOpenGLWidgets | 0 | 1 | 0 | — |
| QtPrintSupport | 0 | 7 | 1 | — |
| QtSql | 3 | 11 | 1 | — |
| QtStateMachine | 0 | 10 | 0 | — |
| QtSvg | 1 | 2 | 0 | — |
| QtSvgWidgets | 0 | 2 | 0 | — |
| QtTest | 1 | 1 | 1 | — |
| QtWidgets | 23 | 160 | 10 | `QTreeWidget.editItem` (1), `QTreeWidgetItem.ChildIndicatorPolicy` (1), `QTreeWidgetItem.setChildIndicatorPolicy` (1) |

Enum walk: 596 classes, 534 enum types, 6234 scoped member spellings and 21584 flat member occurrences.

## PySide6 6.8.3 with Qt 6.8.3

| Module | Implemented | Partial | Missing | Most frequent missing names (uses) |
| --- | ---: | ---: | ---: | --- |
| QtCore | 44 | 127 | 55 | — |
| QtGui | 38 | 141 | 78 | `QOpenGLContext.openGLModuleType` (1) |
| QtNetwork | 3 | 28 | 32 | — |
| QtOpenGL | 2 | 10 | 33 | — |
| QtOpenGLWidgets | 0 | 1 | 1 | — |
| QtPrintSupport | 0 | 7 | 2 | — |
| QtSql | 3 | 11 | 2 | — |
| QtStateMachine | 0 | 10 | 1 | — |
| QtSvg | 1 | 2 | 1 | — |
| QtSvgWidgets | 0 | 2 | 1 | — |
| QtTest | 0 | 2 | 2 | — |
| QtUiTools | 1 | 1 | 1 | — |
| QtWidgets | 11 | 174 | 15 | `QTreeWidgetItem.ChildIndicatorPolicy` (1), `QTreeWidgetItem.setChildIndicatorPolicy` (1) |

Enum walk: 616 classes, 544 enum types, 6297 scoped member spellings and 21661 flat member occurrences.

## Corpus compatibility notes

- The previous `QtSvg` count of six came from five imports of the module
  and one module qualifier in PyQtGraph. The exporter uses the existing
  `QSvgGenerator`. The nested Qt 6 `QtSvg.QtSvg` namespace was a real
  unexercised gap and is now exported with `Option`. The renderer retains
  KestrelUI's static SVG parser and resource policy.
- The Qt for Python anchor-layout example exposes a behavioral gap.
  The anchor layout derives host size from individual child hints.
  Its solver does not include aggregate minimum sizes along constrained
  chains, so an automatically sized host can clip and overlap items.
