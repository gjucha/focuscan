"""The program window."""
import os
import sys
import time
from collections import deque
from datetime import datetime

from PySide6.QtCore import QSettings, QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QGroupBox,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton,
    QScrollArea, QSlider, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget,
    QTextBrowser, QVBoxLayout, QWidget)

from . import i18n, report, widgets
from .elm import BAUD_RATES, available_ports
from .i18n import num, t
from .modules import HS, MODULES, MS
from .obd import NOT_LIVE, PIDS, RPM, SPEED
from .retro import (FRAME, Box, ProgressBar, TabBar, TitleBar, apply_palette, apply_style,
                    draw_frame, notify)
from .sim import SimTransport
from .single import SingleInstance
from .widgets import Chart, Gauge, Select, Spin
from .worker import Worker

GAUGES_PER_ROW = 4
DEFAULT_CHARTS = [0x0C, 0x04, 0x06, 0x05]
COOLANT = 0x05


class Settings:
    def __init__(self, store=None):
        self._s = store or QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                                     "focuscan", "focuscan")
        documents = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation)
        self._defaults = dict(
            language=i18n.DEFAULT, port="", baud=0, theme=widgets.DEFAULT_THEME, advanced=False,
            hide_vin=False, folder=os.path.join(documents, "Focuscan"), report_folder="",
            warn_rpm=6000, warn_coolant=110)

    def __getitem__(self, key):
        default = self._defaults[key]
        return self._s.value(key, default, type(default))

    def __setitem__(self, key, value):
        self._s.setValue(key, value)


def heading(text):
    label = QLabel(text)
    label.setObjectName("heading")
    return label


def paragraph(text):
    label = QLabel(text)
    label.setWordWrap(True)
    return label


def button(text, action, main=False):
    b = QPushButton(text)
    b.clicked.connect(lambda: action())
    if main:
        b.setObjectName("main")
    return b


def row(*items):
    layout = QHBoxLayout()
    for item in items:
        layout.addWidget(item)
    layout.addStretch()
    return layout


def scrollable(content):
    """Makes a tab fit any screen: a scroll bar appears when space runs out."""
    area = QScrollArea()
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidgetResizable(True)
    area.setWidget(content)
    return area


class Window(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowSystemMenuHint | Qt.WindowType.WindowMinMaxButtonsHint)
        self.setContentsMargins(FRAME, FRAME, FRAME, FRAME)
        self.settings = settings or Settings()
        i18n.set_language(self.settings["language"])
        self.session = None
        self.last_scan = None
        self.scanning = False      # the whole scan: engine, HS modules, MS modules
        self.connecting = False
        self.scan_after_connect = False
        self.has_switch = False    # answer to the HS/MS question in this scan
        self.stage = (0, 0, 1, 0)  # progress bar: from %, to %, expected steps, done steps
        self.switch_on_ms = False
        self.sim = None
        self.recorder = None
        self.playback = None
        self.playback_name = ""
        self.history = {code: deque(maxlen=4000) for code in PIDS}
        self.latest = {}
        self.extremes = {}  # {pid: (min, max)} since connecting or resetting

        self.worker = Worker()
        self.worker.progress.connect(self.on_progress)
        self.worker.connected.connect(self.on_connected)
        self.worker.disconnected.connect(self.on_disconnected)
        self.worker.scanned.connect(self.on_scanned)
        self.worker.modules_scanned.connect(self.on_modules_scanned)
        self.worker.engine_back.connect(self.on_engine_back)
        self.worker.cleared.connect(self.on_cleared)
        self.worker.refused.connect(self.on_refused)
        self.worker.sample.connect(self.on_sample)
        self.worker.silent.connect(self.on_silent)
        self.play_timer = QTimer(self)
        self.play_timer.timeout.connect(self._play_step)
        self.chart_timer = QTimer(self)
        self.chart_timer.timeout.connect(self._refresh_charts)

        self._build_ui()
        self.apply_theme()
        self.say(t("Niepołączony"))
        room = self.screen().availableSize()
        self.resize(min(1080, room.width() - 40), min(760, room.height() - 60))
        self.chart_timer.start(200)
        self.worker.start()

    def _build_ui(self):
        """Builds the whole window from scratch; also used when the language changes."""
        self.setWindowTitle("Focuscan: Ford Focus mk3")
        self.setMenuWidget(TitleBar(self, self.show_guide, resizable=True))
        self.tabs = QTabWidget()
        self.tabs.setTabBar(TabBar())
        self.tab_start = self._build_start()
        self.tab_codes = self._build_codes()
        self.tab_gauges = self._build_gauges()
        self.tab_charts = self._build_charts()
        self.tab_report = self._build_report()
        self.tab_options = self._build_options()
        for page, name in ((self.tab_start, t("Start")), (self.tab_codes, t("Skan")),
                           (self.tab_gauges, t("Zegary")), (self.tab_charts, t("Wykresy")),
                           (self.tab_report, t("Raport")), (self.tab_options, t("Opcje"))):
            self.tabs.addTab(page, name)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.banner = QLabel()
        self.banner.setObjectName("banner")
        self.banner.setWordWrap(True)
        self.demo_bar = self._build_demo_bar()
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.addWidget(self.banner)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.demo_bar)
        self.setCentralWidget(root)
        self._refresh_state()

    def _refresh_state(self):
        """Matches buttons, the bar and labels to the current state."""
        on = self.session is not None
        has_scan = self.last_scan is not None
        self.connect_button.setEnabled(not on and not self.connecting)
        free = on and not self.scanning
        self.scan_button.setEnabled(not self.scanning and not self.connecting)
        self.record_button.setEnabled(free)
        self.clear_button.setEnabled(free and has_scan)
        self.disconnect_button.setEnabled(free)
        self.html_button.setEnabled(has_scan)
        self.pdf_button.setEnabled(has_scan)
        self.play_button.setEnabled(not on)
        self.record_button.setText(
            t("■ Zatrzymaj nagrywanie") if self.recorder else t("Nagrywaj do CSV"))
        self.play_button.setText(
            t("Odtwórz nagranie…") if self.playback is None else t("■ Zatrzymaj odtwarzanie"))
        demo = on and self.session.demo
        self.demo_bar.setVisible(demo)
        text = ""
        if self.playback is not None:
            text = t("ODTWARZANIE: {name}. To nie są bieżące dane.").format(name=self.playback_name)
        elif demo:
            text = t("TRYB DEMO: wszystkie dane są zmyślone.")
        self.banner.setText(text)
        self.banner.setVisible(bool(text))
        self._show_connected()
        self._update_gauge_note()

    # --- building the tabs ---
    def _build_demo_bar(self):
        box = QGroupBox(t("Demo: udawany silnik"))
        self.gas = QSlider(Qt.Orientation.Horizontal)
        self.gas.setRange(0, 100)
        self.gas.setTickPosition(QSlider.TickPosition.TicksBelow)  # gives the pointed handle
        self.gas.setTickInterval(10)
        self.gas.setValue(round(self.sim.throttle * 100) if self.sim else 0)
        self.gas.valueChanged.connect(self._gas_changed)
        self.gas.sliderReleased.connect(lambda: self.gas.setValue(0))
        self.demo_engine = QCheckBox(t("Silnik włączony"))
        self.demo_engine.setChecked(self.sim.engine_on if self.sim else True)
        self.demo_engine.toggled.connect(self._engine_toggled)
        layout = QHBoxLayout(box)
        layout.addWidget(self.demo_engine)
        layout.addWidget(QLabel(t("Gaz (przeciągnij i puść):")))
        layout.addWidget(self.gas, 1)
        return box

    def _build_start(self):
        self.steps = QStackedWidget()

        def step(title, text, *extra):
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.addWidget(heading(title))
            if text:
                layout.addWidget(paragraph(text))
            for item in extra:
                layout.addLayout(item) if isinstance(item, QHBoxLayout) else layout.addWidget(item)
            layout.addStretch()
            self.steps.addWidget(page)

        def move(delta):
            return lambda: self.steps.setCurrentIndex(self.steps.currentIndex() + delta)

        def back():
            return button(t("Wstecz"), move(-1))

        def forward():
            return button(t("Dalej"), move(1), True)

        step(t("Witaj w Focuscan"),
             t("Program czyta błędy i dane z auta. Nie koduje modułów i nie zmienia ustawień. "
               "Jedyny wyjątek to kasowanie błędów silnika, zawsze po raporcie i potwierdzeniu.\n\n"
               "Kabel już podłączony? Kliknij Start. Robisz to pierwszy raz? Otwórz instrukcję.\n"
               "Nie masz teraz auta pod ręką? Wypróbuj tryb demo."),
             row(button(t("Start"), self.show_scan, True),
                 button(t("Podłącz auto krok po kroku"), move(1)),
                 button(t("Tryb demo"), self.start_demo)))
        self.port_label = paragraph("")
        step(t("Krok 1 z 4: sterownik i USB"),
             t("Zainstaluj sterownik kabla od sprzedawcy, a potem podłącz kabel do USB. "
               "Do auta jeszcze go nie wpinaj."), self.port_label,
             row(back(), button(t("Sprawdź ponownie"), self._refresh_ports), forward()))
        step(t("Krok 2 z 4: kabel do auta"),
             t("Ustaw przełącznik na kablu w pozycji HS.\nPrzy wyłączonym zapłonie wciśnij wtyczkę "
               "do oporu w gniazdo OBD (pod kierownicą)."),
             row(back(), forward()))
        step(t("Krok 3 z 4: zapłon"),
             t("Auto stoi, zaciągnięty hamulec ręczny, dźwignia biegów na luzie.\n"
               "Włącz zapłon, ale nie uruchamiaj silnika.\n\n"
               "Nie zostawiaj tak auta na długo, bo zapłon rozładowuje akumulator."),
             row(back(), forward()))
        self.connect_button = button(t("Start"), self.connect_car, True)
        self.connect_label = paragraph("")
        step(t("Krok 4 z 4: test połączenia"),
             t("Kliknij Start. Program sam znajdzie kabel i jego prędkość, a potem otworzy okno "
               "skanowania. Może to potrwać kilkanaście sekund."),
             self.connect_label, row(back(), self.connect_button))
        self.connected_label = paragraph("")
        step(t("Połączono"), "", self.connected_label,
             row(button(t("Przejdź do skanowania"), self.show_scan, True),
                 button(t("Pokaż zegary"), lambda: self.tabs.setCurrentWidget(self.tab_gauges)),
                 button(t("Rozłącz"), self.disconnect_car)))
        self._refresh_ports()
        return self.steps

    def _build_codes(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.codes_view = QTextBrowser()
        layout.addWidget(self.codes_view, 1)
        self.scan_label = QLabel(t("Postęp"))
        self.scan_bar = ProgressBar()
        layout.addWidget(self.scan_label)
        layout.addWidget(self.scan_bar)
        self.scan_button = button(t("Skanuj"), self.start_scan, True)
        self.scan_button.setMinimumWidth(160)
        self.clear_button = button(t("Skasuj błędy silnika…"), self.ask_clear)
        self.disconnect_button = button(t("Rozłącz"), self.disconnect_car)
        layout.addLayout(row(self.scan_button, self.clear_button, self.disconnect_button))
        self._show_codes()
        return page

    def _build_gauges(self):
        content = QWidget()
        layout = QVBoxLayout(content)
        self.gauge_note = paragraph("")
        layout.addWidget(self.gauge_note)
        self.record_label = QLabel("")
        layout.addLayout(row(self.record_label,
                             button(t("Wyzeruj rekordy"), self._reset_records)))
        holder = QWidget()
        self.gauge_grid = QGridLayout(holder)
        for column in range(GAUGES_PER_ROW):
            self.gauge_grid.setColumnStretch(column, 1)
        layout.addWidget(holder, 1)
        self.gauges = {}
        self._fill_gauges()
        self._show_records()
        return scrollable(content)

    def _gauge_codes(self):
        """Everything the car or the recording provides; without either, every known parameter."""
        if self.session:
            return self.session.live_pids()
        if self.playback is not None:
            recorded = {code for _, values in self.playback for code in values}
            return [c for c in PIDS if c in recorded]
        return [c for c in PIDS if c not in NOT_LIVE]

    def _fill_gauges(self):
        for gauge in self.gauges.values():
            self.gauge_grid.removeWidget(gauge)
            gauge.hide()
            gauge.deleteLater()
        self.gauges = {}
        for i, code in enumerate(self._gauge_codes()):
            gauge = Gauge(PIDS[code])
            gauge.warn_at = {RPM: self.settings["warn_rpm"],
                             COOLANT: self.settings["warn_coolant"]}.get(code)
            gauge.set_value(self.latest.get(code))
            self.gauges[code] = gauge
            self.gauge_grid.addWidget(gauge, i // GAUGES_PER_ROW, i % GAUGES_PER_ROW)
        self._update_gauge_note()

    def _build_charts(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.record_button = button("", self.toggle_recording, True)
        self.play_button = button("", self.toggle_playback)
        layout.addLayout(row(self.record_button, self.play_button))
        column = QWidget()
        stack = QVBoxLayout(column)
        self.charts = []
        for code in DEFAULT_CHARTS:
            combo, chart = Select(), Chart()
            for pid in PIDS.values():
                unit = f" [{t(pid.unit)}]" if pid.unit else ""
                combo.addItem(t(pid.name) + unit, pid.code)
            combo.setCurrentIndex(combo.findData(code))
            combo.currentIndexChanged.connect(self._refresh_charts)
            stack.addWidget(combo)
            stack.addWidget(chart, 1)
            self.charts.append((combo, chart))
        self.live_table = QTableWidget(0, 5)
        self.live_table.setHorizontalHeaderLabels(
            [t("Parametr"), t("Teraz"), t("Min."), t("Maks."), t("Jednostka")])
        self.live_table.verticalHeader().hide()
        self.live_table.setAlternatingRowColors(True)
        self.live_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.live_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.live_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch)
        for i in range(1, 5):
            self.live_table.setColumnWidth(i, 72)
        self.chart_area = scrollable(column)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.live_table)
        split.addWidget(self.chart_area)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        layout.addWidget(split, 1)
        return page

    def _build_report(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.report_kind = Select()
        self.report_kind.addItems([t("Prosty"), t("Dla mechanika")])
        self.report_kind.setCurrentIndex(int(self.settings["advanced"]))
        self.report_kind.currentIndexChanged.connect(self._refresh_report)
        self.report_vin = QCheckBox(t("Ukryj VIN"))
        self.report_vin.setChecked(self.settings["hide_vin"])
        self.report_vin.toggled.connect(self._refresh_report)
        self.html_button = button(t("Zapisz HTML…"), lambda: self.save_report("html"), True)
        self.pdf_button = button(t("Zapisz PDF…"), lambda: self.save_report("pdf"))
        layout.addLayout(row(QLabel(t("Rodzaj:")), self.report_kind, self.report_vin,
                             self.html_button, self.pdf_button,
                             button(t("Otwórz folder"), self.open_folder)))
        self.report_view = QTextBrowser()
        self.report_view.setObjectName("paper")
        layout.addWidget(self.report_view, 1)
        self._refresh_report()
        return page

    def _build_options(self):
        content = QWidget()
        layout = QVBoxLayout(content)

        def group(title):
            box = QGroupBox(title)
            layout.addWidget(box)
            return QFormLayout(box)

        form = group("Language / Język")
        self.opt_language = Select()
        for code, name in i18n.LANGUAGES.items():
            self.opt_language.addItem(name, code)
        self.opt_language.setCurrentIndex(self.opt_language.findData(i18n.language()))
        self.opt_language.currentIndexChanged.connect(
            lambda: self.change_language(self.opt_language.currentData()))
        form.addRow(row(self.opt_language))

        form = group(t("Wygląd"))
        self.opt_theme = Select()
        for key in widgets.THEMES:
            self.opt_theme.addItem(t(key), key)
        self.opt_theme.setCurrentIndex(max(0, self.opt_theme.findData(self.settings["theme"])))
        self.opt_theme.currentIndexChanged.connect(self._theme_changed)
        form.addRow(t("Motyw:"), row(self.opt_theme))
        self.opt_advanced = QCheckBox(t("Tryb zaawansowany (warunki błędu i szczegóły kabla)"))
        self.opt_advanced.setChecked(self.settings["advanced"])
        self.opt_advanced.toggled.connect(self._advanced_changed)
        form.addRow(self.opt_advanced)

        form = group(t("Połączenie"))
        self.opt_port = Select()
        self._fill_ports()
        self.opt_port.currentIndexChanged.connect(
            lambda: self.settings.__setitem__("port", self.opt_port.currentData() or ""))
        form.addRow(t("Port:"), row(self.opt_port, button(t("Odśwież"), self._fill_ports)))
        self.opt_baud = Select()
        self.opt_baud.addItem(t("Automatycznie"), 0)
        for rate in BAUD_RATES:
            self.opt_baud.addItem(str(rate), rate)
        self.opt_baud.setCurrentIndex(max(0, self.opt_baud.findData(self.settings["baud"])))
        self.opt_baud.currentIndexChanged.connect(
            lambda: self.settings.__setitem__("baud", self.opt_baud.currentData()))
        form.addRow(t("Prędkość:"), row(self.opt_baud))

        form = group(t("Progi ostrzeżeń"))
        for key, label, low, high, step in (
                ("warn_rpm", t("Obroty [obr/min]:"), 2000, 7000, 100),
                ("warn_coolant", t("Temperatura płynu [°C]:"), 90, 130, 1)):
            spin = Spin()
            spin.setRange(low, high)
            spin.setSingleStep(step)
            spin.setValue(self.settings[key])
            spin.valueChanged.connect(lambda v, k=key: self._threshold_changed(k, v))
            form.addRow(label, row(spin))

        form = group(t("Pliki"))
        self.opt_folder = QLineEdit(self.settings["folder"])
        self.opt_folder.setReadOnly(True)
        self.opt_folder.setMinimumWidth(380)
        form.addRow(t("Folder nagrań i dziennika:"),
                    row(self.opt_folder, button(t("Zmień…"), self._pick_folder)))
        form.addRow(t("Gdy coś nie działa:"),
                    row(button(t("Zapisz dziennik połączenia"), self.save_log)))
        layout.addStretch()
        return scrollable(content)

    # --- appearance and language ---
    def apply_theme(self):
        name = self.settings["theme"]
        if name not in widgets.THEMES:
            name = widgets.DEFAULT_THEME
        widgets.theme.update(widgets.THEMES[name])
        apply_palette(QApplication.instance())
        # combobox-popup: 0 gives a plain list with a scroll bar.
        self.setStyleSheet(
            "QWidget{font-size:14px} QLabel#heading{font-size:22px;font-weight:bold}"
            "QComboBox{combobox-popup:0}"
            "QPushButton{padding:4px 12px} QPushButton#main{font-weight:bold}"
            "QLabel#banner{background:#fbb315;color:#0b0b0b;padding:8px;font-weight:bold}"
            "QTextBrowser#paper{background:white;color:#1c1c1a}")
        self._show_codes()

    def _theme_changed(self, *_):
        self.settings["theme"] = self.opt_theme.currentData()
        self.apply_theme()

    def change_language(self, code):
        self.settings["language"] = code
        i18n.set_language(code)
        # After the signal returns, because rebuilding deletes the list that sent it.
        QTimer.singleShot(0, self._rebuild)

    def _rebuild(self):
        step, tab = self.steps.currentIndex(), self.tabs.currentIndex()
        choices = [combo.currentIndex() for combo, _ in self.charts]
        self._build_ui()
        for (combo, _), index in zip(self.charts, choices):
            combo.setCurrentIndex(index)
        self.steps.setCurrentIndex(step)
        self.tabs.setCurrentIndex(tab)
        if self.session is None:
            self.say(t("Niepołączony"))
        else:
            self.say(t("Połączono: demo") if self.session.demo else t("Połączono z autem"))

    def _advanced_changed(self, on):
        self.settings["advanced"] = on
        self.report_kind.setCurrentIndex(int(on))
        self._show_codes()
        self._show_connected()

    def _threshold_changed(self, key, value):
        self.settings[key] = value
        self._fill_gauges()

    def _pick_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, t("Folder nagrań i dziennika"), self.settings["folder"])
        if folder:
            self.settings["folder"] = folder
            self.opt_folder.setText(folder)

    def _fill_ports(self):
        saved = self.settings["port"]
        self.opt_port.blockSignals(True)
        self.opt_port.clear()
        self.opt_port.addItem(t("Automatycznie (USB)"), "")
        for name, text, _ in available_ports():
            self.opt_port.addItem(f"{name}: {text}", name)
        if saved and self.opt_port.findData(saved) < 0:
            self.opt_port.addItem(t("{port} (teraz niewidoczny)").format(port=saved), saved)
        self.opt_port.setCurrentIndex(max(0, self.opt_port.findData(saved)))
        self.opt_port.blockSignals(False)

    def _refresh_ports(self):
        ports = [f"{name}: {text}" for name, text, usb in available_ports() if usb]
        self.port_label.setText(
            "\n".join([t("✔ Widzę urządzenie USB:"), *ports]) if ports else
            t("✖ Nie widzę kabla. Jeśli jest podłączony, zwykle brakuje sterownika. W Menedżerze "
              "urządzeń Windows kabel powinien być w grupie „Porty (COM i LPT)”."))

    # --- connection ---
    def say(self, text):
        self.statusBar().showMessage(text)
        self.connect_label.setText(text if self.session is None else "")

    def connect_car(self):
        self._stop_playback()
        self.sim = None
        self.connecting = True
        self._refresh_state()
        self.worker.connect_cable(self.settings["port"], self.settings["baud"])

    def start_demo(self):
        self._stop_playback()
        self.gas.setValue(0)
        self.demo_engine.setChecked(True)
        self.sim = SimTransport()
        self.worker.connect_demo(self.sim)

    def disconnect_car(self):
        self.worker.disconnect_cable()

    def on_connected(self, session):
        self.session = session
        self.connecting = False
        self._forget_live()
        self.last_scan = None
        self._show_codes()
        self._refresh_report()
        self.say(t("Połączono: demo") if session.demo else t("Połączono z autem"))
        self.steps.setCurrentIndex(self.steps.count() - 1)
        self._fill_gauges()
        for gauge in self.gauges.values():
            gauge.greet()
        self.scan_bar.set_value(0)
        self._refresh_state()
        self.show_scan()
        self._tab_changed()
        if self.scan_after_connect:
            self.scan_after_connect = False
            self.start_scan()

    def _show_connected(self):
        if not self.session:
            return
        s = self.session
        lines = [t("Tryb demo działa. Dane są zmyślone.") if s.demo
                 else t("Kabel i silnik odpowiadają."),
                 t("Rozpoznane parametry na żywo: {count}").format(count=len(s.live_pids()))]
        if self.settings["advanced"]:
            lines += [t("Kabel: {version}, port {port}, prędkość {baud}").format(
                          version=s.elm.version, port=s.elm.port or "—", baud=s.elm.baud or "—"),
                      t("Szybki odczyt zbiorczy: {value}").format(
                          value=t("tak") if s.multi else t("nie")),
                      t("Komendy nieobsługiwane przez kabel: {value}").format(
                          value=", ".join(s.rejected) or t("brak"))]
        self.connected_label.setText("\n".join(lines))

    def on_disconnected(self, reason):
        was_real = self.session is not None and not self.session.demo
        self.session = None
        self.scanning = self.connecting = self.scan_after_connect = False
        self.scan_bar.set_value(0)
        self._stop_recording()
        self._forget_live()
        self._fill_gauges()
        self._refresh_state()
        self.steps.setCurrentIndex(4 if reason else 0)
        self.say(reason or t("Rozłączono"))
        if reason:
            self.tabs.setCurrentWidget(self.tab_start)
        if was_real and (not reason or self.switch_on_ms):
            self._remind_unplug()

    def _remind_unplug(self):
        text = t("Wyłącz zapłon i odepnij kabel od auta. Zostawiony może rozładować akumulator.")
        if self.switch_on_ms:
            text += "\n\n" + t("Przestaw przełącznik na kablu z powrotem na HS.")
            self.switch_on_ms = False
        notify(self, t("Odepnij kabel"), text)

    def _gas_changed(self, value):
        if self.sim:
            self.sim.throttle = value / 100

    def _engine_toggled(self, on):
        if self.sim:
            self.sim.engine_on = on

    # --- scan: engine, then the other modules ---
    def show_scan(self):
        self.tabs.setCurrentWidget(self.tab_codes)

    def show_guide(self):
        """The step-by-step instructions, or the connection details when connected."""
        self.steps.setCurrentIndex(self.steps.count() - 1 if self.session else 1)
        self.tabs.setCurrentWidget(self.tab_start)

    def start_scan(self):
        if self.scanning or self.connecting:
            return
        if not self.session:
            self.scan_after_connect = True
            self.connect_car()
            return
        self._stop_recording()
        self.scanning = True
        self._refresh_state()
        self._set_stage(0, 20, 5)
        self.worker.scan()

    def _set_stage(self, start, end, steps):
        self.stage = (start, end, max(1, steps), 0)
        self.scan_bar.set_value(start)

    def on_progress(self, text):
        self.say(text)
        if self.scanning:
            start, end, steps, done = self.stage
            self.scan_bar.set_value(start + (end - start) * min(done, steps) / steps)
            self.stage = (start, end, steps, done + 1)

    def on_scanned(self, scan):
        self.last_scan = scan
        self._show_codes()
        self._refresh_report()
        self._refresh_state()
        self.show_scan()
        if not self.scanning:  # only the engine is read again after clearing its codes
            self.say(t("Badanie zakończone"))
            return
        self.scan_bar.set_value(20)
        self.has_switch = self._ask_switch(
            t("Przełącznik HS/MS"),
            t("Silnik sprawdzony. Czy Twoje złącze OBD ma przełącznik HS/MS?\n\n"
              "Tak: sprawdzę też sieć MS (np. licznik i radio) i powiem, kiedy go przestawić.\n"
              "Nie: sprawdzę tylko moduły w sieci HS."), t("Tak"), t("Nie"))
        if self.session and self.scanning:
            self._set_stage(20, 60 if self.has_switch else 100, len(MODULES))
            self.worker.scan_modules(HS, [])

    def _ask_switch(self, title, text, yes, no):
        box = Box(self, title, text, QMessageBox.Icon.Question)
        agree = box.addButton(yes, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(no, QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is agree

    def on_modules_scanned(self, bus, results):
        if not (self.session and self.last_scan):
            return
        self.last_scan.modules = results
        self._show_codes()
        self._refresh_report()
        if bus == HS and self.has_switch and self._ask_switch(
                t("Przestaw przełącznik na MS"),
                t("Sieć HS sprawdzona. Teraz przestaw przełącznik na kablu w pozycję MS "
                  "i kliknij Dalej.\n\nZapłon zostaje włączony, silnik zgaszony."),
                t("Dalej"), t("Pomiń MS")):
            if self.session:
                self.switch_on_ms = not self.session.demo
                self._set_stage(60, 100, sum(not r.bus for r in results))
                self.worker.scan_modules(MS, results)
            return
        if self.session and not self.session.demo:
            self.save_log()  # raw answers, needed when a module did not respond
        if bus == MS:
            self._ask_hs(t("Sieć MS sprawdzona. Przestaw przełącznik na kablu z powrotem na HS "
                           "i kliknij Dalej."))
        elif self.session:
            self.worker.return_to_engine()

    def _ask_hs(self, text):
        agreed = self._ask_switch(t("Przestaw przełącznik na HS"), text, t("Dalej"), t("Rozłącz"))
        if not self.session:
            return
        if agreed:
            self.worker.return_to_engine()
        else:
            self.disconnect_car()

    def on_engine_back(self, answers):
        if not self.session:
            return
        if not answers:
            self._ask_hs(t("Silnik nie odpowiada. Sprawdź, czy przełącznik jest w pozycji HS, "
                           "a zapłon włączony, i kliknij Dalej."))
            return
        self.switch_on_ms = False
        self.scanning = False
        self.scan_bar.set_value(100)
        self._refresh_state()
        self._tab_changed()
        self.say(t("Badanie zakończone"))

    def _show_codes(self):
        c = widgets.theme
        self.codes_view.document().setDefaultStyleSheet(
            f"h2{{font-size:17px;margin-top:14px}} .muted{{color:{c['muted']}}}"
            f".warn{{font-weight:bold}}"
            f"td,th{{padding:6px 10px;border-bottom:1px solid {c['grid']}}}"
            f"th{{background-color:{c['grid']}}}")
        self.codes_view.setHtml(
            report.body_html(self.last_scan, self.settings["advanced"], codes_first=True) if self.last_scan
            else "<p>" + t("Kliknij „Skanuj”. Program połączy się z autem, sprawdzi silnik, a potem "
                           "pozostałe moduły.") + "</p><p>"
            + t("Zanim zaczniesz: kabel w USB i w aucie, przełącznik (jeśli jest) na HS, zapłon "
                "włączony, silnik zgaszony.") + "</p>")

    def ask_clear(self):
        scan = self.last_scan
        if not (scan and self.session):
            return
        if scan.stored.codes is None:
            notify(self, t("Nie kasuję"),
                   t("Błędów nie udało się odczytać, więc nie ma czego zapisać w raporcie. "
                     "Sprawdź auto ponownie."), QMessageBox.Icon.Warning)
            return
        path = self._write_report("html", report.build_html(scan, mechanic=True))
        if not path:
            self.say(t("Bez zapisanego raportu nie kasuję błędów."))
            return
        box = Box(
            self, t("Skasować błędy silnika?"),
            t("Raport zapisany:\n{path}\n\nKasowanie nie naprawia usterki. Zeruje też autotesty, "
              "więc nie rób tego tuż przed przeglądem.\n\nSilnik musi być zgaszony, a zapłon "
              "włączony.").format(path=path), QMessageBox.Icon.Warning)
        agree = QCheckBox(t("Rozumiem i chcę skasować błędy"))
        box.setCheckBox(agree)
        yes = box.addButton(t("Skasuj"), QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(t("Anuluj"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        yes.setEnabled(False)
        agree.toggled.connect(yes.setEnabled)
        box.exec()
        if box.clickedButton() is yes and agree.isChecked():
            self.clear_button.setEnabled(False)
            self.worker.clear(path, True)

    def on_cleared(self):
        self.say(t("Błędy skasowane, sprawdzam ponownie…"))

    def on_refused(self, reason):
        self._refresh_state()
        notify(self, t("Błędów nie skasowano"), reason, QMessageBox.Icon.Warning)

    # --- live data ---
    def _tab_changed(self, *_):
        page = self.tabs.currentWidget()
        self.worker.set_live(self.recorder is not None
                             or page in (self.tab_gauges, self.tab_charts))
        if page is self.tab_start:
            self._refresh_ports()

    def on_sample(self, moment, values):
        if self.session is None:
            return  # late sample after disconnecting
        if self.recorder:
            try:
                self.recorder.add(moment, values)
            except OSError as exc:
                self._stop_recording()
                self.say(t("Nagrywanie przerwane: {error}").format(error=exc))
        self._take(moment, values)

    def _take(self, moment, values):
        for code, value in values.items():
            if code not in PIDS:
                continue
            self.latest[code] = value
            self.history[code].append((moment, value))
            low, high = self.extremes.get(code, (value, value))
            self.extremes[code] = (min(low, value), max(high, value))
            if code in self.gauges:
                self.gauges[code].set_value(value)
        self._show_records()
        self._update_gauge_note()

    def _show_records(self):
        peaks = [f"{t(PIDS[c].name)}: {report.fmt(PIDS[c], self.extremes[c][1])}"
                 for c in (RPM, SPEED, COOLANT) if c in self.extremes]
        self.record_label.setText(
            t("Rekordy sesji:") + "  " + "   |   ".join(peaks) if peaks else "")

    def on_silent(self):
        self.latest = {}
        for gauge in self.gauges.values():
            gauge.set_value(None)
        self.say(t("Auto przestało odpowiadać. Sprawdź zapłon i wtyczkę."))

    def _forget_live(self):
        self.latest = {}
        for points in self.history.values():
            points.clear()
        for gauge in self.gauges.values():
            gauge.set_value(None)
        self._reset_records()

    def _reset_records(self):
        self.extremes = {}
        self._show_records()

    def _update_gauge_note(self):
        if self.session is None and self.playback is None:
            text = t("Połącz się z autem albo włącz demo w zakładce Start.")
        else:
            coolant = self.latest.get(COOLANT)
            if coolant is not None and coolant < 70:
                text = t("Silnik jest zimny: nie wkręcaj go na wysokie obroty.")
            else:
                text = t("Gazuj tylko na postoju, na luzie i na otwartej przestrzeni (spaliny).")
        self.gauge_note.setText(text)

    def _refresh_charts(self, *_):
        if self.tabs.currentWidget() is not self.tab_charts:
            return
        for combo, chart in self.charts:
            code = combo.currentData()
            chart.set_series(PIDS[code], self.history[code])
        codes = [c for c in PIDS if c in self.latest]
        if self.live_table.rowCount() != len(codes):
            self.live_table.setRowCount(len(codes))
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        for i, code in enumerate(codes):
            pid, now = PIDS[code], self.latest[code]
            low, high = self.extremes.get(code, (now, now))
            cells = [t(pid.name), num(now, pid.digits), num(low, pid.digits),
                     num(high, pid.digits), t(pid.unit)]
            for column, text in enumerate(cells):
                item = self.live_table.item(i, column)
                if item is None:
                    item = QTableWidgetItem()
                    if 1 <= column <= 3:
                        item.setTextAlignment(right)
                    self.live_table.setItem(i, column, item)
                if item.text() != text:
                    item.setText(text)

    def toggle_recording(self):
        if self.recorder:
            self._stop_recording()
            return
        try:
            self.recorder = report.CsvRecorder(
                self.settings["folder"], [PIDS[c] for c in self.session.live_pids()])
        except OSError as exc:
            self.say(t("Nie udało się zapisać: {error}").format(error=exc))
            return
        self._refresh_state()
        self.say(t("Nagrywam: {path}").format(path=self.recorder.path))
        self._tab_changed()

    def _stop_recording(self):
        if self.recorder:
            self.recorder.close()
            self.say(t("Zapisano: {path}").format(path=self.recorder.path))
            self.recorder = None
            self._refresh_state()
            self._tab_changed()

    def toggle_playback(self):
        if self.playback is not None:
            self._stop_playback()
            return
        path, _ = QFileDialog.getOpenFileName(
            self, t("Nagranie"), self.settings["folder"], "CSV (*.csv)")
        if path:
            self.play_file(path)

    def play_file(self, path):
        try:
            samples = report.load_csv(path)
        except (OSError, ValueError) as exc:
            self.say(str(exc))
            return
        self._forget_live()
        self.playback = deque(samples)
        self.playback_name = os.path.basename(path)
        self._fill_gauges()
        self._play_start = time.monotonic()
        self._refresh_state()
        self.play_timer.start(30)

    def _play_step(self):
        now = time.monotonic() - self._play_start
        while self.playback and self.playback[0][0] <= now:
            moment, values = self.playback.popleft()
            self._take(self._play_start + moment, values)
        if not self.playback:
            self._stop_playback()

    def _stop_playback(self):
        if self.playback is None:
            return
        self.play_timer.stop()
        self.playback = None
        self._refresh_state()
        self.say(t("Koniec odtwarzania"))

    # --- files ---
    def _report_html(self):
        return report.build_html(self.last_scan, bool(self.report_kind.currentIndex()),
                                 self.report_vin.isChecked())

    def _refresh_report(self, *_):
        self.settings["hide_vin"] = self.report_vin.isChecked()
        self.report_view.setHtml(
            self._report_html() if self.last_scan else
            "<p>" + t("Raport pojawi się po sprawdzeniu auta.") + "</p>")

    def _report_folder(self):
        """The last chosen report folder, or the default one if it is missing."""
        folder = self.settings["report_folder"]
        if folder and os.path.isdir(folder):
            return folder
        os.makedirs(self.settings["folder"], exist_ok=True)
        return self.settings["folder"]

    def _write_report(self, kind, html):
        """Asks where to save, then saves. Returns the path or None."""
        try:
            suggested = report.suggest_path(self._report_folder(), "focuscan", kind)
            path, _ = QFileDialog.getSaveFileName(
                self, t("Gdzie zapisać raport?"), suggested, f"{kind.upper()} (*.{kind})")
            if not path:
                self.say(t("Nie zapisano raportu."))
                return None
            (report.save_pdf if kind == "pdf" else report.save_html)(html, path)
        except OSError as exc:
            notify(self, t("Raport"), t("Nie udało się zapisać: {error}").format(error=exc),
                   QMessageBox.Icon.Critical)
            return None
        self.settings["report_folder"] = os.path.dirname(path)
        self.say(t("Zapisano: {path}").format(path=path))
        return path

    def save_report(self, kind):
        return self._write_report(kind, self._report_html())

    def open_folder(self):
        try:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._report_folder()))
        except OSError as exc:
            self.say(str(exc))

    def save_log(self):
        if not self.session:
            self.say(t("Dziennik można zapisać, gdy program jest połączony."))
            return
        try:
            os.makedirs(self.settings["folder"], exist_ok=True)
            path = report.suggest_path(self.settings["folder"], "focuscan_log", "txt")
            with open(path, "w", encoding="utf-8") as f:
                for moment, cmd, answer in list(self.session.elm.log):
                    f.write(f"{datetime.fromtimestamp(moment):%H:%M:%S.%f}  {cmd}  ->  {answer}\n")
        except OSError as exc:
            self.say(t("Nie udało się zapisać: {error}").format(error=exc))
            return
        self.say(t("Zapisano: {path} (zawiera VIN)").format(path=path))

    def come_to_front(self):
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        front = QApplication.activeModalWidget() or self
        front.raise_()
        front.activateWindow()
        self.say(t("Focuscan jest już otwarty. Użyj okna, które już działa."))

    def paintEvent(self, event):
        draw_frame(self)

    def closeEvent(self, event):
        real = self.session is not None and not self.session.demo
        self._stop_recording()
        self.play_timer.stop()
        self.chart_timer.stop()
        self.worker.shutdown()
        if real:
            self._remind_unplug()
        event.accept()


def main():
    app = QApplication(sys.argv)
    apply_style(app)
    single = SingleInstance()
    if not single.acquire():
        if not single.show_first():
            i18n.set_language(Settings()["language"])
            notify(None, "Focuscan", t("Focuscan jest już otwarty. Użyj okna, które już działa."))
        return 0
    window = Window()
    single.on_second_start(window.come_to_front)
    window.show()
    code = app.exec()
    single.release()
    return code
