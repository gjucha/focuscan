"""Talking to the ELM327 cable: port, speed, commands and assembling CAN answers."""
import re
import time
from collections import deque
from dataclasses import dataclass, field

import serial
from serial.tools import list_ports

from . import safety
from .i18n import t

BAUD_RATES = (38400, 115200, 9600, 500000)

OK = "ok"
NO_DATA = "no_data"          # the ECU did not answer
NEGATIVE = "negative"        # the ECU refused
UNSUPPORTED = "unsupported"  # the cable does not know the command
ERROR = "error"              # transmission error


class CableError(Exception):
    """No contact with the cable. The message is meant for the user."""


class CableUnsupported(CableError):
    """The cable answers but does not know a required command."""


@dataclass
class Response:
    status: str
    payloads: list = field(default_factory=list)
    raw: str = ""


class SerialTransport:
    def __init__(self, port: str, baud: int):
        try:
            self._serial = serial.Serial(port, baud, timeout=0.05, write_timeout=2)
        except (serial.SerialException, OSError, ValueError) as exc:
            raise CableError(
                t("Nie mogę otworzyć portu {port}. Sprawdź, czy nie używa go inny "
                  "program, np. FORScan. ({error})").format(port=port, error=exc)
            ) from exc

    def write(self, text: str) -> None:
        try:
            self._serial.reset_input_buffer()
            self._serial.write(text.encode("ascii"))
        except (serial.SerialException, OSError) as exc:
            raise CableError(t("Utracono połączenie z kablem.")) from exc

    def read_until_prompt(self, timeout: float) -> str:
        data = bytearray()
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                data += self._serial.read(self._serial.in_waiting or 1)
            except (serial.SerialException, OSError) as exc:
                raise CableError(t("Utracono połączenie z kablem.")) from exc
            if b">" in data:
                return data.decode("ascii", "replace")
        raise CableError(t("Kabel nie odpowiada."))

    def collect(self, timeout: float, done) -> str:
        """Reads until done(text), a prompt or the end of time. Silence is not an error."""
        data = bytearray()
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                data += self._serial.read(self._serial.in_waiting or 1)
            except (serial.SerialException, OSError) as exc:
                raise CableError(t("Utracono połączenie z kablem.")) from exc
            text = data.decode("ascii", "replace")
            if ">" in text or done(text):
                break
        return data.decode("ascii", "replace")

    def close(self) -> None:
        self._serial.close()


def available_ports() -> list:
    """List of (port, description, is_usb); USB ports first."""
    ports = [(p.device, p.description or p.device, p.vid is not None)
             for p in list_ports.comports()]
    return sorted(ports, key=lambda p: (not p[2], p[0]))


def open_cable(port: str = "", baud: int = 0, progress=lambda text: None) -> "Elm":
    """Finds the cable. Without a given port it tries USB devices only."""
    ports = [port] if port else [p[0] for p in available_ports() if p[2]]
    if not ports:
        raise CableError(
            t("Nie widzę kabla USB. Sprawdź wtyczkę i sterownik, "
            "albo wskaż port ręcznie w Opcjach.")
        )
    last_error = None
    for name in ports:
        for rate in ([baud] if baud else BAUD_RATES):
            progress(t("Sprawdzam {port}, prędkość {baud}…").format(port=name, baud=rate))
            try:
                transport = SerialTransport(name, rate)
            except CableError as exc:
                last_error = exc
                break
            elm = Elm(transport)
            if elm.identify():
                elm.port, elm.baud = name, rate
                return elm
            elm.close()
    raise last_error or CableError(
        t("Port działa, ale nie odpowiada na nim kabel ELM327. "
        "Odłącz kabel od USB, podłącz ponownie i spróbuj jeszcze raz.")
    )


class Elm:
    def __init__(self, transport):
        self._transport = transport
        self.version = ""
        self.port = ""
        self.baud = 0
        self.log = deque(maxlen=5000)
        self.last_had_frames = False  # the last query got frames from the asked module

    def close(self) -> None:
        self._transport.close()

    def command(self, cmd: str, timeout: float = 5.0, allow_clear: bool = False) -> str:
        """The only way to send anything to the cable."""
        safety.check(cmd, allow_clear)
        started = time.monotonic()
        try:
            self._transport.write(cmd + "\r")
            raw = self._transport.read_until_prompt(timeout)
        except CableError as exc:
            self.log.append((time.time(), cmd, f"!! {exc}"))
            raise
        text = raw.replace("\0", "").replace(">", "").replace("\r", "\n")
        lines = [ln.strip() for ln in text.split("\n")]
        text = "\n".join(ln for ln in lines if ln and ln != cmd)
        ms = int((time.monotonic() - started) * 1000)
        self.log.append((time.time(), cmd, f"{text!r} [{ms} ms]"))
        return text

    def listen(self, timeout: float, done) -> str:
        """Passive listening: sends nothing to the car. Only frames allowed by ATCRA arrive."""
        safety.check("ATMA")
        self._transport.write("ATMA\r")
        raw = self._transport.collect(timeout, done)
        if ">" not in raw:
            # Any character stops it. Not Enter: at a prompt it would repeat the last command.
            self._transport.write(" ")
            raw += self._transport.read_until_prompt(2)
        text = raw.replace("\0", "").replace(">", "").replace("\r", "\n")
        text = "\n".join(ln.strip() for ln in text.split("\n") if ln.strip())
        self.log.append((time.time(), "ATMA", repr(text)))
        return text

    def identify(self) -> bool:
        # Two attempts: the first may hit leftovers of the previous conversation.
        # Never send a bare Enter: the ELM327 would repeat the last command.
        for _ in range(2):
            try:
                answer = self.command("ATI", timeout=0.7)
            except CableError:
                continue
            if "ELM" in answer.upper():
                self.version = answer.splitlines()[-1]
                return True
        return False

    def reset(self) -> None:
        """Default settings; the cable stays off the bus until the next request."""
        self.command("ATZ", timeout=4)

    def initialize(self, protocol=("ATTP6",)) -> list:
        """Configures the cable; returns the commands it does not support."""
        self.reset()
        rejected = []
        for cmd in ("ATE0", "ATL0", "ATS0", "ATH1", "ATM0", "ATCAF1", "ATAT1",
                    *protocol, "ATSH7E0"):
            if "OK" not in self.command(cmd):
                rejected.append(cmd)
        essential = {"ATH1", *protocol, "ATSH7E0"} & set(rejected)
        if essential:
            raise CableUnsupported(
                t("Ten kabel nie obsługuje potrzebnych komend: {commands}.").format(
                    commands=", ".join(sorted(essential)))
            )
        return rejected

    def voltage(self):
        match = re.search(r"(\d+\.\d+)", self.command("ATRV"))
        return float(match.group(1)) if match else None

    def query(self, cmd: str, timeout: float = 5.0, allow_clear: bool = False,
              source: str = "7E8") -> Response:
        raw = self.command(cmd, timeout, allow_clear)
        self.last_had_frames = any(line.startswith(source) for line in raw.upper().splitlines())
        return parse_response(raw, int(cmd[:2], 16), source)


def parse_response(raw: str, service: int, source: str = "7E8") -> Response:
    """Assembles ISO-TP frames with headers and judges what the ECU answered."""
    upper = raw.upper()
    if upper.strip() == "?":
        return Response(UNSUPPORTED, raw=raw)
    messages, broken = _assemble(upper.splitlines(), source)
    positive = [m for m in messages if m[0] == service + 0x40]
    if positive:
        return Response(OK, positive, raw)
    if broken:
        return Response(ERROR, raw=raw)
    if any(m[0] == 0x7F for m in messages):
        return Response(NEGATIVE, messages, raw)
    if not upper.strip() or "NO DATA" in upper:
        return Response(NO_DATA, raw=raw)
    return Response(ERROR, raw=raw)


def _assemble(lines, source):
    messages, broken = [], False
    current, expected, sequence = None, 0, 0
    for line in lines:
        line = line.replace(" ", "")
        if not line.startswith(source):
            continue
        body = line[len(source):]
        if not re.fullmatch(r"(?:[0-9A-F]{2})+", body):
            broken = True
            continue
        data = bytes.fromhex(body)
        kind = data[0] >> 4
        if kind == 0:
            size = data[0] & 0x0F
            if size == 0 or len(data) < size + 1:
                broken = True
                continue
            messages.append(data[1:1 + size])
        elif kind == 1 and len(data) >= 3:
            broken = broken or current is not None
            expected = ((data[0] & 0x0F) << 8) | data[1]
            current, sequence = bytearray(data[2:]), 1
        elif kind == 2 and current is not None:
            if data[0] & 0x0F != sequence:
                current, broken = None, True
                continue
            current += data[1:]
            sequence = (sequence + 1) & 0x0F
            if len(current) >= expected:
                messages.append(bytes(current[:expected]))
                current = None
        else:
            broken = True
    return messages, broken or current is not None
