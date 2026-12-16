"""
Komponen UI Autentik macOS Sequoia untuk Notch & Control Center
===============================================================
- MacCapsuleSlider: Slider kapsul putih kaca khas macOS Control Center (Volume / Brightness).
- MacCalendarWidget: Kalender bulanan kompak dengan highlight merah Apple (#FF453A).
- AirDropShelfWidget: File Shelf / Drop Tray ala BoringNotch (drag-in & drag-out file antar aplikasi!).
"""

import os
import math
import time
import zipfile
import calendar
from datetime import date

from PyQt6.QtCore import (
    Qt, QRectF, QPointF, QPoint, QUrl, QMimeData, QFileInfo, pyqtSignal
)
from PyQt6.QtGui import (
    QPainter, QColor, QPainterPath, QPen, QFont, QCursor, QDrag, QPixmap,
    QImage, QAction, QPdfWriter, QPageSize
)
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFileIconProvider, QScrollArea,
    QFrame, QPushButton, QApplication, QMenu
)

from core.config import FONT_FAMILY, UI_FONT
from core.i18n import tr, get_app_language
from widgets.icon_buttons import MediaIconButton


class MacCapsuleSlider(QWidget):
    """
    Slider kapsul autentik macOS Sonoma/Sequoia Control Center:
    - Tinggi 24px penuh, track kaca gelap transparan, isi kapsul putih bersih.
    - Ikon tertanam di sisi kiri (Volume / Sun) yang warnanya otomatis menyesuaikan kontras.
    - Mendukung klik & seret mulus serta klik ikon untuk mute/toggle.
    """
    value_changed = pyqtSignal(int)
    icon_clicked = pyqtSignal()

    def __init__(self, icon_type: str = "volume", value: int = 50, parent=None, compact: bool = False):
        super().__init__(parent)
        self.icon_type = icon_type  # 'volume', 'brightness'
        self._value = max(0, min(100, int(value)))
        self._muted = False
        self._dragging = False
        self._hovered = False
        self._enabled_hw = True
        self.setFixedHeight(20 if compact else 24)
        self.setMinimumWidth(110)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

    def set_value(self, val: int, muted: bool = False):
        if self._dragging:
            return
        v = max(0, min(100, int(val)))
        if v != self._value or muted != self._muted:
            self._value = v
            self._muted = muted
            self.update()

    def set_hw_supported(self, supported: bool):
        self._enabled_hw = supported
        self.setEnabled(supported)
        self.update()

    def _val_from_x(self, x: float) -> int:
        w = max(1.0, float(self.width()))
        h = float(self.height())
        # Sedikit padding agar 0% dan 100% mudah dicapai
        eff_x = max(0.0, min(w - h * 0.4, x - h * 0.2))
        ratio = eff_x / max(1.0, w - h * 0.4)
        return max(0, min(100, int(round(ratio * 100.0))))

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if not self._enabled_hw:
            return
        if event.button() == Qt.MouseButton.LeftButton:
            pos_x = event.position().x()
            # Klik tepat pada area ikon kiri (<= height) jika tipe volume -> toggle mute cepat
            if self.icon_type == "volume" and pos_x <= (self.height() + 2) and self._value > 0:
                self.icon_clicked.emit()
                event.accept()
                return
            self._dragging = True
            self._muted = False
            self._value = self._val_from_x(pos_x)
            self.update()
            self.value_changed.emit(self._value)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and self._enabled_hw:
            new_v = self._val_from_x(event.position().x())
            if new_v != self._value:
                self._value = new_v
                self._muted = False
                self.update()
                self.value_changed.emit(self._value)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        r = h / 2.0
        rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)

        clip_path = QPainterPath()
        clip_path.addRoundedRect(rect, r, r)
        painter.save()
        painter.setClipPath(clip_path)

        # 1. Track Background kaca gelap transparan
        track_alpha = 52 if self._hovered else 38
        painter.fillRect(rect, QColor(255, 255, 255, track_alpha))

        # 2. Fill kapsul putih macOS
        eff_val = 0 if (self._muted or not self._enabled_hw) else self._value
        if eff_val > 0:
            fill_w = max(h, w * (eff_val / 100.0))
            fill_rect = QRectF(0.5, 0.5, min(w - 1.0, fill_w), h - 1.0)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 245))
            painter.drawRoundedRect(fill_rect, r, r)

        # 3. Ikon kontras otomatis di sisi kiri
        icon_on_white = eff_val > 0
        icon_col = QColor(36, 40, 48, 225) if icon_on_white else QColor(255, 255, 255, 190)
        icx = h * 0.52
        icy = h * 0.5

        if self.icon_type == "brightness":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(icon_col)
            painter.drawEllipse(QPointF(icx, icy), 2.6, 2.6)
            pen = QPen(icon_col, 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            for k in range(8):
                ang = k * (math.pi / 4.0)
                painter.drawLine(
                    QPointF(icx + math.cos(ang) * 4.2, icy + math.sin(ang) * 4.2),
                    QPointF(icx + math.cos(ang) * 5.8, icy + math.sin(ang) * 5.8),
                )
        else:
            sp = QPainterPath()
            sp.moveTo(icx - 4.4, icy - 1.8)
            sp.lineTo(icx - 2.2, icy - 1.8)
            sp.lineTo(icx + 0.5, icy - 4.2)
            sp.lineTo(icx + 0.5, icy + 4.2)
            sp.lineTo(icx - 2.2, icy + 1.8)
            sp.lineTo(icx - 4.4, icy + 1.8)
            sp.closeSubpath()
            painter.fillPath(sp, icon_col)

            if self._muted or eff_val == 0:
                painter.setPen(QPen(QColor(255, 69, 58), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(QPointF(icx + 2.0, icy - 2.2), QPointF(icx + 5.2, icy + 2.2))
                painter.drawLine(QPointF(icx + 5.2, icy - 2.2), QPointF(icx + 2.0, icy + 2.2))
            else:
                painter.setPen(QPen(icon_col, 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawArc(QRectF(icx - 0.3, icy - 2.6, 3.8, 5.2), -55 * 16, 110 * 16)
                if eff_val >= 45:
                    painter.drawArc(QRectF(icx + 0.8, icy - 4.2, 5.4, 8.4), -55 * 16, 110 * 16)

        painter.restore()

        # Border kaca 1px
        painter.setPen(QPen(QColor(255, 255, 255, 34), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, r, r)


class MacCalendarWidget(QWidget):
    """Kalender bulanan kompak bergaya macOS Sonoma Widget (highlight merah Apple)."""

    MONTH_NAMES_BY_LANG = {
        "id": ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"],
        "en": ["", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
        "ja": ["", "1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"],
    }
    WEEKDAYS_BY_LANG = {
        "id": ("Sn", "Sl", "Rb", "Km", "Jm", "Sb", "Mg"),
        "en": ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"),
        "ja": ("月", "火", "水", "木", "金", "土", "日"),
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        today = date.today()
        self.view_year = today.year
        self.view_month = today.month
        self.setMinimumSize(196, 140)
        self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))

        self._prev_rect = QRectF()
        self._next_rect = QRectF()
        self._today_rect = QRectF()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            if self._prev_rect.contains(pos):
                self._shift_month(-1)
                event.accept()
                return
            elif self._next_rect.contains(pos):
                self._shift_month(1)
                event.accept()
                return
            elif self._today_rect.contains(pos):
                t = date.today()
                self.view_year, self.view_month = t.year, t.month
                self.update()
                event.accept()
                return
        super().mousePressEvent(event)

    def _shift_month(self, delta: int):
        m = self.view_month + delta
        y = self.view_year
        if m < 1:
            m = 12
            y -= 1
        elif m > 12:
            m = 1
            y += 1
        self.view_month, self.view_year = m, y
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        today = date.today()

        lang = get_app_language()
        months = self.MONTH_NAMES_BY_LANG.get(lang, self.MONTH_NAMES_BY_LANG["en"])
        weekdays = self.WEEKDAYS_BY_LANG.get(lang, self.WEEKDAYS_BY_LANG["en"])

        # Header Bulan & Tahun (kiri) + Navigasi < > (kanan)
        header_h = 22.0
        self._today_rect = QRectF(2, 0, w - 44, header_h)
        painter.setFont(QFont(UI_FONT, 9, QFont.Weight.Bold))
        painter.setPen(QColor(255, 255, 255, 240))
        month_title = f"{self.view_year}年 {months[self.view_month]}" if lang == "ja" else f"{months[self.view_month]} {self.view_year}"
        painter.drawText(self._today_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, month_title)

        self._prev_rect = QRectF(w - 38, 1, 18, 18)
        self._next_rect = QRectF(w - 18, 1, 18, 18)
        pen = QPen(QColor(255, 255, 255, 180), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        # <
        px, py = self._prev_rect.center().x(), self._prev_rect.center().y()
        painter.drawLine(QPointF(px + 2, py - 3.5), QPointF(px - 2, py))
        painter.drawLine(QPointF(px - 2, py), QPointF(px + 2, py + 3.5))
        # >
        nx, ny = self._next_rect.center().x(), self._next_rect.center().y()
        painter.drawLine(QPointF(nx - 2, ny - 3.5), QPointF(nx + 2, ny))
        painter.drawLine(QPointF(nx + 2, ny), QPointF(nx - 2, ny + 3.5))

        # Baris Nama Hari
        col_w = w / 7.0
        day_y = header_h + 2.0
        painter.setFont(QFont(UI_FONT, 7, QFont.Weight.Bold))
        for i, wd in enumerate(weekdays):
            painter.setPen(QColor(255, 95, 86, 210) if i == 6 else QColor(255, 255, 255, 105))
            painter.drawText(QRectF(i * col_w, day_y, col_w, 14), Qt.AlignmentFlag.AlignCenter, wd)

        # Grid Tanggal
        weeks = calendar.monthcalendar(self.view_year, self.view_month)
        grid_top = day_y + 15.0
        row_h = max(15.0, (h - grid_top - 2.0) / max(5, len(weeks)))

        painter.setFont(QFont(UI_FONT, 8, QFont.Weight.Medium))
        for r_idx, week in enumerate(weeks):
            for c_idx, day_num in enumerate(week):
                if day_num == 0:
                    continue
                cell = QRectF(c_idx * col_w, grid_top + r_idx * row_h, col_w, row_h)
                is_today = (
                    day_num == today.day
                    and self.view_month == today.month
                    and self.view_year == today.year
                )
                if is_today:
                    rad = min(col_w, row_h) * 0.44
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(255, 69, 58, 240))  # Apple Calendar Red
                    painter.drawEllipse(cell.center(), rad, rad)
                    painter.setPen(QColor(255, 255, 255))
                    painter.setFont(QFont(UI_FONT, 8, QFont.Weight.Bold))
                    painter.drawText(cell, Qt.AlignmentFlag.AlignCenter, str(day_num))
                    painter.setFont(QFont(UI_FONT, 8, QFont.Weight.Medium))
                else:
                    painter.setPen(QColor(255, 255, 255, 165 if c_idx == 6 else 220))
                    painter.drawText(cell, Qt.AlignmentFlag.AlignCenter, str(day_num))


class _ShelfFileChip(QFrame):
    """Chip file yang dapat diklik, dikonversi (PNG/JPG/WEBP/PDF), di-zip/unzip, atau DISERET KELUAR!"""
    remove_requested = pyqtSignal(str)
    stage_generated_file = pyqtSignal(str)
    pin_image_requested = pyqtSignal(str)
    island_notice = pyqtSignal(str, str)

    IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".ico", ".tiff"}

    def __init__(self, file_path: str, icon_pix: QPixmap, parent=None):
        super().__init__(parent)
        self.file_path = file_path
        self._drag_start: QPoint | None = None
        self.setFixedSize(96, 88)
        self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
        self.setStyleSheet("""
            _ShelfFileChip {
                background-color: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 12px;
            }
            _ShelfFileChip:hover {
                background-color: rgba(255, 255, 255, 0.14);
                border-color: rgba(255, 255, 255, 0.28);
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 5, 6, 5)
        layout.setSpacing(4)

        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(0, 0, 0, 0)
        ext = os.path.splitext(file_path)[1].lstrip(".").upper()[:4] or "DIR"
        badge = QLabel(ext)
        badge.setFont(QFont(UI_FONT, 6, QFont.Weight.Bold))
        badge.setStyleSheet("color: rgba(255,255,255,0.55); background: rgba(255,255,255,0.08); border-radius: 4px; padding: 1px 4px; border: none;")
        top_bar.addWidget(badge)
        top_bar.addStretch()
        btn_del = MediaIconButton("close_x", size=14, parent=self)
        btn_del.setToolTip(tr("shelf_remove_tip"))
        btn_del.clicked.connect(lambda: self.remove_requested.emit(self.file_path))
        top_bar.addWidget(btn_del)
        layout.addLayout(top_bar)

        icon_lbl = QLabel()
        icon_lbl.setFixedSize(34, 34)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if os.path.splitext(file_path)[1].lower() in self.IMAGE_EXTS:
            thumb = QPixmap(file_path)
            if not thumb.isNull():
                icon_pix = thumb
        if icon_pix and not icon_pix.isNull():
            icon_lbl.setPixmap(icon_pix.scaled(34, 34, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        layout.addWidget(icon_lbl, alignment=Qt.AlignmentFlag.AlignCenter)

        base = os.path.basename(file_path)
        short = base if len(base) <= 13 else base[:10] + "..."
        name_lbl = QLabel(short)
        name_lbl.setToolTip(tr("shelf_chip_tip", path=file_path))
        name_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name_lbl.setFont(QFont(UI_FONT, 7, QFont.Weight.Medium))
        name_lbl.setStyleSheet(f"color: rgba(255, 255, 255, 0.88); font-family: {FONT_FAMILY}; background: transparent; border: none;")
        layout.addWidget(name_lbl)

    def contextMenuEvent(self, event):
        ext = os.path.splitext(self.file_path)[1].lower()
        menu = QMenu(self)
        menu.setStyleSheet(f"""
            QMenu {{ background-color: #141720; color: #FFFFFF; border: 1px solid rgba(255,255,255,0.16); border-radius: 10px; padding: 5px; font-family: {FONT_FAMILY}; font-size: 11px; }}
            QMenu::item {{ padding: 5px 14px; border-radius: 6px; }}
            QMenu::item:selected {{ background-color: #0A84FF; }}
        """)
        act_open = QAction(tr("shelf_open_file"), self)
        act_open.triggered.connect(lambda: os.startfile(self.file_path))
        menu.addAction(act_open)

        if ext in self.IMAGE_EXTS:
            act_pin = QAction(tr("shelf_pin_float"), self)
            act_pin.triggered.connect(lambda: self.pin_image_requested.emit(self.file_path))
            menu.addAction(act_pin)

            conv_menu = menu.addMenu(tr("shelf_convert_menu"))
            conv_menu.setStyleSheet(menu.styleSheet())
            for fmt in ("PNG", "JPG", "WEBP", "BMP", "ICO", "PDF"):
                act_f = QAction(tr("shelf_save_as", ext=fmt.lower()), self)
                act_f.triggered.connect(lambda checked=False, f=fmt: self._convert_image(f))
                conv_menu.addAction(act_f)

        if ext == ".zip":
            act_unzip = QAction(tr("shelf_unzip"), self)
            act_unzip.triggered.connect(self._unzip_file)
            menu.addAction(act_unzip)
        else:
            act_zip = QAction(tr("shelf_zip"), self)
            act_zip.triggered.connect(self._zip_single)
            menu.addAction(act_zip)

        menu.addSeparator()
        act_rem = QAction(tr("shelf_remove_tip"), self)
        act_rem.triggered.connect(lambda: self.remove_requested.emit(self.file_path))
        menu.addAction(act_rem)
        menu.exec(event.globalPos())

    def _convert_image(self, target_fmt: str):
        img = QImage(self.file_path)
        if img.isNull():
            return
        stem = os.path.splitext(self.file_path)[0]
        out_ext = target_fmt.lower()
        out_path = f"{stem}_converted.{out_ext}"
        counter = 1
        while os.path.exists(out_path):
            out_path = f"{stem}_converted_{counter}.{out_ext}"
            counter += 1

        if out_ext == "pdf":
            writer = QPdfWriter(out_path)
            writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
            p = QPainter(writer)
            pg = p.viewport()
            scaled = img.scaled(pg.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            x = (pg.width() - scaled.width()) // 2
            y = (pg.height() - scaled.height()) // 2
            p.drawImage(x, y, scaled)
            p.end()
            ok = os.path.exists(out_path)
        else:
            fmt_arg = "JPEG" if out_ext == "jpg" else target_fmt
            ok = img.save(out_path, fmt_arg, 92)

        if ok:
            self.stage_generated_file.emit(out_path)
            self.island_notice.emit("Konversi Selesai", os.path.basename(out_path))

    def _zip_single(self):
        out_zip = f"{self.file_path}.zip"
        try:
            with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                if os.path.isdir(self.file_path):
                    base_dir = os.path.dirname(self.file_path)
                    for root, _, files in os.walk(self.file_path):
                        for fn in files:
                            fp = os.path.join(root, fn)
                            zf.write(fp, os.path.relpath(fp, base_dir))
                else:
                    zf.write(self.file_path, os.path.basename(self.file_path))
            self.stage_generated_file.emit(out_zip)
            self.island_notice.emit("Arsip Dibuat", os.path.basename(out_zip))
        except Exception:
            pass

    def _unzip_file(self):
        dest = os.path.splitext(self.file_path)[0]
        os.makedirs(dest, exist_ok=True)
        try:
            with zipfile.ZipFile(self.file_path, "r") as zf:
                zf.extractall(dest)
            self.stage_generated_file.emit(dest)
            self.island_notice.emit("Diekstrak", os.path.basename(dest))
        except Exception:
            pass

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_start is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            if (event.pos() - self._drag_start).manhattanLength() >= QApplication.startDragDistance():
                self._drag_start = None
                if os.path.exists(self.file_path):
                    drag = QDrag(self)
                    mime = QMimeData()
                    mime.setUrls([QUrl.fromLocalFile(self.file_path)])
                    drag.setMimeData(mime)
                    drag.exec(Qt.DropAction.CopyAction | Qt.DropAction.MoveAction)
                return
        super().mouseMoveEvent(event)

    def mouseDoubleClickEvent(self, event):
        if os.path.exists(self.file_path):
            try:
                os.startfile(self.file_path)
            except Exception:
                pass
        super().mouseDoubleClickEvent(event)


class AirDropShelfWidget(QWidget):
    """
    File & Screenshot Drop Shelf Super Lengkap ala MacBook Notchy:
    - Seret file masuk & keluar antar aplikasi (persisten antar restart!).
    - Klik kanan gambar -> Konversi Offline (PNG/JPG/WEBP/ICO/PDF) + Pin Float.
    - Tombol cepat: Capture Layar, Eyedropper Warna, & Zip Semua File di Shelf!
    """
    files_changed = pyqtSignal(int)
    capture_requested = pyqtSignal()
    eyedropper_requested = pyqtSignal()
    pin_image_requested = pyqtSignal(str)
    island_notice = pyqtSignal(str, str)

    def __init__(self, initial_files: list[str] | None = None, parent=None):
        super().__init__(parent)
        self.staged_files: list[str] = [p for p in (initial_files or []) if p and os.path.exists(p)]
        self.icon_provider = QFileIconProvider()
        self.setAcceptDrops(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(4, 2, 4, 2)
        root.setSpacing(6)

        # Header + Tombol Aksi Cepat (Capture, Eyedropper, Zip All, Bersihkan)
        hdr = QHBoxLayout()
        hdr.setContentsMargins(2, 0, 2, 0)
        hdr.setSpacing(5)
        self.lbl_title = QLabel(tr("shelf_header"))
        self.lbl_title.setFont(QFont(UI_FONT, 8, QFont.Weight.Medium))
        self.lbl_title.setStyleSheet(f"color: rgba(255, 255, 255, 0.62); font-family: {FONT_FAMILY};")
        hdr.addWidget(self.lbl_title)
        hdr.addStretch()

        pill_ss = f"""
            QPushButton {{
                background: rgba(255, 255, 255, 0.10);
                color: rgba(255, 255, 255, 0.86);
                border: none; border-radius: 6px; padding: 0 8px;
                font-size: 10px; font-weight: 600; font-family: {FONT_FAMILY};
            }}
            QPushButton:hover {{ background: rgba(10, 132, 255, 0.78); color: #FFFFFF; }}
        """
        self.btn_capture = QPushButton(tr("btn_capture"))
        self.btn_capture.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_capture.setFixedHeight(20)
        self.btn_capture.setStyleSheet(pill_ss)
        self.btn_capture.setToolTip(tr("shelf_capture_tip"))
        self.btn_capture.clicked.connect(self.capture_requested.emit)
        hdr.addWidget(self.btn_capture)

        self.btn_eyedrop = QPushButton(tr("btn_eyedrop"))
        self.btn_eyedrop.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_eyedrop.setFixedHeight(20)
        self.btn_eyedrop.setStyleSheet(pill_ss)
        self.btn_eyedrop.setToolTip(tr("shelf_eyedrop_tip"))
        self.btn_eyedrop.clicked.connect(self.eyedropper_requested.emit)
        hdr.addWidget(self.btn_eyedrop)

        self.btn_zip_all = QPushButton(tr("btn_zip_all"))
        self.btn_zip_all.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_zip_all.setFixedHeight(20)
        self.btn_zip_all.setStyleSheet(pill_ss)
        self.btn_zip_all.clicked.connect(self.zip_all_files)
        self.btn_zip_all.hide()
        hdr.addWidget(self.btn_zip_all)

        self.btn_clear = QPushButton(tr("btn_clear"))
        self.btn_clear.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_clear.setFixedHeight(20)
        self.btn_clear.setStyleSheet(f"""
            QPushButton {{
                background: rgba(255, 255, 255, 0.10);
                color: rgba(255, 255, 255, 0.80);
                border: none; border-radius: 6px; padding: 0 8px;
                font-size: 10px; font-family: {FONT_FAMILY};
            }}
            QPushButton:hover {{ background: rgba(255, 69, 58, 0.65); color: #FFFFFF; }}
        """)
        self.btn_clear.clicked.connect(self.clear_files)
        self.btn_clear.hide()
        hdr.addWidget(self.btn_clear)
        root.addLayout(hdr)

        # Area Dropzone / Horizontal Scroll Chips
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollBar:horizontal { background: transparent; height: 4px; }
            QScrollBar::handle:horizontal { background: rgba(255, 255, 255, 0.25); border-radius: 2px; }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
        """)

        self.shelf_body = QWidget()
        self.shelf_body.setStyleSheet("background: transparent;")
        self.shelf_layout = QHBoxLayout(self.shelf_body)
        self.shelf_layout.setContentsMargins(2, 2, 2, 2)
        self.shelf_layout.setSpacing(8)

        self.empty_placeholder = QLabel(tr("shelf_empty"))
        self.empty_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_placeholder.setFont(QFont(UI_FONT, 8))
        self.empty_placeholder.setStyleSheet(f"""
            color: rgba(255, 255, 255, 0.48);
            border: 1.5px dashed rgba(255, 255, 255, 0.20);
            border-radius: 12px;
            background-color: rgba(255, 255, 255, 0.03);
            padding: 14px;
            font-family: {FONT_FAMILY};
        """)
        self.shelf_layout.addWidget(self.empty_placeholder, stretch=1)

        self.scroll.setWidget(self.shelf_body)
        root.addWidget(self.scroll, stretch=1)
        if self.staged_files:
            self._rebuild_chips()

    def apply_language(self):
        self.btn_capture.setText(tr("btn_capture"))
        self.btn_capture.setToolTip(tr("shelf_capture_tip"))
        self.btn_eyedrop.setText(tr("btn_eyedrop"))
        self.btn_eyedrop.setToolTip(tr("shelf_eyedrop_tip"))
        self.btn_zip_all.setText(tr("btn_zip_all"))
        self.btn_clear.setText(tr("btn_clear"))
        self.empty_placeholder.setText(tr("shelf_empty"))
        if not self.staged_files:
            self.lbl_title.setText(tr("shelf_header"))
        else:
            self.lbl_title.setText(tr("shelf_count", n=len(self.staged_files)))
            self._rebuild_chips()

    def zip_all_files(self):
        if not self.staged_files:
            return
        first_dir = os.path.dirname(self.staged_files[0])
        out_zip = os.path.join(first_dir, f"GedsND_Bundle_{int(time.time())}.zip")
        try:
            with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                for p in self.staged_files:
                    if os.path.isfile(p):
                        zf.write(p, os.path.basename(p))
            self.add_files([out_zip])
            self.island_notice.emit("Zip Selesai", os.path.basename(out_zip))
        except Exception:
            pass

    def add_files(self, paths: list[str]):
        added = False
        for p in paths:
            if p and os.path.exists(p) and p not in self.staged_files:
                self.staged_files.append(p)
                added = True
        if added:
            self._rebuild_chips()
            self.files_changed.emit(len(self.staged_files))

    def remove_file(self, path: str):
        if path in self.staged_files:
            self.staged_files.remove(path)
            self._rebuild_chips()
            self.files_changed.emit(len(self.staged_files))

    def clear_files(self):
        self.staged_files.clear()
        self._rebuild_chips()
        self.files_changed.emit(0)

    def _rebuild_chips(self):
        while self.shelf_layout.count():
            it = self.shelf_layout.takeAt(0)
            w = it.widget()
            if w and w is not self.empty_placeholder:
                w.deleteLater()

        if not self.staged_files:
            self.empty_placeholder.show()
            self.shelf_layout.addWidget(self.empty_placeholder, stretch=1)
            self.btn_zip_all.hide()
            self.btn_clear.hide()
            self.lbl_title.setText(tr("shelf_header"))
            return

        self.empty_placeholder.hide()
        self.btn_zip_all.setVisible(len(self.staged_files) >= 1)
        self.btn_clear.show()
        self.lbl_title.setText(tr("shelf_count", n=len(self.staged_files)))

        for fp in self.staged_files:
            pix = self.icon_provider.icon(QFileInfo(fp)).pixmap(64, 64)
            chip = _ShelfFileChip(fp, pix, self.shelf_body)
            chip.remove_requested.connect(self.remove_file)
            chip.stage_generated_file.connect(lambda np: self.add_files([np]))
            chip.pin_image_requested.connect(self.pin_image_requested.emit)
            chip.island_notice.connect(self.island_notice.emit)
            self.shelf_layout.addWidget(chip)
        self.shelf_layout.addStretch()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            self.add_files(paths)
            event.acceptProposedAction()
            return
        super().dropEvent(event)


def paint_layered_shadow(painter: QPainter, card_rect: QRectF, radius: float = 16.0, spread: int = 8, max_alpha: int = 44):
    """Menggambar drop-shadow halus murni di dalam margin jendela WA_TranslucentBackground.
    Menghilangkan error Win32 'UpdateLayeredWindowIndirect failed' dan beban CPU Gaussian blur."""
    if spread <= 0 or card_rect.width() <= 0 or card_rect.height() <= 0:
        return
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    steps = min(5, max(2, spread // 2))
    for i in range(steps, 0, -1):
        frac = i / float(steps)
        grow = frac * spread
        alpha = max(3, int(round(max_alpha * ((1.0 - frac) ** 1.45 + 0.14))))
        painter.setBrush(QColor(0, 0, 0, alpha))
        r = card_rect.adjusted(-grow * 0.72, -grow * 0.45, grow * 0.72, grow)
        painter.drawRoundedRect(r, radius + grow * 0.4, radius + grow * 0.4)
    painter.restore()

