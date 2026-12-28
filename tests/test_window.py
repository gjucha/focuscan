"""Walks through the whole window in demo mode. FOCUSCAN_SHOTS=folder saves screenshots."""
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from focuscan.app import Settings, Window
from focuscan.retro import apply_style


@pytest.fixture
def window(tmp_path):
    app = QApplication.instance() or QApplication([])
    apply_style(app)
    settings = Settings(QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat))
    settings["folder"] = str(tmp_path / "reports")
    w = Window(settings)
    w._ask_switch = lambda *a: True  # every question answered with the first button
    w.show()
    yield w
    w.close()


def wait(condition, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QApplication.processEvents()
        if condition():
            return
        time.sleep(0.005)
    raise AssertionError("Timed out waiting")


def pause(seconds):
    end = time.monotonic() + seconds
    wait(lambda: time.monotonic() > end, seconds + 1)


def shot(w, name):
    folder = os.environ.get("FOCUSCAN_SHOTS")
    if folder:
        w.grab().save(os.path.join(folder, name + ".png"))


def wheel(target, steps=3):
    c = target.rect().center()
    for _ in range(steps):
        QApplication.sendEvent(target, QWheelEvent(
            QPointF(c), QPointF(target.mapToGlobal(c)), QPoint(0, 0), QPoint(0, -120),
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase, False))
        QApplication.processEvents()


def test_pdf_fonts_do_not_depend_on_the_window(window):
    from focuscan.report import pdf_document
    document = pdf_document("<h1>Title</h1><p>Text</p>")
    fonts = [document.defaultFont(), document.begin().begin().fragment().charFormat().font()]
    assert all(f.pointSizeF() > 0 and f.pixelSize() == -1 for f in fonts)


def test_scrolling_on_small_screen(window):
    w = window
    w.start_demo()
    wait(lambda: w.session)
    w.start_scan()
    wait(lambda: w.last_scan and not w.scanning, 20)
    w.resize(800, 520)
    pause(0.2)
    assert w.height() <= 540  # the window fits on a small screen

    def scrolls(view):
        wheel(view.viewport())
        value = view.verticalScrollBar().value()
        assert value > 0
        pause(0.6)
        assert view.verticalScrollBar().value() == value  # refreshing does not scroll the list back

    scrolls(w.codes_view)
    for tab, view in ((w.tab_gauges, w.tab_gauges), (w.tab_charts, w.chart_area),
                      (w.tab_options, w.tab_options)):
        w.tabs.setCurrentWidget(tab)
        pause(0.2)
        scrolls(view)
    w.tabs.setCurrentWidget(w.tab_report)
    scrolls(w.report_view)
    w.tabs.setCurrentWidget(w.tab_charts)
    wait(lambda: w.live_table.rowCount() > 12)
    scrolls(w.live_table)

    combo = w.charts[0][0]
    wheel(combo)
    assert combo.currentIndex() == 0  # the wheel does not change the selection
    combo.showPopup()
    pause(0.2)
    assert combo.view().verticalScrollBar().isVisible()
    scrolls(combo.view())
    combo.hidePopup()


def test_language_and_theme(window):
    w = window
    assert w.settings["theme"] == "Jasny" and w.settings["language"] == "en"
    assert w.tabs.tabText(1) == "Scan"
    w.start_demo()
    wait(lambda: w.session)
    w.start_scan()
    wait(lambda: w.last_scan and not w.scanning, 20)
    assert "Mixture too lean" in w.codes_view.toPlainText()
    w.tabs.setCurrentWidget(w.tab_options)
    w.opt_language.setCurrentIndex(1)
    wait(lambda: w.tabs.tabText(1) == "Skan")
    assert w.tabs.currentWidget() is w.tab_options
    assert w.session and w.scan_button.isEnabled()
    wait(lambda: w.demo_bar.isVisible())
    assert "Mieszanka zbyt uboga" in w.codes_view.toPlainText()
    w.tabs.setCurrentWidget(w.tab_codes)
    shot(w, "codes_pl")
    w.tabs.setCurrentWidget(w.tab_gauges)
    wait(lambda: 0x0C in w.latest)


def test_cancelled_report_blocks_clearing(window, monkeypatch):
    w = window
    w.start_demo()
    wait(lambda: w.session)
    w.start_scan()
    wait(lambda: w.last_scan and not w.scanning, 20)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: ("", ""))
    monkeypatch.setattr(QMessageBox, "exec", lambda *a: pytest.fail("clearing dialog"))
    assert w.save_report("html") is None
    w.ask_clear()
    pause(0.3)
    assert "04" not in w.sim.sent


def test_demo_walkthrough(window, monkeypatch, tmp_path):
    w = window
    asked = []

    def choose(parent, title, suggested, kinds):
        asked.append(suggested)
        return str(tmp_path / f"chosen{len(asked)}{os.path.splitext(suggested)[1]}"), kinds
    monkeypatch.setattr(QFileDialog, "getSaveFileName", choose)
    shot(w, "start")
    w.start_demo()
    wait(lambda: w.session)
    w.start_scan()
    wait(lambda: w.last_scan and not w.scanning, 20)
    assert "P0171" in w.codes_view.toPlainText()
    shot(w, "codes")

    w.tabs.setCurrentWidget(w.tab_gauges)
    pause(1.8)
    assert w.tab_gauges.verticalScrollBar().value() == 0  # opens at the top
    assert set(w.gauges) == set(w.session.live_pids()) and len(w.gauges) > 12
    rows = [w.gauge_grid.getItemPosition(i)[:2] for i in range(w.gauge_grid.count())]
    assert sorted(rows) == [(i // 4, i % 4) for i in range(len(w.gauges))]
    wait(lambda: all(g.value is not None for g in w.gauges.values()))
    idle = w.latest[0x0C]
    w.gas.setValue(80)
    wait(lambda: w.latest.get(0x0C, 0) > idle + 2500)
    pause(0.5)
    shot(w, "gauges")

    w.tabs.setCurrentWidget(w.tab_charts)
    w.toggle_recording()
    path = w.recorder.path
    pause(1)
    w.gas.setValue(0)
    pause(1)
    shot(w, "charts")
    w.toggle_recording()

    w.tabs.setCurrentWidget(w.tab_report)
    shot(w, "report")
    assert os.path.getsize(w.save_report("html")) > 500
    pdf = w.save_report("pdf")
    with open(pdf, "rb") as f:
        assert f.read(4) == b"%PDF"
    assert os.path.dirname(asked[1]) == str(tmp_path)  # remembers the chosen folder
    w.save_log()

    w.tabs.setCurrentWidget(w.tab_options)
    w.opt_theme.setCurrentIndex(1)
    assert w.settings["theme"] == "Ciemny"
    w.opt_advanced.setChecked(True)
    shot(w, "options")
    w.tabs.setCurrentWidget(w.tab_gauges)
    pause(0.3)
    shot(w, "gauges_dark")

    # Clearing: refused while the engine runs, allowed once it is off.
    warnings = []
    monkeypatch.setattr("focuscan.app.notify", lambda *a: warnings.append(a[2]))
    saved = w.save_report("html")
    w.worker.clear(saved, True)
    wait(lambda: warnings)
    assert "Turn the engine off" in warnings[0]
    w.demo_engine.setChecked(False)
    wait(lambda: w.sim._rpm == 0)
    old = w.last_scan
    w.worker.clear(saved, True)
    wait(lambda: w.last_scan is not old)
    assert w.last_scan.stored.codes == []

    w.disconnect_car()
    wait(lambda: w.session is None)
    w.play_file(path)
    wait(lambda: 0x0C in w.latest)
    wait(lambda: w.playback is None)


def test_module_scan(window):
    """One button: engine, the HS/MS question, both buses."""
    w = window
    titles, values = [], []

    def ask(title, *rest):
        titles.append(title)
        values.append(w.scan_bar.value)
        return True
    w._ask_switch = ask
    w.start_demo()
    wait(lambda: w.session)
    assert w.tabs.currentWidget() is w.tab_codes and w.last_scan is None  # waits for Scan
    shot(w, "scan_ready")
    w.scan_button.click()
    assert not w.clear_button.isEnabled() and not w.scan_button.isEnabled()
    wait(lambda: w.last_scan and not w.scanning, 20)
    assert titles == ["HS/MS switch", "Set the switch to MS", "Set the switch to HS"]
    assert values == sorted(values) and w.scan_bar.value == 100
    text = w.codes_view.toPlainText()
    assert "P0171" in text and "Airbags" in text and "U0155-00" in text and "No answer" in text
    assert "Not checked on MS" not in text
    assert w.clear_button.isEnabled() and w.scan_button.isEnabled()
    shot(w, "modules")
    w.tabs.setCurrentWidget(w.tab_gauges)
    wait(lambda: 0x0C in w.latest)


def test_scan_without_switch_stays_on_hs(window):
    w = window
    titles = []
    w._ask_switch = lambda title, *a: titles.append(title)  # None: "No"
    w.start_demo()
    wait(lambda: w.session)
    w.start_scan()
    wait(lambda: w.last_scan and not w.scanning, 20)
    assert titles == ["HS/MS switch"] and not w.switch_on_ms
    assert "ATTPB" not in w.sim.sent
    assert "Not checked on MS" in w.codes_view.toPlainText()


def test_start_leads_to_scan_and_scan_connects(window, monkeypatch):
    from focuscan.sim import SimTransport
    w = window
    w.show_scan()
    assert w.scan_button.isEnabled() and not w.disconnect_button.isEnabled()
    monkeypatch.setattr(w.worker, "connect_cable",
                        lambda port, baud: w.worker.connect_demo(SimTransport()))
    w.scan_button.click()
    assert not w.scan_button.isEnabled()
    wait(lambda: w.last_scan and not w.scanning, 20)
    w.show_guide()
    assert w.tabs.currentWidget() is w.tab_start


def test_message_box_look(window):
    from PySide6.QtCore import QTimer
    from focuscan.app import Window as W
    from focuscan.retro import TitleBar
    seen = []

    def look():
        box = QApplication.activeModalWidget()
        seen.append((box.findChild(TitleBar) is not None, box.windowTitle()))
        shot(box, "question")
        box.buttons()[0].click()
    QTimer.singleShot(400, look)
    assert W._ask_switch(window, "HS/MS switch", "Question?\n\nSecond line.", "Yes", "No")
    assert seen == [(True, "HS/MS switch")]


def test_lost_cable_on_ms_reminds_about_switch(window, monkeypatch):
    w = window
    shown = []
    monkeypatch.setattr("focuscan.app.notify", lambda *a: shown.append(a[2]))
    w.start_demo()
    wait(lambda: w.session)
    w.session.demo = False
    w.switch_on_ms = w.scanning = True
    w.on_disconnected("lost")
    assert len(shown) == 1 and "back to HS" in shown[0]
    assert not w.switch_on_ms and not w.scanning


def test_lost_cable_returns_to_start(window):
    from focuscan.elm import CableError
    w = window
    w.start_demo()
    wait(lambda: w.session)
    w.tabs.setCurrentWidget(w.tab_gauges)

    def broken(text):
        raise CableError("Utracono połączenie z kablem.")
    w.sim.write = broken
    wait(lambda: w.session is None)
    assert w.tabs.currentWidget() is w.tab_start
    assert "Utracono" in w.connect_label.text()
    assert w.connect_button.isEnabled()


def test_second_start_shows_the_first_window(window):
    from focuscan.single import SingleInstance
    name = f"focuscan-test-{os.getpid()}"
    first, second = SingleInstance(name), SingleInstance(name)
    try:
        assert first.acquire() and not second.acquire()
        first.on_second_start(window.come_to_front)
        window.showMinimized()
        assert second.show_first()
        wait(lambda: "already open" in window.statusBar().currentMessage())
        assert not window.isMinimized()
    finally:
        first.release()
    assert second.acquire()  # closing the first one frees the place
    second.release()


def test_connect_without_cable(window, monkeypatch):
    monkeypatch.setattr("focuscan.elm.available_ports", lambda: [])
    window.connect_car()
    wait(lambda: "No USB cable" in window.connect_label.text())
    assert window.connect_button.isEnabled()
