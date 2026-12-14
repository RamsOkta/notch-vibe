"""
Nusa-Lite Living Search (macOS Sequoia Spotlight Style) untuk Windows
=====================================================================
Antarmuka pencarian cepat autentik macOS Spotlight / Raycast:
- Desain kaca buram dinamis mengikuti tema (Dark Glass / Frosted Light / OLED Black).
- Split View khas macOS: Kolom hasil kiri & Panel Preview Detail kanan.
- Kalkulator Matematika Real-time (ketik '250000 * 12' atau 'sqrt(144)' -> Enter untuk salin!).
- Pembuka URL Web Langsung (ketik 'youtube.com' atau 'github.com').
- Indeks Asinkron di Background Thread: startup instan (<20ms) bahkan di laptop HDD!
- 100% fitur Windows Search: Aplikasi, Pengaturan (ms-settings), Alat Admin, Folder, Daya, Web.
"""

import os
import re
import ast
import math
import time
import threading
import subprocess
import webbrowser
import ctypes

from PyQt6.QtCore import (
    Qt, QRectF, QPointF, QFileInfo, QSize
)
from PyQt6.QtGui import (
    QColor, QPainter, QFont, QLinearGradient,
    QPen, QPixmap, QKeyEvent, QIcon
)
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLineEdit,
    QListWidget, QListWidgetItem, QLabel, QFileIconProvider,
    QGraphicsDropShadowEffect, QFrame
)

from config import FONT_FAMILY, UI_FONT, IS_WINDOWS, get_theme

if IS_WINDOWS:
    user32 = ctypes.windll.user32


# =============================================================================
# Safe AST Math Evaluator (Kalkulator Instan Spotlight macOS)
# =============================================================================

_SAFE_MATH_FUNCS = {
    "sqrt": math.sqrt,
    "abs": abs,
    "round": round,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log10,
    "ln": math.log,
    "pow": pow,
    "pi": math.pi,
    "e": math.e,
}


def try_evaluate_math(expr: str) -> str | None:
    """Mengevaluasi ekspresi matematika sederhana secara aman (bebas eval berbahaya)."""
    clean = expr.strip()
    if not clean or len(clean) > 64:
        return None
    # Harus mengandung setidaknya satu digit dan satu operator/fungsi agar tidak memicu angka polos
    if not re.search(r"\d", clean):
        return None
    if not re.search(r"[\+\-\*\/\%\^\(\)]|\b(sqrt|sin|cos|tan|log|ln)\b", clean):
        return None

    clean = clean.replace("^", "**").replace("×", "*").replace("÷", "/").replace(",", ".")

    try:
        tree = ast.parse(clean, mode="eval")
    except Exception:
        return None

    def _eval(node):
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.UnaryOp):
            val = _eval(node.operand)
            if isinstance(node.op, ast.UAdd):
                return +val
            if isinstance(node.op, ast.USub):
                return -val
        if isinstance(node, ast.BinOp):
            left, right = _eval(node.left), _eval(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
            if isinstance(node.op, ast.FloorDiv):
                return left // right
            if isinstance(node.op, ast.Mod):
                return left % right
            if isinstance(node.op, ast.Pow):
                if abs(right) > 1000:
                    raise ValueError("Exponent too large")
                return left ** right
        if isinstance(node, ast.Name) and node.id in _SAFE_MATH_FUNCS:
            val = _SAFE_MATH_FUNCS[node.id]
            if isinstance(val, (int, float)):
                return float(val)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fn = _SAFE_MATH_FUNCS.get(node.func.id)
            if callable(fn):
                args = [_eval(a) for a in node.args]
                return float(fn(*args))
        raise ValueError("Unsupported expression")

    try:
        res = _eval(tree)
        if math.isnan(res) or math.isinf(res):
            return None
        if abs(res - round(res)) < 1e-9:
            return f"{int(round(res)):,}"
        return f"{res:,.6f}".rstrip("0").rstrip(".")
    except Exception:
        return None


_URL_RE = re.compile(r"^(https?://)?([a-zA-Z0-9-]+\.)+(com|id|org|net|io|dev|ai|co|app|edu|gov|gg|me)(/.*)?$", re.IGNORECASE)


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
        self.indexed_apps: list[dict] = []
        self._index_lock = threading.Lock()

        self.setFixedSize(712, 448)

        self._setup_ui()
        self.apply_theme(theme_key)

        # Muat perintah sistem secara instan (<1ms), lalu scan Start Menu di background thread!
        self.indexed_apps = self._get_builtin_commands()
        threading.Thread(target=self._scan_start_menu_async, daemon=True).start()

    def _setup_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(16, 16, 16, 16)
        root_layout.setSpacing(0)

        self.container = QFrame(self)
        self.container.setObjectName("spotlightContainer")

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(36)
        shadow.setColor(QColor(0, 0, 0, 175))
        shadow.setOffset(0, 10)
        self.container.setGraphicsEffect(shadow)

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
        self.search_input.setPlaceholderText("Spotlight Search  •  Cari aplikasi, hitung (25*4), atau buka web...")
        self.search_input.textChanged.connect(self._on_search_text_changed)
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
        self.results_list.setIconSize(QSize(28, 28))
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
        preview_layout.addWidget(self.preview_icon, alignment=Qt.AlignmentFlag.AlignCenter)

        self.preview_title = QLabel("-")
        self.preview_title.setFont(QFont(UI_FONT, 14, QFont.Weight.Bold))
        self.preview_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_title.setWordWrap(True)
        preview_layout.addWidget(self.preview_title)

        self.preview_badge = QLabel("Aplikasi")
        self.preview_badge.setFont(QFont(UI_FONT, 9, QFont.Weight.Medium))
        self.preview_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview_layout.addWidget(self.preview_badge, alignment=Qt.AlignmentFlag.AlignCenter)

        self.preview_desc = QLabel("")
        self.preview_desc.setFont(QFont(UI_FONT, 9))
        self.preview_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_desc.setWordWrap(True)
        preview_layout.addWidget(self.preview_desc)

        preview_layout.addStretch()

        self.preview_action_btn = QLabel("↵ Buka")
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

        self.nav_hint = QLabel("↑ ↓ Navigasi   •   ↵ Buka / Salin   •   esc Tutup")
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
                padding: 7px 12px;
                border-radius: 9px;
                margin-bottom: 2px;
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

    # =========================================================================
    # Indeks Asinkron 100% Fitur Windows Search
    # =========================================================================

    @staticmethod
    def _get_builtin_commands() -> list[dict]:
        return [
            # Pengaturan Windows
            {"name": "Pengaturan Windows (Settings)", "path": "ms-settings:", "type": "settings", "category": "Pengaturan Sistem", "desc": "Pusat pengaturan utama Windows"},
            {"name": "Wi-Fi & Jaringan Internet", "path": "ms-settings:network-wifi", "type": "settings", "category": "Jaringan", "desc": "Kelola koneksi Wi-Fi dan adapter"},
            {"name": "Bluetooth & Perangkat", "path": "ms-settings:bluetooth", "type": "settings", "category": "Perangkat", "desc": "Hubungkan headphone, mouse, dan printer"},
            {"name": "Tampilan & Layar (Display)", "path": "ms-settings:display", "type": "settings", "category": "Tampilan", "desc": "Resolusi layar, refresh rate, kecerahan"},
            {"name": "Suara & Volume (Sound)", "path": "ms-settings:sound", "type": "settings", "category": "Audio", "desc": "Pengaturan speaker dan mikrofon"},
            {"name": "Baterai & Mode Hemat Daya", "path": "ms-settings:powersleep", "type": "settings", "category": "Daya", "desc": "Status baterai, tidur, dan layar mati"},
            {"name": "Penyimpanan (Storage Sense)", "path": "ms-settings:storagesense", "type": "settings", "category": "Sistem", "desc": "Pembersihan disk dan file sementara"},
            {"name": "Personalisasi & Tema", "path": "ms-settings:personalization", "type": "settings", "category": "Personalisasi", "desc": "Ganti wallpaper, warna aksen, tema"},
            {"name": "Mode Gelap / Terang (Colors)", "path": "ms-settings:personalization-colors", "type": "settings", "category": "Personalisasi", "desc": "Pilih mode warna gelap atau terang"},
            {"name": "Aplikasi Terinstal (Installed Apps)", "path": "ms-settings:appsfeatures", "type": "settings", "category": "Aplikasi", "desc": "Hapus atau kelola aplikasi Windows"},
            {"name": "Windows Update", "path": "ms-settings:windowsupdate", "type": "settings", "category": "Pembaruan", "desc": "Periksa dan instal pembaruan keamanan"},
            {"name": "Keamanan Windows (Defender)", "path": "windowsdefender:", "type": "settings", "category": "Keamanan", "desc": "Perlindungan virus dan firewall"},
            # Alat Sistem & Administrasi
            {"name": "Activity Monitor / Task Manager", "path": "taskmgr.exe", "type": "cmd", "category": "Alat Sistem", "desc": "Pantau CPU, RAM, disk, dan proses berjalan"},
            {"name": "Terminal / PowerShell", "path": "powershell.exe", "type": "cmd", "category": "Terminal", "desc": "Konsol baris perintah PowerShell"},
            {"name": "Command Prompt (CMD)", "path": "cmd.exe", "type": "cmd", "category": "Terminal", "desc": "Windows Command Processor klasik"},
            {"name": "Control Panel", "path": "control.exe", "type": "cmd", "category": "Panel Kontrol", "desc": "Panel kontrol klasik Windows"},
            {"name": "Registry Editor (Regedit)", "path": "regedit.exe", "type": "cmd", "category": "Alat Admin", "desc": "Konfigurasi registry sistem Windows"},
            {"name": "Device Manager", "path": "devmgmt.msc", "type": "cmd", "category": "Hardware", "desc": "Kelola driver dan perangkat keras PC"},
            {"name": "Disk Management", "path": "diskmgmt.msc", "type": "cmd", "category": "Penyimpanan", "desc": "Kelola partisi SSD/HDD"},
            {"name": "Services (Layanan Windows)", "path": "services.msc", "type": "cmd", "category": "Alat Admin", "desc": "Kelola layanan latar belakang Windows"},
            {"name": "Kalkulator (Calculator)", "path": "calc.exe", "type": "cmd", "category": "Utilitas", "desc": "Kalkulator standar & ilmiah"},
            {"name": "Notepad", "path": "notepad.exe", "type": "cmd", "category": "Utilitas", "desc": "Editor teks cepat"},
            {"name": "Snipping Tool (Tangkapan Layar)", "path": "ms-screenclip:", "type": "cmd", "category": "Utilitas", "desc": "Ambil screenshot layar"},
            {"name": "Paint", "path": "mspaint.exe", "type": "cmd", "category": "Utilitas", "desc": "Edit gambar sederhana"},
            {"name": "Disk Cleanup (Pembersih Disk)", "path": "cleanmgr.exe", "type": "cmd", "category": "Pemeliharaan", "desc": "Hapus file sampah sistem"},
            # Folder Khusus
            {"name": "Finder / File Explorer", "path": "explorer.exe", "type": "cmd", "category": "Folder", "desc": "Jelajahi file dan folder Anda"},
            {"name": "Folder Unduhan (Downloads)", "path": "shell:Downloads", "type": "shell", "category": "Folder", "desc": "Buka folder unduhan browser"},
            {"name": "Folder Dokumen (Documents)", "path": "shell:Personal", "type": "shell", "category": "Folder", "desc": "Buka folder dokumen pribadi"},
            {"name": "Folder Gambar (Pictures)", "path": "shell:My Pictures", "type": "shell", "category": "Folder", "desc": "Buka koleksi foto dan gambar"},
            {"name": "Tempat Sampah (Trash / Recycle Bin)", "path": "shell:RecycleBinFolder", "type": "shell", "category": "Folder", "desc": "Lihat atau kosongkan file terhapus"},
            # Perintah Daya
            {"name": "Kunci Komputer (Lock PC)", "path": "cmd_lock", "type": "action", "category": "Daya & Akun", "desc": "Kunci layar seketika (Win + L)"},
            {"name": "Tidur (Sleep)", "path": "cmd_sleep", "type": "action", "category": "Daya", "desc": "Hemat baterai tanpa menutup aplikasi"},
            {"name": "Muat Ulang (Restart PC)", "path": "cmd_restart", "type": "action", "category": "Daya", "desc": "Nyalakan ulang komputer"},
            {"name": "Matikan Laptop (Shut Down)", "path": "cmd_shutdown", "type": "action", "category": "Daya", "desc": "Matikan daya komputer secara aman"},
        ]

    def _scan_start_menu_async(self):
        start_folders = [
            r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs",
            os.path.expanduser(r"~\AppData\Roaming\Microsoft\Windows\Start Menu\Programs"),
        ]
        discovered = []
        seen_names = {it["name"].lower() for it in self.indexed_apps}

        for folder in start_folders:
            if not os.path.exists(folder):
                continue
            try:
                for root, _, files in os.walk(folder):
                    for f in files:
                        if f.lower().endswith(".lnk"):
                            name = os.path.splitext(f)[0]
                            clean_name = name.replace("-", " ").strip()
                            lower_name = clean_name.lower()
                            if lower_name in seen_names or "uninstall" in lower_name or "help" == lower_name:
                                continue
                            seen_names.add(lower_name)
                            full_path = os.path.join(root, f)
                            discovered.append({
                                "name": clean_name,
                                "path": full_path,
                                "type": "lnk",
                                "category": "Aplikasi",
                                "desc": full_path,
                            })
            except Exception:
                pass

        with self._index_lock:
            self.indexed_apps = self._get_builtin_commands() + discovered

    # =========================================================================
    # Tampilan & Pencarian Cerdas
    # =========================================================================

    def show_search(self, target_screen=None):
        screen = target_screen or QApplication.primaryScreen()
        if screen:
            geom = screen.geometry()
            x = geom.x() + (geom.width() - self.width()) // 2
            y = geom.y() + int(geom.height() * 0.17)
            self.move(x, y)

        self._opened_time = time.time()
        self.search_input.clear()
        with self._index_lock:
            default_list = list(self.indexed_apps[:12])
        self._populate_results(default_list)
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
            with self._index_lock:
                self._populate_results(list(self.indexed_apps[:12]))
            return

        results = []

        # 1. Kalkulator Instan macOS Spotlight
        calc_res = try_evaluate_math(raw)
        if calc_res is not None:
            results.append({
                "name": f"= {calc_res}",
                "path": calc_res,
                "type": "calc",
                "category": "Kalkulator Spotlight",
                "desc": f"{raw}  =  {calc_res}\nTekan Enter untuk menyalin hasil ke clipboard",
            })

        # 2. Deteksi URL Web Langsung (misal youtube.com / github.com)
        if _URL_RE.match(raw):
            url = raw if raw.startswith(("http://", "https://")) else f"https://{raw}"
            results.append({
                "name": f"Buka Situs  {raw}",
                "path": url,
                "type": "web",
                "category": "Situs Web",
                "desc": url,
            })

        # 3. Pencarian Indeks Aplikasi & Perintah
        matches = []
        with self._index_lock:
            snapshot = list(self.indexed_apps)

        for item in snapshot:
            name_lower = item["name"].lower()
            category_lower = item.get("category", "").lower()
            if query in name_lower:
                score = 0 if name_lower.startswith(query) else 1
                matches.append((score, item))
            elif query in category_lower:
                matches.append((2, item))

        matches.sort(key=lambda x: (x[0], len(x[1]["name"])))
        results.extend([m[1] for m in matches[:15]])

        # 4. Pencarian Google Web Fallback
        results.append({
            "name": f'Cari di Web "{raw}"',
            "path": f"https://www.google.com/search?q={raw}",
            "type": "web",
            "category": "Pencarian Web",
            "desc": "Buka hasil pencarian di browser default",
        })

        self._populate_results(results)

    def _populate_results(self, items: list[dict]):
        self.results_list.clear()
        for item in items:
            icon_pix = self._get_icon_for_item(item["name"], item["path"], item["type"])
            list_item = SpotlightResultItem(item, QIcon(icon_pix) if icon_pix else None)
            self.results_list.addItem(list_item)

        total_count = self.results_list.count()
        self.results_count_lbl.setText(f"{total_count} hasil ditemukan" if total_count > 0 else "")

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
        category = item.get("category", "Aplikasi Windows")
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
        self.preview_action_btn.setText("↵ Salin Hasil" if item_type == "calc" else "↵ Buka")

    def _get_icon_for_item(self, name: str, path: str, item_type: str) -> QPixmap:
        cache_key = f"{item_type}:{path if item_type != 'calc' else 'calc'}"
        if cache_key in self._icon_cache:
            return self._icon_cache[cache_key]

        pix = None
        if item_type == "lnk" and os.path.exists(path):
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

    def _on_item_activated(self, item: QListWidgetItem):
        data = item.item_data if isinstance(item, SpotlightResultItem) else None
        if not data:
            return

        path = data.get("path", "")
        item_type = data.get("type", "")
        self.hide()

        if item_type == "calc":
            cb = QApplication.clipboard()
            if cb:
                cb.setText(str(path).replace(",", ""))
            return

        if item_type == "action":
            if path == "cmd_lock" and IS_WINDOWS:
                user32.LockWorkStation()
            elif path == "cmd_shutdown":
                os.system("shutdown /s /t 0")
            elif path == "cmd_restart":
                os.system("shutdown /r /t 0")
            elif path == "cmd_sleep" and IS_WINDOWS:
                ctypes.windll.PowrProf.SetSuspendState(0, 1, 0)
            return

        if item_type == "web":
            webbrowser.open(path)
            return

        if path:
            try:
                os.startfile(path)
            except Exception:
                try:
                    subprocess.Popen(path, shell=True)
                except Exception as e:
                    print(f"[Spotlight] Gagal membuka {path}: {e}")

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
                self._on_item_activated(current)
            return
        super().keyPressEvent(event)

    def changeEvent(self, event):
        if event.type() == event.Type.ActivationChange and not self.isActiveWindow():
            if (time.time() - self._opened_time) > 0.35:
                self.hide()
        super().changeEvent(event)
