"""
Geds N&D (Notch & Dock) — System Settings
=========================================
Antarmuka pengaturan terpadu untuk seluruh ekosistem Geds N&D (Notch & Dock):
- Sidebar kiri bergaya macOS System Settings + kartu grup kanan.
- Apple-style Pill Switch (toggle bulat khas macOS) bukan checkbox kotak kaku.
- 4 Kategori lengkap:
  1. Desktop & Dock (ukuran, magnifikasi, auto-hide mode, taskbar Windows, Downloads Stack)
  2. Aplikasi Tersemat (tambah, hapus, urutkan atas/bawah, reset default)
  3. Dynamic Notch (aktifkan, HUD volume/brightness/baterai, hide fullscreen, File Shelf, Glow)
  4. Performa & Layar (mode adaptif/hemat/ultra, info spek laptop, tema kaca, multi-monitor, startup)
"""

import os
import json

from PyQt6.QtCore import Qt, pyqtSignal, QFileInfo, QSize, QRectF
from PyQt6.QtGui import QFont, QColor, QPainter, QCursor
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QSlider, QStackedWidget,
    QWidget, QFileDialog, QMessageBox, QFileIconProvider, QFrame,
    QComboBox, QApplication, QScrollArea
)

from core.config import FONT_FAMILY, UI_FONT, MACOS_THEMES
from core.i18n import LANGUAGE_OPTIONS, detect_system_language, set_app_language, tr
from core.system_api import (
    detect_hardware_specs,
    find_default_pinned_apps,
    is_autostart_enabled,
    set_autostart_enabled,
    resolve_exe_from_path,
)


class MacSwitch(QWidget):
    """Switch pill animasi bersih bergaya asli macOS Ventura/Sequoia."""
    toggled = pyqtSignal(bool)

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self._checked = bool(checked)
        self.setFixedSize(40, 22)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, val: bool):
        b = bool(val)
        if b != self._checked:
            self._checked = b
            self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._checked = not self._checked
            self.update()
            self.toggled.emit(self._checked)
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = float(self.width()), float(self.height())
        r = h / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        bg = QColor(10, 132, 255) if self._checked else QColor(255, 255, 255, 42)
        painter.setBrush(bg)
        painter.drawRoundedRect(QRectF(0.0, 0.0, w, h), r, r)

        knob_d = h - 4.0
        kx = (w - knob_d - 2.0) if self._checked else 2.0
        painter.setBrush(QColor(255, 255, 255))
        painter.drawEllipse(QRectF(kx, 2.0, knob_d, knob_d))


def _make_setting_row(title: str, subtitle: str, right_widget: QWidget) -> QWidget:
    row = QWidget()
    lay = QHBoxLayout(row)
    lay.setContentsMargins(12, 8, 12, 8)
    lay.setSpacing(12)

    col = QVBoxLayout()
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(2)
    lbl = QLabel(title)
    lbl.setFont(QFont(UI_FONT, 9, QFont.Weight.DemiBold))
    lbl.setStyleSheet(f"color: #F3F4F6; font-family: {FONT_FAMILY}; background: transparent;")
    col.addWidget(lbl)
    if subtitle:
        sub = QLabel(subtitle)
        sub.setWordWrap(True)
        sub.setFont(QFont(UI_FONT, 8))
        sub.setStyleSheet(f"color: rgba(255, 255, 255, 0.48); font-family: {FONT_FAMILY}; background: transparent;")
        col.addWidget(sub)

    lay.addLayout(col, stretch=1)
    lay.addWidget(right_widget, alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return row


def _make_group_card(rows: list[QWidget]) -> QFrame:
    card = QFrame()
    card.setObjectName("groupCard")
    card.setStyleSheet("""
        QFrame#groupCard {
            background-color: rgba(255, 255, 255, 0.055);
            border: 1px solid rgba(255, 255, 255, 0.09);
            border-radius: 12px;
        }
    """)
    lay = QVBoxLayout(card)
    lay.setContentsMargins(0, 2, 0, 2)
    lay.setSpacing(0)
    for i, rw in enumerate(rows):
        lay.addWidget(rw)
        if i < len(rows) - 1:
            sep = QFrame()
            sep.setFixedHeight(1)
            sep.setStyleSheet("background-color: rgba(255, 255, 255, 0.07); border: none; margin-left: 12px; margin-right: 12px;")
            lay.addWidget(sep)
    return card


class GedsSettingsDialog(QDialog):
    """Jendela Pengaturan Terpadu bergaya macOS Sequoia System Settings — Geds N&D."""

    config_saved = pyqtSignal(dict)
    settings_saved = pyqtSignal(dict)  # Alias kompatibilitas mundur

    def __init__(self, current_config: dict, parent=None):
        super().__init__(parent)
        self.cfg = json.loads(json.dumps(current_config))
        set_app_language(self.cfg.get("language", "auto"))
        self.setWindowTitle(tr("set_title"))
        self.setFixedSize(720, 584)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)

        dock_cfg = self.cfg.setdefault("dock", {})
        self.pinned_apps = [it for it in dock_cfg.get("items", []) if it.get("type") == "app"]
        self.icon_provider = QFileIconProvider()

        self._init_ui()
        self._load_values()

    def _init_ui(self):
        self.setStyleSheet(f"""
            QDialog {{
                background-color: #161820;
                color: #F3F4F6;
                font-family: {FONT_FAMILY};
            }}
            QListWidget#sidebar {{
                background-color: #11131A;
                border-right: 1px solid rgba(255, 255, 255, 0.08);
                border-top: none; border-bottom: none; border-left: none;
                padding: 10px 8px;
                outline: none;
            }}
            QListWidget#sidebar::item {{
                padding: 9px 12px;
                border-radius: 8px;
                margin-bottom: 3px;
                color: rgba(255, 255, 255, 0.78);
                font-size: 12px;
                font-weight: 600;
            }}
            QListWidget#sidebar::item:selected {{
                background-color: #0A84FF;
                color: #FFFFFF;
            }}
            QListWidget#sidebar::item:hover:!selected {{
                background-color: rgba(255, 255, 255, 0.07);
            }}
            QListWidget#appList {{
                background-color: #11131A;
                border: 1px solid rgba(255, 255, 255, 0.09);
                border-radius: 10px;
                color: #FFFFFF;
                padding: 4px;
                outline: none;
            }}
            QListWidget#appList::item {{
                padding: 6px 10px;
                border-radius: 7px;
                margin-bottom: 2px;
            }}
            QListWidget#appList::item:selected {{
                background-color: #0A84FF;
            }}
            QComboBox {{
                background-color: rgba(255, 255, 255, 0.09);
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 7px;
                color: #FFFFFF;
                padding: 4px 10px;
                min-width: 170px;
                font-size: 11px;
            }}
            QComboBox QAbstractItemView {{
                background-color: #1A1D28;
                color: #FFFFFF;
                selection-background-color: #0A84FF;
                border: 1px solid rgba(255, 255, 255, 0.14);
            }}
            QPushButton {{
                background-color: rgba(255, 255, 255, 0.09);
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 8px;
                color: #FFFFFF;
                padding: 6px 14px;
                font-size: 11px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: rgba(255, 255, 255, 0.16);
            }}
            QPushButton#btnPrimary {{
                background-color: #0A84FF;
                border-color: #3898FF;
            }}
            QPushButton#btnPrimary:hover {{
                background-color: #0070E0;
            }}
            QSlider::groove:horizontal {{
                height: 5px;
                background: rgba(255, 255, 255, 0.14);
                border-radius: 2.5px;
            }}
            QSlider::sub-page:horizontal {{
                background: #0A84FF;
                border-radius: 2.5px;
            }}
            QSlider::handle:horizontal {{
                background: #FFFFFF;
                width: 14px;
                height: 14px;
                margin-top: -5px;
                margin-bottom: -5px;
                border-radius: 7px;
            }}
        """)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # --- SIDEBAR KIRI ---
        left_panel = QWidget()
        left_panel.setFixedWidth(226)
        left_panel.setStyleSheet("background-color: #11131A;")
        lp_lay = QVBoxLayout(left_panel)
        lp_lay.setContentsMargins(0, 14, 0, 12)
        lp_lay.setSpacing(8)

        # Header Brand ala macOS
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(16, 0, 16, 6)
        brand_lbl = QLabel("Geds N&D")
        brand_lbl.setFont(QFont(UI_FONT, 13, QFont.Weight.Bold))
        brand_lbl.setStyleSheet("color: #FFFFFF; background: transparent;")
        brand_row.addWidget(brand_lbl)
        lp_lay.addLayout(brand_row)

        self.sidebar = QListWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sidebar.addItems([
            tr("set_nav_dock"),
            tr("set_nav_apps"),
            tr("set_nav_notch"),
            tr("set_nav_perf"),
        ])
        self.sidebar.currentRowChanged.connect(self._on_page_changed)
        lp_lay.addWidget(self.sidebar, stretch=1)

        specs = detect_hardware_specs()
        os_lang_names = {"id": "Bahasa Indonesia", "en": "English", "ja": "日本語"}
        self._detected_os_lang = os_lang_names.get(detect_system_language(), "English")
        self._specs = specs
        self.spec_lbl = QLabel(
            tr("set_detected_hw", threads=specs["cpu_threads"], ram=specs["ram_gb"], os_lang=self._detected_os_lang)
        )
        self.spec_lbl.setStyleSheet("color: rgba(255,255,255,0.40); font-size: 10px; padding: 0 14px;")
        lp_lay.addWidget(self.spec_lbl)

        outer.addWidget(left_panel)

        # --- KONTEN KANAN ---
        right_panel = QWidget()
        rp_lay = QVBoxLayout(right_panel)
        rp_lay.setContentsMargins(20, 18, 20, 16)
        rp_lay.setSpacing(14)

        self.page_title = QLabel(tr("set_nav_dock"))
        self.page_title.setFont(QFont(UI_FONT, 15, QFont.Weight.Bold))
        self.page_title.setStyleSheet("color: #FFFFFF; background: transparent;")
        rp_lay.addWidget(self.page_title)

        self.pages = QStackedWidget()
        rp_lay.addWidget(self.pages, stretch=1)

        self._build_page_dock()
        self._build_page_pinned()
        self._build_page_notch()
        self._build_page_perf()

        # Footer Tombol
        footer = QHBoxLayout()
        footer.setSpacing(10)
        self.btn_reset = QPushButton(tr("set_reset"))
        self.btn_reset.clicked.connect(self._on_reset)
        footer.addWidget(self.btn_reset)
        footer.addStretch()

        self.btn_cancel = QPushButton(tr("set_cancel"))
        self.btn_cancel.clicked.connect(self.reject)
        footer.addWidget(self.btn_cancel)

        self.btn_save = QPushButton(tr("set_save"))
        self.btn_save.setObjectName("btnPrimary")
        self.btn_save.clicked.connect(self._on_save)
        footer.addWidget(self.btn_save)
        rp_lay.addLayout(footer)

        outer.addWidget(right_panel, stretch=1)
        self.sidebar.setCurrentRow(0)

    def _on_page_changed(self, row: int):
        titles = [tr("set_nav_dock"), tr("set_nav_apps"), tr("set_nav_notch"), tr("set_nav_perf")]
        if 0 <= row < len(titles):
            self.page_title.setText(titles[row])
            self.pages.setCurrentIndex(row)

    def _refresh_dialog_language(self, lang_pref: str | None = None):
        if lang_pref is not None:
            set_app_language(lang_pref)
        self.setWindowTitle(tr("set_title"))
        nav_titles = [tr("set_nav_dock"), tr("set_nav_apps"), tr("set_nav_notch"), tr("set_nav_perf")]
        for i, title in enumerate(nav_titles):
            it = self.sidebar.item(i)
            if it:
                it.setText(title)
        row = self.sidebar.currentRow()
        if 0 <= row < len(nav_titles):
            self.page_title.setText(nav_titles[row])
        self.spec_lbl.setText(
            tr("set_detected_hw", threads=self._specs["cpu_threads"], ram=self._specs["ram_gb"], os_lang=self._detected_os_lang)
        )
        self.btn_reset.setText(tr("set_reset"))
        self.btn_cancel.setText(tr("set_cancel"))
        self.btn_save.setText(tr("set_save"))

    def reject(self):
        set_app_language(self.cfg.get("language", "auto"))
        super().reject()

    # --- PAGE 0: Desktop & Dock ---
    def _build_page_dock(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        # Slider Ukuran & Magnifikasi
        size_wrap = QWidget()
        sw_lay = QHBoxLayout(size_wrap)
        sw_lay.setContentsMargins(0, 0, 0, 0)
        sw_lay.setSpacing(8)
        self.slider_size = QSlider(Qt.Orientation.Horizontal)
        self.slider_size.setFixedWidth(160)
        self.slider_size.setRange(34, 58)
        self.lbl_size_val = QLabel("46 px")
        self.lbl_size_val.setFixedWidth(38)
        self.lbl_size_val.setStyleSheet("color: #38BDF8; font-weight: bold;")
        self.slider_size.valueChanged.connect(lambda v: self.lbl_size_val.setText(f"{v} px"))
        sw_lay.addWidget(self.slider_size)
        sw_lay.addWidget(self.lbl_size_val)

        mag_wrap = QWidget()
        mw_lay = QHBoxLayout(mag_wrap)
        mw_lay.setContentsMargins(0, 0, 0, 0)
        mw_lay.setSpacing(8)
        self.sw_magnify = MacSwitch(True)
        self.slider_mag = QSlider(Qt.Orientation.Horizontal)
        self.slider_mag.setFixedWidth(115)
        self.slider_mag.setRange(120, 160)
        self.lbl_mag_val = QLabel("1.4x")
        self.lbl_mag_val.setFixedWidth(34)
        self.lbl_mag_val.setStyleSheet("color: #38BDF8; font-weight: bold;")
        self.slider_mag.valueChanged.connect(lambda v: self.lbl_mag_val.setText(f"{v / 100.0:.2f}x"))
        mw_lay.addWidget(self.slider_mag)
        mw_lay.addWidget(self.lbl_mag_val)
        mw_lay.addWidget(self.sw_magnify)

        self.cmb_autohide = QComboBox()
        self.cmb_autohide.addItem("Intellihide Cerdas (Fullscreen)", "intellihide")
        self.cmb_autohide.addItem("Selalu Auto-Hide (Khas macOS)", "always_hide")
        self.cmb_autohide.addItem("Selalu Tampil", "always_show")

        self.sw_hide_taskbar = MacSwitch(True)
        self.sw_running = MacSwitch(True)
        self.sw_downloads = MacSwitch(True)

        card1 = _make_group_card([
            _make_setting_row("Ukuran Ikon Dock", "Skala otomatis jika aplikasi terlalu banyak agar tidak keluar layar.", size_wrap),
            _make_setting_row("Efek Magnifikasi Hover", "Memperbesar ikon secara organik saat kursor melintas.", mag_wrap),
            _make_setting_row("Mode Auto-Hide Dock", "Pilih kapan Dock bersembunyi dan muncul otomatis.", self.cmb_autohide),
        ])
        card2 = _make_group_card([
            _make_setting_row("Sembunyikan Taskbar Bawaan Windows", "Gantikan penuh Taskbar Windows (otomatis pulih saat keluar).", self.sw_hide_taskbar),
            _make_setting_row("Tampilkan Aplikasi yang Sedang Berjalan", "Deteksi otomatis jendela aktif & minimized dengan titik putih.", self.sw_running),
            _make_setting_row("Tampilkan Folder Stack Unduhan (Downloads)", "Akses cepat 14 file terbaru & drag-out dari Dock.", self.sw_downloads),
        ])

        lay.addWidget(card1)
        lay.addWidget(card2)
        lay.addStretch()
        self.pages.addWidget(page)

    # --- PAGE 1: Pinned Apps ---
    def _build_page_pinned(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        hint = QLabel("Tip: Anda juga bisa menyeret ikon langsung di Dock untuk mengurutkan, atau menyeret ke atas untuk melepas (Unpin).")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: rgba(255,255,255,0.52); font-size: 11px;")
        lay.addWidget(hint)

        body = QHBoxLayout()
        body.setSpacing(12)

        self.app_list = QListWidget()
        self.app_list.setObjectName("appList")
        self.app_list.setIconSize(QSize(26, 26))
        body.addWidget(self.app_list, stretch=1)

        btns = QVBoxLayout()
        btns.setSpacing(8)
        b_add = QPushButton("+ Tambah Aplikasi...")
        b_add.clicked.connect(self._on_add_app)
        b_del = QPushButton("Hapus")
        b_del.clicked.connect(self._on_remove_app)
        b_up = QPushButton("▲ Geser Kiri/Atas")
        b_up.clicked.connect(self._on_move_up)
        b_dn = QPushButton("▼ Geser Kanan/Bawah")
        b_dn.clicked.connect(self._on_move_down)

        for b in (b_add, b_del, b_up, b_dn):
            btns.addWidget(b)
        btns.addStretch()
        body.addLayout(btns)
        lay.addLayout(body, stretch=1)

        self.pages.addWidget(page)

    # --- PAGE 2: Dynamic Notch (Scrollable untuk seluruh fitur Notchy) ---
    def _build_page_notch(self):
        page = QWidget()
        outer_lay = QVBoxLayout(page)
        outer_lay.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical { background: transparent; width: 5px; }
            QScrollBar::handle:vertical { background: rgba(255,255,255,0.22); border-radius: 2.5px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        """)
        body = QWidget()
        body.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(10)

        self.sw_notch_en = MacSwitch(True)
        self.cmb_notch_mode = QComboBox()
        self.cmb_notch_mode.addItem("Intellihide Cerdas (Anti-Tutupi Tab)", "intellihide")
        self.cmb_notch_mode.addItem("MacBook Bezel (Turunkan Batas Layar)", "bezel_reserve")
        self.cmb_notch_mode.addItem("Selalu Tampil di Atas", "always_show")

        self.cmb_hud_style = QComboBox()
        self.cmb_hud_style.addItem("Di Dalam Notch (Standar)", "in_notch")
        self.cmb_hud_style.addItem("Kapsul Tepi Layar (Edge Pill)", "edge_pill")
        self.cmb_hud_style.addItem("Gauge Melingkar (Circular)", "circular_gauge")

        self.cmb_idle_style = QComboBox()
        self.cmb_idle_style.addItem("Minimalis (Hemat Daya 0% CPU)", "minimal")
        self.cmb_idle_style.addItem("Bola Berdenyut (Breathing Orb)", "breathing_orb")
        self.cmb_idle_style.addItem("Kilau Spektrum (Waveform Glow)", "waveform_glow")

        self.sw_notch_peek = MacSwitch(True)
        self.sw_notch_hud = MacSwitch(True)
        self.sw_notch_caps = MacSwitch(True)
        self.sw_notch_dl = MacSwitch(True)
        self.sw_notch_usb = MacSwitch(True)
        self.sw_notch_fs = MacSwitch(True)
        self.sw_notch_cap_hide = MacSwitch(False)
        self.sw_notch_shelf = MacSwitch(True)
        self.sw_notch_glow = MacSwitch(True)
        self.sw_notch_spec = MacSwitch(True)
        self.sw_notch_api = MacSwitch(False)

        full_wrap = QWidget()
        fw_lay = QHBoxLayout(full_wrap)
        fw_lay.setContentsMargins(0, 0, 0, 0)
        fw_lay.setSpacing(8)
        self.slider_full_bat = QSlider(Qt.Orientation.Horizontal)
        self.slider_full_bat.setFixedWidth(120)
        self.slider_full_bat.setRange(80, 100)
        self.lbl_full_bat = QLabel("95%")
        self.lbl_full_bat.setFixedWidth(36)
        self.lbl_full_bat.setStyleSheet("color: #34D399; font-weight: bold;")
        self.slider_full_bat.valueChanged.connect(lambda v: self.lbl_full_bat.setText(f"{v}%"))
        fw_lay.addWidget(self.slider_full_bat)
        fw_lay.addWidget(self.lbl_full_bat)

        card1 = _make_group_card([
            _make_setting_row("Aktifkan MacBook Dynamic Notch", "Tampilkan Dynamic Notch di bagian atas tengah layar.", self.sw_notch_en),
            _make_setting_row("Perilaku Notch terhadap Tab Aplikasi", "Intellihide naik saat browser fullscreen agar tab bebas diklik (tahan kursor di garis atas untuk panggil).", self.cmb_notch_mode),
            _make_setting_row("Gaya Tampilan HUD (Alt HUD Styles)", "Pilih HUD menyatu di Notch, kapsul melayang di pojok, atau gauge melingkar.", self.cmb_hud_style),
            _make_setting_row("Animasi Saat Idle (Custom Idle)", "Pilih efek visual ketika musik tidak sedang berputar.", self.cmb_idle_style),
            _make_setting_row("Peek on Hover (Kontrol Ringkas Saat Hover)", "Arahkan kursor ke pill untuk kontrol musik cepat tanpa membuka laci penuh.", self.sw_notch_peek),
        ])
        card2 = _make_group_card([
            _make_setting_row("Hardware HUD Pop-up (Volume & Layar)", "Muncul otomatis saat mengubah volume, kecerahan, atau mencolok charger.", self.sw_notch_hud),
            _make_setting_row("Caps Lock HUD", "Tampilkan konfirmasi singkat saat tombol Caps Lock aktif/mati.", self.sw_notch_caps),
            _make_setting_row("Target Notifikasi Baterai Penuh", "Peringatan saat daya mencapai batas untuk mencabut charger.", full_wrap),
            _make_setting_row("Download & USB Eject Alerts", "Island instan saat unduhan selesai atau USB Drive dicolokkan.", self.sw_notch_dl),
            _make_setting_row("USB One-Tap Eject", "Munculkan tombol cepat Eject aman saat flashdisk terdeteksi.", self.sw_notch_usb),
        ])
        card3 = _make_group_card([
            _make_setting_row("Spektrum Audio Live (CoreAudio Peak)", "Bar spektrum musik bereaksi langsung terhadap level suara sistem.", self.sw_notch_spec),
            _make_setting_row("Ambient Glow Warna Cover Album", "Cahaya lembut dinamis mengikuti warna sampul lagu yang sedang diputar.", self.sw_notch_glow),
            _make_setting_row("Sembunyikan dari Screen Capture / Share", "Jaga privasi Notch agar tidak terekam saat rapat Zoom/Meet/OBS.", self.sw_notch_cap_hide),
            _make_setting_row("Sembunyi Otomatis saat Video / Game F11", "Menghilang total ketika menonton video atau bermain game layar penuh.", self.sw_notch_fs),
            _make_setting_row("AirDrop File Shelf & Image/Zip Tools", "Aktifkan drop zone file dengan konverter gambar & kompresi ZIP offline.", self.sw_notch_shelf),
            _make_setting_row("Developer Local HTTP API (127.0.0.1:9999)", "Izinkan skrip lokal mengirim live activity ke Notch (Nonaktif secara default).", self.sw_notch_api),
        ])
        lay.addWidget(card1)
        lay.addWidget(card2)
        lay.addWidget(card3)
        lay.addStretch()
        scroll.setWidget(body)
        outer_lay.addWidget(scroll)
        self.pages.addWidget(page)

    # --- PAGE 3: Performance & Display ---
    def _build_page_perf(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        self.cmb_theme = QComboBox()
        for key, data in MACOS_THEMES.items():
            self.cmb_theme.addItem(data["name"], key)

        self.cmb_language = QComboBox()
        sys_lang = detect_system_language()
        for code, label_id, label_en in LANGUAGE_OPTIONS:
            disp = label_id if (code == "auto" and sys_lang == "id") else label_en
            self.cmb_language.addItem(disp, code)
        self.cmb_language.currentIndexChanged.connect(
            lambda: self._refresh_dialog_language(self.cmb_language.currentData() or "auto")
        )

        self.cmb_perf = QComboBox()
        self.cmb_perf.addItem("Otomatis / Adaptif (Direkomendasikan)", "auto")
        self.cmb_perf.addItem("Hemat Baterai (Laptop Ringan / 4GB)", "battery")
        self.cmb_perf.addItem("Ultra Mulus (60–144 FPS Penuh)", "ultra")

        self.cmb_monitor = QComboBox()
        screens = QApplication.screens()
        for idx, scr in enumerate(screens):
            g = scr.geometry()
            hz = int(round(scr.refreshRate() or 60))
            primary_tag = " [Utama]" if scr == QApplication.primaryScreen() else ""
            self.cmb_monitor.addItem(f"Layar {idx + 1}: {g.width()}x{g.height()} ({hz}Hz){primary_tag}", idx)

        self.sw_autostart = MacSwitch(is_autostart_enabled())

        card = _make_group_card([
            _make_setting_row(tr("set_lang_label"), tr("set_lang_sub"), self.cmb_language),
            _make_setting_row("Tema Kaca macOS", "Berlaku serentak untuk Dock, Spotlight Search, Control Center, & Stack.", self.cmb_theme),
            _make_setting_row("Profil Performa Laptop", "Menyesuaikan FPS animasi & interval pemindaian agar mulus di spek apa pun.", self.cmb_perf),
            _make_setting_row("Target Monitor (Multi-Display)", "Pilih monitor tempat Dock dan Notch ditampilkan.", self.cmb_monitor),
            _make_setting_row("Jalankan Otomatis Saat Windows Nyala", "Otomatis memulai Geds N&D (Notch & Dock) ketika masuk ke Windows.", self.sw_autostart),
        ])
        lay.addWidget(card)
        lay.addStretch()
        self.pages.addWidget(page)

    # =========================================================================
    # Load / Populate / Save
    # =========================================================================

    def _load_values(self):
        dock = self.cfg.get("dock", {})
        notch = self.cfg.get("notch", {})

        # Dock
        sz = int(dock.get("base_size", 46))
        self.slider_size.setValue(sz)
        self.lbl_size_val.setText(f"{sz} px")

        mag_str = int(round(float(dock.get("magnify_strength", 1.42)) * 100))
        self.slider_mag.setValue(max(120, min(160, mag_str)))
        self.lbl_mag_val.setText(f"{self.slider_mag.value() / 100.0:.2f}x")
        self.sw_magnify.setChecked(dock.get("magnification", True))

        ah_mode = dock.get("auto_hide_mode", "intellihide")
        ah_idx = self.cmb_autohide.findData(ah_mode)
        if ah_idx >= 0:
            self.cmb_autohide.setCurrentIndex(ah_idx)

        self.sw_hide_taskbar.setChecked(dock.get("hide_windows_taskbar", True))
        self.sw_running.setChecked(dock.get("show_running_apps", True))
        self.sw_downloads.setChecked(dock.get("show_downloads_stack", True))
        self._populate_app_list()

        # Notch
        self.sw_notch_en.setChecked(notch.get("enabled", True))
        nm_idx = self.cmb_notch_mode.findData(notch.get("auto_hide_mode", "intellihide"))
        if nm_idx >= 0:
            self.cmb_notch_mode.setCurrentIndex(nm_idx)
        hs_idx = self.cmb_hud_style.findData(notch.get("hud_style", "in_notch"))
        if hs_idx >= 0:
            self.cmb_hud_style.setCurrentIndex(hs_idx)
        is_idx = self.cmb_idle_style.findData(notch.get("idle_style", "minimal"))
        if is_idx >= 0:
            self.cmb_idle_style.setCurrentIndex(is_idx)
        self.sw_notch_peek.setChecked(notch.get("peek_on_hover", True))
        self.sw_notch_hud.setChecked(notch.get("show_hud_popups", True))
        self.sw_notch_caps.setChecked(notch.get("caps_lock_hud", True))
        f_bat = int(notch.get("full_charge_target", 95))
        self.slider_full_bat.setValue(max(80, min(100, f_bat)))
        self.lbl_full_bat.setText(f"{self.slider_full_bat.value()}%")
        self.sw_notch_dl.setChecked(notch.get("download_alerts", True))
        self.sw_notch_usb.setChecked(notch.get("usb_eject_alerts", True))
        self.sw_notch_spec.setChecked(notch.get("live_audio_spectrum", True))
        self.sw_notch_glow.setChecked(notch.get("ambient_album_glow", True))
        self.sw_notch_cap_hide.setChecked(notch.get("hide_from_capture", False))
        self.sw_notch_fs.setChecked(notch.get("hide_in_fullscreen", True))
        self.sw_notch_shelf.setChecked(notch.get("enable_file_shelf", True))
        self.sw_notch_api.setChecked(notch.get("dev_api_enabled", False))

        # Performa, Bahasa & Tema
        l_idx = self.cmb_language.findData(self.cfg.get("language", "auto"))
        if l_idx >= 0:
            self.cmb_language.setCurrentIndex(l_idx)

        t_idx = self.cmb_theme.findData(self.cfg.get("theme", "dark_glass"))
        if t_idx >= 0:
            self.cmb_theme.setCurrentIndex(t_idx)

        p_idx = self.cmb_perf.findData(self.cfg.get("performance_mode", "auto"))
        if p_idx >= 0:
            self.cmb_perf.setCurrentIndex(p_idx)

        m_idx = self.cmb_monitor.findData(int(self.cfg.get("monitor_index", 0)))
        if m_idx >= 0:
            self.cmb_monitor.setCurrentIndex(m_idx)

        self.sw_autostart.setChecked(is_autostart_enabled())

    def _populate_app_list(self):
        self.app_list.clear()
        for app in self.pinned_apps:
            item = QListWidgetItem(app.get("name", "Aplikasi"))
            path = app.get("path", "")
            if path and os.path.exists(path):
                item.setIcon(self.icon_provider.icon(QFileInfo(path)))
            item.setToolTip(path)
            self.app_list.addItem(item)

    def _on_add_app(self):
        fpath, _ = QFileDialog.getOpenFileName(
            self, "Pilih Aplikasi untuk Disematkan", "C:\\",
            "Aplikasi / Shortcut (*.exe *.lnk);;Semua File (*.*)"
        )
        if fpath:
            base = os.path.splitext(os.path.basename(fpath))[0]
            self.pinned_apps.append({
                "id": f"custom_{len(self.pinned_apps)}_{base}",
                "name": base.replace("_", " ").title(),
                "path": fpath,
                "match_exe": resolve_exe_from_path(fpath),
                "type": "app",
            })
            self._populate_app_list()
            self.app_list.setCurrentRow(len(self.pinned_apps) - 1)

    def _on_remove_app(self):
        row = self.app_list.currentRow()
        if 0 <= row < len(self.pinned_apps):
            self.pinned_apps.pop(row)
            self._populate_app_list()
            if row < len(self.pinned_apps):
                self.app_list.setCurrentRow(row)

    def _on_move_up(self):
        row = self.app_list.currentRow()
        if row > 0:
            item = self.pinned_apps.pop(row)
            self.pinned_apps.insert(row - 1, item)
            self._populate_app_list()
            self.app_list.setCurrentRow(row - 1)

    def _on_move_down(self):
        row = self.app_list.currentRow()
        if 0 <= row < len(self.pinned_apps) - 1:
            item = self.pinned_apps.pop(row)
            self.pinned_apps.insert(row + 1, item)
            self._populate_app_list()
            self.app_list.setCurrentRow(row + 1)

    def _on_reset(self):
        ans = QMessageBox.question(
            self, "Reset Konfigurasi",
            "Kembalikan seluruh pengaturan Dock, Notch, & Performa ke standar awal?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.pinned_apps = find_default_pinned_apps()
            self.cfg = {
                "theme": "dark_glass",
                "language": "auto",
                "performance_mode": "auto",
                "monitor_index": 0,
                "dock": {
                    "auto_hide_mode": "intellihide",
                    "hide_windows_taskbar": True,
                    "magnification": True,
                    "magnify_strength": 1.42,
                    "show_running_apps": True,
                    "show_downloads_stack": True,
                    "base_size": 46.0,
                    "items": list(self.pinned_apps),
                },
                "notch": {
                    "enabled": True,
                    "auto_hide_mode": "intellihide",
                    "show_hud_popups": True,
                    "hide_in_fullscreen": True,
                    "enable_file_shelf": True,
                    "ambient_album_glow": True,
                },
            }
            self._load_values()

    def _on_save(self):
        set_autostart_enabled(self.sw_autostart.isChecked())

        notch_merged = dict(self.cfg.get("notch", {}))
        notch_merged.update({
            "enabled": self.sw_notch_en.isChecked(),
            "auto_hide_mode": self.cmb_notch_mode.currentData() or "intellihide",
            "hud_style": self.cmb_hud_style.currentData() or "in_notch",
            "idle_style": self.cmb_idle_style.currentData() or "minimal",
            "peek_on_hover": self.sw_notch_peek.isChecked(),
            "show_hud_popups": self.sw_notch_hud.isChecked(),
            "caps_lock_hud": self.sw_notch_caps.isChecked(),
            "full_charge_target": int(self.slider_full_bat.value()),
            "download_alerts": self.sw_notch_dl.isChecked(),
            "usb_eject_alerts": self.sw_notch_usb.isChecked(),
            "live_audio_spectrum": self.sw_notch_spec.isChecked(),
            "ambient_album_glow": self.sw_notch_glow.isChecked(),
            "hide_from_capture": self.sw_notch_cap_hide.isChecked(),
            "hide_in_fullscreen": self.sw_notch_fs.isChecked(),
            "enable_file_shelf": self.sw_notch_shelf.isChecked(),
            "dev_api_enabled": self.sw_notch_api.isChecked(),
        })

        new_cfg = {
            "theme": self.cmb_theme.currentData() or "dark_glass",
            "language": self.cmb_language.currentData() or "auto",
            "performance_mode": self.cmb_perf.currentData() or "auto",
            "monitor_index": int(self.cmb_monitor.currentData() or 0),
            "dock": {
                "auto_hide_mode": self.cmb_autohide.currentData() or "intellihide",
                "hide_windows_taskbar": self.sw_hide_taskbar.isChecked(),
                "magnification": self.sw_magnify.isChecked(),
                "magnify_strength": round(self.slider_mag.value() / 100.0, 2),
                "show_running_apps": self.sw_running.isChecked(),
                "show_downloads_stack": self.sw_downloads.isChecked(),
                "base_size": float(self.slider_size.value()),
                "items": list(self.pinned_apps),
            },
            "notch": notch_merged,
        }
        self.config_saved.emit(new_cfg)
        self.settings_saved.emit(new_cfg)
        self.accept()


# Alias kompatibilitas mundur
NusaSettingsDialog = GedsSettingsDialog
DockSettingsDialog = GedsSettingsDialog
