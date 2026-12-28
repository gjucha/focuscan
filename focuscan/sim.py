"""Cable and engine simulator for demo mode and tests.

It stands in for SerialTransport, so the demo uses the same code as a real car.
The VIN and the codes are made up.
"""
import math
import re
import time

DEMO_VIN = "DEM0F0CUS00000105"

_SUPPORTED = {0x01, 0x04, 0x05, 0x06, 0x07, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x11, 0x1F,
              0x20, 0x21, 0x2F, 0x31, 0x33, 0x40, 0x42, 0x44, 0x46, 0x49}


# Made-up module answers: {bus: {address: [(3 code bytes, status)]}}
_MODULES = {
    "HS": {0x760: [], 0x737: [], 0x730: [],
           0x720: [(b"\xC1\x40\x00", 0x08)],
           0x726: [(b"\x9A\xBC\x15", 0x09), (b"\xC1\x55\x00", 0x08)]},
    "MS": {0x733: [], 0x727: [(b"\xC1\x40\x00", 0x04)]},
}


class SimTransport:
    def __init__(self, delay: float = 0.03, clock=time.monotonic):
        self.throttle = 0.0      # 0..1, set by the slider in the window
        self.engine_on = True
        self.multi = True        # False: acts as an ECU without grouped requests
        self.stored = [(0x01, 0x71), (0x03, 0x02)]
        self.pending = [(0x01, 0x71)]
        self.distance_clear = 1840
        self.sent = []
        self.heard = ""          # what passive listening picks up
        self.modules = {bus: dict(found) for bus, found in _MODULES.items()}
        self._bus, self._header = "HS", 0x7E0
        self._delay = delay
        self._clock = clock
        self._start = self._last = clock()
        self._rpm = 780.0
        self._coolant = 45.0
        self._answer = ""

    # --- transport interface ---
    def write(self, text: str) -> None:
        command = text.strip()
        self.sent.append(command)
        self._answer = self._reply(command)

    def read_until_prompt(self, timeout: float) -> str:
        if self._delay:
            time.sleep(self._delay)
        return self._answer + "\r\r>"

    def collect(self, timeout: float, done) -> str:
        return self.heard

    def close(self) -> None:
        pass

    # --- rough physics ---
    def _step(self) -> None:
        now = self._clock()
        dt, self._last = min(now - self._last, 1.0), now
        target = (780 + self.throttle * 5400) if self.engine_on else 0
        rate = 3.5 if target > self._rpm else 1.8
        self._rpm += (target - self._rpm) * (1 - math.exp(-rate * dt))
        if self._rpm < 5:
            self._rpm = 0.0
        if self.engine_on:
            self._coolant += (90 - self._coolant) * (1 - math.exp(-dt / 60))

    def _pid(self, pid: int):
        t = self._clock() - self._start
        rpm, gas = self._rpm, self.throttle
        wobble = math.sin(t * 2.1) + math.sin(t * 3.7)
        running = rpm > 0
        byte = lambda x: bytes([max(0, min(255, round(x)))])
        word = lambda x: max(0, min(65535, round(x))).to_bytes(2, "big")
        if pid in (0x00, 0x20, 0x40):
            bits = sum(1 << (32 - n) for n in range(1, 33) if pid + n in _SUPPORTED)
            return bits.to_bytes(4, "big")
        if pid not in _SUPPORTED:
            return None
        if pid == 0x01:
            mil = (0x80 if self.stored else 0) | len(self.stored)
            return bytes([mil, 0x07, 0x65, 0x00 if self.stored else 0x65])
        return {
            0x04: lambda: byte((22 + gas * 55 + wobble) * 2.55 if running else 0),
            0x05: lambda: byte(self._coolant + 40),
            0x06: lambda: byte((wobble * 2 + 100) * 1.28 if running else 128),
            0x07: lambda: byte((9 + 100) * 1.28),
            0x0B: lambda: byte(32 + gas * 60 + wobble if running else 100),
            0x0C: lambda: word((rpm + wobble * 8) * 4 if running else 0),
            0x0D: lambda: byte(0),
            0x0E: lambda: byte((10 + gas * 20 + wobble + 64) * 2),
            0x0F: lambda: byte(24 + 40),
            0x11: lambda: byte((14 + gas * 70) * 2.55),
            0x1F: lambda: word(t if running else 0),
            0x21: lambda: word(63 if self.stored else 0),
            0x2F: lambda: byte(58 * 2.55),
            0x31: lambda: word(self.distance_clear),
            0x33: lambda: byte(100),
            0x42: lambda: word((14.1 if running else 12.4) * 1000 + wobble * 30),
            0x44: lambda: word(32768),
            0x46: lambda: byte(12 + 40),
            0x49: lambda: byte((15 + gas * 65) * 2.55),
        }[pid]()

    # --- protocol ---
    def _reply(self, cmd: str) -> str:
        self._step()
        if cmd == "ATRV":
            return "14.0V" if self.engine_on else "12.3V"
        if cmd == "ATZ":
            self._bus, self._header = "HS", 0x7E0
        if cmd == "ATTPB":
            self._bus = "MS"
        if cmd.startswith("ATSH"):
            self._header = int(cmd[4:], 16)
        if cmd in ("ATZ", "ATI"):
            return "ELM327 v1.5"
        if cmd == "ATDPN":
            return "6"
        if cmd.startswith("AT"):
            return "OK"
        if not re.fullmatch(r"(?:[0-9A-F]{2})+", cmd):
            return "?"
        if self._header != 0x7E0:
            codes = self.modules[self._bus].get(self._header)
            if codes is None or cmd != "19020D":
                return "NO DATA"
            records = b"".join(code + bytes([status]) for code, status in codes)
            return frames(b"\x59\x02\xFF" + records, f"{self._header + 8:03X}")
        if self._bus != "HS":
            return "NO DATA"
        payload = self._service(bytes.fromhex(cmd))
        return "NO DATA" if payload is None else frames(payload)

    def _service(self, req: bytes):
        service = req[0]
        if service == 0x01:
            if len(req) > 2 and not self.multi:
                return None
            out = b""
            for pid in req[1:]:
                data = self._pid(pid)
                if data is not None:
                    out += bytes([pid]) + data
            return b"\x41" + out if out else None
        if service == 0x02:
            if req[1] == 0x02:
                return bytes([0x42, 2, 0, *(self.stored[0] if self.stored else (0, 0))])
            frozen = {0x0C: b"\x2B\xC0", 0x0D: b"\x3A", 0x05: b"\x80", 0x04: b"\x73",
                      0x06: b"\x92", 0x07: b"\x8C"}.get(req[1])
            return bytes([0x42, req[1], 0]) + frozen if frozen and self.stored else None
        if service in (0x03, 0x07, 0x0A):
            codes = {0x03: self.stored, 0x07: self.pending, 0x0A: self.stored}[service]
            return bytes([service + 0x40, len(codes)]) + b"".join(map(bytes, codes))
        if service == 0x09 and req[1] == 0x02:
            return b"\x49\x02\x01" + DEMO_VIN.encode()
        if service == 0x04:
            self.stored, self.pending, self.distance_clear = [], [], 0
            return b"\x44"
        return None


def frames(payload: bytes, source: str = "7E8") -> str:
    """Splits an answer into ISO-TP frames the way the ELM327 prints them with headers."""
    if len(payload) <= 7:
        parts = [bytes([len(payload)]) + payload]
    else:
        parts = [bytes([0x10 | len(payload) >> 8, len(payload) & 0xFF]) + payload[:6]]
        for n, i in enumerate(range(6, len(payload), 7), 1):
            parts.append(bytes([0x20 | n & 15]) + payload[i:i + 7])
    return "\r".join(source + p.ljust(8, b"\0").hex().upper() for p in parts)
