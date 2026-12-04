"""Local channel so a GNOME global shortcut can control the running app.

On Wayland an app cannot grab global keys; GNOME runs
``local-transcriptor-ctl dictate``, which sends the command over a local socket.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

SERVER_NAME = "local-transcriptor-ipc"
COMMANDS = {"dictate", "meeting", "meeting-sysonly", "summary", "show", "quit", "ping"}


class IPCServer(QObject):
    command = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        self.server.newConnection.connect(self._on_conn)

    def listen(self) -> bool:
        if self.server.listen(SERVER_NAME):
            return True
        QLocalServer.removeServer(SERVER_NAME)  # stale socket from a previous run
        return self.server.listen(SERVER_NAME)

    def _on_conn(self) -> None:
        sock = self.server.nextPendingConnection()
        sock.readyRead.connect(lambda s=sock: self._read(s))

    def _read(self, sock: QLocalSocket) -> None:
        cmd = bytes(sock.readAll()).decode(errors="ignore").strip()
        sock.write(b"ok\n" if cmd in COMMANDS else b"unknown\n")
        sock.flush()
        sock.disconnectFromServer()
        if cmd in COMMANDS:
            self.command.emit(cmd)


def send(cmd: str, timeout_ms: int = 800) -> bool:
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    if not sock.waitForConnected(timeout_ms):
        return False
    sock.write(cmd.encode())
    sock.flush()
    sock.waitForReadyRead(timeout_ms)
    sock.disconnectFromServer()
    return True
