"""
Geds N&D (Notch & Dock) — Living Spotlight Search
=================================================
Antarmuka pencarian cepat autentik macOS Spotlight / Raycast:
- Desain kaca buram dinamis mengikuti tema (Dark Glass / Frosted Light / OLED Black).
- Split View khas macOS: Kolom hasil kiri & Panel Preview Detail kanan.
- Kalkulator Matematika Real-time (ketik '250000 * 12' atau 'sqrt(144)' -> Enter untuk salin!).
- Pembuka URL Web Langsung (ketik 'youtube.com' atau 'github.com').
- Indeks Asinkron di Background Thread: startup instan (<20ms) bahkan di laptop HDD!
- 100% fitur Windows Search: Aplikasi, Pengaturan (ms-settings), Alat Admin, Folder, Daya, Web.
"""

import os
import time
import subprocess
import webbrowser
import ctypes

from PyQt6.QtCore import (
    Qt, QRectF, QPointF, QFileInfo, QSize, pyqtSignal
)
from PyQt6.QtGui import (
    QColor, QPainter, QFont, QLinearGradient,
    QPen, QPixmap, QKeyEvent, QIcon
)
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
    QListWidget, QListWidgetItem, QLabel, QFileIconProvider, QFrame
)

from core.config import FONT_FAMILY, UI_FONT, IS_WINDOWS, get_theme
from widgets.macos_components import paint_layered_shadow
from core.system_api import (
    APP_CATALOG,
    try_evaluate_math,
    URL_PATTERN,
    execute_system_action,
    WindowManagerWin32,
    score_search_match,
    launch_catalog_item,
    detect_terminal_shell_from_path,
)
from core.i18n import tr

# ctypes masih dipakai secara lokal oleh Windows API bila dibutuhkan



class SpotlightResultItem(QListWidgetItem):
    """Item khusus dalam list hasil Spotlight macOS."""
    def __init__(self, data: dict, icon: QIcon | None = None):
        super().__init__()
        self.item_data = data
        self.setText(data.get("name", ""))
        if icon:
            self.setIcon(icon)


class LivingSearch(QWidget):
    """Spotlight Search Overlay bergaya macOS Sequoia (Asinkron, Kalkulator Instan, Multi-Tema)."""

    terminal_requested = pyqtSignal(str)

    def __init__(self, theme_key: str = "dark_glass", parent=None):
        super().__init__(parent)
        self.theme_key = theme_key
        self._opened_time = 0.0

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.icon_provider = QFileIconProvider()
        self._icon_cache: dict[str, QPixmap] = {}
        self._win_manager = WindowManagerWin32()
        self._running_windows: list[dict] = []

        self.setFixedSize(712, 464)

        self._setup_ui()
        self.apply_theme(theme_key)
        APP_CATALOG.ensure_indexed_async()

    def _setup_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(16, 16, 16, 16)
        root_layout.setSpacing(0)

        self.container = QFrame(self)
        self.container.setObjectName("spotlightContainer")

        container_layout = QVBoxLayout(self.container)
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(0)

        # 1. Search Bar Header
        header_frame = QFrame()
        header_frame.setFixedHeight(56)
        header_frame.setStyleSheet("background: transparent;")
        header_layout = QHBoxLayout(header_frame)
        header_layout.setContentsMargins(18, 0, 18, 0)
        header_layout.setSpacing(12)

        self.glass_label = QLabel()
        self.glass_label.setFixedSize(22, 22)
        header_layout.addWidget(self.glass_label)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(tr("spotlight_placeholder"))
        self.search_input.textChanged.connect(self._on_search_text_changed)
        self.search_input.returnPressed.connect(self._launch_current_item)
        header_layout.addWidget(self.search_input, stretch=1)

        self.esc_badge = QLabel("esc")
        self.esc_badge.setFixedHeight(24)
        self.esc_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.esc_badge.setFont(QFont(UI_FONT, 9, QFont.Weight.Medium))
        header_layout.addWidget(self.esc_badge, alignment=Qt.AlignmentFlag.AlignVCenter)

        container_layout.addWidget(header_frame)

        self.divider_h1 = QFrame()
        self.divider_h1.setFixedHeight(1)
        container_layout.addWidget(self.divider_h1)

        # 2. Split View (Kiri: List Hasil, Kanan: Preview Panel)
        content_frame = QFrame()
        content_frame.setStyleSheet("background: transparent;")
        content_layout = QHBoxLayout(content_frame)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        left_box = QFrame()
        left_layout = QVBoxLayout(left_box)
        left_layout.setContentsMargins(8, 8, 8, 8)
        left_layout.setSpacing(0)

        self.results_list = QListWidget()
        self.results_list.setIconSize(QSize(26, 26))
        self.results_list.setUniformItemSizes(True)
        self.results_list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerItem)
        self.results_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.results_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.results_list.itemActivated.connect(self._on_item_activated)
        self.results_list.currentItemChanged.connect(self._on_item_selected_changed)
        left_layout.addWidget(self.results_list)
        content_layout.addWidget(left_box, stretch=3)

        self.divider_v = QFrame()
        self.divider_v.setFixedWidth(1)
        content_layout.addWidget(self.divider_v)

        # Sisi Kanan: Preview Panel
        self.preview_panel = QFrame()
        preview_layout = QVBoxLayout(self.preview_panel)
        preview_layout.setContentsMargins(20, 24, 20, 20)
        preview_layout.setSpacing(10)
        preview_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)

        self.preview_icon = QLabel()
        self.preview_icon.setFixedSize(64, 64)
        self.preview_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_icon.setStyleSheet("background: transparent; border: none;")
        preview_layout.addWidget(self.preview_icon, alignment=Qt.AlignmentFlag.AlignCenter)

        self.preview_title = QLabel("-")
        self.preview_title.setFont(QFont(UI_FONT, 14, QFont.Weight.Bold))
        self.preview_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_title.setWordWrap(True)
        preview_layout.addWidget(self.preview_title)

        self.preview_badge = QLabel(tr("spot_app"))
        self.preview_badge.setFont(QFont(UI_FONT, 9, QFont.Weight.Medium))
        self.preview_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview_layout.addWidget(self.preview_badge, alignment=Qt.AlignmentFlag.AlignCenter)

        self.preview_desc = QLabel("")
        self.preview_desc.setFont(QFont(UI_FONT, 9))
        self.preview_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_desc.setWordWrap(True)
        preview_layout.addWidget(self.preview_desc)

        preview_layout.addStretch()

        self.preview_action_btn = QLabel(tr("spot_enter_open"))
        self.preview_action_btn.setFont(QFont(UI_FONT, 9, QFont.Weight.Bold))
        self.preview_action_btn.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview_layout.addWidget(self.preview_action_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        content_layout.addWidget(self.preview_panel, stretch=2)
        container_layout.addWidget(content_frame, stretch=1)

        # 3. Footer
        self.divider_h2 = QFrame()
        self.divider_h2.setFixedHeight(1)
        container_layout.addWidget(self.divider_h2)

        footer_frame = QFrame()
        footer_frame.setFixedHeight(32)
        footer_frame.setStyleSheet("background: transparent;")
        footer_layout = QHBoxLayout(footer_frame)
        footer_layout.setContentsMargins(18, 0, 18, 0)

        self.results_count_lbl = QLabel("")
        footer_layout.addWidget(self.results_count_lbl)
        footer_layout.addStretch()

        self.nav_hint = QLabel(tr("spotlight_nav"))
        footer_layout.addWidget(self.nav_hint)

        container_layout.addWidget(footer_frame)
        root_layout.addWidget(self.container)

    def apply_theme(self, theme_key: str):
        self.theme_key = theme_key
        th = get_theme(theme_key)
        is_light = (theme_key == "light_glass")

        self.container.setStyleSheet(f"""
            #spotlightContainer {{
                background-color: {th['panel_bg']};
                border: 1px solid {th['panel_border']};
                border-radius: 18px;
            }}
        """)

        self.glass_label.setPixmap(self._draw_search_glass_icon(is_light))

        placeholder_col = "rgba(17, 19, 24, 0.40)" if is_light else "rgba(255, 255, 255, 0.34)"
        self.search_input.setStyleSheet(f"""
            QLineEdit {{
                background: transparent;
                border: none;
                color: {th['panel_text']};
                font-family: {FONT_FAMILY};
                font-size: 16px;
                font-weight: 400;
                selection-background-color: {th['accent']};
            }}
            QLineEdit::placeholder {{ color: {placeholder_col}; }}
        """)

        self.esc_badge.setStyleSheet(f"""
            color: {th['panel_subtext']};
            background-color: {th['panel_card']};
            border: 1px solid {th['panel_border']};
            border-radius: 5px;
            padding: 2px 7px;
            font-family: {FONT_FAMILY};
        """)

        for d in (self.divider_h1, self.divider_h2, self.divider_v):
            d.setStyleSheet(f"background-color: {th['panel_border']};")

        hover_bg = "rgba(0, 0, 0, 0.06)" if is_light else "rgba(255, 255, 255, 0.08)"
        self.results_list.setStyleSheet(f"""
            QListWidget {{
                background: transparent;
                border: none;
                color: {th['panel_text']};
                font-family: {FONT_FAMILY};
                outline: none;
            }}
            QListWidget::item {{
                padding: 8px 12px;
                border-radius: 9px;
                margin: 0px 4px 2px 0px;
                font-size: 13px;
                font-weight: 500;
                color: {th['panel_text']};
            }}
            QListWidget::item:selected {{
                background-color: {th['accent']};
                color: #FFFFFF;
            }}
            QListWidget::item:hover:!selected {{
                background-color: {hover_bg};
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 4px;
                margin: 4px 2px 4px 0;
            }}
            QScrollBar::handle:vertical {{
                background: rgba(128, 128, 128, 0.35);
                border-radius: 2px;
                min-height: 24px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        """)

        prev_bg = "rgba(0, 0, 0, 0.03)" if is_light else "rgba(0, 0, 0, 0.16)"
        self.preview_panel.setStyleSheet(f"background-color: {prev_bg}; border-bottom-right-radius: 17px;")
        self.preview_title.setStyleSheet(f"color: {th['panel_text']}; background: transparent;")
        self.preview_badge.setStyleSheet(f"""
            color: {th['panel_subtext']};
            background-color: {th['panel_card']};
            border-radius: 6px;
            padding: 3px 8px;
            font-family: {FONT_FAMILY};
        """)
        self.preview_desc.setStyleSheet(f"color: {th['panel_subtext']}; background: transparent;")
        self.preview_action_btn.setStyleSheet(f"""
            color: #FFFFFF;
            background-color: {th['accent']};
            border-radius: 7px;
            padding: 6px 16px;
            font-family: {FONT_FAMILY};
        """)
        self.results_count_lbl.setStyleSheet(f"color: {th['panel_subtext']}; font-size: 11px;")
        self.nav_hint.setStyleSheet(f"color: {th['panel_subtext']}; font-size: 11px; font-weight: 500;")

    def _draw_search_glass_icon(self, is_light: bool = False) -> QPixmap:
        pix = QPixmap(44, 44)
        pix.setDevicePixelRatio(2.0)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = QColor(30, 34, 42, 185) if is_light else QColor(255, 255, 255, 175)
        painter.setPen(QPen(col, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(9.5, 9.5), 5.8, 5.8)
        painter.drawLine(QPointF(13.8, 13.8), QPointF(18.8, 18.8))
        painter.end()
        return pix

    def apply_language(self):
        self.search_input.setPlaceholderText(tr("spotlight_placeholder"))
        self.nav_hint.setText(tr("spotlight_nav"))

    # =========================================================================
    # Tampilan & Pencarian Cerdas (Menggunakan Shared APP_CATALOG)
    # =========================================================================

    def show_search(self, target_screen=None):
        screen = target_screen or QApplication.primaryScreen()
        if screen:
            geom = screen.geometry()
            x = geom.x() + (geom.width() - self.width()) // 2
            y = geom.y() + int(geom.height() * 0.17)
            self.move(x, y)

        APP_CATALOG.refresh_if_stale_async()
        self._running_windows = []
        if IS_WINDOWS:
            try:
                running = self._win_manager.scan_running_apps(os.getpid())
                for exe_name, data in running.items():
                    for w in data.get("windows", []):
                        title = w.get("title", "")
                        hwnd = w.get("hwnd", 0)
                        if hwnd and title:
                            self._running_windows.append({
                                "name": title,
                                "path": str(hwnd),
                                "type": "hwnd",
                                "category": tr("spot_running", exe=exe_name),
                                "desc": exe_name,
                            })
            except Exception:
                pass

        self._opened_time = time.time()
        self.search_input.clear()
        default_items = self._running_windows[:4] + APP_CATALOG.get_items()[:10] + APP_CATALOG.get_files(limit=6)
        self._populate_results(default_items[:15])
        self.show()
        self.raise_()
        self.activateWindow()
        self.search_input.setFocus()

    def toggle_search(self, target_screen=None):
        if self.isVisible():
            self.hide()
        else:
            self.show_search(target_screen)

    def _on_search_text_changed(self, text: str):
        raw = text.strip()
        query = raw.lower()
        if not query:
            default_items = self._running_windows[:4] + APP_CATALOG.get_items()[:10] + APP_CATALOG.get_files(limit=6)
            self._populate_results(default_items[:15])
            return

        results = []

        # 0. Perintah Terminal Langsung (> perintah) & Path Lokal Langsung
        if raw.startswith(">") and len(raw) > 1:
            cmd = raw[1:].strip()
            results.append({
                "name": tr("spot_run_cmd", cmd=cmd),
                "path": f"run_cmd:{cmd}",
                "type": "shell",
                "category": "PowerShell",
                "desc": tr("spot_run_cmd_desc"),
            })
        expanded_raw = os.path.expanduser(raw)
        if (":" in expanded_raw or expanded_raw.startswith(("\\\\", "/"))) and os.path.exists(expanded_raw):
            is_d = os.path.isdir(expanded_raw)
            results.append({
                "name": tr("spot_open_path", path=os.path.basename(expanded_raw) or expanded_raw),
                "path": os.path.abspath(expanded_raw),
                "type": "folder" if is_d else "file",
                "category": tr("spot_folder" if is_d else "spot_file"),
                "desc": tr("spot_path_desc") + f"\n{expanded_raw}",
            })

        # 1. Kalkulator Instan macOS Spotlight
        calc_res = try_evaluate_math(raw)
        if calc_res is not None:
            results.append({
                "name": f"= {calc_res}",
                "path": calc_res,
                "type": "calc",
                "category": tr("spot_calc_cat"),
                "desc": tr("spot_calc_desc", raw=raw, res=calc_res),
            })

        # 2. Deteksi URL Web Langsung
        if URL_PATTERN.match(raw):
            url = raw if raw.startswith(("http://", "https://")) else f"https://{raw}"
            results.append({
                "name": tr("spot_open_site", raw=raw),
                "path": url,
                "type": "web",
                "category": tr("spot_web_cat"),
                "desc": url,
            })

        # 3. Jendela Aplikasi yang Sedang Berjalan
        win_matches = []
        for w in self._running_windows:
            sc = score_search_match(raw, w["name"], w["category"], w.get("desc", ""))
            if sc is not None:
                win_matches.append((sc, w))
        win_matches.sort(key=lambda x: x[0])
        results.extend([w for _, w in win_matches[:6]])

        # 4. Pencarian Cerdas Terpadu (Semua Aplikasi Win32/UWP + Semua File & Folder)
        results.extend(APP_CATALOG.search(raw, include_files=True, limit=28))

        # 5. Pencarian Google Web Fallback
        clean_q = raw[1:].strip() if raw.startswith("?") else raw
        if clean_q:
            results.append({
                "name": tr("spot_search_web", raw=clean_q),
                "path": f"https://www.google.com/search?q={clean_q}",
                "type": "web",
                "category": tr("spot_web_search_cat"),
                "desc": tr("spot_web_search_desc"),
            })

        self._populate_results(results)

    def _populate_results(self, items: list[dict]):
        self.results_list.clear()
        for item in items:
            icon_pix = self._get_icon_for_item(item["name"], item["path"], item["type"])
            list_item = SpotlightResultItem(item, QIcon(icon_pix) if icon_pix else None)
            self.results_list.addItem(list_item)

        total_count = self.results_list.count()
        self.results_count_lbl.setText(tr("spot_count", n=total_count) if total_count > 0 else "")

        if total_count > 0:
            self.results_list.setCurrentRow(0)
            self._update_preview_panel(items[0])

    def _on_item_selected_changed(self, current: QListWidgetItem, previous: QListWidgetItem):
        if isinstance(current, SpotlightResultItem):
            self._update_preview_panel(current.item_data)

    def _update_preview_panel(self, item: dict):
        name = item.get("name", "")
        path = item.get("path", "")
        item_type = item.get("type", "app")
        category = item.get("category", tr("spot_default_cat"))
        desc = item.get("desc", path)

        icon_pix = self._get_icon_for_item(name, path, item_type)
        if icon_pix and not icon_pix.isNull():
            scaled = icon_pix.scaled(
                128, 128, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            scaled.setDevicePixelRatio(2.0)
            self.preview_icon.setPixmap(scaled)

        self.preview_title.setText(name)
        self.preview_badge.setText(category)
        self.preview_desc.setText(desc if len(desc) < 72 else desc[:69] + "...")
        self.preview_action_btn.setText(f"↵ {tr('btn_copy')}" if item_type == "calc" else tr("spot_enter_open"))

    def _get_icon_for_item(self, name: str, path: str, item_type: str) -> QPixmap:
        cache_key = f"{item_type}:{path if item_type != 'calc' else 'calc'}"
        if cache_key in self._icon_cache:
            return self._icon_cache[cache_key]

        pix = None
        if item_type in ("lnk", "app", "file", "folder") and path and os.path.exists(path):
            try:
                pix = self.icon_provider.icon(QFileInfo(path)).pixmap(64, 64)
            except Exception:
                pix = None

        if pix is None or pix.isNull():
            pix = self._draw_vector_fallback_icon(name, item_type)

        if len(self._icon_cache) < 250:
            self._icon_cache[cache_key] = pix
        return pix

    def _draw_vector_fallback_icon(self, name: str, item_type: str) -> QPixmap:
        pix = QPixmap(128, 128)
        pix.setDevicePixelRatio(2.0)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if item_type == "calc":
            c1, c2 = QColor(255, 159, 10), QColor(255, 105, 0)
            sym = "="
        elif item_type == "settings":
            c1, c2 = QColor(142, 142, 147), QColor(99, 99, 102)
            sym = "⚙"
        elif item_type == "action":
            c1, c2 = QColor(255, 69, 58), QColor(215, 0, 21)
            sym = "⏻"
        elif item_type == "web":
            c1, c2 = QColor(50, 173, 230), QColor(10, 132, 255)
            sym = "🌐"
        elif item_type == "shell":
            c1, c2 = QColor(90, 200, 250), QColor(0, 122, 255)
            sym = "▤"
        elif item_type == "folder":
            c1, c2 = QColor(56, 189, 248), QColor(2, 132, 199)
            sym = "📁"
        elif item_type == "file":
            c1, c2 = QColor(100, 116, 139), QColor(71, 85, 105)
            sym = "📄"
        elif item_type == "hwnd":
            c1, c2 = QColor(52, 211, 153), QColor(5, 150, 105)
            sym = "▣"
        else:
            c1, c2 = QColor(10, 132, 255), QColor(94, 92, 230)
            sym = name[0].upper() if name else "A"

        grad = QLinearGradient(0, 0, 64, 64)
        grad.setColorAt(0.0, c1)
        grad.setColorAt(1.0, c2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawRoundedRect(QRectF(6, 6, 52, 52), 14, 14)

        painter.setPen(QColor(255, 255, 255))
        painter.setFont(QFont(UI_FONT, 18, QFont.Weight.Bold))
        painter.drawText(QRectF(0, 0, 64, 64), Qt.AlignmentFlag.AlignCenter, sym)
        painter.end()
        return pix

    def _launch_current_item(self):
        cur = self.results_list.currentItem()
        if cur:
            self._on_item_activated(cur, reveal=None)

    def _on_item_activated(self, item: QListWidgetItem, reveal: bool | None = None):
        data = item.item_data if isinstance(item, SpotlightResultItem) else None
        if not data:
            return
        if reveal is None:
            reveal = bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier)

        path = data.get("path", "")
        item_type = data.get("type", "")
        self.hide()

        if item_type == "calc":
            cb = QApplication.clipboard()
            if cb:
                cb.setText(str(path).replace(",", ""))
            return

        if item_type == "hwnd":
            try:
                hwnd = int(path)
                if hwnd:
                    self._win_manager.focus_window(hwnd, toggle_minimize=False)
            except Exception:
                pass
            return

        if item_type == "action":
            execute_system_action(path)
            return

        if item_type == "web":
            webbrowser.open(path)
            return

        if path:
            if not reveal:
                sh_mode = detect_terminal_shell_from_path(path, data.get("name", ""))
                if sh_mode:
                    self.terminal_requested.emit(sh_mode)
                    return
            launch_catalog_item(path, reveal=reveal)

    def paintEvent(self, event):
        p = QPainter(self)
        paint_layered_shadow(p, QRectF(self.container.geometry()), radius=18.0, spread=14, max_alpha=48)
        super().paintEvent(event)

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.hide()
            return
        elif key == Qt.Key.Key_Down:
            row = self.results_list.currentRow()
            if row < self.results_list.count() - 1:
                self.results_list.setCurrentRow(row + 1)
            return
        elif key == Qt.Key.Key_Up:
            row = self.results_list.currentRow()
            if row > 0:
                self.results_list.setCurrentRow(row - 1)
            return
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            current = self.results_list.currentItem()
            if current:
                is_ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
                self._on_item_activated(current, reveal=is_ctrl)
            return
        super().keyPressEvent(event)

    def changeEvent(self, event):
        if event.type() == event.Type.ActivationChange and not self.isActiveWindow():
            if (time.time() - self._opened_time) > 0.35:
                self.hide()
        super().changeEvent(event)
