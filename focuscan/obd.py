"""Meaning of OBD-II data and the engine session (read-only + guarded clearing)."""
import os
from dataclasses import dataclass, field
from datetime import datetime

from .elm import NEGATIVE, NO_DATA, OK, UNSUPPORTED, CableError, Elm
from .i18n import t


@dataclass(frozen=True)
class Pid:
    code: int
    size: int
    name: str
    unit: str
    low: float
    high: float
    decode: object
    digits: int = 0


def _word(d):
    return d[0] * 256 + d[1]


def _percent(d):
    return d[0] * 100 / 255


def _trim(d):
    return d[0] * 100 / 128 - 100


PIDS = {p.code: p for p in (
    Pid(0x0C, 2, "Obroty silnika", "obr/min", 0, 7000, lambda d: _word(d) / 4),
    Pid(0x0D, 1, "Prędkość", "km/h", 0, 220, lambda d: d[0]),
    Pid(0x05, 1, "Temperatura płynu", "°C", -40, 140, lambda d: d[0] - 40),
    Pid(0x04, 1, "Obciążenie silnika", "%", 0, 100, _percent),
    Pid(0x42, 2, "Napięcie sterownika", "V", 8, 16, lambda d: _word(d) / 1000, 1),
    Pid(0x11, 1, "Położenie przepustnicy", "%", 0, 100, _percent),
    Pid(0x49, 1, "Położenie pedału gazu", "%", 0, 100, _percent),
    Pid(0x0B, 1, "Ciśnienie w dolocie", "kPa", 0, 250, lambda d: d[0]),
    Pid(0x10, 2, "Przepływ powietrza", "g/s", 0, 200, lambda d: _word(d) / 100, 1),
    Pid(0x06, 1, "Korekta paliwa krótka", "%", -30, 30, _trim, 1),
    Pid(0x07, 1, "Korekta paliwa długa", "%", -30, 30, _trim, 1),
    Pid(0x0F, 1, "Temperatura w dolocie", "°C", -40, 100, lambda d: d[0] - 40),
    Pid(0x46, 1, "Temperatura otoczenia", "°C", -40, 60, lambda d: d[0] - 40),
    Pid(0x5C, 1, "Temperatura oleju", "°C", -40, 160, lambda d: d[0] - 40),
    Pid(0x0E, 1, "Wyprzedzenie zapłonu", "°", -20, 60, lambda d: d[0] / 2 - 64, 1),
    Pid(0x44, 2, "Lambda zadana", "", 0, 2, lambda d: _word(d) / 32768, 2),
    Pid(0x2F, 1, "Poziom paliwa", "%", 0, 100, _percent),
    Pid(0x33, 1, "Ciśnienie otoczenia", "kPa", 60, 110, lambda d: d[0]),
    Pid(0x1F, 2, "Czas od rozruchu", "s", 0, 3600, _word),
    Pid(0x21, 2, "Dystans z włączoną kontrolką", "km", 0, 65535, _word),
    Pid(0x31, 2, "Dystans od kasowania błędów", "km", 0, 65535, _word),
)}

RPM, SPEED = 0x0C, 0x0D
FAST = (0x0C, 0x0D, 0x04, 0x11, 0x0B, 0x10)
NOT_LIVE = (0x21, 0x31)

_CONTINUOUS = ("Wypadanie zapłonów", "Układ paliwowy", "Podzespoły elektryczne")
_NON_CONTINUOUS = (
    "Katalizator", "Podgrzewany katalizator", "Odpowietrzanie zbiornika (EVAP)",
    "Powietrze wtórne", "Klimatyzacja / filtr GPF", "Sondy lambda",
    "Grzałki sond lambda", "EGR / zmienne fazy rozrządu",
)
# The same bits mean other tests in a diesel; None: reserved in the standard.
_NON_CONTINUOUS_DIESEL = (
    "Katalizator NMHC", "Układ NOx / SCR", None, "Ciśnienie doładowania", None,
    "Czujnik spalin", "Filtr cząstek stałych (DPF)", "EGR / zmienne fazy rozrządu",
)

STATUS_TEXT = {
    NO_DATA: "Brak odpowiedzi sterownika. To nie znaczy, że nie ma błędów.",
    NEGATIVE: "Sterownik odmówił odpowiedzi.",
    UNSUPPORTED: "Kabel nie obsługuje tego zapytania.",
}


def status_text(status: str) -> str:
    """Polish text; the window translates it."""
    return STATUS_TEXT.get(status, "Błąd transmisji, odczyt jest niepewny.")


@dataclass
class CodeList:
    """codes=None means the read failed. An empty list: there really are no codes."""
    codes: list = None
    problem: str = ""


@dataclass
class Scan:
    when: datetime
    vin: str = ""
    vin_problem: str = ""
    mil: bool = None
    diesel: bool = False
    monitors: list = field(default_factory=list)  # (name, complete)
    distance_clear: float = None
    distance_mil: float = None
    stored: CodeList = field(default_factory=CodeList)
    pending: CodeList = field(default_factory=CodeList)
    permanent: CodeList = field(default_factory=CodeList)
    freeze_code: str = ""
    freeze: list = field(default_factory=list)    # (Pid, value)
    live: list = field(default_factory=list)
    voltage: float = None
    cable: str = ""
    demo: bool = False
    modules: list = field(default_factory=list)   # ModuleResult


def decode_dtc(high: int, low: int) -> str:
    return "PCBU"[high >> 6] + f"{(high >> 4) & 3}{high & 15:X}{low:02X}"


def decode_dtc_list(payload: bytes) -> list:
    """CAN answer to 03/07/0A: service, number of codes, byte pairs."""
    if len(payload) < 2:
        raise ValueError("Answer too short")
    count, data = payload[1], payload[2:]
    if len(data) < 2 * count:
        raise ValueError("Incomplete code list")
    pairs = (data[i:i + 2] for i in range(0, 2 * count, 2))
    return [decode_dtc(*p) for p in pairs if any(p)]


def is_diesel(data: bytes) -> bool:
    """PID 01, byte B, bit 3: compression ignition."""
    return bool(data[1] & 0x08)


def decode_monitors(data: bytes):
    """PID 01: (warning light, [(name, complete)])."""
    a, b, c, d = data[:4]
    names = _NON_CONTINUOUS_DIESEL if is_diesel(data) else _NON_CONTINUOUS
    monitors = [(name, not b >> (i + 4) & 1)
                for i, name in enumerate(_CONTINUOUS) if b >> i & 1]
    monitors += [(name, not d >> i & 1)
                 for i, name in enumerate(names) if name and c >> i & 1]
    return bool(a & 0x80), monitors


def split_pids(payload: bytes, wanted) -> dict:
    """Splits the answer to a request for several parameters at once."""
    result, i = {}, 1
    while i < len(payload):
        pid = PIDS.get(payload[i])
        if pid is None or pid.code not in wanted:
            break
        chunk = payload[i + 1:i + 1 + pid.size]
        if len(chunk) < pid.size:
            break
        result[pid.code] = pid.decode(chunk)
        i += 1 + pid.size
    return result


class ClearRefused(Exception):
    """The conditions for clearing codes are not met."""


class Session:
    def __init__(self, elm: Elm, demo: bool = False):
        self.elm = elm
        self.demo = demo
        self.supported = set()
        self.multi = False
        self.rejected = []
        self._slow_index = 0
        self.on_engine = True  # False while the cable is set up for other modules

    def start(self) -> None:
        self.rejected = self.elm.initialize()
        reply = self.elm.query("0100", timeout=10)
        if reply.status != OK:
            raise CableError(
                t("Kabel działa, ale silnik nie odpowiada. Włącz zapłon, sprawdź "
                "przełącznik (pozycja HS) i wciśnij wtyczkę do oporu.")
            )
        base = 0
        while reply.status == OK:
            payload = next((p for p in reply.payloads
                            if len(p) >= 6 and p[1] == base), None)
            if payload is None:
                break
            bits = int.from_bytes(payload[2:6], "big")
            self.supported |= {base + n for n in range(1, 33) if bits >> (32 - n) & 1}
            base += 0x20
            if base not in self.supported:
                break
            reply = self.elm.query(f"01{base:02X}")
        self._probe_multi()

    def return_to_engine(self) -> bool:
        """Back to the engine ECU after other modules; False if it does not answer."""
        self.elm.initialize()
        self.on_engine = self.elm.query("0100", timeout=10).status == OK
        return self.on_engine

    def live_pids(self) -> list:
        return [c for c in PIDS if c in self.supported and c not in NOT_LIVE]

    def _probe_multi(self) -> None:
        pids = self.live_pids()[:6]
        if len(pids) > 1:
            self.multi = set(self._read_multi(pids)) == set(pids)

    def _read_multi(self, pids) -> dict:
        reply = self.elm.query("01" + "".join(f"{p:02X}" for p in pids))
        values = {}
        if reply.status == OK:
            for payload in reply.payloads:
                values.update(split_pids(payload, pids))
        return values

    def read_pid(self, code: int):
        pid = PIDS[code]
        reply = self.elm.query(f"01{code:02X}")
        for payload in reply.payloads if reply.status == OK else ():
            if payload[1] == code and len(payload) >= 2 + pid.size:
                return pid.decode(payload[2:2 + pid.size])
        return None

    def poll(self) -> dict:
        """One cycle: fast parameters every time, slow ones in turn."""
        live = self.live_pids()
        fast = [p for p in FAST if p in live]
        slow = [p for p in live if p not in fast]
        room = max(1, 6 - len(fast)) if self.multi else 1
        batch = []
        for _ in range(min(room, len(slow))):
            batch.append(slow[self._slow_index % len(slow)])
            self._slow_index += 1
        if self.multi:
            wanted = fast + batch
            values = {}
            for i in range(0, len(wanted), 6):
                values.update(self._read_multi(wanted[i:i + 6]))
            return values
        values = {p: self.read_pid(p) for p in fast + batch}
        return {k: v for k, v in values.items() if v is not None}

    def _codes(self, service: str) -> CodeList:
        reply = self.elm.query(service)
        if reply.status != OK:
            return CodeList(None, status_text(reply.status))
        try:
            codes = []
            for payload in reply.payloads:
                codes += decode_dtc_list(payload)
        except ValueError:
            return CodeList(None, "Sterownik przysłał niepełną listę błędów. "
                                  "Odczyt jest niepewny.")
        return CodeList(list(dict.fromkeys(codes)))

    def _vin(self, scan: Scan) -> None:
        reply = self.elm.query("0902")
        if reply.status == OK:
            text = reply.payloads[0][3:].decode("ascii", "replace").strip("\0 ")
            if len(text) == 17 and text.isalnum() and text.isascii():
                scan.vin = text
                return
        scan.vin_problem = ("Nie udało się odczytać VIN. Niektóre klony kabla gubią "
                            "dłuższe odpowiedzi.")

    def _freeze_frame(self, scan: Scan) -> None:
        reply = self.elm.query("020200")
        if reply.status != OK or len(reply.payloads[0]) < 5:
            return
        high, low = reply.payloads[0][3:5]
        if not high and not low:
            return
        scan.freeze_code = decode_dtc(high, low)
        for code in PIDS:
            if code not in self.supported or code in NOT_LIVE:
                continue
            reply = self.elm.query(f"02{code:02X}00")
            pid = PIDS[code]
            if reply.status == OK:
                data = reply.payloads[0]
                if data[1] == code and len(data) >= 3 + pid.size:
                    scan.freeze.append((pid, pid.decode(data[3:3 + pid.size])))

    def scan(self, progress=lambda text: None) -> Scan:
        scan = Scan(datetime.now(), cable=self.elm.version, demo=self.demo)
        progress(t("Czytam VIN…"))
        self._vin(scan)
        progress(t("Czytam błędy…"))
        scan.stored = self._codes("03")
        scan.pending = self._codes("07")
        scan.permanent = self._codes("0A")
        progress(t("Sprawdzam kontrolkę i autotesty…"))
        reply = self.elm.query("0101")
        if reply.status == OK and len(reply.payloads[0]) >= 6:
            scan.mil, scan.monitors = decode_monitors(reply.payloads[0][2:6])
            scan.diesel = is_diesel(reply.payloads[0][2:6])
        if 0x31 in self.supported:
            scan.distance_clear = self.read_pid(0x31)
        if 0x21 in self.supported:
            scan.distance_mil = self.read_pid(0x21)
        progress(t("Czytam warunki wystąpienia błędu…"))
        self._freeze_frame(scan)
        progress(t("Czytam bieżące parametry…"))
        for code in self.live_pids():
            value = self.read_pid(code)
            if value is not None:
                scan.live.append((PIDS[code], value))
        scan.voltage = self.elm.voltage()
        return scan

    def clear_dtcs(self, report_path: str, confirmed: bool) -> None:
        """The only write to the car. Every condition is checked right before sending."""
        if not self.on_engine:
            raise ClearRefused(t("Najpierw dokończ skan innych modułów."))
        if not confirmed:
            raise ClearRefused(t("Brak potwierdzenia."))
        if not report_path or not os.path.isfile(report_path) \
                or os.path.getsize(report_path) == 0:
            raise ClearRefused(t("Najpierw musi powstać raport."))
        rpm, speed = self.read_pid(RPM), self.read_pid(SPEED)
        if rpm is None or speed is None:
            raise ClearRefused(t("Nie mogę sprawdzić, czy silnik jest zgaszony."))
        if rpm > 0 or speed > 0:
            raise ClearRefused(t("Zgaś silnik i zostaw włączony zapłon. "
                               "Kasowanie działa tylko na postoju."))
        try:
            reply = self.elm.query("04", timeout=10, allow_clear=True)
        finally:
            # So that noise on the port cannot repeat command 04.
            self.elm.command("ATI")
        if reply.status != OK:
            raise ClearRefused(t("Sterownik nie potwierdził kasowania.") + " "
                               + t(status_text(reply.status)))
