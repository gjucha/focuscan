"""Classic Windows look: title bar, raised window frame, message boxes and progress bar."""
from PySide6.QtCore import QEvent, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QHBoxLayout, QMessageBox, QSizePolicy, QTabBar, QWidget, qDrawWinButton,
    qDrawWinPanel)

from .i18n import t
from .widgets import color, theme

FRAME = 3  # pixels of the raised edge around a window


def apply_style(app) -> None:
    app.setStyle("Windows")
    font = QFont("Microsoft Sans Serif")
    font.setPixelSize(14)
    font.setStyleStrategy(QFont.StyleStrategy.NoAntialias)
    app.setFont(font)
    apply_palette(app)


def apply_palette(app) -> None:
    palette = QPalette()
    for role, name in (("Window", "page"), ("Button", "page"), ("Base", "surface"),
                       ("AlternateBase", "stripe"), ("WindowText", "ink"), ("Text", "ink"),
                       ("ButtonText", "ink"), ("Highlight", "title"),
                       ("HighlightedText", "title_ink"), ("PlaceholderText", "muted"),
                       ("Light", "light"), ("Midlight", "midlight"), ("Mid", "axis"),
                       ("Dark", "dark"), ("Shadow", "shadow")):
        palette.setColor(QPalette.ColorRole[role], QColor(theme[name]))
    for role in ("WindowText", "Text", "ButtonText"):
        palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole[role], color("muted"))
    app.setPalette(palette)


class CaptionButton(QAbstractButton):
    def __init__(self, kind, name, action):
        super().__init__()
        self._kind = kind
        self.setToolTip(name)
        self.setAccessibleName(name)
        self.setFixedSize(22, 20)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clicked.connect(lambda: action())

    def paintEvent(self, event):
        p = QPainter(self)
        down = self.isDown()
        qDrawWinButton(p, self.rect(), self.palette(), down, self.palette().button())
        if down:
            p.translate(1, 1)
        p.setPen(QPen(color("ink"), 2))
        if self._kind == "close":
            p.drawLine(7, 6, 14, 13)
            p.drawLine(14, 6, 7, 13)
        elif self._kind == "min":
            p.drawLine(6, 14, 12, 14)
        elif self._kind == "max":
            p.setPen(QPen(color("ink"), 1))
            p.drawRect(6, 5, 9, 9)
            p.drawLine(6, 6, 15, 6)
        else:
            font = QFont(self.font())
            font.setBold(True)
            p.setFont(font)
            p.drawText(self.rect().adjusted(0, 0, -1, -1), Qt.AlignmentFlag.AlignCenter, "?")


class TitleBar(QWidget):
    """Moves the window when dragged; double click maximises a resizable one."""

    def __init__(self, window, help_action=None, resizable=False):
        super().__init__()
        self._window = window
        self._resizable = resizable
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(28)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(2)
        layout.addStretch()
        if help_action:
            layout.addWidget(CaptionButton("help", t("Pomoc w podłączeniu"), help_action))
        if resizable:
            layout.addWidget(CaptionButton("min", t("Zminimalizuj"), window.showMinimized))
            layout.addWidget(CaptionButton("max", t("Maksymalizuj lub przywróć"),
                                           self._toggle_size))
        layout.addWidget(CaptionButton("close", t("Zamknij"), window.close))
        window.windowTitleChanged.connect(lambda *_: self.update())

    def _toggle_size(self):
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.ActivationChange:
            self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._window.windowHandle():
            self._window.windowHandle().startSystemMove()

    def mouseDoubleClickEvent(self, event):
        if self._resizable:
            self._toggle_size()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), color("title" if self.isActiveWindow() else "axis"))
        font = QFont(self.font())
        font.setPixelSize(15)
        font.setBold(True)
        p.setFont(font)
        p.setPen(color("title_ink"))
        p.drawText(self.rect().adjusted(8, 0, -110, 0),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   self._window.windowTitle())


def draw_frame(window) -> None:
    p = QPainter(window)
    qDrawWinPanel(p, window.rect(), window.palette(), False, window.palette().window())


class Box(QMessageBox):
    """A message box with the same title bar as the main window."""

    def __init__(self, parent=None, title="", text="", icon=QMessageBox.Icon.NoIcon):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setContentsMargins(FRAME, FRAME, FRAME, FRAME)
        self.setWindowTitle(title)
        self.setText(text)
        self.setIcon(icon)

    def exec(self):
        # Last, because QMessageBox rebuilds its layout when its content changes.
        self.layout().setMenuBar(TitleBar(self))
        return super().exec()

    def paintEvent(self, event):
        draw_frame(self)


def notify(parent, title, text, icon=QMessageBox.Icon.Information) -> None:
    Box(parent, title, text, icon).exec()


class TabBar(QTabBar):
    def tabSizeHint(self, index):
        # The classic style leaves no room for letters like g and y.
        return super().tabSizeHint(index) + QSize(4, 6)


class ProgressBar(QWidget):
    def __init__(self):
        super().__init__()
        self.value = 0
        self.setFixedHeight(24)

    def set_value(self, value):
        self.value = max(0, min(100, round(value)))
        self.update()

    def sizeHint(self):
        return QSize(200, 24)

    def paintEvent(self, event):
        p = QPainter(self)
        qDrawWinPanel(p, self.rect(), self.palette(), True, self.palette().base())
        inner = self.rect().adjusted(2, 2, -2, -2)
        done = QRect(inner.left(), inner.top(), inner.width() * self.value // 100, inner.height())
        p.fillRect(done, color("title"))
        rest = inner.adjusted(done.width(), 0, 0, 0)
        # The text changes colour exactly where the filled part ends.
        for part, ink in ((done, "title_ink"), (rest, "ink")):
            p.setClipRect(part)
            p.setPen(color(ink))
            p.drawText(inner, Qt.AlignmentFlag.AlignCenter, f"{self.value}%")
