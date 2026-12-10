"""Run original localhost behavior scenarios under KestrelUI or PyQt5."""

import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread


@contextmanager
def http_server():
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def respond(self, status, body, **headers):
            self.send_response(status)
            for key, value in headers.items():
                self.send_header(key.replace("_", "-"), value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/redirect":
                self.respond(302, b"", Location="/get")
            else:
                self.respond(200, b"get")

        def do_POST(self):
            self.respond(201, self.rfile.read(int(self.headers["Content-Length"])))

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def probe(core, network):
    app = core.QCoreApplication([])
    results = {}

    def until(predicate, *signals):
        if predicate():
            return
        loop = core.QEventLoop()
        timer = core.QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)

        def check(*_):
            if predicate():
                loop.quit()

        for signal in signals:
            signal.connect(check)
        timer.start(3000)
        loop.exec_()
        timer.stop()
        for signal in signals:
            signal.disconnect(check)
        assert predicate(), "local probe timed out"

    address = network.QHostAddress(network.QHostAddress.LocalHost)
    server = network.QTcpServer()
    assert server.listen(address)
    port = server.serverPort()

    def trace(socket):
        events = []
        socket.stateChanged.connect(lambda value: events.append(["state", int(value)]))
        socket.hostFound.connect(lambda: events.append(["hostFound"]))
        socket.connected.connect(lambda: events.append(["connected"]))
        socket.disconnected.connect(lambda: events.append(["disconnected"]))
        socket.readChannelFinished.connect(lambda: events.append(["readChannelFinished"]))
        socket.errorOccurred.connect(lambda code: events.append(["error", int(code)]))
        return events

    client = network.QTcpSocket()
    events = trace(client)
    client.connectToHost("127.0.0.1", port)
    until(lambda: client.state() == client.ConnectedState, client.connected)
    client.disconnectFromHost()
    until(lambda: client.state() == client.UnconnectedState, client.disconnected)
    results["tcp"] = list(events)
    client.abort()
    server.close()

    refused = network.QTcpSocket()
    events = trace(refused)
    refused.connectToHost(address, port)
    until(lambda: any(event[0] == "error" for event in events), refused.errorOccurred)
    results["refused"] = [entry for entry in events if entry[0] == "error"]

    unknown = network.QTcpSocket()
    events = trace(unknown)
    unknown.connectToHost("", port)
    until(lambda: any(event[0] == "error" for event in events), unknown.errorOccurred)
    results["unknown"] = [entry for entry in events if entry[0] == "error"]

    manager = network.QNetworkAccessManager()
    with http_server() as url:
        for name in ("get", "post", "redirect", "follow"):
            request = network.QNetworkRequest(core.QUrl(url + "/" + ("redirect" if name == "follow" else name)))
            if name == "follow":
                request.setAttribute(request.RedirectPolicyAttribute, request.NoLessSafeRedirectPolicy)
            if name == "post":
                request.setHeader(request.ContentTypeHeader, "application/octet-stream")
                reply = manager.post(request, b"uploaded")
            else:
                reply = manager.get(request)
            events = []
            reply.metaDataChanged.connect(lambda: events.append("headers"))
            reply.readyRead.connect(lambda: events.append("ready"))
            reply.finished.connect(lambda: events.append("finished"))
            reply.redirected.connect(lambda: events.append("redirected"))
            until(reply.isFinished, reply.finished)
            target = reply.attribute(request.RedirectionTargetAttribute)
            results[name] = {
                "events": list(dict.fromkeys(events)),
                "status": reply.attribute(request.HttpStatusCodeAttribute),
                "body": bytes(reply.readAll()).decode(),
                "target": target.toString() if target is not None else None,
            }
        manager.clearConnectionCache()
        app.processEvents()
    return results


def main():
    """Select one runtime and print its probe results as JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", choices=("kestrelui", "PyQt5"))
    args = parser.parse_args()
    if args.runtime == "kestrelui":
        from kestrelui import QtCore, QtNetwork
    else:
        from PyQt5 import QtCore, QtNetwork
    print(json.dumps(probe(QtCore, QtNetwork), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
