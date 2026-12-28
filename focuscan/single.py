"""Only one program window at a time, because only one can use the cable."""
import ctypes
import getpass
import os
import sys

from PySide6.QtCore import QDir, QLockFile
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class SingleInstance:
    def __init__(self, name: str = ""):
        self._name = name or f"focuscan-{getpass.getuser()}"
        self._lock = QLockFile(os.path.join(QDir.tempPath(), self._name + ".lock"))
        self._lock.setStaleLockTime(0)  # only a dead process frees the lock, not the passing time
        self._server = None

    def acquire(self) -> bool:
        return self._lock.tryLock(100)

    def on_second_start(self, action) -> None:
        """Calls action when somebody starts the program again."""
        QLocalServer.removeServer(self._name)
        self._server = QLocalServer()
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)

        def connected():
            self._server.nextPendingConnection().deleteLater()
            action()
        self._server.newConnection.connect(connected)
        self._server.listen(self._name)

    def show_first(self) -> bool:
        """Asks the running program to show its window; False if it does not react."""
        if sys.platform == "win32":
            ctypes.windll.user32.AllowSetForegroundWindow(-1)  # any process may come to front
        socket = QLocalSocket()
        socket.connectToServer(self._name)
        return socket.waitForConnected(1500)

    def release(self) -> None:
        if self._server:
            self._server.close()
        self._lock.unlock()
