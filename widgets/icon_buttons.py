import math
from PyQt6.QtCore import Qt, QRectF, QPointF, pyqtSignal
from PyQt6.QtGui import QPainter, QColor, QPainterPath, QPen, QCursor
from PyQt6.QtWidgets import QWidget


class MediaIconButton(QWidget):
    """
    Tombol ikon vektor presisi tinggi bergaya macOS SF Symbols:
    - Digambar langsung dengan QPainter (bebas dependensi font/emoji, selalu tajam di HiDPI)
    - Mendukung: prev, play, pause, next, lyrics_bubble, arrow_right, pin,
      music_note, tray_shelf, calendar, volume_high, volume_mute, sun,
      snip, lock, settings, chevron_left, chevron_right, close_x
    """
    clicked = pyqtSignal()

    def __init__(self, icon_type: str, size: int = 24, parent=None, pill_bg: bool = False):
        super().__init__(parent)
        self.icon_type = icon_type
        self.pill_bg = pill_bg
        self.setFixedSize(size, size)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.is_hovered = False
        self.is_pressed = False
        self.is_active = False

    def set_active(self, active: bool):
        if self.is_active != active:
            self.is_active = active
            self.update()

    def set_icon_type(self, icon_type: str):
        if self.icon_type != icon_type:
            self.icon_type = icon_type
            self.update()

    def enterEvent(self, event):
        self.is_hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.is_hovered = False
        self.is_pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_pressed = True
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.is_pressed:
                self.is_pressed = False
                self.update()
                if self.rect().contains(event.pos()):
                    self.clicked.emit()
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        cx = w / 2.0
        cy = h / 2.0

        # Background lingkaran / pill opsional untuk tombol kontrol cepat macOS
        if self.pill_bg:
            if self.is_active:
                bg = QColor(10, 132, 255, 225)
            elif self.is_pressed:
                bg = QColor(255, 255, 255, 48)
            elif self.is_hovered:
                bg = QColor(255, 255, 255, 34)
            else:
                bg = QColor(255, 255, 255, 18)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), w / 2.0, h / 2.0)

        # Warna ikon dinamis
        if self.is_pressed:
            fill_color = QColor(255, 255, 255, 165)
        elif self.is_hovered or self.is_active:
            fill_color = QColor(255, 255, 255, 255)
        else:
            fill_color = QColor(255, 255, 255, 205)

        painter.setBrush(fill_color)
        painter.setPen(Qt.PenStyle.NoPen)
        it = self.icon_type

        if it == "prev":
            s = min(6.0, w * 0.27)
            p1 = QPainterPath()
            p1.moveTo(cx - 0.5, cy)
            p1.lineTo(cx + s - 0.5, cy - s)
            p1.lineTo(cx + s - 0.5, cy + s)
            p1.closeSubpath()
            painter.fillPath(p1, fill_color)

            p2 = QPainterPath()
            p2.moveTo(cx - s - 0.5, cy)
            p2.lineTo(cx - 0.5, cy - s)
            p2.lineTo(cx - 0.5, cy + s)
            p2.closeSubpath()
            painter.fillPath(p2, fill_color)

        elif it == "next":
            s = min(6.0, w * 0.27)
            p1 = QPainterPath()
            p1.moveTo(cx + 0.5, cy)
            p1.lineTo(cx - s + 0.5, cy - s)
            p1.lineTo(cx - s + 0.5, cy + s)
            p1.closeSubpath()
            painter.fillPath(p1, fill_color)

            p2 = QPainterPath()
            p2.moveTo(cx + s + 0.5, cy)
            p2.lineTo(cx + 0.5, cy - s)
            p2.lineTo(cx + 0.5, cy + s)
            p2.closeSubpath()
            painter.fillPath(p2, fill_color)

        elif it == "pause":
            bar_w = max(2.8, w * 0.15)
            bar_h = max(10.0, h * 0.54)
            gap = max(3.4, w * 0.17)
            r = bar_w / 2.2
            x1 = cx - gap / 2.0 - bar_w
            x2 = cx + gap / 2.0
            y = cy - bar_h / 2.0
            painter.drawRoundedRect(QRectF(x1, y, bar_w, bar_h), r, r)
            painter.drawRoundedRect(QRectF(x2, y, bar_w, bar_h), r, r)

        elif it == "play":
            s = min(7.0, w * 0.30)
            p = QPainterPath()
            p.moveTo(cx - s + 2.0, cy - s)
            p.lineTo(cx + s + 1.0, cy)
            p.lineTo(cx - s + 2.0, cy + s)
            p.closeSubpath()
            painter.fillPath(p, fill_color)

        elif it == "lyrics_bubble":
            bw = min(17.0, w * 0.82)
            bh = min(13.0, h * 0.65)
            bx = cx - bw / 2.0
            by = cy - bh / 2.0 - 1.0
            r = 3.5

            path = QPainterPath()
            path.addRoundedRect(QRectF(bx, by, bw, bh), r, r)
            tail = QPainterPath()
            tail.moveTo(bx + 4.0, by + bh)
            tail.lineTo(bx + 2.0, by + bh + 2.8)
            tail.lineTo(bx + 7.2, by + bh)
            tail.closeSubpath()
            bubble = path.united(tail)

            if self.is_active:
                painter.fillPath(bubble, fill_color)
                painter.setBrush(QColor(0, 0, 0, 220))
                painter.drawEllipse(QPointF(cx - 3.2, cy - 1.0), 1.15, 1.15)
                painter.drawEllipse(QPointF(cx, cy - 1.0), 1.15, 1.15)
                painter.drawEllipse(QPointF(cx + 3.2, cy - 1.0), 1.15, 1.15)
            else:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                pen = QPen(fill_color, 1.4)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                painter.drawPath(bubble)

                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(fill_color)
                painter.drawEllipse(QPointF(cx - 3.2, cy - 1.0), 1.1, 1.1)
                painter.drawEllipse(QPointF(cx, cy - 1.0), 1.1, 1.1)
                painter.drawEllipse(QPointF(cx + 3.2, cy - 1.0), 1.1, 1.1)

        elif it == "arrow_right":
            radius = min(w, h) / 2.0 - 1.0
            circle_color = QColor(255, 255, 255, 68 if self.is_hovered else 38)
            painter.setBrush(circle_color)
            painter.drawEllipse(QPointF(cx, cy), radius, radius)

            pen = QPen(QColor(255, 255, 255), 1.9)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)

            path = QPainterPath()
            path.moveTo(cx - 1.8, cy - 4.2)
            path.lineTo(cx + 2.4, cy)
            path.lineTo(cx - 1.8, cy + 4.2)
            painter.drawPath(path)

        elif it == "chevron_left":
            pen = QPen(fill_color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            p = QPainterPath()
            p.moveTo(cx + 2.0, cy - 4.0)
            p.lineTo(cx - 2.2, cy)
            p.lineTo(cx + 2.0, cy + 4.0)
            painter.drawPath(p)

        elif it == "chevron_right":
            pen = QPen(fill_color, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            p = QPainterPath()
            p.moveTo(cx - 2.0, cy - 4.0)
            p.lineTo(cx + 2.2, cy)
            p.lineTo(cx - 2.0, cy + 4.0)
            painter.drawPath(p)

        elif it == "pin":
            pin_color = QColor(10, 132, 255) if self.is_active else QColor(255, 255, 255, 165 if self.is_hovered else 95)
            pen = QPen(pin_color, 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(pin_color if self.is_active else Qt.BrushStyle.NoBrush)

            pin_path = QPainterPath()
            pin_path.moveTo(cx - 3.2, cy - 4.5)
            pin_path.lineTo(cx + 3.2, cy - 4.5)
            pin_path.lineTo(cx + 1.8, cy - 0.8)
            pin_path.lineTo(cx + 3.6, cy + 1.0)
            pin_path.lineTo(cx - 3.6, cy + 1.0)
            pin_path.lineTo(cx - 1.8, cy - 0.8)
            pin_path.closeSubpath()
            painter.drawPath(pin_path)
            painter.drawLine(QPointF(cx, cy + 1.0), QPointF(cx, cy + 5.2))

        elif it == "music_note":
            painter.setBrush(fill_color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(cx - 3.2, cy + 3.6), 2.3, 1.8)
            painter.drawEllipse(QPointF(cx + 2.8, cy + 2.4), 2.3, 1.8)
            pen = QPen(fill_color, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(cx - 1.1, cy + 3.2), QPointF(cx - 1.1, cy - 4.2))
            painter.drawLine(QPointF(cx + 4.9, cy + 2.0), QPointF(cx + 4.9, cy - 5.4))
            painter.drawLine(QPointF(cx - 1.1, cy - 4.2), QPointF(cx + 4.9, cy - 5.4))

        elif it == "tray_shelf":
            pen = QPen(fill_color, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            # Tray box
            painter.drawRoundedRect(QRectF(cx - 5.5, cy - 1.5, 11.0, 6.5), 2.0, 2.0)
            # Down arrow into tray
            painter.drawLine(QPointF(cx, cy - 5.5), QPointF(cx, cy + 1.0))
            painter.drawLine(QPointF(cx - 2.6, cy - 1.6), QPointF(cx, cy + 1.0))
            painter.drawLine(QPointF(cx + 2.6, cy - 1.6), QPointF(cx, cy + 1.0))

        elif it == "calendar":
            pen = QPen(fill_color, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(cx - 5.2, cy - 4.2, 10.4, 9.6), 2.2, 2.2)
            painter.drawLine(QPointF(cx - 5.2, cy - 1.0), QPointF(cx + 5.2, cy - 1.0))
            painter.drawLine(QPointF(cx - 2.6, cy - 5.6), QPointF(cx - 2.6, cy - 3.6))
            painter.drawLine(QPointF(cx + 2.6, cy - 5.6), QPointF(cx + 2.6, cy - 3.6))

        elif it in ("volume_high", "volume_mute"):
            # Speaker cone
            sp = QPainterPath()
            sp.moveTo(cx - 5.5, cy - 2.2)
            sp.lineTo(cx - 2.8, cy - 2.2)
            sp.lineTo(cx + 0.5, cy - 5.0)
            sp.lineTo(cx + 0.5, cy + 5.0)
            sp.lineTo(cx - 2.8, cy + 2.2)
            sp.lineTo(cx - 5.5, cy + 2.2)
            sp.closeSubpath()
            painter.fillPath(sp, fill_color)

            pen = QPen(fill_color, 1.45, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if it == "volume_high":
                painter.drawArc(QRectF(cx - 0.5, cy - 3.2, 4.5, 6.4), -55 * 16, 110 * 16)
                painter.drawArc(QRectF(cx + 0.8, cy - 5.2, 6.4, 10.4), -55 * 16, 110 * 16)
            else:
                painter.setPen(QPen(QColor(255, 69, 58), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(QPointF(cx + 2.2, cy - 2.5), QPointF(cx + 6.2, cy + 2.5))
                painter.drawLine(QPointF(cx + 6.2, cy - 2.5), QPointF(cx + 2.2, cy + 2.5))

        elif it == "sun":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill_color)
            painter.drawEllipse(QPointF(cx, cy), 3.0, 3.0)
            pen = QPen(fill_color, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            for k in range(8):
                ang = k * (math.pi / 4.0)
                x1 = cx + math.cos(ang) * 4.8
                y1 = cy + math.sin(ang) * 4.8
                x2 = cx + math.cos(ang) * 6.8
                y2 = cy + math.sin(ang) * 6.8
                painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        elif it == "snip":
            pen = QPen(fill_color, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            # Corner crop viewfinder
            r = 5.2
            seg = 3.0
            painter.drawLine(QPointF(cx - r, cy - r), QPointF(cx - r + seg, cy - r))
            painter.drawLine(QPointF(cx - r, cy - r), QPointF(cx - r, cy - r + seg))
            painter.drawLine(QPointF(cx + r, cy - r), QPointF(cx + r - seg, cy - r))
            painter.drawLine(QPointF(cx + r, cy - r), QPointF(cx + r, cy - r + seg))
            painter.drawLine(QPointF(cx - r, cy + r), QPointF(cx - r + seg, cy + r))
            painter.drawLine(QPointF(cx - r, cy + r), QPointF(cx - r, cy + r - seg))
            painter.drawLine(QPointF(cx + r, cy + r), QPointF(cx + r - seg, cy + r))
            painter.drawLine(QPointF(cx + r, cy + r), QPointF(cx + r, cy + r - seg))
            painter.drawEllipse(QPointF(cx, cy), 1.8, 1.8)

        elif it == "lock":
            pen = QPen(fill_color, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawArc(QRectF(cx - 2.8, cy - 5.6, 5.6, 5.6), 0, 180 * 16)
            painter.setBrush(fill_color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(QRectF(cx - 4.4, cy - 1.2, 8.8, 6.4), 1.8, 1.8)

        elif it == "settings":
            pen = QPen(fill_color, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), 3.2, 3.2)
            for k in range(6):
                ang = k * (math.pi / 3.0)
                x1 = cx + math.cos(ang) * 4.4
                y1 = cy + math.sin(ang) * 4.4
                x2 = cx + math.cos(ang) * 6.2
                y2 = cy + math.sin(ang) * 6.2
                painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        elif it == "close_x":
            pen = QPen(fill_color, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            d = 3.2
            painter.drawLine(QPointF(cx - d, cy - d), QPointF(cx + d, cy + d))
            painter.drawLine(QPointF(cx + d, cy - d), QPointF(cx - d, cy + d))

        elif it in ("mic", "mic_mute"):
            pen = QPen(QColor(255, 69, 58) if it == "mic_mute" else fill_color, 1.45, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(cx - 2.3, cy - 5.2, 4.6, 7.2), 2.3, 2.3)
            painter.drawArc(QRectF(cx - 4.4, cy - 2.4, 8.8, 6.8), 180 * 16, 180 * 16)
            painter.drawLine(QPointF(cx, cy + 4.4), QPointF(cx, cy + 6.4))
            painter.drawLine(QPointF(cx - 2.4, cy + 6.4), QPointF(cx + 2.4, cy + 6.4))
            if it == "mic_mute":
                painter.drawLine(QPointF(cx - 5.0, cy + 4.5), QPointF(cx + 5.0, cy - 4.5))

        elif it == "camera":
            pen = QPen(fill_color, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(cx - 6.0, cy - 3.6, 8.2, 7.2), 1.8, 1.8)
            tri = QPainterPath()
            tri.moveTo(cx + 2.4, cy - 1.4)
            tri.lineTo(cx + 6.0, cy - 3.4)
            tri.lineTo(cx + 6.0, cy + 3.4)
            tri.lineTo(cx + 2.4, cy + 1.4)
            tri.closeSubpath()
            painter.drawPath(tri)

        elif it == "mixer":
            pen = QPen(fill_color, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            for idx_x, dot_y in ((-3.8, cy - 2.0), (0.0, cy + 2.2), (3.8, cy - 0.8)):
                painter.drawLine(QPointF(cx + idx_x, cy - 5.2), QPointF(cx + idx_x, cy + 5.2))
                painter.setBrush(QColor(10, 132, 255) if self.is_active else fill_color)
                painter.drawEllipse(QPointF(cx + idx_x, dot_y), 1.8, 1.8)

        elif it == "palette":
            pen = QPen(fill_color, 1.45, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(cx - 5.6, cy - 5.0, 11.2, 10.0), 2.5, 2.5)
            painter.drawLine(QPointF(cx - 3.0, cy - 1.8), QPointF(cx + 3.0, cy - 1.8))
            painter.drawLine(QPointF(cx - 3.0, cy + 1.5), QPointF(cx + 1.2, cy + 1.5))

        elif it == "coffee":
            pen = QPen(QColor(255, 214, 10) if self.is_active else fill_color, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(cx - 4.6, cy - 1.8, 7.6, 6.4), 2.0, 2.0)
            painter.drawArc(QRectF(cx + 2.6, cy - 1.0, 3.4, 3.8), -90 * 16, 180 * 16)
            painter.drawLine(QPointF(cx - 2.4, cy - 5.0), QPointF(cx - 2.4, cy - 3.4))
            painter.drawLine(QPointF(cx + 0.6, cy - 5.4), QPointF(cx + 0.6, cy - 3.4))

        elif it == "eye":
            pen = QPen(fill_color, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            p = QPainterPath()
            p.moveTo(cx - 6.0, cy)
            p.quadTo(cx, cy - 4.8, cx + 6.0, cy)
            p.quadTo(cx, cy + 4.8, cx - 6.0, cy)
            painter.drawPath(p)
            painter.setBrush(fill_color)
            painter.drawEllipse(QPointF(cx, cy), 1.8, 1.8)
