import math
from PyQt6.QtCore import Qt, QTimer, QRectF
from PyQt6.QtGui import QPainter, QColor, QLinearGradient
from PyQt6.QtWidgets import QWidget


class AppleWaveform(QWidget):
    """
    Visualizer spektrum audio 5-bar dinamis ala macOS Dynamic Island / Apple Music:
    - Live Audio Spectrum: bereaksi langsung terhadap amplitudo output sistem via CoreAudio IAudioMeterInformation!
    - Custom Idle Animation: mendukung gaya idle ('minimal', 'breathing_orb', 'waveform_glow').
    - Zero-CPU saat Idle minimal: Timer berhenti total ketika lagu jeda & idle mode minimal!
    - Warna Aksen Dinamis: Mengikuti warna dominan cover album secara otomatis.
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
        self._live_level: float = 0.0
        self._live_active: bool = False
        self._idle_style: str = "minimal"

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def set_interval(self, ms: int):
        self._interval_ms = max(20, min(80, int(ms)))
        if self._timer.isActive():
            self._timer.setInterval(self._interval_ms)

    def set_idle_style(self, style: str):
        self._idle_style = style or "minimal"
        if not self.is_playing:
            if self._idle_style != "minimal":
                if not self._timer.isActive():
                    self._timer.start(self._interval_ms)
            elif not self._timer.isActive():
                self.update()

    def set_live_level(self, level: float | None):
        """Menerima amplitudo audio sistem real-time (0.0 .. 1.0) dari CoreAudio Peak Meter."""
        if level is None:
            self._live_active = False
            return
        lvl = max(0.0, min(1.0, float(level)))
        self._live_active = True
        self._live_level = self._live_level * 0.35 + lvl * 0.65

    def set_accent_color(self, color: QColor):
        if color and color.isValid():
            self.accent_color = QColor(color)
            self.update()

    def set_playing(self, playing: bool):
        if self.is_playing != playing:
            self.is_playing = playing
            if playing or self._idle_style != "minimal":
                if not self._timer.isActive():
                    self._timer.start(self._interval_ms)
            else:
                if not self._timer.isActive():
                    self._timer.start(self._interval_ms)
            self.update()

    def _tick(self):
        self.phase += 0.32 * (self._interval_ms / 36.0)
        if self.is_playing:
            freqs = (1.15, 1.85, 2.45, 1.55, 2.05)
            offsets = (0.0, 1.1, 2.3, 0.7, 2.9)
            gain = 0.32 + 0.92 * min(1.0, self._live_level * 2.2) if (self._live_active and self._live_level > 0.008) else 0.85
            for i in range(self.bar_count):
                f = freqs[i % len(freqs)]
                o = offsets[i % len(offsets)]
                env = 0.20 + 0.78 * gain * abs(math.sin(self.phase * f + o))
                target = max(0.18, min(0.98, env))
                self.heights[i] += (target - self.heights[i]) * 0.45
            self.update()
        elif self._idle_style == "waveform_glow":
            for i in range(self.bar_count):
                target = 0.24 + 0.22 * abs(math.sin(self.phase * 0.45 + i * 0.8))
                self.heights[i] += (target - self.heights[i]) * 0.25
            self.update()
        elif self._idle_style == "breathing_orb":
            for i in range(self.bar_count):
                val = 0.28 + 0.26 * (0.5 + 0.5 * math.sin(self.phase * 0.4))
                self.heights[i] = val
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
                self._timer.stop()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if not self.is_playing and self._idle_style == "breathing_orb":
            cx, cy = self.width() / 2.0, self.height() / 2.0
            r = 2.6 + 1.8 * (0.5 + 0.5 * math.sin(self.phase * 0.4))
            painter.setPen(Qt.PenStyle.NoPen)
            c = QColor(self.accent_color)
            c.setAlpha(185)
            painter.setBrush(c)
            painter.drawEllipse(QRectF(cx - r, cy - r, r * 2.0, r * 2.0))
            return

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

            if self.is_playing or self._idle_style == "waveform_glow":
                grad = QLinearGradient(x, y, x, y + h)
                top_c = QColor(self.accent_color)
                top_c.setAlpha(250 if self.is_playing else 155)
                bot_c = QColor(255, 255, 255, 235 if self.is_playing else 135)
                grad.setColorAt(0.0, top_c)
                grad.setColorAt(1.0, bot_c)
                painter.setBrush(grad)
            else:
                painter.setBrush(QColor(255, 255, 255, 85))

            painter.drawRoundedRect(QRectF(x, y, bar_w, h), 1.1, 1.1)
