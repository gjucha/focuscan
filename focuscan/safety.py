"""Command whitelist. The only place that decides what may be sent to the cable and car.

Anything not listed here is blocked. Command 04 (clearing engine codes) does not
pass check() without an explicit allow_clear=True, which is set only by
Session.clear_dtcs() after it has checked the conditions.
"""
import re

from .i18n import t


class BlockedCommand(Exception):
    """Attempt to send a command that is not on the whitelist."""


# Cable settings: volatile only. ATPP (permanent parameters) and ATSP (saves the
# protocol in the cable's memory) are left out on purpose.
_ADAPTER = re.compile(
    r"ATPB8104|ATTPB|ATST96|ATSTFF|ATST10|ATAT0|ATCTM1|ATCTM5|ATMA|ATFCSD300000|ATFCSM1|"  # MS bus, waiting time, passive listening, long answers
    r"ATZ|ATI|ATE0|ATL0|ATS0|ATH1|ATM0|ATCAF1|ATAT1|ATTP6|ATDPN|ATRV|ATSH7E0"
)

# Read-only OBD-II requests.
_READ = re.compile(
    r"01(?:[0-9A-F]{2}){1,6}"  # current data, up to 6 parameters at once
    r"|02[0-9A-F]{2}00"        # freeze frame (frame 0)
    r"|03|07|0A"               # codes: stored, pending, permanent
    r"|09[0-9A-F]{2}"          # vehicle information (VIN)
)

_CLEAR = "04"

# Other modules: only these addresses and one read-only request (UDS 19 02, stored codes).
MODULE_ADDRESSES = ("720", "726", "727", "730", "733", "736", "737", "740", "741", "760",
                    "7A7", "7D0", "797", "7A5", "701")
MODULE_DTC_REQUEST = "19020D"
_MODULE = re.compile("|".join(
    [MODULE_DTC_REQUEST]
    + [f"ATSH{a}|ATFCSH{a}|ATCRA{int(a, 16) + 8:03X}" for a in MODULE_ADDRESSES]))


def check(command: str, allow_clear: bool = False) -> str:
    """Returns the command ready to send or raises BlockedCommand."""
    if any(p.fullmatch(command) for p in (_ADAPTER, _READ, _MODULE)):
        return command
    if allow_clear and command == _CLEAR:
        return command
    raise BlockedCommand(t("Komenda spoza białej listy: {command}").format(command=repr(command)))
