from PyQt6.QtCore import Qt, QPointF, QRectF, pyqtSignal
from PyQt6.QtGui import (
    QPainter, QLinearGradient, QColor, QPen, QPixmap, QPainterPath
)
from PyQt6.QtWidgets import QWidget


def extract_dominant_color(pixmap: QPixmap) -> QColor:
    """
    Mengekstrak warna dominan yang cerah dari cover album secara instan (<0.2ms)
    untuk efek ambient glow & spektrum audio khas macOS / Dynamic Island.
    """
    if not pixmap or pixmap.isNull():
        return QColor(56, 189, 248)  # Default Apple Cyan

    try:
        tiny = pixmap.scaled(8, 8, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
        img = tiny.toImage()
        best_color = QColor(56, 189, 248)
        best_score = -1.0

        for y in range(img.height()):
            for x in range(img.width()):
                c = img.pixelColor(x, y)
                h, s, v, _ = c.getHsv()
                if h < 0:
                    continue
                # Prioritaskan warna jenuh dan terang agar glow terlihat mewah di latar hitam OLED
                score = (s / 255.0) * 1.4 + (v / 255.0) * 0.8
                if v < 55:
                    score *= 0.2
                if score > best_score:
                    best_score = score
                    best_color = c

        h, s, v, _ = best_color.getHsv()
        if h >= 0:
            # Pastikan warna aksen tetap terang & elegan di atas latar OLED hitam
            return QColor.fromHsv(h, max(120, min(235, s)), max(195, min(255, v)))
    except Exception:
        pass
    return QColor(56, 189, 248)


class AppleAlbumArtWidget(QWidget):
    """
    Cover Art Squircle Retina 2x khas macOS Sonoma / Apple Music:
    - Squircle dengan corner radius adaptif & border kaca 1px
    - Ekstraksi warna dominan otomatis untuk ambient glow Notch
    - Efek kilau halus & fallback artistik saat tanpa koneksi
    """
    accent_color_changed = pyqtSignal(QColor)

    def __init__(self, parent=None, size: int = 58, corner_radius: float = 10.0):
        super().__init__(parent)
        self._corner_radius = corner_radius
        self.setFixedSize(size, size)
        self.pixmap = None
        self.title_seed = "Paper Sky"
        self.dominant_color = QColor(56, 189, 248)
        self._is_playing = False

    def set_playing(self, playing: bool):
        if self._is_playing != playing:
            self._is_playing = playing
            self.update()

    def set_artwork(self, img_bytes: bytes, title: str = ""):
        if title:
            self.title_seed = title
        if img_bytes:
            raw_pix = QPixmap()
            if raw_pix.loadFromData(img_bytes):
                self.dominant_color = extract_dominant_color(raw_pix)
                # Render pada resolusi 2x Retina agar tajam pada layar HiDPI (150%/200%)
                target_px = max(64, self.width() * 2)
                scaled = raw_pix.scaled(
                    target_px, target_px,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation
                )
                scaled.setDevicePixelRatio(2.0)
                self.pixmap = scaled
            else:
                self.pixmap = None
                self.dominant_color = QColor(56, 189, 248)
        else:
            self.pixmap = None
            self.dominant_color = QColor(56, 189, 248)

        self.accent_color_changed.emit(self.dominant_color)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        w = float(self.width())
        h = float(self.height())
        r = min(self._corner_radius, w * 0.25)
        rect = QRectF(0.0, 0.0, w, h)

        path = QPainterPath()
        path.addRoundedRect(rect, r, r)

        painter.save()
        painter.setClipPath(path)

        if self.pixmap and not self.pixmap.isNull():
            # Crop terpusat agar cover non-persegi tetap proporsional
            pw = self.pixmap.width() / self.pixmap.devicePixelRatio()
            ph = self.pixmap.height() / self.pixmap.devicePixelRatio()
            dx = (w - pw) / 2.0
            dy = (h - ph) / 2.0
            painter.drawPixmap(QPointF(dx, dy), self.pixmap)
        else:
            # Fallback Apple Music Vinyl/Gradient minimalis
            grad = QLinearGradient(0.0, 0.0, w, h)
            grad.setColorAt(0.0, QColor(42, 48, 66))
            grad.setColorAt(1.0, QColor(20, 24, 36))
            painter.fillRect(rect, grad)

            # Simbol not balok minimalis ala Apple Music
            cx, cy = w / 2.0, h / 2.0
            scale = w / 58.0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 190))
            painter.drawEllipse(QPointF(cx - 7 * scale, cy + 8 * scale), 5.0 * scale, 3.8 * scale)
            painter.drawEllipse(QPointF(cx + 6 * scale, cy + 5 * scale), 5.0 * scale, 3.8 * scale)
            pen = QPen(QColor(255, 255, 255, 190), max(1.5, 2.6 * scale))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(QPointF(cx - 2.5 * scale, cy + 7 * scale), QPointF(cx - 2.5 * scale, cy - 10 * scale))
            painter.drawLine(QPointF(cx + 10.5 * scale, cy + 4 * scale), QPointF(cx + 10.5 * scale, cy - 13 * scale))
            painter.drawLine(QPointF(cx - 2.5 * scale, cy - 10 * scale), QPointF(cx + 10.5 * scale, cy - 13 * scale))

        # Kilau cahaya diagonal kaca (macOS glass sheen)
        sheen = QLinearGradient(0.0, 0.0, w * 0.65, h * 0.65)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 34))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillPath(path, sheen)

        painter.restore()

        # Border 1px transparan
        painter.setPen(QPen(QColor(255, 255, 255, 36), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
