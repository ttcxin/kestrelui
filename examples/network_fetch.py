"""Fetch a URL with QtNetwork, or try a built-in loopback echo server."""

import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread

from kestrelui.QtCore import QTimer, QUrl
from kestrelui.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from kestrelui.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
    QProgressBar, QPushButton, QVBoxLayout, QWidget,
)


class FetchWindow(QWidget):
    """Display the response headers and download progress for one URL."""

    def __init__(self, url):
        super().__init__()
        self.setWindowTitle("Network fetch")
        self.resize(680, 370)
        self._manager = QNetworkAccessManager(self)
        self._manager.setTransferTimeout(15000)
        self._manager.setRedirectPolicy(QNetworkRequest.NoLessSafeRedirectPolicy)
        self._reply = None
        self._received = 0

        self.address = QLineEdit(url)
        self.address.setAccessibleName("URL")
        self.address.setPlaceholderText("Enter a URL")
        self.fetch_button = QPushButton("&Fetch")
        self.cancel_button = QPushButton("&Cancel")
        self.cancel_button.setEnabled(False)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Download progress")
        self.progress.setFormat("%p%")
        self.progress.setValue(0)
        self.status = QLabel("Ready")
        self.headers = QPlainTextEdit()
        self.headers.setReadOnly(True)
        self.headers.setAccessibleName("Response headers")

        address_row = QHBoxLayout()
        address_row.addWidget(self.address, 1)
        address_row.addWidget(self.fetch_button)
        address_row.addWidget(self.cancel_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        layout.addLayout(address_row)
        layout.addWidget(self.progress)
        layout.addWidget(self.status)
        layout.addWidget(QLabel("Response headers"))
        layout.addWidget(self.headers, 1)
        self.address.returnPressed.connect(self.fetch)
        self.fetch_button.clicked.connect(self.fetch)
        self.cancel_button.clicked.connect(self.cancel)

    def fetch(self):
        """Start a fresh asynchronous download."""
        if self._reply is not None:
            return
        url = QUrl(self.address.text().strip())
        request = QNetworkRequest(url)
        self._received = 0
        self.progress.setRange(0, 0)
        self.headers.clear()
        self.status.setText("Connecting…")
        self.fetch_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        reply = self._reply = self._manager.get(request)
        reply.metaDataChanged.connect(self._show_headers)
        reply.readyRead.connect(self._read)
        reply.downloadProgress.connect(self._progress)
        reply.finished.connect(self._finished)

    def cancel(self):
        """Cancel the current download."""
        if self._reply is not None:
            self._reply.abort()

    def _show_headers(self):
        reply = self._reply
        status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
        reason = reply.attribute(QNetworkRequest.HttpReasonPhraseAttribute)
        fields = [f"HTTP {status} {reason}" if status else reply.url().scheme().upper()]
        fields.extend(f"{bytes(key).decode('latin-1')}: {bytes(value).decode('latin-1')}"
                      for key, value in reply.rawHeaderPairs())
        self.headers.setPlainText("\n".join(fields))

    def _read(self):
        self._received += len(self._reply.readAll())

    def _progress(self, received, total):
        if total > 0:
            self.progress.setRange(0, 100)
            self.progress.setValue(round(received * 100 / total))
        self.status.setText(f"Received {received:,} bytes")

    def _finished(self):
        reply, self._reply = self._reply, None
        self._received += len(reply.readAll())
        self.progress.setRange(0, 100)
        if reply.error() == QNetworkReply.NoError:
            self.progress.setValue(100)
            self.status.setText(f"Downloaded {self._received:,} bytes")
        else:
            self.progress.setValue(0)
            self.status.setText(reply.errorString())
        self.fetch_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        reply.deleteLater()


@contextmanager
def echo_server():
    """Serve a paced text echo on an ephemeral IPv4 loopback port."""
    stopped = Event()

    class EchoHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/missing":
                self.send_error(404)
                return
            payload = ("Echo " + self.path[:256] + "\n").encode("utf-8") * 96
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("X-Echo-Server", "KestrelUI")
            self.end_headers()
            try:
                for offset in range(0, len(payload), 128):
                    self.wfile.write(payload[offset:offset + 128])
                    if stopped.wait(0.025):
                        break
            except (BrokenPipeError, ConnectionResetError):
                pass

    with ThreadingHTTPServer(("127.0.0.1", 0), EchoHandler) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            stopped.set()
            server.shutdown()
            worker.join()


def _show(app, url, frames):
    window = FetchWindow(url)
    window.show()
    QTimer.singleShot(0, window.fetch)
    if frames:
        timer = QTimer(window)
        remaining = frames

        def frame():
            nonlocal remaining
            window.repaint()
            remaining -= 1
            if remaining == 0:
                app.quit()

        timer.timeout.connect(frame)
        timer.start(16)
    return app.exec()


def main():
    """Run the fetcher with an optional URL or embedded echo server."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?")
    parser.add_argument("--echo", action="store_true", help="start a local echo server")
    parser.add_argument("--frames", type=int, default=0, help="exit after this many frames")
    args = parser.parse_args()
    if args.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([])
    if args.echo:
        with echo_server() as url:
            return _show(app, args.url or url + "/kestrel", args.frames)
    return _show(app, args.url or "data:text/plain,KestrelUI%20network%20fetch", args.frames)


if __name__ == "__main__":
    raise SystemExit(main())
