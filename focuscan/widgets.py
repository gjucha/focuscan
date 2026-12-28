"""Drawn widgets: a round gauge and a single-parameter chart."""
import math
import time
from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QComboBox, QSizePolicy, QSpinBox, QWidget, qDrawWinPanel

from .i18n import num, t
from .report import fmt

THEMES = {
    "Jasny": dict(page="#d4d0c8", surface="#ffffff", stripe="#f0eee8", ink="#000000",
                  muted="#5c5a55", grid="#d4d0c8", axis="#808080", series="#000099",
                  critical="#c00000", title="#000090", title_ink="#ffffff",
                  light="#ffffff", midlight="#e6e3dc", dark="#808080", shadow="#303030"),
    "Ciemny": dict(page="#3c3c3c", surface="#1a1a1a", stripe="#262626", ink="#f0f0f0",
                   muted="#a8a8a8", grid="#404040", axis="#707070", series="#7f9cff",
                   critical="#ff5c5c", title="#000090", title_ink="#ffffff",
                   light="#787878", midlight="#505050", dark="#202020", shadow="#000000"),
}
DEFAULT_THEME = "Jasny"
theme = dict(THEMES[DEFAULT_THEME])


def color(name: str) -> QColor:
    return QColor(theme[name])


def _font(widget, pixels, bold=False) -> QFont:
    font = QFont(widget.font())
    font.setPixelSize(max(9, int(pixels)))
    font.setBold(bold)
    return font


def scale_step(span):
    """The smallest round step that divides the scale evenly into at most 11 parts."""
    for step in (0.2, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000):
        count = span / step
        if count <= 11 and abs(count - round(count)) < 1e-6:
            return step
    return span / 5


class Select(QComboBox):
    """Drop-down list: the mouse wheel scrolls the page and never silently changes the choice."""

    def __init__(self):
        super().__init__()
        self.setMaxVisibleItems(12)

    def showPopup(self):
        # Some Qt styles hide the scroll bar of a long list.
        self.view().setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        super().showPopup()

    def wheelEvent(self, event):
        event.ignore()


class Spin(QSpinBox):
    def wheelEvent(self, event):
        event.ignore()


class Gauge(QWidget):
    START, SWEEP = 225, 270  # degrees; clockwise from the bottom left

    def __init__(self, pid):
        super().__init__()
        self.pid = pid
        self.value = None
        self.warn_at = None
        self._shown = pid.low
        self._sweep_start = None
        self._last = time.monotonic()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self.setMinimumSize(150, 230)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def showEvent(self, event):
        self._last = time.monotonic()
        self._timer.start(16)

    def hideEvent(self, event):
        self._timer.stop()

    def set_value(self, value):
        self.value = value
        self.update()

    def greet(self):
        """Welcome animation: the needle sweeps to the end and back."""
        self._sweep_start = time.monotonic()

    def _animate(self):
        now = time.monotonic()
        dt, self._last = now - self._last, now
        span = self.pid.high - self.pid.low
        if self._sweep_start is not None:
            phase = (now - self._sweep_start) / 1.4
            if phase < 1:
                self._shown = self.pid.low + span * math.sin(math.pi * phase)
                self.update()
                return
            self._sweep_start = None
        target = self.pid.low if self.value is None else self.value
        target = min(self.pid.high, max(self.pid.low, target))
        if abs(target - self._shown) > span * 0.0005:
            self._shown += (target - self._shown) * (1 - math.exp(-dt * 12))
            self.update()

    def _angle(self, value):
        part = (value - self.pid.low) / (self.pid.high - self.pid.low)
        return self.START - self.SWEEP * min(1, max(0, part))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        qDrawWinPanel(p, self.rect(), self.palette(), True, self.palette().base())
        size = min(self.width(), self.height()) - 12
        p.translate(self.width() / 2, self.height() / 2)
        r = size / 2

        warning = (self.warn_at is not None and self.value is not None
                   and self.value >= self.warn_at)
        arc = QRectF(-r * .86, -r * .86, r * 1.72, r * 1.72)
        width = r * .07
        p.setBrush(Qt.BrushStyle.NoBrush)

        def draw_arc(low, high, name):
            pen = QPen(color(name), width)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(pen)
            a, b = self._angle(low), self._angle(high)
            p.drawArc(arc, round(a * 16), round((b - a) * 16))

        draw_arc(self.pid.low, self.pid.high, "grid")
        draw_arc(self.pid.low, self._shown, "critical" if warning else "series")
        if self.warn_at is not None and self.warn_at < self.pid.high:
            p.setPen(QPen(color("critical"), 3))
            a = math.radians(self._angle(self.warn_at))
            p.drawLine(QPointF(math.cos(a) * r * .80, -math.sin(a) * r * .80),
                       QPointF(math.cos(a) * r * .92, -math.sin(a) * r * .92))

        p.setFont(_font(self, r * .10))
        p.setPen(color("muted"))
        thousands = self.pid.high >= 1000
        step = scale_step(self.pid.high - self.pid.low)
        for i in range(round((self.pid.high - self.pid.low) / step) + 1):
            value = self.pid.low + step * i
            a = math.radians(self._angle(value))
            center = QPointF(math.cos(a) * r * .68, -math.sin(a) * r * .68)
            label = f"{value / 1000:.0f}" if thousands else num(value, 0 if step >= 1 else 1)
            p.drawText(QRectF(center.x() - 30, center.y() - 12, 60, 24),
                       Qt.AlignmentFlag.AlignCenter, label)

        a = math.radians(self._angle(self._shown))
        tip = QPointF(math.cos(a) * r * .56, -math.sin(a) * r * .56)
        side = QPointF(math.sin(a) * r * .025, math.cos(a) * r * .025)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color("ink"))
        p.drawPolygon(QPolygonF([tip, side, -side]))
        p.drawEllipse(QPointF(0, 0), r * .05, r * .05)

        center = Qt.AlignmentFlag.AlignCenter
        p.setPen(color("ink"))
        p.setFont(_font(self, r * .19, True))
        text = "—" if self.value is None else num(self.value, self.pid.digits)
        p.drawText(QRectF(-r, r * .26, 2 * r, r * .24), center, text)
        p.setPen(color("muted"))
        p.setFont(_font(self, r * .095))
        unit = t(self.pid.unit) + (" (×1000)" if thousands else "")
        p.drawText(QRectF(-r, r * .47, 2 * r, r * .14), center, unit)
        name = t("⚠ Próg przekroczony") if warning else t(self.pid.name)
        p.setPen(color("ink"))
        p.drawText(QRectF(-r * .62, r * .62, r * 1.24, r * .14), center, name)


class Chart(QWidget):
    """One parameter, one axis, the last minute. Hovering shows the value."""
    SECONDS = 60

    def __init__(self):
        super().__init__()
        self.pid = None
        self.points = deque()
        self._mouse = None
        self.setMouseTracking(True)
        self.setMinimumHeight(130)

    def set_series(self, pid, points):
        self.pid, self.points = pid, points
        self.update()

    def mouseMoveEvent(self, event):
        self._mouse = event.position().x()
        self.update()

    def leaveEvent(self, event):
        self._mouse = None
        self.update()

    def _range(self, values):
        low, high = min(values), max(values)
        least = (self.pid.high - self.pid.low) * 0.1
        if high - low < least:
            middle = (low + high) / 2
            low, high = middle - least / 2, middle + least / 2
        pad = (high - low) * 0.08
        return low - pad, high + pad

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        qDrawWinPanel(p, self.rect(), self.palette(), True, self.palette().base())
        area = QRectF(58, 12, self.width() - 74, self.height() - 38)
        p.setFont(_font(self, 11))
        if self.pid is None or len(self.points) < 2:
            p.setPen(color("muted"))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, t("Czekam na dane…"))
            return
        end = self.points[-1][0]
        shown = [pt for pt in self.points if pt[0] >= end - self.SECONDS]
        low, high = self._range([v for _, v in shown])
        x = lambda t: area.right() - (end - t) / self.SECONDS * area.width()
        y = lambda v: area.bottom() - (v - low) / (high - low) * area.height()
        for i in range(4):
            value = low + (high - low) * i / 3
            p.setPen(QPen(color("axis" if i == 0 else "grid"), 1))
            p.drawLine(QPointF(area.left(), y(value)), QPointF(area.right(), y(value)))
            p.setPen(color("muted"))
            digits = self.pid.digits if high - low > 5 else max(1, self.pid.digits)
            p.drawText(QRectF(0, y(value) - 8, 52, 16),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       num(value, digits))
        for back in (60, 40, 20, 0):
            label = t("teraz") if back == 0 else f"−{back} s"
            p.drawText(QRectF(x(end - back) - 30, area.bottom() + 5, 60, 16),
                       Qt.AlignmentFlag.AlignCenter, label)
        p.setPen(QPen(color("series"), 2))
        p.drawPolyline(QPolygonF([QPointF(x(t), y(v)) for t, v in shown]))
        if self._mouse is not None and area.left() <= self._mouse <= area.right():
            at, v = min(shown, key=lambda pt: abs(x(pt[0]) - self._mouse))
            p.setPen(QPen(color("axis"), 1))
            p.drawLine(QPointF(x(at), area.top()), QPointF(x(at), area.bottom()))
            p.setPen(QPen(color("surface"), 2))
            p.setBrush(color("series"))
            p.drawEllipse(QPointF(x(at), y(v)), 5, 5)
            text = f"{fmt(self.pid, v)}  (−{end - at:.0f} s)"
            width = p.fontMetrics().horizontalAdvance(text) + 14
            left = min(x(at) + 10, area.right() - width)
            box = QRectF(left, area.top(), width, 22)
            p.setPen(QPen(color("axis"), 1))
            p.setBrush(color("page"))
            p.drawRoundedRect(box, 4, 4)
            p.setPen(color("ink"))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
