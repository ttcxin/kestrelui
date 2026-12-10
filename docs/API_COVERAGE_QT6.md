# Qt 6 API coverage

This audit compares public names on Linux and signature shapes where the
binding exposes them. Implemented means all surveyed public member names
are present. Partial includes shared classes with missing member names or
known compatibility limits. Counts measure API shape, not behavioral parity.
The ranking counts export name occurrences and member accesses with a resolved
receiver across the original examples, six fetched examples, and the PyQtGraph
0.14.0 wheel. A dash means the corpus did not provide a ranked match.

## PyQt6 6.8.1 with Qt 6.8.2

| Module | Implemented | Partial | Missing | Most frequent missing names (uses) |
| --- | ---: | ---: | ---: | --- |
| QtCore | 59 | 113 | 52 | `Qt.ColorScheme` (3) |
| QtGui | 50 | 111 | 26 | `QOpenGLContext.openGLModuleType` (1), `QStyleHints.colorScheme` (1), `QStyleHints.colorSchemeChanged` (1) |
| QtNetwork | 4 | 27 | 27 | — |
| QtOpenGL | 2 | 10 | 9 | — |
| QtOpenGLWidgets | 0 | 1 | 0 | — |
| QtPrintSupport | 0 | 7 | 1 | — |
| QtSql | 3 | 11 | 1 | — |
| QtStateMachine | 0 | 10 | 0 | — |
| QtSvg | 0 | 2 | 1 | `QtSvg` (6) |
| QtSvgWidgets | 0 | 2 | 0 | — |
| QtTest | 1 | 1 | 1 | — |
| QtWidgets | 23 | 160 | 10 | `QTreeWidget.editItem` (1), `QTreeWidgetItem.ChildIndicatorPolicy` (1), `QTreeWidgetItem.setChildIndicatorPolicy` (1) |

Enum walk: 595 classes, 531 enum types, 6078 scoped member spellings and 21578 flat member occurrences.

## PySide6 6.8.3 with Qt 6.8.3

| Module | Implemented | Partial | Missing | Most frequent missing names (uses) |
| --- | ---: | ---: | ---: | --- |
| QtCore | 44 | 127 | 55 | `Qt.ColorScheme` (3) |
| QtGui | 37 | 142 | 78 | `QOpenGLContext.openGLModuleType` (1) |
| QtNetwork | 3 | 28 | 32 | — |
| QtOpenGL | 2 | 10 | 33 | — |
| QtOpenGLWidgets | 0 | 1 | 1 | — |
| QtPrintSupport | 0 | 7 | 2 | — |
| QtSql | 3 | 11 | 2 | — |
| QtStateMachine | 0 | 10 | 1 | — |
| QtSvg | 0 | 2 | 2 | `QtSvg` (6) |
| QtSvgWidgets | 0 | 2 | 1 | — |
| QtTest | 0 | 2 | 2 | — |
| QtUiTools | 1 | 1 | 1 | — |
| QtWidgets | 11 | 174 | 15 | `QTreeWidgetItem.ChildIndicatorPolicy` (1), `QTreeWidgetItem.setChildIndicatorPolicy` (1) |

Enum walk: 615 classes, 541 enum types, 6141 scoped member spellings and 21655 flat member occurrences.
