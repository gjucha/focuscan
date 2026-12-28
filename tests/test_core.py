import re

import pytest

from focuscan import report
from focuscan.dtc import describe
from focuscan.elm import (ERROR, NEGATIVE, NO_DATA, OK, UNSUPPORTED, CableError, Elm,
                          parse_response)
from focuscan.i18n import set_language
from focuscan.obd import (ClearRefused, Session, decode_dtc, decode_dtc_list,
                          decode_monitors)
from focuscan.safety import BlockedCommand, check
from focuscan.sim import DEMO_VIN, SimTransport, frames


@pytest.fixture
def sim():
    return SimTransport(delay=0)


@pytest.fixture
def session(sim):
    s = Session(Elm(sim), demo=True)
    s.start()
    return s


@pytest.mark.parametrize("cmd", [
    "04", "1101", "14FFFFFF", "2701", "2EF19000", "2F000003", "310100", "3400", "1003",
    "1902FF", "22F190", "3E00", "0800", "", "\r", "010C\r04", "03\n", "ATSP6", "ATPP2CSV81",
    "ATSH7E1", "010c", " 03", "01", "0101020304050607",
])
def test_blocked(cmd):
    with pytest.raises(BlockedCommand):
        check(cmd)


def test_clear_flag_opens_only_04():
    assert check("04", allow_clear=True) == "04"
    with pytest.raises(BlockedCommand):
        check("14FFFFFF", allow_clear=True)


def test_blocked_command_never_reaches_cable(sim):
    with pytest.raises(BlockedCommand):
        Elm(sim).command("2EF19000")
    assert sim.sent == []


def test_dtc_decoding():
    assert decode_dtc(0x01, 0x71) == "P0171"
    assert decode_dtc(0xC1, 0x00) == "U0100"
    assert decode_dtc(0x9A, 0xBC) == "B1ABC"
    assert decode_dtc(0x44, 0x20) == "C0420"
    assert decode_dtc_list(b"\x43\x00") == []
    with pytest.raises(ValueError):
        decode_dtc_list(b"\x43\x02\x01\x71")


def test_monitors():
    mil, monitors = decode_monitors(bytes([0x81, 0x27, 0x01, 0x01]))
    assert mil
    assert monitors[0][1] and not monitors[1][1]  # bit 5: fuel system incomplete
    assert monitors[-1] == ("Katalizator", False)


def test_diesel_is_recognised_and_warned_about(session, sim):
    assert "Diesel engine" not in report.build_html(session.scan())
    original = sim._pid
    sim._pid = lambda pid: bytes([0, 0x0F, 0xFF, 0x40]) if pid == 1 else original(pid)
    scan = session.scan()
    assert scan.diesel
    names = [name for name, _ in scan.monitors]
    assert len(names) == 9 and "Katalizator" not in names  # 3 common, 6 diesel, 2 reserved
    assert ("Filtr cząstek stałych (DPF)", False) in scan.monitors
    assert "Diesel engine" in report.body_html(scan, False, codes_first=True)
    assert "Diesel engine" in report.build_html(scan)


def test_boost_fits_on_the_gauge():
    from focuscan.obd import PIDS
    from focuscan.widgets import scale_step
    assert PIDS[0x0B].high >= 240 and scale_step(PIDS[0x0B].high) == 50


def test_parse_statuses():
    assert parse_response("NO DATA", 3).status == NO_DATA
    assert parse_response("?", 3).status == UNSUPPORTED
    assert parse_response("7E8037F0311", 3).status == NEGATIVE
    assert parse_response("CAN ERROR", 3).status == ERROR
    assert parse_response("7E8024300", 3).status == OK
    # a "wait" answer, then the real one
    assert parse_response("7E8037F0378\n7E8024300", 3).payloads == [b"\x43\x00"]
    # another module or a late answer to a different request is not a result
    assert parse_response("7E9024300", 3).status != OK
    assert parse_response("7E803410D00", 3).status != OK


def test_multiframe_and_lost_frame():
    text = frames(b"\x49\x02\x01" + DEMO_VIN.encode()).replace("\r", "\n")
    assert parse_response(text, 9).payloads[0][3:].decode() == DEMO_VIN
    lines = text.split("\n")
    assert parse_response("\n".join([lines[0], lines[2]]), 9).status == ERROR
    assert parse_response("\n".join(lines[:2]), 9).status == ERROR


@pytest.mark.parametrize("multi", [True, False])
def test_session(sim, multi):
    sim.multi = multi
    s = Session(Elm(sim), demo=True)
    s.start()
    assert s.multi is multi
    seen = {}
    for _ in range(20):
        seen.update(s.poll())
    assert set(seen) == set(s.live_pids())
    assert 700 < seen[0x0C] < 900
    scan = s.scan()
    assert scan.vin == DEMO_VIN
    assert scan.stored.codes == ["P0171", "P0302"]
    assert scan.freeze_code == "P0171"
    assert scan.mil is True and scan.distance_clear == 1840
    assert dict((p.code, v) for p, v in scan.freeze)[0x0C] == 2800


def test_no_answer_is_not_no_errors(session, sim):
    original = sim._service
    sim._service = lambda req: None if req[0] == 3 else original(req)
    scan = session.scan()
    assert scan.stored.codes is None
    html = report.build_html(scan)
    assert "Not read. The ECU did not answer" in html


def test_clear_needs_every_condition(session, sim, tmp_path):
    saved = tmp_path / "r.html"
    with pytest.raises(ClearRefused):
        session.clear_dtcs(str(saved), True)      # no report
    saved.write_text("x")
    with pytest.raises(ClearRefused):
        session.clear_dtcs(str(saved), False)     # no confirmation
    with pytest.raises(ClearRefused):
        session.clear_dtcs(str(saved), True)      # engine running
    sim.engine_on, sim._rpm = False, 0
    read = session.read_pid
    session.read_pid = lambda code: None
    with pytest.raises(ClearRefused):
        session.clear_dtcs(str(saved), True)      # unknown whether the engine is off
    session.read_pid = read
    assert "04" not in sim.sent
    session.clear_dtcs(str(saved), True)
    assert sim.sent.count("04") == 1 and sim.sent[-1] == "ATI"
    assert session.scan().stored.codes == []


def test_everything_sent_is_read_only(session, sim):
    session.scan()
    session.poll()
    assert all(re.match(r"AT|0[1-3]|07|09|0A", c) for c in sim.sent)


def test_engine_silent(sim):
    sim._service = lambda req: None
    with pytest.raises(CableError, match="ignition"):
        Session(Elm(sim)).start()


def test_unknown_code_has_no_invented_text():
    info = describe("P1ABC")
    assert not info.known and "No description" in info.text


def test_ford_codes():
    info = describe("P1000")
    assert info.known and info.text == "Ford: Self-tests not complete yet"
    assert not describe("P1261").known  # injector code left out of the table
    try:
        set_language("pl")
        assert describe("P1299").text == "Ford: Czujnik temperatury głowicy wykrył przegrzanie silnika"
        assert describe("P1299").urgency == "Pilne"
    finally:
        set_language("en")


def test_report_and_csv(session, tmp_path):
    html = report.build_html(session.scan(), mechanic=True, hide_vin=True)
    assert DEMO_VIN not in html and "DEMO MODE" in html and "Conditions when" in html
    first = report.save_html(html, report.suggest_path(str(tmp_path), "r", "html"))
    assert report.suggest_path(str(tmp_path), "r", "html") != first
    rows = {r[0]: r for r in report.code_rows(session.scan())}
    assert list(rows) == ["P0302", "P0171"]  # urgent on top, each code once
    assert rows["P0171"][2] == "stored, pending, permanent"
    pids = [p for p, _ in session.scan().live]
    recorder = report.CsvRecorder(str(tmp_path), pids)
    recorder.add(10.0, {0x0C: 812.5})
    recorder.add(10.5, {0x0C: 900.0, 0x05: 80})
    recorder.close()
    assert report.load_csv(recorder.path) == [(0.0, {0x0C: 812.5}), (0.5, {0x0C: 900.0, 0x05: 80.0})]
    bad = tmp_path / "bad.csv"
    bad.write_text("abc;def\n1;2")
    with pytest.raises(ValueError):
        report.load_csv(str(bad))
