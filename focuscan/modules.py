"""Reading trouble codes from the other modules (UDS service 19, read-only).

Addresses come from public Ford module lists; 797, 7A5 and 701 from a FORScan log of a 2014
Focus, which also confirmed 760, 737, 736, 726, 727, 720 and 7D0. The bus of a module can
differ between cars, so every module is asked on HS and, if silent, again on MS.
"""
from dataclasses import dataclass, field

from .elm import ERROR, NEGATIVE, NO_DATA, OK, UNSUPPORTED, CableUnsupported, Response, parse_response
from .i18n import t
from .obd import decode_dtc
from .safety import MODULE_DTC_REQUEST

HS, MS = "HS", "MS"
BUSY = "busy"      # the module exists but kept asking for more time
PARTIAL = "partial"  # a long list started, but the cable could not take all of it
LISTEN = 10.0        # seconds; a module may take several to prepare its answer

MODULES = {
    "760": "ABS / ESP",
    "737": "Poduszki powietrzne",
    "730": "Wspomaganie kierownicy",
    "720": "Licznik",
    "726": "Komputer nadwozia (BCM)",
    "733": "Klimatyzacja",
    "727": "Radio (ACM)",
    "7A7": "Panel sterowania radia (FCIM)",
    "7D0": "SYNC (APIM)",
    "740": "Drzwi kierowcy",
    "741": "Drzwi pasażera",
    "736": "Czujniki parkowania",
    "797": "Czujnik skrętu kierownicy (SASM)",
    "7A5": "Wyświetlacz i panel przedni (FCDIM)",
    "701": "Nawigacja GPS (GPSM)",
}

PROBLEMS = {
    NO_DATA: "Brak odpowiedzi. Auto może nie mieć tego modułu. To nie znaczy, że nie ma błędów.",
    NEGATIVE: "Moduł odpowiada, ale odmówił podania błędów.",
    UNSUPPORTED: "Kabel nie obsługuje tego zapytania.",
    BUSY: "Moduł jest w aucie, ale nie zdążył podać błędów. Spróbuj ponownie. "
          "To nie znaczy, że nie ma błędów.",
    PARTIAL: "Moduł zgłasza błędy, ale kabel nie odebrał całej listy. Odczytaj je w FORScan.",
    ERROR: "Błąd transmisji, odczyt jest niepewny.",
}

_FAILED, _PENDING, _CONFIRMED = 0x01, 0x04, 0x08


@dataclass
class ModuleResult:
    """codes=None means the read failed. An empty list: the module reported no codes."""
    address: str
    name: str
    status: str = NO_DATA
    bus: str = ""                              # where it answered
    asked: list = field(default_factory=list)  # buses on which it was asked
    codes: list = None                         # [(code, failure type, state)]


def decode_module_dtcs(payload: bytes) -> list:
    """Answer to 19 02: 59 02 mask, then 3 code bytes and a status byte for each code."""
    records = payload[3:]
    if len(payload) < 3 or payload[1] != 0x02 or len(records) % 4:
        raise ValueError("Incomplete code list")
    codes = []
    for i in range(0, len(records), 4):
        high, low, kind, status = records[i:i + 4]
        if not status & (_FAILED | _PENDING | _CONFIRMED):
            continue
        state = ("aktywny" if status & _FAILED else
                 "zapisany" if status & _CONFIRMED else "oczekujący")
        codes.append((decode_dtc(high, low), f"{kind:02X}", state))
    return codes


def _asks_to_wait(reply) -> bool:
    return reply.status == NEGATIVE and all(p[-1] == 0x78 for p in reply.payloads)


def _ask_patiently(elm, source: str) -> Response:
    """For a module that answered "wait" (7F 19 78) and needs more than the cable's 1 second."""
    elm.command("ATAT0")
    try:
        # Newer cables can wait five times longer; this also handles long lists.
        if "OK" in elm.command("ATCTM5"):
            elm.command("ATSTFF")
            reply = elm.query(MODULE_DTC_REQUEST, timeout=15, source=source)
            elm.command("ATCTM1")
            if reply.status == OK or (reply.status == NEGATIVE and not _asks_to_wait(reply)):
                return reply
        # Otherwise ask, return at once and listen passively for the late answer.
        elm.command("ATST10")
        for _ in range(2):
            reply = elm.query(MODULE_DTC_REQUEST, source=source)
            if reply.status == OK or (reply.status == NEGATIVE and not _asks_to_wait(reply)):
                return reply
            text = elm.listen(LISTEN, lambda heard: _late_answer(heard, source))
            if any(line.startswith(source + "1") for line in text.splitlines()):
                return Response(PARTIAL, raw=text)
            reply = parse_response(text, int(MODULE_DTC_REQUEST[:2], 16), source)
            if reply.status == OK or (reply.status == NEGATIVE and not _asks_to_wait(reply)):
                return reply
        return Response(BUSY, raw=text)
    finally:
        elm.command("ATAT1")
        elm.command("ATST96")


def _late_answer(heard: str, source: str) -> bool:
    """True once a complete line from the module is something other than "wait"."""
    lines = [ln.replace(" ", "") for ln in heard.replace("\r", "\n").split("\n")[:-1]]
    return any(ln.startswith(source) and not ln.startswith(source + "037F1978") for ln in lines)


def _ask(elm, result: ModuleResult) -> None:
    source = f"{int(result.address, 16) + 8:03X}"
    commands = (f"ATSH{result.address}", f"ATCRA{source}")
    if any("OK" not in elm.command(c) for c in commands):
        result.status = UNSUPPORTED
        return
    # Flow control for long answers. A cable without it still reads short ones.
    for c in (f"ATFCSH{result.address}", "ATFCSD300000", "ATFCSM1"):
        elm.command(c)
    reply = elm.query(MODULE_DTC_REQUEST, source=source)
    if reply.status == NO_DATA:
        reply = elm.query(MODULE_DTC_REQUEST, source=source)
    if _asks_to_wait(reply):
        reply = _ask_patiently(elm, source)
    result.status = reply.status
    if reply.status == OK:
        try:
            result.codes = decode_module_dtcs(reply.payloads[0])
        except ValueError:
            result.status = ERROR


def _set_up(elm, bus: str) -> None:
    elm.initialize(("ATPB8104", "ATTPB") if bus == MS else ("ATTP6",))
    elm.command("ATST96")


def scan_bus(elm, bus: str, results: list, progress=lambda text: None) -> list:
    """Asks the modules that have not answered yet. Leaves the cable reset and off the bus."""
    results = results or [ModuleResult(a, n) for a, n in MODULES.items()]
    waiting = [r for r in results if not r.bus]
    # On HS the engine has already answered, so the switch and the bus are fine. On MS an error
    # before the first answer may mean a wrong switch position: stop disturbing the bus.
    works, failures = bus == HS, 0
    try:
        _set_up(elm, bus)
        for r in waiting:
            progress(t("Pytam moduł: {name} ({bus})…").format(name=t(r.name), bus=bus))
            before = r.status
            r.asked.append(bus)
            _ask(elm, r)
            if _bus_error(elm, r) and works:
                _set_up(elm, bus)  # a reset clears the error state of the cable
                _ask(elm, r)
            if _bus_error(elm, r):
                failures += 1
                if not works or failures == 3:
                    break
                _set_up(elm, bus)
                continue
            failures = 0
            if r.status in (OK, NEGATIVE, ERROR, BUSY, PARTIAL):
                r.bus, works = bus, True
            elif r.status == NO_DATA and before == ERROR:
                r.status = ERROR  # silence on this bus does not explain the error on the other
    except CableUnsupported:
        for r in waiting:
            r.status = UNSUPPORTED
    elm.reset()
    return results


def _bus_error(elm, result: ModuleResult) -> bool:
    """An error without a single frame from the module, so not just a damaged answer."""
    return result.status == ERROR and not elm.last_had_frames
