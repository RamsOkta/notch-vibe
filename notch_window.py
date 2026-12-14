"""
Nusa MacBook Pro Living Notch (macOS Sequoia Dynamic Notch Edition)
===================================================================
Menghadirkan pengalaman MacBook Pro Dynamic Notch / BoringNotch / Alcove secara autentik:
- Geometri Notch Hitam Pekat OLED (#000000) presisi dengan telinga melengkung khas MacBook Pro.
- Anti-Clipping HiDPI: Teks baterai 100% / ⚡100% + Mini Cover Art tampil utuh tajam di semua skala DPI.
- Tab-Aware Smart Intellihide:
  * Saat aplikasi/browser dimaksimalkan (fullscreen) sehingga tab berada di bagian atas layar,
    Notch otomatis meluncur naik ke atas bezel (0 piksel menghalangi klik tab browser!).
  * Sentuhkan & tahan kursor ~0.25 detik tepat di garis paling atas-tengah layar untuk memanggil Notch kapan saja.
  * Otomatis meluncur turun kembali saat di Desktop atau tidak ada tab jendela yang tertutup.
  * Juga mendukung 'MacBook Bezel Mode' (menurunkan batas atas jendela maximize di bawah Notch).
- Hardware HUD Pop-ups Real-time (Volume, Brightness, Battery Charging).
- Hub Multi-Tab MacBook Notch: Musik & Lirik Karaoke, AirDrop File Shelf (Drag-In & Drag-Out), Kalender & Sistem.
"""

import os
import subprocess
import ctypes
from datetime import datetime

from PyQt6.QtCore import (
    Qt, QTimer, QPropertyAnimation, QRect, QRectF, QPointF, QEasingCurve,
    pyqtProperty, QParallelAnimationGroup, pyqtSignal, QSize
)
from PyQt6.QtGui import (
    QColor, QPainter, QPainterPath, QFont, QAction, QCursor,
    QLinearGradient, QRadialGradient, QPen, QBrush, QRegion, QFontMetrics
)
from PyQt6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QMenu, QGraphicsOpacityEffect, QFrame, QStackedWidget, QSizePolicy
)

from config import (
    IS_WINDOWS,
    COMPACT_W, COMPACT_H,
    COMPACT_MUSIC_W, COMPACT_MUSIC_H,
    HUD_W, HUD_H,
    MUSIC_W, MUSIC_H,
    LYRICS_W, LYRICS_H,
    TRAY_W, TRAY_H,
    UTILITY_W, UTILITY_H,
    CANVAS_W, CANVAS_H,
    EAR_RADIUS,
    FONT_FAMILY,
    UI_FONT,
)
from widgets import (
    AppleWaveform,
    AppleAlbumArtWidget,
    SmoothProgressBar,
    AppleLyricsWidget,
    MediaIconButton,
    StatusRingWidget,
    MacCapsuleSlider,
    MacCalendarWidget,
    AirDropShelfWidget,
)
from media import MediaWorker
from system_api import (
    SystemAudioController,
    SystemBrightnessController,
    SystemStatsMonitor,
    WindowManagerWin32,
    compute_performance_profile,
    set_window_click_through,
    load_nusa_config,
)


class _DynamicStackedWidget(QStackedWidget):
    """QStackedWidget yang ukurannya selalu mengikuti halaman aktif saja (anti-meluber di HiDPI!)."""
    def sizeHint(self) -> QSize:
        w = self.currentWidget()
        return w.sizeHint() if w is not None else super().sizeHint()

    def minimumSizeHint(self) -> QSize:
        w = self.currentWidget()
        return w.minimumSizeHint() if w is not None else super().minimumSizeHint()


class _NotchTabPill(QPushButton):
    """Tombol tab segmen pill minimalis khas macOS Dynamic Notch header."""
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFixedHeight(20)
        self._active = False
        self._apply_style()

    def set_active(self, active: bool):
        if self._active != active:
            self._active = active
            self._apply_style()

    def _apply_style(self):
        if self._active:
            self.setStyleSheet(f"""
                QPushButton {{
                    background-color: rgba(255, 255, 255, 0.18);
                    color: #FFFFFF;
                    border: none;
                    border-radius: 10px;
                    padding: 0 10px;
                    font-family: {FONT_FAMILY};
                    font-size: 10px;
                    font-weight: 600;
                }}
            """)
        else:
            self.setStyleSheet(f"""
                QPushButton {{
                    background-color: transparent;
                    color: rgba(255, 255, 255, 0.55);
                    border: none;
                    border-radius: 10px;
                    padding: 0 10px;
                    font-family: {FONT_FAMILY};
                    font-size: 10px;
                    font-weight: 500;
                }}
                QPushButton:hover {{
                    background-color: rgba(255, 255, 255, 0.08);
                    color: rgba(255, 255, 255, 0.88);
                }}
            """)


class LivingNotch(QWidget):
    """MacBook Pro Dynamic Notch lengkap dengan Tab-Aware Intellihide, HUD, AirDrop Shelf, & Kalender."""

    settings_requested = pyqtSignal()

    def __init__(
        self,
        config: dict | None = None,
        audio_ctrl: SystemAudioController | None = None,
        brightness_ctrl: SystemBrightnessController | None = None,
        stats_monitor: SystemStatsMonitor | None = None,
        win_manager: WindowManagerWin32 | None = None,
        shared_worker: MediaWorker | None = None,
    ):
        super().__init__()
        self.nusa_config = config if config is not None else load_nusa_config()
        self.notch_cfg = self.nusa_config.get("notch", {})

        self._owns_audio = audio_ctrl is None
        self.audio_ctrl = audio_ctrl if audio_ctrl is not None else SystemAudioController()
        self.brightness_ctrl = brightness_ctrl if brightness_ctrl is not None else SystemBrightnessController()
        self.stats_monitor = stats_monitor if stats_monitor is not None else SystemStatsMonitor()
        self.win_manager = win_manager if win_manager is not None else WindowManagerWin32()

        # State utama & Intellihide anti-tutupi tab browser
        self.is_expanded = False
        self.is_pinned = False
        self.active_tab = "music"     # 'music', 'tray', 'utility'
        self.music_submode = "music"  # 'music' atau 'lyrics'
        self.is_hud_active = False
        self.is_hidden_fullscreen = False
        self.is_tabs_covered = False
        self.is_tucked_up = False
        self._edge_dwell_ticks = 0

        # State media & visual
        self.last_position = 0.0
        self.track_duration = 210.0
        self.is_playing = False
        self.has_media = False
        self.current_title = "Tidak ada musik"
        self.current_artist = "Putar Spotify / YouTube"
        self.battery_pct = 100
        self._prev_charging: bool | None = None
        self.accent_color = QColor(56, 189, 248)
        self._last_el_txt = ""
        self._last_rem_txt = ""
        self._last_clock_txt = ""

        self._last_vol, self._last_muted = self.audio_ctrl.get_volume()
        self._last_bright = self.brightness_ctrl.get_brightness()

        # Geometri animasi (termasuk _slide_y untuk meluncur naik saat tab browser fullscreen!)
        self._notch_w = COMPACT_W
        self._notch_h = COMPACT_H
        self._slide_y = 0.0
        self._morph_progress = 0.0

        self.perf_profile = compute_performance_profile(
            self.nusa_config.get("performance_mode", "auto"), 60.0
        )

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFixedSize(CANVAS_W, CANVAS_H)

        self._init_ui()
        self._init_animations()
        self._init_timers()

        self._setup_screen_handling()
        self._reposition_center()
        self._apply_performance_profile()
        self._update_mask_and_layout()

        self._owns_worker = shared_worker is None
        self.worker = shared_worker if shared_worker is not None else MediaWorker()
        self.worker.media_updated.connect(self._on_media_updated)
        self.worker.lyrics_updated.connect(self._on_lyrics_updated)
        self.worker.artwork_updated.connect(self._on_artwork_updated)
        if self._owns_worker:
            self.worker.start_worker()

        app = QApplication.instance()
        if app:
            app.aboutToQuit.connect(self._cleanup_on_quit)

    def _cleanup_on_quit(self):
        if self._owns_worker and self.worker:
            self.worker.stop_worker()
        if self._owns_audio and self.audio_ctrl:
            self.audio_ctrl.close()

    # =========================================================================
    # Animated Properties
    # =========================================================================

    @pyqtProperty(float)
    def notchWidth(self) -> float:
        return self._notch_w

    @notchWidth.setter
    def notchWidth(self, val: float):
        self._notch_w = val
        self._update_mask_and_layout()
        self.update()

    @pyqtProperty(float)
    def notchHeight(self) -> float:
        return self._notch_h

    @notchHeight.setter
    def notchHeight(self, val: float):
        self._notch_h = val
        self._update_mask_and_layout()
        self.update()

    @pyqtProperty(float)
    def notchSlideY(self) -> float:
        return self._slide_y

    @notchSlideY.setter
    def notchSlideY(self, val: float):
        self._slide_y = val
        self._update_mask_and_layout()
        self.update()

    @pyqtProperty(float)
    def morphProgress(self) -> float:
        return self._morph_progress

    @morphProgress.setter
    def morphProgress(self, val: float):
        self._morph_progress = val
        self.update()

    # =========================================================================
    # Konfigurasi Dinamis & Multi-Monitor
    # =========================================================================

    def apply_config(self, cfg: dict):
        self.nusa_config = cfg
        self.notch_cfg = cfg.get("notch", {})
        enabled = self.notch_cfg.get("enabled", True)
        self.setVisible(enabled)

        self._reposition_center()
        self._apply_performance_profile()

        if not self.notch_cfg.get("hide_in_fullscreen", True) and self.is_hidden_fullscreen:
            self.is_hidden_fullscreen = False
            self.setWindowOpacity(1.0)

        mode = self.notch_cfg.get("auto_hide_mode", "intellihide")
        if mode != "intellihide" and self.is_tucked_up:
            self._untuck_notch()
        else:
            self._check_window_overlap_and_fullscreen()
        self.update()

    def _get_target_screen(self):
        screens = QApplication.screens()
        idx = int(self.nusa_config.get("monitor_index", 0))
        if 0 <= idx < len(screens):
            return screens[idx]
        return QApplication.primaryScreen() or (screens[0] if screens else None)

    def _apply_performance_profile(self):
        scr = self._get_target_screen()
        hz = scr.refreshRate() if scr else 60.0
        self.perf_profile = compute_performance_profile(
            self.nusa_config.get("performance_mode", "auto"), hz
        )
        self.waveform.set_interval(self.perf_profile["waveform_ms"])
        self.hud_poll_timer.setInterval(self.perf_profile["hud_poll_ms"])
        self.overlap_timer.setInterval(self.perf_profile["fg_poll_ms"])

    def _setup_screen_handling(self):
        app = QApplication.instance()
        if app:
            app.primaryScreenChanged.connect(self._on_screen_topology_changed)
            app.screenAdded.connect(self._on_screen_topology_changed)
            app.screenRemoved.connect(self._on_screen_topology_changed)
        self._bind_all_screens()

    def _bind_all_screens(self):
        for scr in QApplication.screens():
            for sig in (scr.geometryChanged, scr.logicalDotsPerInchChanged):
                try:
                    sig.disconnect(self._on_screen_topology_changed)
                except Exception:
                    pass
                sig.connect(self._on_screen_topology_changed)

    def _on_screen_topology_changed(self, *args):
        self._bind_all_screens()
        self._reposition_center()
        QTimer.singleShot(150, self._reposition_center)
        QTimer.singleShot(500, self._reposition_center)

    def _reposition_center(self, *args):
        screen = self._get_target_screen()
        if not screen:
            return
        handle = self.windowHandle()
        if handle and handle.screen() != screen:
            handle.setScreen(screen)
        geom = screen.geometry()
        win_x = geom.x() + (geom.width() - CANVAS_W) // 2
        win_y = geom.y()
        self.move(win_x, win_y)
        self._update_mask_and_layout()
        self.update()

    def _get_pill_rect(self) -> QRectF:
        x = (float(self.width()) - self._notch_w) / 2.0
        return QRectF(x, self._slide_y, self._notch_w, self._notch_h)

    def _apply_tight_or_hidden_mask(self):
        """
        Saat Notch bersembunyi di atas bezel (is_tucked_up) atau video F11 fullscreen,
        aktifkan WS_EX_TRANSPARENT + mask 1x1 agar 100% tab browser & tombol close/minimize
        di atas layar BEBAS DIKLIK tanpa terhalang 1 piksel pun!
        """
        hidden_now = (self.is_tucked_up and not self.is_expanded and not self.is_hud_active) or self.is_hidden_fullscreen
        set_window_click_through(int(self.winId()), hidden_now)
        if hidden_now:
            self.setMask(QRegion(0, 0, 1, 1))
            return
        rect = self._get_pill_rect()
        vis_bottom = int(rect.bottom()) + 6
        if vis_bottom <= 1:
            set_window_click_through(int(self.winId()), True)
            self.setMask(QRegion(0, 0, 1, 1))
        else:
            self.setMask(QRegion(int(rect.x()) - 2, 0, int(rect.width()) + 4, vis_bottom))

    def _update_mask_and_layout(self):
        if not hasattr(self, "inner_container"):
            return
        rect = self._get_pill_rect()
        ear = EAR_RADIUS
        inner_x = int(rect.x() + ear + 6)
        inner_w = int(rect.width() - (ear + 6) * 2)
        inner_h = int(rect.height() - 4)
        self.inner_container.setGeometry(inner_x, int(2 + self._slide_y), max(120, inner_w), max(24, inner_h))

        is_animating = hasattr(self, "anim_group") and self.anim_group.state() == QParallelAnimationGroup.State.Running
        if not is_animating:
            self._apply_tight_or_hidden_mask()

    # =========================================================================
    # UI Construction (Anti-Clipping Battery + Dead-Center Clock)
    # =========================================================================

    def _init_ui(self):
        self.inner_container = QWidget(self)
        self.inner_container.setMouseTracking(True)

        self.root_layout = QVBoxLayout(self.inner_container)
        self.root_layout.setContentsMargins(6, 3, 6, 6)
        self.root_layout.setSpacing(6)

        # =====================================================================
        # 1. HEADER BAR (Tanpa QStackedWidget di tengah agar baterai TIDAK PERNAH terjepit!)
        # =====================================================================
        self.header_stack = QStackedWidget(self)
        self.header_stack.setFixedHeight(26)

        self.std_header = QWidget()
        header_bar = QHBoxLayout(self.std_header)
        header_bar.setContentsMargins(2, 0, 2, 0)
        header_bar.setSpacing(4)

        # Sisi Kiri: Mini Album Art + Battery Ring + Persentase Utuh Anti-Kepotong
        self.left_header_widget = QWidget()
        left_box = QHBoxLayout(self.left_header_widget)
        left_box.setContentsMargins(0, 0, 0, 0)
        left_box.setSpacing(5)

        self.mini_art = AppleAlbumArtWidget(self, size=18, corner_radius=4.5)
        self.mini_art.hide()
        left_box.addWidget(self.mini_art)

        self.status_ring = StatusRingWidget(self)
        self.status_ring.battery_changed.connect(self._on_battery_changed)
        left_box.addWidget(self.status_ring)

        self.battery_label = QLabel(f"{self.status_ring.percent}%")
        self.battery_label.setFont(QFont(UI_FONT, 8, QFont.Weight.DemiBold))
        self.battery_label.setMinimumWidth(44)
        self.battery_label.setStyleSheet(f"color: rgba(255, 255, 255, 0.85); font-family: {FONT_FAMILY};")
        left_box.addWidget(self.battery_label)
        left_box.addStretch()
        self.left_header_widget.setFixedWidth(74)
        header_bar.addWidget(self.left_header_widget)

        # Sisi Tengah: Jam Dead-Center (saat compact) & Segmented Pill Tabs (saat expanded)
        center_holder = QWidget()
        center_lay = QHBoxLayout(center_holder)
        center_lay.setContentsMargins(0, 0, 0, 0)
        center_lay.setSpacing(0)
        center_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.header_date_time = QLabel("<b>15:00</b>")
        self.header_date_time.setFont(QFont(UI_FONT, 9))
        self.header_date_time.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.header_date_time.setStyleSheet(f"color: #FFFFFF; font-family: {FONT_FAMILY};")
        center_lay.addWidget(self.header_date_time)

        self.tab_capsule = QFrame()
        self.tab_capsule.setStyleSheet("background-color: rgba(255, 255, 255, 0.07); border-radius: 11px;")
        tc_lay = QHBoxLayout(self.tab_capsule)
        tc_lay.setContentsMargins(2, 1, 2, 1)
        tc_lay.setSpacing(2)

        self.tab_btn_music = _NotchTabPill("Musik")
        self.tab_btn_music.set_active(True)
        self.tab_btn_music.clicked.connect(lambda: self._switch_tab("music"))

        self.tab_btn_tray = _NotchTabPill("Tray")
        self.tab_btn_tray.clicked.connect(lambda: self._switch_tab("tray"))

        self.tab_btn_util = _NotchTabPill("Kalender")
        self.tab_btn_util.clicked.connect(lambda: self._switch_tab("utility"))

        tc_lay.addWidget(self.tab_btn_music)
        tc_lay.addWidget(self.tab_btn_tray)
        tc_lay.addWidget(self.tab_btn_util)
        self.tab_capsule.hide()
        center_lay.addWidget(self.tab_capsule)

        header_bar.addWidget(center_holder, stretch=1)

        # Sisi Kanan: Lebar simetris dengan sisi kiri agar jam & tab selalu 100% di tengah!
        self.right_header_widget = QWidget()
        right_box = QHBoxLayout(self.right_header_widget)
        right_box.setContentsMargins(0, 0, 0, 0)
        right_box.setSpacing(5)
        right_box.addStretch()

        self.expanded_clock = QLabel("15:00")
        self.expanded_clock.setFont(QFont(UI_FONT, 8, QFont.Weight.Bold))
        self.expanded_clock.setStyleSheet(f"color: rgba(255, 255, 255, 0.80); font-family: {FONT_FAMILY};")
        self.expanded_clock.hide()
        right_box.addWidget(self.expanded_clock)

        self.btn_pin = MediaIconButton("pin", size=17, parent=self)
        self.btn_pin.setToolTip("Kunci Notch Tetap Terbuka (Stay Open)")
        self.btn_pin.clicked.connect(self._toggle_pin)
        right_box.addWidget(self.btn_pin)

        self.btn_settings = MediaIconButton("settings", size=16, parent=self)
        self.btn_settings.setToolTip("Pengaturan Nusa macOS")
        self.btn_settings.clicked.connect(self.settings_requested.emit)
        self.btn_settings.hide()
        right_box.addWidget(self.btn_settings)

        self.waveform = AppleWaveform(self)
        right_box.addWidget(self.waveform)
        self.right_header_widget.setFixedWidth(74)
        header_bar.addWidget(self.right_header_widget)

        self.header_stack.addWidget(self.std_header)

        # --- Header Page 1: Hardware HUD Pop-up Bar ---
        self.hud_header = QWidget()
        hud_lay = QHBoxLayout(self.hud_header)
        hud_lay.setContentsMargins(6, 0, 6, 0)
        hud_lay.setSpacing(10)

        self.hud_icon = MediaIconButton("volume_high", size=18, parent=self)
        self.hud_icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        hud_lay.addWidget(self.hud_icon)

        self.hud_label = QLabel("Volume")
        self.hud_label.setFont(QFont(UI_FONT, 8, QFont.Weight.DemiBold))
        self.hud_label.setStyleSheet(f"color: rgba(255, 255, 255, 0.85); font-family: {FONT_FAMILY};")
        hud_lay.addWidget(self.hud_label)

        self.hud_bar = SmoothProgressBar(self)
        self.hud_bar.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        hud_lay.addWidget(self.hud_bar, stretch=1)

        self.hud_val = QLabel("50%")
        self.hud_val.setFont(QFont(UI_FONT, 8, QFont.Weight.Bold))
        self.hud_val.setStyleSheet(f"color: #FFFFFF; font-family: {FONT_FAMILY}; min-width: 36px;")
        self.hud_val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        hud_lay.addWidget(self.hud_val)

        self.header_stack.addWidget(self.hud_header)
        self.root_layout.addWidget(self.header_stack)

        # =====================================================================
        # 2. CONTAINER KONTEN EXPANDED (_DynamicStackedWidget bebas QGraphicsEffect bug di 150% HiDPI & 0 overhead!)
        # =====================================================================
        self.stack_container = _DynamicStackedWidget(self)
        self.stack_container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        # --- Page 0: Music Dashboard ---
        self.music_page = QWidget()
        music_layout = QVBoxLayout(self.music_page)
        music_layout.setContentsMargins(4, 2, 4, 2)
        music_layout.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.setSpacing(12)

        self.m1_art = AppleAlbumArtWidget(self, size=60, corner_radius=11.0)
        self.m1_art.accent_color_changed.connect(self._on_accent_color_changed)
        top_row.addWidget(self.m1_art)

        m1_col = QVBoxLayout()
        m1_col.setSpacing(2)
        m1_col.setContentsMargins(0, 2, 0, 2)

        self.m1_title = QLabel("Tidak ada musik")
        self.m1_title.setFont(QFont(UI_FONT, 11, QFont.Weight.Bold))
        self.m1_title.setMinimumHeight(22)
        self.m1_title.setStyleSheet(f"color: #FFFFFF; font-family: {FONT_FAMILY}; font-weight: 700;")

        self.m1_artist = QLabel("Putar Spotify / YouTube")
        self.m1_artist.setFont(QFont(UI_FONT, 8))
        self.m1_artist.setMinimumHeight(16)
        self.m1_artist.setStyleSheet(f"color: rgba(255, 255, 255, 0.56); font-family: {FONT_FAMILY};")

        m1_col.addStretch()
        m1_col.addWidget(self.m1_title)
        m1_col.addWidget(self.m1_artist)
        m1_col.addStretch()
        top_row.addLayout(m1_col, stretch=1)

        self.btn_goto_lyrics = MediaIconButton("arrow_right", size=24, parent=self)
        self.btn_goto_lyrics.setToolTip("Buka Mode Lirik Karaoke")
        self.btn_goto_lyrics.clicked.connect(self._toggle_lyrics_submode)
        top_row.addWidget(self.btn_goto_lyrics)
        music_layout.addLayout(top_row)

        scrub_row = QHBoxLayout()
        scrub_row.setContentsMargins(2, 0, 2, 0)
        scrub_row.setSpacing(8)

        self.m1_elapsed = QLabel("00:00")
        self.m1_elapsed.setFont(QFont(UI_FONT, 8, QFont.Weight.Medium))
        self.m1_elapsed.setStyleSheet(f"color: rgba(255, 255, 255, 0.65); font-family: {FONT_FAMILY}; min-width: 32px;")

        self.m1_prog = SmoothProgressBar(self)
        self.m1_prog.seek_requested.connect(self._on_seek_requested)

        self.m1_remaining = QLabel("-00:00")
        self.m1_remaining.setFont(QFont(UI_FONT, 8, QFont.Weight.Medium))
        self.m1_remaining.setStyleSheet(f"color: rgba(255, 255, 255, 0.65); font-family: {FONT_FAMILY}; min-width: 36px;")
        self.m1_remaining.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        scrub_row.addWidget(self.m1_elapsed)
        scrub_row.addWidget(self.m1_prog, stretch=1)
        scrub_row.addWidget(self.m1_remaining)
        music_layout.addLayout(scrub_row)

        ctl_row = QHBoxLayout()
        ctl_row.setContentsMargins(4, 0, 4, 0)
        ctl_row.setSpacing(16)

        self.m1_btn_lyrics = MediaIconButton("lyrics_bubble", size=20, parent=self)
        self.m1_btn_lyrics.setToolTip("Tampilkan Lirik Tersinkronisasi")
        self.m1_btn_lyrics.clicked.connect(self._toggle_lyrics_submode)
        ctl_row.addWidget(self.m1_btn_lyrics)
        ctl_row.addStretch()

        self.m1_btn_prev = MediaIconButton("prev", size=22, parent=self)
        self.m1_btn_prev.clicked.connect(lambda: self.worker.send_command("prev"))

        self.m1_btn_play = MediaIconButton("play", size=26, parent=self)
        self.m1_btn_play.clicked.connect(lambda: self.worker.send_command("play_pause"))

        self.m1_btn_next = MediaIconButton("next", size=22, parent=self)
        self.m1_btn_next.clicked.connect(lambda: self.worker.send_command("next"))

        ctl_row.addWidget(self.m1_btn_prev)
        ctl_row.addWidget(self.m1_btn_play)
        ctl_row.addWidget(self.m1_btn_next)
        ctl_row.addStretch()

        self.m1_btn_mute = MediaIconButton("volume_mute" if self._last_muted else "volume_high", size=20, parent=self)
        self.m1_btn_mute.setToolTip("Bisukan / Bunyikan Audio")
        self.m1_btn_mute.clicked.connect(self._toggle_mute)
        ctl_row.addWidget(self.m1_btn_mute)

        music_layout.addLayout(ctl_row)
        self.stack_container.addWidget(self.music_page)

        # --- Page 1: Side-by-Side Live Karaoke Lyrics ---
        self.lyrics_page = QWidget()
        lyr_layout = QHBoxLayout(self.lyrics_page)
        lyr_layout.setContentsMargins(2, 0, 2, 0)
        lyr_layout.setSpacing(10)

        left_player = QWidget()
        left_player.setFixedWidth(210)
        lp_lay = QVBoxLayout(left_player)
        lp_lay.setContentsMargins(0, 2, 0, 2)
        lp_lay.setSpacing(6)

        lp_top = QHBoxLayout()
        lp_top.setSpacing(8)
        self.m2_art = AppleAlbumArtWidget(self, size=48, corner_radius=9.0)
        lp_top.addWidget(self.m2_art)

        lp_col = QVBoxLayout()
        lp_col.setSpacing(2)
        self.m2_title = QLabel("Tidak ada musik")
        self.m2_title.setFont(QFont(UI_FONT, 10, QFont.Weight.Bold))
        self.m2_title.setStyleSheet(f"color: #FFFFFF; font-family: {FONT_FAMILY}; font-weight: 700;")
        self.m2_artist = QLabel("Putar Spotify / YouTube")
        self.m2_artist.setFont(QFont(UI_FONT, 8))
        self.m2_artist.setStyleSheet(f"color: rgba(255, 255, 255, 0.52); font-family: {FONT_FAMILY};")
        lp_col.addWidget(self.m2_title)
        lp_col.addWidget(self.m2_artist)
        lp_top.addLayout(lp_col, stretch=1)
        lp_lay.addLayout(lp_top)

        lp_scrub = QHBoxLayout()
        lp_scrub.setSpacing(6)
        self.m2_elapsed = QLabel("00:00")
        self.m2_elapsed.setFont(QFont(UI_FONT, 7, QFont.Weight.Medium))
        self.m2_elapsed.setStyleSheet(f"color: rgba(255, 255, 255, 0.65); font-family: {FONT_FAMILY}; min-width: 28px;")
        self.m2_prog = SmoothProgressBar(self)
        self.m2_prog.seek_requested.connect(self._on_seek_requested)
        self.m2_remaining = QLabel("-00:00")
        self.m2_remaining.setFont(QFont(UI_FONT, 7, QFont.Weight.Medium))
        self.m2_remaining.setStyleSheet(f"color: rgba(255, 255, 255, 0.65); font-family: {FONT_FAMILY}; min-width: 32px;")
        self.m2_remaining.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lp_scrub.addWidget(self.m2_elapsed)
        lp_scrub.addWidget(self.m2_prog, stretch=1)
        lp_scrub.addWidget(self.m2_remaining)
        lp_lay.addLayout(lp_scrub)

        lp_ctl = QHBoxLayout()
        lp_ctl.setSpacing(12)
        self.m2_btn_lyrics = MediaIconButton("lyrics_bubble", size=18, parent=self)
        self.m2_btn_lyrics.set_active(True)
        self.m2_btn_lyrics.clicked.connect(self._toggle_lyrics_submode)
        lp_ctl.addWidget(self.m2_btn_lyrics)
        lp_ctl.addStretch()

        self.m2_btn_prev = MediaIconButton("prev", size=18, parent=self)
        self.m2_btn_prev.clicked.connect(lambda: self.worker.send_command("prev"))
        self.m2_btn_play = MediaIconButton("play", size=22, parent=self)
        self.m2_btn_play.clicked.connect(lambda: self.worker.send_command("play_pause"))
        self.m2_btn_next = MediaIconButton("next", size=18, parent=self)
        self.m2_btn_next.clicked.connect(lambda: self.worker.send_command("next"))

        lp_ctl.addWidget(self.m2_btn_prev)
        lp_ctl.addWidget(self.m2_btn_play)
        lp_ctl.addWidget(self.m2_btn_next)
        lp_ctl.addStretch()
        lp_lay.addLayout(lp_ctl)
        lyr_layout.addWidget(left_player)

        v_div1 = QFrame()
        v_div1.setFixedWidth(1)
        v_div1.setFixedHeight(108)
        v_div1.setStyleSheet("background-color: rgba(255, 255, 255, 0.12); border: none;")
        lyr_layout.addWidget(v_div1)

        self.lyrics_widget = AppleLyricsWidget(self)
        lyr_layout.addWidget(self.lyrics_widget, stretch=1)
        self.stack_container.addWidget(self.lyrics_page)

        # --- Page 2: AirDrop File Shelf ---
        self.tray_page = AirDropShelfWidget(self)
        self.tray_page.files_changed.connect(self._on_shelf_files_changed)
        self.stack_container.addWidget(self.tray_page)

        # --- Page 3: Kalender + Live CPU/RAM + Sliders ---
        self.utility_page = QWidget()
        util_lay = QHBoxLayout(self.utility_page)
        util_lay.setContentsMargins(4, 2, 4, 2)
        util_lay.setSpacing(12)

        self.calendar_widget = MacCalendarWidget(self)
        self.calendar_widget.setFixedWidth(206)
        util_lay.addWidget(self.calendar_widget)

        v_div2 = QFrame()
        v_div2.setFixedWidth(1)
        v_div2.setStyleSheet("background-color: rgba(255, 255, 255, 0.12); border: none;")
        util_lay.addWidget(v_div2)

        right_util = QVBoxLayout()
        right_util.setContentsMargins(0, 2, 0, 2)
        right_util.setSpacing(8)

        stat_row = QHBoxLayout()
        stat_row.setSpacing(8)

        self.cpu_pill = QLabel("CPU  --%")
        self.cpu_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cpu_pill.setFixedHeight(26)
        self.cpu_pill.setStyleSheet(f"""
            background-color: rgba(255, 255, 255, 0.08);
            border: 1px solid rgba(255, 255, 255, 0.12);
            border-radius: 8px;
            color: #38BDF8;
            font-family: {FONT_FAMILY};
            font-size: 10px;
            font-weight: 700;
        """)

        self.ram_pill = QLabel("RAM  --%")
        self.ram_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ram_pill.setFixedHeight(26)
        self.ram_pill.setStyleSheet(f"""
            background-color: rgba(255, 255, 255, 0.08);
            border: 1px solid rgba(255, 255, 255, 0.12);
            border-radius: 8px;
            color: #A78BFA;
            font-family: {FONT_FAMILY};
            font-size: 10px;
            font-weight: 700;
        """)
        stat_row.addWidget(self.cpu_pill, stretch=1)
        stat_row.addWidget(self.ram_pill, stretch=1)
        right_util.addLayout(stat_row)

        self.util_vol_slider = MacCapsuleSlider("volume", self._last_vol, self, compact=True)
        self.util_vol_slider.value_changed.connect(self._on_util_volume_changed)
        self.util_vol_slider.icon_clicked.connect(self._toggle_mute)
        right_util.addWidget(self.util_vol_slider)

        self.util_bright_slider = MacCapsuleSlider("brightness", self._last_bright or 50, self, compact=True)
        self.util_bright_slider.set_hw_supported(self._last_bright is not None)
        self.util_bright_slider.value_changed.connect(self._on_util_brightness_changed)
        right_util.addWidget(self.util_bright_slider)

        act_row = QHBoxLayout()
        act_row.setSpacing(8)
        act_row.addWidget(self._make_quick_btn("Tangkapan", self._action_screenshot))
        act_row.addWidget(self._make_quick_btn("Kunci PC", self._action_lock_pc))
        act_row.addWidget(self._make_quick_btn("Setelan", self.settings_requested.emit))
        right_util.addLayout(act_row)

        util_lay.addLayout(right_util, stretch=1)
        self.stack_container.addWidget(self.utility_page)

        self.stack_container.hide()
        self.root_layout.addWidget(self.stack_container, stretch=1)

    def _sync_header_side_widths(self):
        """Menjaga keseimbangan simetris kiri-kanan agar jam/tab selalu 100% di tengah & teks tidak pernah kepotong."""
        if self.is_expanded:
            self.left_header_widget.setFixedWidth(116)
            self.right_header_widget.setFixedWidth(116)
        elif self.mini_art.isVisible():
            self.left_header_widget.setFixedWidth(98)
            self.right_header_widget.setFixedWidth(98)
        else:
            self.left_header_widget.setFixedWidth(74)
            self.right_header_widget.setFixedWidth(74)

    def _make_quick_btn(self, label: str, slot) -> QPushButton:
        btn = QPushButton(label)
        btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn.setFixedHeight(26)
        btn.setStyleSheet(f"""
            QPushButton {{
                background-color: rgba(255, 255, 255, 0.09);
                border: 1px solid rgba(255, 255, 255, 0.13);
                border-radius: 8px;
                color: rgba(255, 255, 255, 0.90);
                font-family: {FONT_FAMILY};
                font-size: 10px;
                font-weight: 600;
                padding: 0 6px;
            }}
            QPushButton:hover {{
                background-color: rgba(10, 132, 255, 0.78);
                border-color: rgba(10, 132, 255, 0.95);
                color: #FFFFFF;
            }}
        """)
        btn.clicked.connect(slot)
        return btn

    # =========================================================================
    # Animasi & Timers (Termasuk Slide-Up Tab-Aware Intellihide!)
    # =========================================================================

    def _init_animations(self):
        self.anim_w = QPropertyAnimation(self, b"notchWidth")
        self.anim_h = QPropertyAnimation(self, b"notchHeight")
        self.anim_slide = QPropertyAnimation(self, b"notchSlideY")
        self.anim_morph = QPropertyAnimation(self, b"morphProgress")

        self.anim_group = QParallelAnimationGroup(self)
        self.anim_group.addAnimation(self.anim_w)
        self.anim_group.addAnimation(self.anim_h)
        self.anim_group.addAnimation(self.anim_slide)
        self.anim_group.addAnimation(self.anim_morph)
        self.anim_group.finished.connect(self._on_animation_finished)

    def _animate_geometry(
        self,
        target_w: float,
        target_h: float,
        target_slide_y: float = 0.0,
        duration: int = 270,
        show_content: bool = False,
    ):
        self.anim_group.stop()

        if show_content or target_slide_y >= -0.5:
            set_window_click_through(int(self.winId()), False)
        max_w = max(self._notch_w, target_w)
        max_h = max(self._notch_h, target_h)
        trans_x = int((self.width() - max_w) / 2.0)
        self.setMask(QRegion(trans_x - 14, 0, int(max_w) + 28, int(max_h) + 22))

        if show_content and self.perf_profile["mode"] != "battery":
            curve = QEasingCurve(QEasingCurve.Type.OutBack)
            curve.setOvershoot(0.42)
        else:
            curve = QEasingCurve(QEasingCurve.Type.OutCubic)

        self.anim_w.setDuration(duration)
        self.anim_w.setEasingCurve(curve)
        self.anim_w.setStartValue(self._notch_w)
        self.anim_w.setEndValue(target_w)

        self.anim_h.setDuration(duration)
        self.anim_h.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim_h.setStartValue(self._notch_h)
        self.anim_h.setEndValue(target_h)

        self.anim_slide.setDuration(duration)
        self.anim_slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim_slide.setStartValue(self._slide_y)
        self.anim_slide.setEndValue(target_slide_y)

        self.anim_morph.setDuration(duration)
        self.anim_morph.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim_morph.setStartValue(self._morph_progress)
        self.anim_morph.setEndValue(1.0 if show_content else 0.0)

        self.anim_group.start()

    def _init_timers(self):
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self._update_clock)
        self.clock_timer.start(1000)
        self._update_clock()

        self.collapse_timer = QTimer(self)
        self.collapse_timer.setSingleShot(True)
        self.collapse_timer.timeout.connect(self._collapse_notch)

        self.watchdog_timer = QTimer(self)
        self.watchdog_timer.setInterval(130)
        self.watchdog_timer.timeout.connect(self._watchdog_check)

        self.hud_poll_timer = QTimer(self)
        self.hud_poll_timer.setInterval(260)
        self.hud_poll_timer.timeout.connect(self._poll_hardware_hud)
        self.hud_poll_timer.start()

        self.hud_hide_timer = QTimer(self)
        self.hud_hide_timer.setSingleShot(True)
        self.hud_hide_timer.setInterval(1500)
        self.hud_hide_timer.timeout.connect(self._dismiss_hud)

        self.stats_timer = QTimer(self)
        self.stats_timer.setInterval(1100)
        self.stats_timer.timeout.connect(self._refresh_utility_stats)

        # Per-Monitor Tab Overlap & Fullscreen Watcher (anti-tutupi tab browser!)
        self.overlap_timer = QTimer(self)
        self.overlap_timer.setInterval(260)
        self.overlap_timer.timeout.connect(self._check_window_overlap_and_fullscreen)
        self.overlap_timer.start()

        # Top-Bezel Edge Summon Watcher (hanya memicu jika kursor ditahan di y <= 2px selama ~240ms)
        self.top_edge_timer = QTimer(self)
        self.top_edge_timer.setInterval(80)
        self.top_edge_timer.timeout.connect(self._check_top_bezel_summon)
        self.top_edge_timer.start()

    # =========================================================================
    # Tab-Aware Smart Intellihide & Top-Bezel Edge Summon
    # =========================================================================

    def _check_window_overlap_and_fullscreen(self):
        if not self.notch_cfg.get("enabled", True):
            return
        scr = self._get_target_screen()
        if not scr:
            return
        dpr = float(scr.devicePixelRatio() or 1.0)
        cw, ch = self._get_compact_target_size()
        state = self.win_manager.check_monitor_window_state(
            int(self.winId()),
            os.getpid(),
            notch_w_phys=int((cw + 24) * dpr),
            notch_h_phys=int((ch + 10) * dpr),
        )

        # 1. Exclusive Fullscreen (F11 Video / Game)
        excl_fs = bool(state.get("is_exclusive_fullscreen", False)) and self.notch_cfg.get("hide_in_fullscreen", True)
        if excl_fs != self.is_hidden_fullscreen and not self.is_expanded and not self.is_pinned:
            self.is_hidden_fullscreen = excl_fs
            self.setWindowOpacity(0.0 if excl_fs else 1.0)
            self._apply_tight_or_hidden_mask()

        # 2. Tab-Aware Intellihide (tidak pernah menutupi tab browser yang dimaksimalkan!)
        mode = self.notch_cfg.get("auto_hide_mode", "intellihide")
        if mode != "intellihide":
            self.is_tabs_covered = False
            if self.is_tucked_up:
                self._untuck_notch()
            return

        self.is_tabs_covered = bool(state.get("notch_area_covered", False))
        if self.is_expanded or self.is_pinned or self.is_hud_active:
            return

        if self.is_tabs_covered and not self.is_tucked_up:
            self._tuck_up_notch()
        elif not self.is_tabs_covered and self.is_tucked_up:
            self._untuck_notch()

    def _tuck_up_notch(self):
        """Meluncurkan Notch naik masuk ke bezel atas agar 100% tab browser di bawahnya bebas diklik."""
        self.is_tucked_up = True
        cw, ch = self._get_compact_target_size()
        self._animate_geometry(cw, ch, target_slide_y=-(ch + 6.0), duration=210, show_content=False)

    def _untuck_notch(self):
        """Meluncurkan Notch turun kembali ke posisi MacBook Pro saat tidak menutupi tab."""
        self.is_tucked_up = False
        cw, ch = self._get_compact_target_size()
        self._animate_geometry(cw, ch, target_slide_y=0.0, duration=230, show_content=False)

    def _check_top_bezel_summon(self):
        """
        Saat Notch bersembunyi agar tidak menutupi tab browser:
        Geser & tahan kursor ~240ms tepat di tepi paling atas-tengah layar (y <= 2px) untuk membuka Notch!
        Klik cepat pada tab browser (y = 8..34px) TIDAK AKAN memicu Notch secara tidak sengaja!
        """
        if not self.is_tucked_up or self.is_expanded or self.is_hidden_fullscreen:
            self._edge_dwell_ticks = 0
            return

        scr = self._get_target_screen()
        if not scr:
            return
        geom = scr.geometry()
        cpos = QCursor.pos()
        center_x = geom.x() + geom.width() // 2

        at_top_center_lip = (
            abs(cpos.x() - center_x) <= 130
            and geom.y() <= cpos.y() <= (geom.y() + 2)
        )
        if at_top_center_lip:
            self._edge_dwell_ticks += 1
            # Jika tombol mouse sedang ditekan (misal menggeser tab browser), minta dwell lebih lama (480ms)
            # agar drag tab browser tidak memicu Notch, namun drag-hold file ke atas tetap bisa membuka AirDrop Tray!
            btn_held = QApplication.mouseButtons() != Qt.MouseButton.NoButton
            needed_ticks = 6 if btn_held else 3
            if self._edge_dwell_ticks >= needed_ticks:
                self._edge_dwell_ticks = 0
                self._expand_notch()
        else:
            self._edge_dwell_ticks = 0

    # =========================================================================
    # Hardware HUD Pop-ups (Volume, Brightness, Power/Charging)
    # =========================================================================

    def _poll_hardware_hud(self):
        if not self.notch_cfg.get("show_hud_popups", True) or self.is_hidden_fullscreen:
            return

        vol, muted = self.audio_ctrl.get_volume()
        if vol != self._last_vol or muted != self._last_muted:
            self._last_vol, self._last_muted = vol, muted
            self.m1_btn_mute.set_icon_type("volume_mute" if (muted or vol == 0) else "volume_high")
            self.util_vol_slider.set_value(vol, muted)
            if not self.is_expanded:
                if muted or vol == 0:
                    self._show_hud("volume_mute", "Bisukan", 0.0, "Muted", QColor(255, 69, 58))
                else:
                    self._show_hud("volume_high", "Volume", vol / 100.0, f"{vol}%", QColor(255, 255, 255))
            return

        br = self.brightness_ctrl.get_brightness()
        if br is not None and self._last_bright is not None and br != self._last_bright:
            self._last_bright = br
            self.util_bright_slider.set_value(br)
            if not self.is_expanded:
                self._show_hud("sun", "Layar", br / 100.0, f"{br}%", QColor(255, 214, 10))

    def _show_hud(self, icon_type: str, label: str, ratio: float, val_txt: str, bar_color: QColor):
        self.is_hud_active = True
        self.hud_icon.set_icon_type(icon_type)
        self.hud_label.setText(label)
        self.hud_bar.set_fill_color(bar_color)
        self.hud_bar.set_progress(ratio)
        self.hud_val.setText(val_txt)
        self.header_stack.setCurrentWidget(self.hud_header)
        self._animate_geometry(HUD_W, HUD_H, target_slide_y=0.0, duration=210, show_content=False)
        self.hud_hide_timer.start()

    def _dismiss_hud(self):
        if not self.is_hud_active:
            return
        self.is_hud_active = False
        self.header_stack.setCurrentWidget(self.std_header)
        if not self.is_expanded:
            cw, ch = self._get_compact_target_size()
            should_tuck = (self.notch_cfg.get("auto_hide_mode", "intellihide") == "intellihide") and self.is_tabs_covered
            self.is_tucked_up = should_tuck
            target_y = -(ch + 6.0) if should_tuck else 0.0
            self._animate_geometry(cw, ch, target_slide_y=target_y, duration=230, show_content=False)

    # =========================================================================
    # Interaksi Tab, Media, Utility, & Drag-Drop File Shelf
    # =========================================================================

    def _get_compact_target_size(self) -> tuple[float, float]:
        if self.is_playing and self.has_media:
            return COMPACT_MUSIC_W, COMPACT_MUSIC_H
        return COMPACT_W, COMPACT_H

    def _get_expanded_target_size(self) -> tuple[float, float]:
        if self.active_tab == "tray":
            return TRAY_W, TRAY_H
        elif self.active_tab == "utility":
            return UTILITY_W, UTILITY_H
        else:
            if self.music_submode == "lyrics":
                return LYRICS_W, LYRICS_H
            return MUSIC_W, MUSIC_H

    def _switch_tab(self, tab_name: str):
        self.active_tab = tab_name
        self.tab_btn_music.set_active(tab_name == "music")
        self.tab_btn_tray.set_active(tab_name == "tray")
        self.tab_btn_util.set_active(tab_name == "utility")

        if tab_name == "music":
            self.stack_container.setCurrentWidget(
                self.lyrics_page if self.music_submode == "lyrics" else self.music_page
            )
            if self.music_submode == "lyrics":
                self.lyrics_widget.sync_time(self.last_position)
            self.stats_timer.stop()
        elif tab_name == "tray":
            self.stack_container.setCurrentWidget(self.tray_page)
            self.stats_timer.stop()
        elif tab_name == "utility":
            self.stack_container.setCurrentWidget(self.utility_page)
            self._refresh_utility_stats()
            if not self.stats_timer.isActive():
                self.stats_timer.start()

        if self.is_expanded:
            tw, th = self._get_expanded_target_size()
            self._animate_geometry(tw, th, target_slide_y=0.0, duration=260, show_content=True)

    def _toggle_lyrics_submode(self):
        self.music_submode = "lyrics" if self.music_submode == "music" else "music"
        self._switch_tab("music")

    def _refresh_utility_stats(self):
        if not self.is_expanded or self.active_tab != "utility":
            self.stats_timer.stop()
            return
        st = self.stats_monitor.sample()
        self.cpu_pill.setText(f"CPU  {st['cpu_pct']}%")
        self.ram_pill.setText(f"RAM  {st['ram_pct']}% ({st['ram_used_gb']:.1f}G)")
        vol, muted = self.audio_ctrl.get_volume()
        self.util_vol_slider.set_value(vol, muted)
        br = self.brightness_ctrl.get_brightness()
        if br is not None:
            self.util_bright_slider.set_hw_supported(True)
            self.util_bright_slider.set_value(br)

    def _on_util_volume_changed(self, pct: int):
        self._last_vol = pct
        self._last_muted = False
        self.audio_ctrl.set_volume(pct)
        self.m1_btn_mute.set_icon_type("volume_mute" if pct == 0 else "volume_high")

    def _on_util_brightness_changed(self, pct: int):
        self._last_bright = pct
        self.brightness_ctrl.set_brightness(pct)

    def _toggle_mute(self):
        vol, muted = self.audio_ctrl.toggle_mute()
        self._last_vol, self._last_muted = vol, muted
        self.m1_btn_mute.set_icon_type("volume_mute" if (muted or vol == 0) else "volume_high")
        self.util_vol_slider.set_value(vol, muted)

    def _on_seek_requested(self, ratio: float):
        self.worker.seek_to_ratio(ratio)

    def _on_shelf_files_changed(self, count: int):
        self.tab_btn_tray.setText(f"Tray ({count})" if count > 0 else "Tray")

    def _action_screenshot(self):
        self._collapse_notch(force=True)
        try:
            os.startfile("ms-screenclip:")
        except Exception:
            try:
                subprocess.Popen("snippingtool.exe", shell=True)
            except Exception:
                pass

    def _action_lock_pc(self):
        if IS_WINDOWS:
            ctypes.windll.user32.LockWorkStation()

    def _on_accent_color_changed(self, color: QColor):
        self.accent_color = QColor(color)
        self.waveform.set_accent_color(self.accent_color)
        self.update()

    def _on_battery_changed(self, percent: int, is_charging: bool):
        self.battery_pct = percent
        chg_icon = "⚡" if is_charging else ""
        self.battery_label.setText(f"{chg_icon}{percent}%")

        if self._prev_charging is not None and self._prev_charging != is_charging:
            if self.notch_cfg.get("show_hud_popups", True) and not self.is_expanded:
                if is_charging:
                    self._show_hud("sun", "Mengisi Daya", percent / 100.0, f"⚡ {percent}%", QColor(52, 211, 153))
                else:
                    self._show_hud("sun", "Mode Baterai", percent / 100.0, f"{percent}%", QColor(251, 191, 36))
        self._prev_charging = is_charging

    @staticmethod
    def _fmt_time(seconds: float) -> str:
        s = max(0, int(seconds))
        return f"{s // 60:02d}:{s % 60:02d}"

    def _update_clock(self):
        now = datetime.now()
        t_str = now.strftime("%H:%M")
        if t_str != self._last_clock_txt:
            self._last_clock_txt = t_str
            self.header_date_time.setText(f"<b>{t_str}</b>")
            self.expanded_clock.setText(t_str)

    def _on_media_updated(self, info: dict):
        was_playing = self.is_playing
        self.has_media = bool(info.get("has_media", True)) and info.get("title") != "Tidak ada musik"
        self.is_playing = bool(info.get("is_playing", False))
        self.last_position = float(info.get("position", 0.0))
        self.track_duration = max(1.0, float(info.get("duration", 210.0)))
        new_title = info.get("title", "Tidak ada musik")
        new_artist = info.get("artist", "Putar Spotify / YouTube")

        self.waveform.set_playing(self.is_playing)
        self.mini_art.setVisible(self.is_playing and self.has_media and not self.is_expanded)
        self._sync_header_side_widths()

        # Pastikan lebar kapsul compact SELALU sinkron dengan visibilitas mini_art (anti-clipping 100%!)
        if not self.is_expanded and not self.is_hud_active:
            cw, ch = self._get_compact_target_size()
            target_y = -(ch + 6.0) if self.is_tucked_up else 0.0
            if abs(self._notch_w - cw) > 0.5 or abs(self._notch_h - ch) > 0.5:
                self._animate_geometry(cw, ch, target_slide_y=target_y, duration=260, show_content=False)

        play_icon = "pause" if self.is_playing else "play"
        self.m1_btn_play.set_icon_type(play_icon)
        self.m2_btn_play.set_icon_type(play_icon)

        elapsed = self.last_position
        remaining = max(0.0, self.track_duration - elapsed)
        el_txt = self._fmt_time(elapsed)
        rem_txt = f"-{self._fmt_time(remaining)}"
        if el_txt != self._last_el_txt or rem_txt != self._last_rem_txt:
            self._last_el_txt, self._last_rem_txt = el_txt, rem_txt
            self.m1_elapsed.setText(el_txt)
            self.m1_remaining.setText(rem_txt)
            self.m2_elapsed.setText(el_txt)
            self.m2_remaining.setText(rem_txt)

        progress_ratio = elapsed / max(1.0, self.track_duration)
        self.m1_prog.set_progress(progress_ratio)
        self.m2_prog.set_progress(progress_ratio)

        if self.is_expanded and self.active_tab == "music" and self.music_submode == "lyrics":
            self.lyrics_widget.sync_time(elapsed)

        if new_title != self.current_title or new_artist != self.current_artist:
            self.current_title = new_title
            self.current_artist = new_artist
            fm1_t = QFontMetrics(self.m1_title.font())
            fm1_a = QFontMetrics(self.m1_artist.font())
            self.m1_title.setText(fm1_t.elidedText(new_title, Qt.TextElideMode.ElideRight, 265))
            self.m1_artist.setText(fm1_a.elidedText(new_artist, Qt.TextElideMode.ElideRight, 265))

            fm2_t = QFontMetrics(self.m2_title.font())
            fm2_a = QFontMetrics(self.m2_artist.font())
            self.m2_title.setText(fm2_t.elidedText(new_title, Qt.TextElideMode.ElideRight, 142))
            self.m2_artist.setText(fm2_a.elidedText(new_artist, Qt.TextElideMode.ElideRight, 142))

    def _on_lyrics_updated(self, lyrics_list: list, status: str):
        self.lyrics_widget.set_lyrics(lyrics_list, status)

    def _on_artwork_updated(self, img_bytes: bytes):
        self.m1_art.set_artwork(img_bytes, self.current_title)
        self.m2_art.set_artwork(img_bytes, self.current_title)
        self.mini_art.set_artwork(img_bytes, self.current_title)

    # =========================================================================
    # Expand / Collapse / Pin / Watchdog / Drag & Drop Events
    # =========================================================================

    def _toggle_pin(self):
        self.is_pinned = not self.is_pinned
        self.btn_pin.set_active(self.is_pinned)
        if self.is_pinned:
            self.collapse_timer.stop()
            if not self.is_expanded:
                self._expand_notch()
        else:
            self._collapse_notch(force=True)

    def _expand_notch(self):
        self.hud_hide_timer.stop()
        self.is_hud_active = False
        self.is_tucked_up = False
        self.header_stack.setCurrentWidget(self.std_header)

        self.is_expanded = True
        self.mini_art.hide()
        self.header_date_time.hide()
        self.tab_capsule.show()
        self.expanded_clock.show()
        self.btn_settings.show()
        self._sync_header_side_widths()
        self.waveform.setVisible(self.is_playing)
        self.stack_container.show()

        if self.active_tab == "utility":
            self._refresh_utility_stats()
            if not self.stats_timer.isActive():
                self.stats_timer.start()
        elif self.active_tab == "music" and self.music_submode == "lyrics":
            self.lyrics_widget.sync_time(self.last_position)

        tw, th = self._get_expanded_target_size()
        self._animate_geometry(tw, th, target_slide_y=0.0, duration=280, show_content=True)
        self.raise_()
        if not self.watchdog_timer.isActive():
            self.watchdog_timer.start()

    def _collapse_notch(self, force: bool = False):
        if self.is_pinned and not force:
            return
        if not self.is_expanded:
            return

        if not force:
            local_pos = self.mapFromGlobal(QCursor.pos())
            if self._get_pill_rect().adjusted(-4, -4, 4, 4).contains(QPointF(local_pos)):
                return

        self.is_expanded = False
        self.stats_timer.stop()
        self.watchdog_timer.stop()
        self.stack_container.hide()

        self.tab_capsule.hide()
        self.header_date_time.show()
        self.expanded_clock.hide()
        self.btn_settings.hide()
        self.waveform.show()
        self.mini_art.setVisible(self.is_playing and self.has_media)
        self._sync_header_side_widths()

        cw, ch = self._get_compact_target_size()
        should_tuck = (self.notch_cfg.get("auto_hide_mode", "intellihide") == "intellihide") and self.is_tabs_covered
        self.is_tucked_up = should_tuck
        target_y = -(ch + 6.0) if should_tuck else 0.0
        self._animate_geometry(cw, ch, target_slide_y=target_y, duration=240, show_content=False)

    def _watchdog_check(self):
        if self.is_expanded and not self.is_pinned:
            local_pos = self.mapFromGlobal(QCursor.pos())
            if not self._get_pill_rect().adjusted(-10, -8, 10, 10).contains(QPointF(local_pos)):
                if not self.collapse_timer.isActive():
                    self.collapse_timer.start(160)
        else:
            self.watchdog_timer.stop()

    def _on_animation_finished(self):
        if not self.is_expanded:
            self.stack_container.hide()
        self._apply_tight_or_hidden_mask()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self._get_pill_rect().contains(event.position()):
                child = self.childAt(event.pos())
                interactive = (QPushButton, MediaIconButton, SmoothProgressBar, MacCapsuleSlider, MacCalendarWidget)
                if not isinstance(child, interactive):
                    self._toggle_pin()
                    return
        super().mousePressEvent(event)

    def enterEvent(self, event):
        if self.is_hidden_fullscreen or self.is_tucked_up:
            return
        self.collapse_timer.stop()
        if not self.is_expanded:
            self._expand_notch()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if not self.is_pinned:
            self.collapse_timer.start(190)
        super().leaveEvent(event)

    def dragEnterEvent(self, event):
        if self.notch_cfg.get("enable_file_shelf", True) and event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.collapse_timer.stop()
            self.active_tab = "tray"
            self._switch_tab("tray")
            if not self.is_expanded:
                self._expand_notch()
            return
        super().dragEnterEvent(event)

    def dropEvent(self, event):
        if self.notch_cfg.get("enable_file_shelf", True) and event.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            self.tray_page.add_files(paths)
            event.acceptProposedAction()
            return
        super().dropEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.setStyleSheet(f"""
            QMenu {{
                background-color: #12141C;
                color: #FFFFFF;
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 12px;
                padding: 6px;
                font-family: {FONT_FAMILY};
                font-size: 11px;
            }}
            QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
            QMenu::item:selected {{ background-color: #0A84FF; }}
            QMenu::separator {{ height: 1px; background-color: rgba(255, 255, 255, 0.10); margin: 4px 8px; }}
        """)

        pin_act = QAction("Lepas Kunci Notch (Unpin)" if self.is_pinned else "Kunci Notch Terbuka (Pin)", self)
        pin_act.triggered.connect(self._toggle_pin)
        menu.addAction(pin_act)

        tab_music = QAction("Tab Musik & Lirik", self)
        tab_music.triggered.connect(lambda: (self._switch_tab("music"), self._expand_notch()))
        menu.addAction(tab_music)

        tab_tray = QAction("Tab AirDrop File Shelf", self)
        tab_tray.triggered.connect(lambda: (self._switch_tab("tray"), self._expand_notch()))
        menu.addAction(tab_tray)

        tab_cal = QAction("Tab Kalender & Sistem", self)
        tab_cal.triggered.connect(lambda: (self._switch_tab("utility"), self._expand_notch()))
        menu.addAction(tab_cal)

        menu.addSeparator()

        reset_sync = QAction("Reset Offset Lirik (0s)", self)
        reset_sync.triggered.connect(self.worker.reset_lyric_timer)
        menu.addAction(reset_sync)

        cfg_act = QAction("⚙ Pengaturan Nusa macOS...", self)
        cfg_act.triggered.connect(self.settings_requested.emit)
        menu.addAction(cfg_act)

        menu.addSeparator()
        quit_act = QAction("Keluar dari Nusa", self)
        quit_act.triggered.connect(QApplication.instance().quit)
        menu.addAction(quit_act)

        menu.exec(event.globalPos())

    # =========================================================================
    # MacBook Pro Notch Vector Geometry & Rendering
    # =========================================================================

    @staticmethod
    def _build_mac_notch_path(x: float, y: float, w: float, h: float, ear_r: float, corner_r: float) -> QPainterPath:
        """Geometri autentik Notch MacBook Pro dengan dukungan offset vertikal y (slide-up)."""
        corner_r = min(corner_r, max(4.0, h - ear_r - 2.0))
        path = QPainterPath()
        path.moveTo(x, y)
        path.cubicTo(x + ear_r * 0.45, y, x + ear_r, y + ear_r * 0.45, x + ear_r, y + ear_r)
        path.lineTo(x + ear_r, y + h - corner_r)
        path.cubicTo(
            x + ear_r, y + h - corner_r * 0.45,
            x + ear_r + corner_r * 0.45, y + h,
            x + ear_r + corner_r, y + h
        )
        path.lineTo(x + w - ear_r - corner_r, y + h)
        path.cubicTo(
            x + w - ear_r - corner_r * 0.45, y + h,
            x + w - ear_r, y + h - corner_r * 0.45,
            x + w - ear_r, y + h - corner_r
        )
        path.lineTo(x + w - ear_r, y + ear_r)
        path.cubicTo(x + w - ear_r, y + ear_r * 0.45, x + w - ear_r * 0.45, y, x + w, y)
        path.closeSubpath()
        return path

    def paintEvent(self, event):
        rect = self._get_pill_rect()
        if rect.bottom() <= 0.5:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
        ear_r = EAR_RADIUS
        corner_r = 15.0 + 9.0 * self._morph_progress

        layers = self.perf_profile.get("shadow_layers", 3)
        for i in range(1, layers + 1):
            spread = float(i * 2.5)
            alpha = max(4, int(30 - i * 6))
            sp = self._build_mac_notch_path(
                x - spread * 0.38, y, w + spread * 0.76, h + spread, ear_r, corner_r + spread * 0.45
            )
            painter.fillPath(sp, QColor(0, 0, 0, alpha))

        main_path = self._build_mac_notch_path(x, y, w, h, ear_r, corner_r)
        painter.fillPath(main_path, QColor(0, 0, 0, 255))

        if (
            self.is_playing
            and self.notch_cfg.get("ambient_album_glow", True)
            and self.perf_profile.get("ambient_glow", True)
        ):
            glow = QRadialGradient(QPointF(x + w * 0.25, y + h * 0.45), max(120.0, w * 0.55))
            c1 = QColor(self.accent_color)
            c1.setAlpha(34 if self.is_expanded else 22)
            c2 = QColor(self.accent_color)
            c2.setAlpha(0)
            glow.setColorAt(0.0, c1)
            glow.setColorAt(1.0, c2)
            painter.fillPath(main_path, glow)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        rim_grad = QLinearGradient(x, y, x, y + h)
        rim_grad.setColorAt(0.0, QColor(255, 255, 255, 0))
        rim_grad.setColorAt(0.35, QColor(255, 255, 255, 16))
        rim_grad.setColorAt(1.0, QColor(255, 255, 255, 38 if self.is_hud_active else 28))
        painter.strokePath(main_path, QPen(QBrush(rim_grad), 1.0))
