import pytest

from focuscan import modules, report, safety
from focuscan.elm import ERROR, NEGATIVE, NO_DATA, OK, UNSUPPORTED, Elm, SerialTransport
from focuscan.modules import HS, MS, decode_module_dtcs, scan_bus
from focuscan.obd import ClearRefused, Session
from focuscan.sim import SimTransport, frames


@pytest.fixture
def sim():
    return SimTransport(delay=0)


def by_address(results):
    return {r.address: r for r in results}


def test_whitelist_is_narrow():
    assert set(modules.MODULES) == set(safety.MODULE_ADDRESSES)
    for cmd in ("ATSH7E1", "ATSH7DF", "ATCRA7E9", "14FFFFFF", "1002", "1003", "1101", "190A",
                "19020D00", "2701", "ATPB8101", "ATSPB"):
        with pytest.raises(safety.BlockedCommand):
            safety.check(cmd)


def test_decoding():
    assert decode_module_dtcs(bytes.fromhex("5902FF")) == []
    # the last record only says "test not run this cycle", so it is not a fault
    data = bytes.fromhex("5902FF" "C1400008" "9ABC1509" "C1210004" "C1550050")
    assert decode_module_dtcs(data) == [
        ("U0140", "00", "zapisany"), ("B1ABC", "15", "aktywny"), ("U0121", "00", "oczekujący")]
    with pytest.raises(ValueError):
        decode_module_dtcs(bytes.fromhex("5902FFC14000"))


def test_both_buses(sim):
    elm = Elm(sim)
    results = scan_bus(elm, HS, [])
    found = by_address(results)
    assert found["737"].codes == [] and found["737"].bus == HS
    assert found["733"].codes is None and found["733"].status == NO_DATA
    assert sim.sent[-1] == "ATZ"  # off the bus before the switch is moved
    asked = len(sim.sent)
    found = by_address(scan_bus(elm, MS, results))
    assert found["733"].bus == MS and found["733"].codes == []
    assert found["740"].codes is None and found["740"].asked == [HS, MS]
    assert "ATSH737" not in sim.sent[asked:]  # already answered on HS
    assert sim.sent[-1] == "ATZ"


def test_long_answer(sim):
    sim.modules["HS"][0x760] = [(bytes([0xC1, n, 0]), 0x08) for n in range(20)]
    assert len(by_address(scan_bus(Elm(sim), HS, []))["760"].codes) == 20


def answer(sim, text):
    original = sim._reply
    sim._reply = lambda cmd: text if cmd == "19020D" else original(cmd)


def test_bus_error_stops_the_scan(sim):
    answer(sim, "CAN ERROR")
    results = scan_bus(Elm(sim), MS, [])
    assert sim.sent.count("19020D") == 1
    assert results[0].status == ERROR and not results[1].asked


def failing(sim, address, times):
    original, left = sim._reply, [times]

    def reply(cmd):
        if cmd == "19020D" and sim._header == address and left[0]:
            left[0] -= 1
            return "CAN ERROR"
        return original(cmd)
    sim._reply = reply


def test_one_error_does_not_stop_a_working_bus(sim):
    failing(sim, 0x737, 1)
    found = by_address(scan_bus(Elm(sim), HS, []))
    assert found["737"].codes == [] and found["726"].codes
    failing(sim, 0x737, 99)
    elm = Elm(sim)
    results = scan_bus(elm, HS, [])
    found = by_address(results)
    assert found["737"].status == ERROR and found["726"].codes
    assert all(r.asked == [HS] for r in results)
    found = by_address(scan_bus(elm, MS, results))
    assert found["737"].status == ERROR  # not hidden by the silence on MS


def test_dead_bus_stops_after_three_modules(sim):
    answer(sim, "CAN ERROR")
    results = scan_bus(Elm(sim), HS, [])
    assert sum(bool(r.asked) for r in results) == 3


def slow(sim, address, answers):
    """The module gives these answers first, then the normal one."""
    original, left = sim._reply, list(answers)

    def reply(cmd):
        if cmd == "19020D" and sim._header == address and left:
            return left.pop(0)
        return original(cmd)
    sim._reply = reply


WAIT = "73F037F1978"  # seen in the real car; the answer came more than a second later


def rejecting_ctm(sim):
    original = sim._reply
    sim._reply = lambda cmd: "?" if cmd == "ATCTM5" else original(cmd)


def test_late_answer_with_longer_timeout(sim):
    slow(sim, 0x737, [WAIT, WAIT + "\r73F035902FF"])
    assert by_address(scan_bus(Elm(sim), HS, []))["737"].codes == []
    assert "ATMA" not in sim.sent and sim.sent.count("ATCTM1") == 1


@pytest.mark.parametrize("heard, status, codes", [
    ("73F037F1978\r73F035902FF\r", OK, []),
    ("73F035902FF0000000000\r", OK, []),
    ("73F0759020FD1010008\r", OK, [("U1101", "00", "zapisany")]),
    ("73F100B5902FFC14000\r", modules.PARTIAL, None),
    ("73F037F1922\r", NEGATIVE, None),
    ("73F037F1978\r", modules.BUSY, None),
    ("", modules.BUSY, None),
])
def test_late_answer_by_listening(sim, heard, status, codes):
    rejecting_ctm(sim)
    slow(sim, 0x737, [WAIT] * 9)
    sim.heard = heard
    results = scan_bus(Elm(sim), HS, [])
    found = by_address(results)
    assert (found["737"].status, found["737"].codes, found["737"].bus) == (status, codes, HS)
    assert found["726"].codes  # the scan goes on
    asked = len(sim.sent)
    scan_bus(Elm(sim), MS, results)
    assert "ATSH737" not in sim.sent[asked:]


def test_recognising_the_late_answer():
    assert not modules._late_answer("73F037F1978\r", "73F")
    assert not modules._late_answer("73F037F1978\r73F0359", "73F")  # line not finished
    assert modules._late_answer("73F037F1978\r73F035902FF\r", "73F")


class FakeSerial:
    """Real transport code against a scripted port: monitoring runs until any character."""
    def __init__(self):
        self.out, self.written = bytearray(), []

    in_waiting = property(lambda self: len(self.out))

    def reset_input_buffer(self):
        self.out.clear()

    def write(self, data):
        self.written.append(data)
        self.out += {b"ATMA\r": b"73F037F1978\r73F035902FF\r", b" ": b"STOPPED\r\r>"}[data]

    def read(self, count):
        data, self.out = bytes(self.out[:count]), self.out[count:]
        return data


def test_listening_on_the_real_transport():
    transport = SerialTransport.__new__(SerialTransport)
    transport._serial = FakeSerial()
    text = Elm(transport).listen(2, lambda heard: modules._late_answer(heard, "73F"))
    assert text.splitlines() == ["73F037F1978", "73F035902FF", "STOPPED"]
    assert transport._serial.written == [b"ATMA\r", b" "]


def test_wait_and_answer_together(sim):
    slow(sim, 0x737, ["73F037F1978\r73F035902FF"])
    assert by_address(scan_bus(Elm(sim), HS, []))["737"].codes == []


def test_refusal_and_lost_frame(sim):
    answer(sim, "768037F1911")
    assert by_address(scan_bus(Elm(sim), HS, []))["760"].status == NEGATIVE
    lost = frames(bytes.fromhex("5902FF") + bytes(16), "768").split("\r")
    answer(sim, lost[0])
    results = by_address(scan_bus(Elm(sim), HS, []))
    assert results["760"].status == ERROR and results["760"].codes is None


def test_cable_without_ms(sim):
    original = sim._reply
    sim._reply = lambda cmd: "?" if cmd == "ATPB8104" else original(cmd)
    results = scan_bus(Elm(sim), MS, [])
    assert all(r.status == UNSUPPORTED for r in results) and "19020D" not in sim.sent


def test_no_clearing_during_module_scan(sim, tmp_path):
    session = Session(Elm(sim), demo=True)
    session.start()
    saved = tmp_path / "r.html"
    saved.write_text("x")
    sim.engine_on, sim._rpm = False, 0
    session.on_engine = False
    with pytest.raises(ClearRefused):
        session.clear_dtcs(str(saved), True)
    assert session.return_to_engine() and "04" not in sim.sent


def test_report(sim):
    session = Session(Elm(sim), demo=True)
    session.start()
    scan = session.scan()
    assert "covers the engine ECU only" in report.build_html(scan)
    scan.modules = scan_bus(session.elm, HS, [])
    html = report.build_html(scan)
    assert "Airbags" in html and "U0140-00" in html and "No answer" in html
    assert "covers the engine ECU only" not in html
