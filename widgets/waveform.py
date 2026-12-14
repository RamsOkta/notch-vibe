import math
from PyQt6.QtCore import Qt, QTimer, QRectF
from PyQt6.QtGui import QPainter, QColor, QLinearGradient
from PyQt6.QtWidgets import QWidget


class AppleWaveform(QWidget):
    """
    Visualizer spektrum audio 5-bar dinamis ala macOS Dynamic Island / Apple Music:
    - Zero-CPU saat Idle: Timer berhenti total ketika lagu jeda & bar telah tenang!
    - Warna Aksen Dinamis: Mengikuti warna dominan cover album secara otomatis.
    - Adaptif terhadap profil performa (interval timer bisa diatur dinamis).
    """

    def __init__(self, parent=None, bar_count: int = 5):
        super().__init__(parent)
        self.bar_count = bar_count
        self.setFixedSize(22, 14)
        self.is_playing = False
        self.phase = 0.0
        self.heights = [0.22] * bar_count
        self.accent_color = QColor(255, 255, 255)
        self._interval_ms = 36

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def set_interval(self, ms: int):
        self._interval_ms = max(20, min(80, int(ms)))
        if self._timer.isActive():
            self._timer.setInterval(self._interval_ms)

    def set_accent_color(self, color: QColor):
        if color and color.isValid():
            self.accent_color = QColor(color)
            self.update()

    def set_playing(self, playing: bool):
        if self.is_playing != playing:
            self.is_playing = playing
            if playing:
                if not self._timer.isActive():
                    self._timer.start(self._interval_ms)
            else:
                # Tetap jalankan sebentar agar bar turun halus, lalu berhenti otomatis (0% CPU)
                if not self._timer.isActive():
                    self._timer.start(self._interval_ms)
            self.update()

    def _tick(self):
        if self.is_playing:
            self.phase += 0.32 * (self._interval_ms / 36.0)
            freqs = (1.15, 1.85, 2.45, 1.55, 2.05)
            offsets = (0.0, 1.1, 2.3, 0.7, 2.9)
            for i in range(self.bar_count):
                f = freqs[i % len(freqs)]
                o = offsets[i % len(offsets)]
                target = 0.24 + 0.74 * abs(math.sin(self.phase * f + o))
                self.heights[i] += (target - self.heights[i]) * 0.42
            self.update()
        else:
            settled = True
            for i in range(self.bar_count):
                diff = 0.20 - self.heights[i]
                if abs(diff) > 0.012:
                    self.heights[i] += diff * 0.28
                    settled = False
                else:
                    self.heights[i] = 0.20
            self.update()
            if settled:
                # Nol CPU saat diam!
                self._timer.stop()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        bar_w = 2.2
        gap = 1.8
        total_w = self.bar_count * bar_w + (self.bar_count - 1) * gap
        start_x = (self.width() - total_w) / 2.0
        max_h = float(self.height() - 2)

        painter.setPen(Qt.PenStyle.NoPen)

        for i in range(self.bar_count):
            h = max(2.4, self.heights[i] * max_h)
            x = start_x + i * (bar_w + gap)
            y = (self.height() - h) / 2.0

            if self.is_playing:
                grad = QLinearGradient(x, y, x, y + h)
                top_c = QColor(self.accent_color)
                top_c.setAlpha(250)
                bot_c = QColor(255, 255, 255, 235)
                grad.setColorAt(0.0, top_c)
                grad.setColorAt(1.0, bot_c)
                painter.setBrush(grad)
            else:
                painter.setBrush(QColor(255, 255, 255, 85))

            painter.drawRoundedRect(QRectF(x, y, bar_w, h), 1.1, 1.1)
