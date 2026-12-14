from PyQt6.QtCore import Qt, QRectF, pyqtSignal
from PyQt6.QtGui import QPainter, QColor
from PyQt6.QtWidgets import QWidget


class SmoothProgressBar(QWidget):
    """
    Scrubber bar durasi lagu & slider kapsul khas macOS Sequoia / Apple Music:
    - Tipis 3.5px saat idle, membesar mulus ke 6px saat di-hover atau diseret
    - Mendukung klik dan drag langsung (interactive scrubbing)
    """
    seek_requested = pyqtSignal(float)

    def __init__(self, parent=None, accent_color: QColor | None = None):
        super().__init__(parent)
        self.setFixedHeight(14)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.progress = 0.0  # 0.0 s/d 1.0
        self.is_hovered = False
        self.is_dragging = False
        self.fill_color = accent_color if accent_color else QColor(255, 255, 255, 245)

    def set_progress(self, value: float):
        if self.is_dragging:
            return
        val = max(0.0, min(1.0, float(value)))
        if abs(val - self.progress) > 0.001:
            self.progress = val
            self.update()

    def set_fill_color(self, color: QColor):
        if color and color.isValid():
            self.fill_color = QColor(color)
            self.update()

    def enterEvent(self, event):
        self.is_hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.is_hovered = False
        self.update()
        super().leaveEvent(event)

    def _ratio_from_x(self, x: float) -> float:
        return max(0.0, min(1.0, x / max(1.0, float(self.width()))))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_dragging = True
            self.progress = self._ratio_from_x(event.position().x())
            self.update()
            self.seek_requested.emit(self.progress)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.is_dragging:
            self.progress = self._ratio_from_x(event.position().x())
            self.update()
            self.seek_requested.emit(self.progress)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.is_dragging:
            self.is_dragging = False
            self.progress = self._ratio_from_x(event.position().x())
            self.update()
            self.seek_requested.emit(self.progress)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        active = self.is_hovered or self.is_dragging
        h = 5.6 if active else 3.6
        y = (self.height() - h) / 2.0
        radius = h / 2.0

        # Track Latar Belakang
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 65 if active else 48))
        painter.drawRoundedRect(QRectF(0.0, y, w, h), radius, radius)

        # Fill Progress
        fill_w = max(h, w * self.progress) if self.progress > 0 else 0.0
        if fill_w > 0:
            painter.setBrush(self.fill_color)
            painter.drawRoundedRect(QRectF(0.0, y, min(w, fill_w), h), radius, radius)

            if active:
                thumb_x = max(5.0, min(w - 5.0, fill_w))
                thumb_r = 4.8
                painter.setBrush(QColor(255, 255, 255))
                painter.drawEllipse(
                    QRectF(thumb_x - thumb_r, self.height() / 2.0 - thumb_r, thumb_r * 2, thumb_r * 2)
                )
