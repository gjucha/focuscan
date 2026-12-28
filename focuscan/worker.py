"""Communication thread. Only it talks to the cable, so the window never freezes."""
import queue
import time

from PySide6.QtCore import QThread, Signal

from .elm import CableError, Elm, open_cable
from .i18n import t
from .modules import scan_bus
from .obd import ClearRefused, Session
from .sim import SimTransport


class Worker(QThread):
    progress = Signal(str)
    connected = Signal(object)        # Session
    disconnected = Signal(str)        # reason; empty = requested by the user
    scanned = Signal(object)          # Scan
    modules_scanned = Signal(str, object)  # bus, [ModuleResult]
    engine_back = Signal(bool)        # whether the engine answers again
    cleared = Signal()
    refused = Signal(str)
    sample = Signal(float, object)    # time, {pid: value}
    silent = Signal()                 # the car stopped responding

    def __init__(self):
        super().__init__()
        self._jobs = queue.Queue()
        self._live = False
        self._session = None

    # --- called from the window ---
    def connect_cable(self, port="", baud=0):
        self._jobs.put(lambda: self._open(
            lambda: Session(open_cable(port, baud, self.progress.emit))))

    def connect_demo(self, sim: SimTransport):
        def make():
            elm = Elm(sim)
            elm.identify()
            return Session(elm, demo=True)
        self._jobs.put(lambda: self._open(make))

    def disconnect_cable(self):
        self._jobs.put(lambda: self._close(""))

    def scan(self):
        self._jobs.put(self._scan)

    def scan_modules(self, bus: str, results: list):
        self._jobs.put(lambda: self._scan_modules(bus, results))

    def return_to_engine(self):
        self._jobs.put(self._return_to_engine)

    def clear(self, report_path: str, confirmed: bool):
        self._jobs.put(lambda: self._clear(report_path, confirmed))

    def set_live(self, on: bool):
        self._live = on

    def shutdown(self):
        self._jobs.put(None)
        self.wait(8000)

    # --- thread ---
    def run(self):
        empty = 0
        while True:
            polling = self._live and self._session is not None and self._session.on_engine
            try:
                job = self._jobs.get(timeout=0.001 if polling else 0.1)
            except queue.Empty:
                job = False
            if job is None:
                break
            try:
                if job:
                    job()
                elif polling:
                    values = self._session.poll()
                    if values:
                        empty = 0
                        self.sample.emit(time.monotonic(), values)
                    else:
                        empty += 1
                        if empty == 3:
                            self.silent.emit()
                        time.sleep(0.2)
            except CableError as exc:
                self._close(str(exc))
            except Exception as exc:  # a program error must not silently kill the thread
                self._close(t("Nieoczekiwany błąd: {error}").format(
                    error=f"{type(exc).__name__}: {exc}"))
        if self._session:
            self._session.elm.close()

    def _open(self, factory):
        if self._session:
            self._session.elm.close()
            self._session = None
        session = factory()
        try:
            self.progress.emit(t("Kabel znaleziony. Łączę się z silnikiem…"))
            session.start()
        except BaseException:
            session.elm.close()
            raise
        self._session = session
        self.connected.emit(session)

    def _close(self, reason):
        if self._session:
            self._session.elm.close()
            self._session = None
        self.disconnected.emit(reason)

    def _scan(self):
        if self._session:
            self.scanned.emit(self._session.scan(self.progress.emit))

    def _scan_modules(self, bus, results):
        if self._session:
            self._session.on_engine = False
            self.modules_scanned.emit(
                bus, scan_bus(self._session.elm, bus, results, self.progress.emit))

    def _return_to_engine(self):
        if self._session:
            self.engine_back.emit(self._session.return_to_engine())

    def _clear(self, report_path, confirmed):
        if not self._session:
            return
        try:
            self._session.clear_dtcs(report_path, confirmed)
        except ClearRefused as exc:
            self.refused.emit(str(exc))
            return
        self.cleared.emit()
        self._scan()
