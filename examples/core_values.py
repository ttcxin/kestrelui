"""Preview a localized export with a timestamp, file URL and JSON payload."""

from pathlib import Path
import sys

from kestrelui.QtCore import (
    QByteArray, QCommandLineOption, QCommandLineParser, QDateTime, QJsonDocument, QLibraryInfo,
    QLocale, QLoggingCategory, QRandomGenerator, QTimeZone, QTimer, QUrl, QUrlQuery, QUuid, qInfo,
)
from kestrelui.QtWidgets import QApplication, QComboBox, QDoubleSpinBox, QFormLayout, QLineEdit, QSpinBox, QWidget


def main():
    """Show a live export preview and optionally quit after a frame budget."""
    parser = QCommandLineParser()
    parser.addHelpOption()
    parser.addVersionOption()
    parser.setApplicationDescription(__doc__)
    frames = QCommandLineOption("frames", "Quit after the given number of frames.", "count", "0")
    parser.addOption(frames)
    QApplication.setApplicationVersion(QLibraryInfo.version().toString())
    parser.process(sys.argv)
    remaining, ok = QByteArray(parser.value(frames).encode()).toInt()
    if not ok or remaining < 0:
        parser.showHelp(1)

    app = QApplication(sys.argv)
    window = QWidget()
    window.setWindowTitle("Localized export preview")
    form = QFormLayout(window)
    languages = QComboBox()
    languages.addItems(["en_US", "de_DE", "fr_FR", "hi_IN"])
    amount, copies = QDoubleSpinBox(), QSpinBox()
    amount.setRange(0, 99999999)
    amount.setValue(1234567.89)
    copies.setRange(1, 10000)
    copies.setValue(QRandomGenerator(7).bounded(1000, 3000))
    amount.setGroupSeparatorShown(True)
    copies.setGroupSeparatorShown(True)
    created, target, payload = QLineEdit(), QLineEdit(), QLineEdit()
    for preview in (created, target, payload):
        preview.setReadOnly(True)

    form.addRow("&Locale", languages)
    form.addRow("&Amount", amount)
    form.addRow("&Copies", copies)
    form.addRow("Created", created)
    form.addRow("Destination", target)
    form.addRow("JSON", payload)

    identifier = QUuid.createUuid().toString(QUuid.WithoutBraces)
    timestamp = QDateTime.currentDateTimeUtc().toTimeZone(QTimeZone.utc())
    category = QLoggingCategory("kestrel.export")

    def refresh(*_):
        locale = QLocale(languages.currentText())
        window.setLocale(locale)
        created.setText(locale.toString(timestamp, QLocale.LongFormat))
        query = QUrlQuery()
        query.addQueryItem("locale", locale.name())
        destination = QUrl.fromLocalFile(Path.cwd() / "export #1.json")
        destination.setQuery(query)
        target.setText(destination.toString())
        document = QJsonDocument.fromVariant({
            "id": identifier, "amount": amount.value(), "copies": copies.value(),
        })
        payload.setText(bytes(document.toJson(QJsonDocument.Compact)).decode())
        qInfo(f"Updated export preview for {locale.name()}", category)

    languages.currentTextChanged.connect(refresh)
    amount.valueChanged.connect(refresh)
    copies.valueChanged.connect(refresh)
    refresh()
    window.resize(610, window.sizeHint().height())
    window.show()
    timer = QTimer(window)

    def frame():
        nonlocal remaining
        window.repaint()
        remaining -= 1
        if remaining == 0:
            app.quit()

    if remaining:
        timer.timeout.connect(frame)
        timer.start(16)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
