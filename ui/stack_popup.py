"""
Geds N&D (Notch & Dock) — Downloads Stack Popup
===============================================
Flyout Stack Folder ala macOS Dock saat mengklik ikon Downloads:
- Menampilkan 12 file terbaru di folder Unduhan (~/Downloads) lengkap dengan ikon OS tajam.
- Klik tunggal untuk langsung membuka file.
- Mendukung Drag-Out langsung dari Stack ke WhatsApp, Browser, VS Code, atau folder lain!
- Tombol cepat "Buka di Explorer →" di bagian bawah.
"""

import os
import time

from PyQt6.QtCore import (
    Qt, QPoint, QRectF, QSize, QFileInfo, QUrl, QMimeData
)
from PyQt6.QtGui import QColor, QFont, QCursor, QKeyEvent, QDrag, QIcon, QPainter
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QFrame, QFileIconProvider
)

from core.config import FONT_FAMILY, UI_FONT, get_theme
from core.i18n import tr
from widgets.macos_components import paint_layered_shadow


def _fmt_size(num_bytes: int) -> str:
    val = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024.0 or unit == "GB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return "0 B"


class _DraggableFileList(QListWidget):
    """QListWidget yang mendukung seret-keluar (Drag-Out) file langsung ke aplikasi lain."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._drag_start: QPoint | None = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_start is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            if (event.pos() - self._drag_start).manhattanLength() >= QApplication.startDragDistance():
                item = self.itemAt(self._drag_start)
                self._drag_start = None
                if item:
                    fpath = item.data(Qt.ItemDataRole.UserRole)
                    if fpath and os.path.exists(fpath):
                        drag = QDrag(self)
                        mime = QMimeData()
                        mime.setUrls([QUrl.fromLocalFile(fpath)])
                        drag.setMimeData(mime)
                        drag.exec(Qt.DropAction.CopyAction)
                        return
        super().mouseMoveEvent(event)


class DownloadsStackPopup(QWidget):
    """Popup Stack Folder Downloads bergaya macOS Sequoia."""

    def __init__(self, theme_key: str = "dark_glass", parent=None):
        super().__init__(parent)
        self.theme_key = theme_key
        self._opened_time = 0.0
        self.downloads_dir = os.path.expanduser(r"~\Downloads")
        self.icon_provider = QFileIconProvider()

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(344, 386)

        self._init_ui()
        self.apply_theme(theme_key)

    def _init_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)

        self.card = QFrame(self)
        self.card.setObjectName("stackCard")

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(12, 12, 12, 10)
        lay.setSpacing(8)

        # Header
        hdr = QHBoxLayout()
        hdr.setContentsMargins(4, 0, 4, 0)
        self.lbl_title = QLabel(tr("stack_title"))
        self.lbl_title.setFont(QFont(UI_FONT, 10, QFont.Weight.Bold))
        self.lbl_count = QLabel("")
        self.lbl_count.setFont(QFont(UI_FONT, 8))
        hdr.addWidget(self.lbl_title)
        hdr.addStretch()
        hdr.addWidget(self.lbl_count)
        lay.addLayout(hdr)

        # List File Terbaru
        self.file_list = _DraggableFileList(self)
        self.file_list.setIconSize(QSize(26, 26))
        self.file_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.file_list.itemClicked.connect(self._on_file_clicked)
        lay.addWidget(self.file_list, stretch=1)

        # Footer "Buka di Explorer"
        self.btn_open_folder = QPushButton(tr("stack_open"))
        self.btn_open_folder.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_open_folder.setFixedHeight(30)
        self.btn_open_folder.clicked.connect(self._open_downloads_folder)
        lay.addWidget(self.btn_open_folder)

        root.addWidget(self.card)

    def apply_language(self):
        self.lbl_title.setText(tr("stack_title"))
        self.btn_open_folder.setText(tr("stack_open"))

    def apply_theme(self, theme_key: str):
        self.theme_key = theme_key
        th = get_theme(theme_key)
        is_light = (theme_key == "light_glass")

        self.card.setStyleSheet(f"""
            #stackCard {{
                background-color: {th['panel_bg']};
                border: 1px solid {th['panel_border']};
                border-radius: 18px;
            }}
        """)
        self.lbl_title.setStyleSheet(f"color: {th['panel_text']}; font-family: {FONT_FAMILY}; background: transparent;")
        self.lbl_count.setStyleSheet(f"color: {th['panel_subtext']}; font-family: {FONT_FAMILY}; background: transparent;")

        hover_bg = "rgba(0,0,0,0.08)" if is_light else "rgba(255,255,255,0.10)"
        self.file_list.setStyleSheet(f"""
            QListWidget {{
                background: transparent;
                border: none;
                color: {th['panel_text']};
                font-family: {FONT_FAMILY};
                outline: none;
            }}
            QListWidget::item {{
                padding: 6px 8px;
                border-radius: 8px;
                margin-bottom: 2px;
                font-size: 11px;
                font-weight: 500;
            }}
            QListWidget::item:hover {{
                background-color: {hover_bg};
            }}
            QListWidget::item:selected {{
                background-color: {th['accent']};
                color: #FFFFFF;
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 4px;
            }}
            QScrollBar::handle:vertical {{
                background: rgba(128, 128, 128, 0.35);
                border-radius: 2px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        """)

        self.btn_open_folder.setStyleSheet(f"""
            QPushButton {{
                background-color: {th['panel_card']};
                border: 1px solid {th['panel_border']};
                border-radius: 9px;
                color: {th['panel_text']};
                font-family: {FONT_FAMILY};
                font-size: 11px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: {th['accent']};
                border-color: {th['accent']};
                color: #FFFFFF;
            }}
        """)

    def refresh_files(self):
        self.file_list.clear()
        if not os.path.isdir(self.downloads_dir):
            self.lbl_count.setText(tr("stack_missing"))
            return

        entries = []
        try:
            with os.scandir(self.downloads_dir) as it:
                for entry in it:
                    if entry.name.startswith(".") or entry.name.lower() == "desktop.ini":
                        continue
                    try:
                        st = entry.stat()
                        entries.append((st.st_mtime, entry.name, entry.path, st.st_size, entry.is_dir()))
                    except Exception:
                        pass
        except Exception:
            pass

        entries.sort(key=lambda x: x[0], reverse=True)
        top_entries = entries[:14]
        self.lbl_count.setText(tr("stack_items", n=len(entries)))

        if not top_entries:
            empty_item = QListWidgetItem(tr("stack_empty"))
            empty_item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.file_list.addItem(empty_item)
            return

        for _, name, path, size_b, is_dir in top_entries:
            # Potong nama file dengan aman (maks 22 karakter) agar ukuran file (KB/MB) selalu utuh terbaca
            short = name if len(name) <= 22 else name[:19] + "..."
            meta = tr("spot_folder") if is_dir else _fmt_size(size_b)
            item = QListWidgetItem(f"{short}  ·  {meta}")
            item.setToolTip(tr("stack_item_tip", name=name))
            item.setData(Qt.ItemDataRole.UserRole, path)
            try:
                pix = self.icon_provider.icon(QFileInfo(path)).pixmap(48, 48)
                if not pix.isNull():
                    item.setIcon(QIcon(pix))
            except Exception:
                pass
            self.file_list.addItem(item)

    def toggle_at(self, anchor_global: QPoint, screen_geom):
        if self.isVisible():
            self.hide()
            return
        self.refresh_files()

        x = anchor_global.x() - self.width() // 2
        y = anchor_global.y() - self.height() - 10
        x = max(screen_geom.x() + 10, min(screen_geom.x() + screen_geom.width() - self.width() - 10, x))
        y = max(screen_geom.y() + 10, y)
        self.move(x, y)

        self._opened_time = time.time()
        self.show()
        self.raise_()
        self.activateWindow()

    def _on_file_clicked(self, item: QListWidgetItem):
        fpath = item.data(Qt.ItemDataRole.UserRole)
        if fpath and os.path.exists(fpath):
            self.hide()
            try:
                os.startfile(fpath)
            except Exception:
                pass

    def _open_downloads_folder(self):
        self.hide()
        try:
            os.startfile(self.downloads_dir)
        except Exception:
            pass

    def paintEvent(self, event):
        p = QPainter(self)
        paint_layered_shadow(p, QRectF(self.card.geometry()), radius=18.0, spread=12, max_alpha=44)
        super().paintEvent(event)

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(event)

    def changeEvent(self, event):
        if event.type() == event.Type.ActivationChange and not self.isActiveWindow():
            if (time.time() - self._opened_time) > 0.35:
                self.hide()
        super().changeEvent(event)
