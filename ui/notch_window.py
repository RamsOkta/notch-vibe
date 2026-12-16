"""
Geds N&D (Notch & Dock) — MacBook Pro Living Notch (Notchy Edition)
===================================================================
Menghadirkan seluruh pengalaman MacBook Pro Dynamic Notch & Notchy di Geds N&D:
- Geometri Notch Hitam Pekat OLED (#000000) dengan telinga melengkung presisi khas MacBook Pro.
- Anti-Clipping HiDPI & Tab-Aware Smart Intellihide:
  * Otomatis meluncur naik & tembus klik (WS_EX_TRANSPARENT) saat browser/aplikasi fullscreen
    agar 100% tab browser & tombol jendela bebas diklik!
  * Sentuh & tahan kursor ~0.25s di garis paling atas-tengah layar untuk memanggil kapan saja.
- Multiple Live Activities & Hardware/System Islands:
  * Volume, Brightness, & Battery Charging HUD (dengan pilihan gaya In-Notch, Edge Pill, atau Circular Gauge).
  * Caps Lock HUD, Full Charge Island (80–100%), Download Alerts, & USB Drive One-Tap Eject!
  * Privacy Indicator Dots asli macOS (Hijau Kamera, Oranye Mikrofon) via Win32 Registry.
  * Drift-free Stopwatch & Pomodoro Countdown (+ Timer Mascot) berjalan live di pill.
- Live Audio Spectrum (CoreAudio IAudioMeterInformation) + Custom Idle Animation + Peek on Hover.
- Hub 5 Tab Produktivitas Penuh:
  1. Musik (Play/Pause/Scrub, Synced Lyrics LRCLIB, & Per-App Sound Mixer)
  2. Shelf (Drag-In/Out File, Offline Image Converter PNG/JPG/WEBP/PDF, Zip/Unzip, Capture, Eyedropper, Pin Float)
  3. Klip (Smart Clipboard History + Pin + URL/Hex/Email Actions, Snippets, Search & Translate 9 Mesin)
  4. Fokus (Pomodoro, Stopwatch, Keep Awake, Mic Mute Global, Mode DND, Quick Notes, Reminders, Teleprompter)
  5. Alat (Kalender, Live CPU/RAM/Net/Cuaca, Window Snapping, Camera Mirror, Clean Lock, Terminal, AI Usage)
- Command Palette, Hidden from Screen Capture (WDA_EXCLUDEFROMCAPTURE), & Opt-In Local Developer HTTP API.
"""

import os
import json
import time
import threading
import subprocess
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

from PyQt6.QtCore import (
    Qt, QTimer, QPropertyAnimation, QRect, QRectF, QPointF, QEasingCurve,
    pyqtProperty, QParallelAnimationGroup, pyqtSignal, QSize, QFileSystemWatcher
)
from PyQt6.QtGui import (
    QColor, QPainter, QPainterPath, QFont, QAction, QCursor,
    QLinearGradient, QRadialGradient, QPen, QBrush, QRegion, QFontMetrics
)
from PyQt6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QMenu, QFrame, QStackedWidget, QSizePolicy
)

from core.config import (
    IS_WINDOWS,
    COMPACT_W, COMPACT_H,
    COMPACT_MUSIC_W, COMPACT_MUSIC_H,
    COMPACT_ACTIVITY_W, COMPACT_ACTIVITY_H,
    HUD_W, HUD_H,
    MUSIC_W, MUSIC_H,
    MIXER_W, MIXER_H,
    LYRICS_W, LYRICS_H,
    TRAY_W, TRAY_H,
    CLIP_W, CLIP_H,
    FOCUS_W, FOCUS_H,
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
    SoundMixerWidget,
    ClipAndSnippetWidget,
    FocusProductivityWidget,
    NotchTerminalWidget,
    NotchToolsSubpanel,
    CameraMirrorPopup,
    TeleprompterPopup,
    ColorEyedropperOverlay,
    ScreenCaptureOverlay,
    PinnedCaptureCard,
    CleanLockOverlay,
    EdgeFloatingHudPopup,
    NotchCommandPalette,
)
from media import MediaWorker
from core.system_api import (
    SystemAudioController,
    SystemBrightnessController,
    AudioPeakAndMixerController,
    KeepAwakeController,
    NetworkSpeedMonitor,
    SystemStatsMonitor,
    WindowManagerWin32,
    compute_performance_profile,
    set_window_click_through,
    set_window_exclude_from_capture,
    get_privacy_indicator_state,
    get_caps_lock_state,
    list_removable_drives,
    eject_removable_drive,
    snap_window,
    execute_system_action,
    get_cached_ai_usage,
    load_config,
    save_config,
)
from core.i18n import tr, set_app_language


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
                    background-color: rgba(255, 255, 255, 0.19);
                    color: #FFFFFF;
                    border: none;
                    border-radius: 10px;
                    padding: 0 9px;
                    font-family: {FONT_FAMILY};
                    font-size: 10px;
                    font-weight: 600;
                }}
            """)
        else:
            self.setStyleSheet(f"""
                QPushButton {{
                    background-color: transparent;
                    color: rgba(255, 255, 255, 0.56);
                    border: none;
                    border-radius: 10px;
                    padding: 0 9px;
                    font-family: {FONT_FAMILY};
                    font-size: 10px;
                    font-weight: 500;
                }}
                QPushButton:hover {{
                    background-color: rgba(255, 255, 255, 0.08);
                    color: rgba(255, 255, 255, 0.90);
                }}
            """)


class _PrivacyDot(QWidget):
    """Titik indikator privasi macOS asli (Hijau Kamera, Oranye Mikrofon)."""
    def __init__(self, color: QColor, tooltip: str, parent=None):
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(7, 7)
        self.setToolTip(tooltip)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._color)
        p.drawEllipse(QRectF(0.5, 0.5, 6.0, 6.0))


class LivingNotch(QWidget):
    """MacBook Pro Dynamic Notch + Notchy Suite terpadu."""

    settings_requested = pyqtSignal()
    spotlight_requested = pyqtSignal()
    mac_terminal_requested = pyqtSignal(str, str)
    external_island_signal = pyqtSignal(str, str, float)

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
        self.nusa_config = config if config is not None else load_config()
        self.notch_cfg = self.nusa_config.get("notch", {})

        self._owns_audio = audio_ctrl is None
        self.audio_ctrl = audio_ctrl if audio_ctrl is not None else SystemAudioController(0)
        self.mic_ctrl = SystemAudioController(1)
        self.mixer_ctrl = AudioPeakAndMixerController()
        self.keep_awake_ctrl = KeepAwakeController()
        self.net_monitor = NetworkSpeedMonitor()
        self.brightness_ctrl = brightness_ctrl if brightness_ctrl is not None else SystemBrightnessController()
        self.stats_monitor = stats_monitor if stats_monitor is not None else SystemStatsMonitor()
        self.win_manager = win_manager if win_manager is not None else WindowManagerWin32()

        # State utama & Intellihide
        self.is_expanded = False
        self.is_pinned = False
        self.active_tab = "music"     # 'music', 'tray', 'clipboard', 'focus', 'utility'
        self.music_submode = "music"  # 'music', 'lyrics', 'mixer'
        self.util_submode = "main"    # 'main', 'terminal'
        self.is_hud_active = False
        self.is_hidden_fullscreen = False
        self.is_tabs_covered = False
        self.is_tucked_up = False
        self._edge_dwell_ticks = 0
        self._peek_active = False

        # Live Activities & Sensor States
        self.last_position = 0.0
        self.track_duration = 210.0
        self.is_playing = False
        self.has_media = False
        self.current_title = "Tidak ada musik"
        self.current_artist = "Putar Spotify / YouTube"
        self.battery_pct = 100
        self._prev_charging: bool | None = None
        self._full_charge_notified = False
        self._last_caps = get_caps_lock_state()
        self._known_drives = {d["letter"] for d in list_removable_drives()}
        self._pending_eject_drive = ""
        self._pending_download_path = ""
        self._known_downloads: set[str] = set()
        self._active_timer_text = ""
        self._dnd_active = False
        self._weather_text = "Cuaca: Lokal"
        self.accent_color = QColor(56, 189, 248)
        self._last_el_txt = ""
        self._last_rem_txt = ""
        self._last_clock_txt = ""
        self._dev_http_server = None
        self._hud_action_callback = None
        self._pinned_capture_cards: list[PinnedCaptureCard] = []

        self._last_vol, self._last_muted = self.audio_ctrl.get_volume()
        self._last_bright = self.brightness_ctrl.get_brightness()
        self._last_bright_poll_ts = time.monotonic()

        # Geometri animasi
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

        # Popups & Overlays pendukung Notchy
        self.edge_hud = EdgeFloatingHudPopup()
        self.cmd_palette = NotchCommandPalette()
        self.cmd_palette.set_context_provider(self._get_palette_context)
        self.cmd_palette.action_triggered.connect(self._handle_palette_command)
        self.camera_popup = CameraMirrorPopup()
        self.teleprompter_popup = TeleprompterPopup()
        self.eyedropper_overlay = ColorEyedropperOverlay()
        self.eyedropper_overlay.color_picked.connect(self._on_color_picked)
        self.capture_overlay = ScreenCaptureOverlay()
        self.capture_overlay.captured_file.connect(self._on_screen_captured)
        self.clean_lock_overlay = CleanLockOverlay()

        self._init_ui()
        self._init_animations()
        self._init_timers()
        self._init_download_watcher()

        self._setup_screen_handling()
        self._reposition_center()
        self._apply_performance_profile()
        self._apply_privacy_capture_mode()
        self.apply_language()
        self.terminal_page.apply_terminal_theme(self.nusa_config.get("terminal_theme", "macos_dark"))
        self._update_mask_and_layout()
        self._manage_dev_api_server()
        self._fetch_weather_async()
        # Hangatkan cache AI Usage di background agar klik Tab Alat selalu 0ms
        QTimer.singleShot(900, get_cached_ai_usage)

        self.external_island_signal.connect(self._on_external_island)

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
        self.keep_awake_ctrl.set_active(False)
        self.terminal_page.cleanup()
        self.camera_popup.stop_and_hide()
        self._stop_dev_api_server()
        if self._owns_worker and self.worker:
            self.worker.stop_worker()
        if self._owns_audio and self.audio_ctrl:
            self.audio_ctrl.close()
        self.mic_ctrl.close()
        self.mixer_ctrl.close()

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

        set_app_language(cfg.get("language", "auto"))
        self.apply_language()
        self.terminal_page.apply_terminal_theme(cfg.get("terminal_theme", "macos_dark"))

        self._reposition_center()
        self._apply_performance_profile()
        self._apply_privacy_capture_mode()
        self._manage_dev_api_server()

        if not self.notch_cfg.get("hide_in_fullscreen", True) and self.is_hidden_fullscreen:
            self.is_hidden_fullscreen = False
            self.setWindowOpacity(1.0)

        mode = self.notch_cfg.get("auto_hide_mode", "intellihide")
        if mode != "intellihide" and self.is_tucked_up:
            self._untuck_notch()
        else:
            self._check_window_overlap_and_fullscreen()
        self.update()

    def apply_language(self):
        """Menerapkan bahasa aktif ke seluruh tab, subpanel, dan kontrol Notch secara instan."""
        self.tab_btn_music.setText(tr("tab_music"))
        self.tab_btn_tray.setText(tr("tab_shelf"))
        self.tab_btn_clip.setText(tr("tab_clip"))
        self.tab_btn_focus.setText(tr("tab_focus"))
        self.tab_btn_util.setText(tr("tab_tools"))
        self.pk_open.setText(tr("open_btn"))

        self.btn_pin.setToolTip(tr("pin_tooltip"))
        self.btn_palette.setToolTip(tr("palette_tooltip"))
        self.btn_settings.setToolTip(tr("settings_tooltip"))
        self.btn_goto_mixer.setToolTip(tr("mixer_tooltip"))
        self.btn_goto_lyrics.setToolTip(tr("lyrics_tooltip"))
        self.m1_btn_mic.setToolTip(tr("mic_tooltip"))
        self.m1_btn_mute.setToolTip(tr("mute_tooltip"))
        self.privacy_cam_dot.setToolTip(tr("notch_cam_active"))
        self.privacy_mic_dot.setToolTip(tr("notch_mic_active"))
        self.hud_action_btn.setText(tr("hud_action"))

        if not self.has_media:
            self.current_title = tr("no_music")
            self.current_artist = tr("play_hint")
            self.m1_title.setText(self.current_title)
            self.m1_artist.setText(self.current_artist)
            self.m2_title.setText(self.current_title)
            self.m2_artist.setText(self.current_artist)

        if "Offline" in self._weather_text or "オフライン" in self._weather_text:
            self._weather_text = tr("weather_offline")
        elif "°" not in self._weather_text:
            self._weather_text = tr("weather_local")
        self.tools_subpanel.weather_pill.setText(self._weather_text)

        for sub in (
            self.mixer_page, self.tray_page, self.clip_page, self.focus_page,
            self.tools_subpanel, self.cmd_palette, self.terminal_page,
            self.camera_popup, self.teleprompter_popup, self.clean_lock_overlay,
            self.lyrics_widget, self.calendar_widget,
        ):
            if hasattr(sub, "apply_language"):
                sub.apply_language()
        self.calendar_widget.update()

    def _apply_privacy_capture_mode(self):
        hide_cap = bool(self.notch_cfg.get("hide_from_capture", False))
        set_window_exclude_from_capture(int(self.winId()), hide_cap)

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
        self.waveform.set_idle_style(self.notch_cfg.get("idle_style", "minimal"))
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
        """Saat tucked-up atau video F11 fullscreen, aktifkan WS_EX_TRANSPARENT + mask 1x1."""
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
    # UI Construction (5-Tab Notchy Architecture + Header Privacy/Live Badges)
    # =========================================================================

    def _init_ui(self):
        self.inner_container = QWidget(self)
        self.inner_container.setMouseTracking(True)

        self.root_layout = QVBoxLayout(self.inner_container)
        self.root_layout.setContentsMargins(6, 3, 6, 6)
        self.root_layout.setSpacing(6)

        # =====================================================================
        # 1. HEADER BAR (Anti-Clipping Battery + Privacy Dots + 5 Tabs)
        # =====================================================================
        self.header_stack = QStackedWidget(self)
        self.header_stack.setFixedHeight(26)

        self.std_header = QWidget()
        header_bar = QHBoxLayout(self.std_header)
        header_bar.setContentsMargins(2, 0, 2, 0)
        header_bar.setSpacing(4)

        # Sisi Kiri: Mini Art + Privacy Dots + Battery Ring + Label + Live Badge
        self.left_header_widget = QWidget()
        left_box = QHBoxLayout(self.left_header_widget)
        left_box.setContentsMargins(0, 0, 0, 0)
        left_box.setSpacing(4)

        self.mini_art = AppleAlbumArtWidget(self, size=18, corner_radius=4.5)
        self.mini_art.hide()
        left_box.addWidget(self.mini_art)

        self.privacy_cam_dot = _PrivacyDot(QColor(48, 209, 88), tr("notch_cam_active"), self)
        self.privacy_cam_dot.hide()
        left_box.addWidget(self.privacy_cam_dot)

        self.privacy_mic_dot = _PrivacyDot(QColor(255, 159, 10), tr("notch_mic_active"), self)
        self.privacy_mic_dot.hide()
        left_box.addWidget(self.privacy_mic_dot)

        self.status_ring = StatusRingWidget(self)
        self.status_ring.battery_changed.connect(self._on_battery_changed)
        left_box.addWidget(self.status_ring)

        self.battery_label = QLabel(f"{self.status_ring.percent}%")
        self.battery_label.setFont(QFont(UI_FONT, 8, QFont.Weight.DemiBold))
        self.battery_label.setMinimumWidth(42)
        self.battery_label.setStyleSheet(f"color: rgba(255, 255, 255, 0.85); font-family: {FONT_FAMILY};")
        left_box.addWidget(self.battery_label)

        self.live_badge = QLabel("")
        self.live_badge.setFont(QFont(UI_FONT, 7, QFont.Weight.Bold))
        self.live_badge.setStyleSheet(f"color: #38BDF8; font-family: {FONT_FAMILY};")
        self.live_badge.hide()
        left_box.addWidget(self.live_badge)
        left_box.addStretch()
        self.left_header_widget.setFixedWidth(74)
        header_bar.addWidget(self.left_header_widget)

        # Sisi Tengah: Jam / Peek Bar / Segmented Pill 5 Tabs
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

        # Peek on Hover bar (kontrol ringkas tanpa harus expand penuh)
        self.peek_bar = QWidget()
        pk_lay = QHBoxLayout(self.peek_bar)
        pk_lay.setContentsMargins(0, 0, 0, 0)
        pk_lay.setSpacing(6)
        self.pk_prev = MediaIconButton("prev", size=14, parent=self)
        self.pk_prev.clicked.connect(lambda: self.worker.send_command("prev"))
        self.pk_play = MediaIconButton("play", size=15, parent=self)
        self.pk_play.clicked.connect(lambda: self.worker.send_command("play_pause"))
        self.pk_next = MediaIconButton("next", size=14, parent=self)
        self.pk_next.clicked.connect(lambda: self.worker.send_command("next"))
        self.pk_open = QPushButton(tr("open_btn"))
        self.pk_open.setFixedHeight(17)
        self.pk_open.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.pk_open.setStyleSheet(f"QPushButton {{ background: rgba(255,255,255,0.16); color: #FFF; border: none; border-radius: 8px; padding: 0 7px; font-size: 9px; font-weight: 600; font-family: {FONT_FAMILY}; }}")
        self.pk_open.clicked.connect(self._expand_notch)
        for w in (self.pk_prev, self.pk_play, self.pk_next, self.pk_open):
            pk_lay.addWidget(w)
        self.peek_bar.hide()
        center_lay.addWidget(self.peek_bar)

        self.tab_capsule = QFrame()
        self.tab_capsule.setStyleSheet("background-color: rgba(255, 255, 255, 0.07); border-radius: 11px;")
        tc_lay = QHBoxLayout(self.tab_capsule)
        tc_lay.setContentsMargins(2, 1, 2, 1)
        tc_lay.setSpacing(1)

        self.tab_btn_music = _NotchTabPill("Musik")
        self.tab_btn_music.set_active(True)
        self.tab_btn_music.clicked.connect(lambda: self._switch_tab("music"))

        self.tab_btn_tray = _NotchTabPill("Shelf")
        self.tab_btn_tray.clicked.connect(lambda: self._switch_tab("tray"))

        self.tab_btn_clip = _NotchTabPill("Klip")
        self.tab_btn_clip.clicked.connect(lambda: self._switch_tab("clipboard"))

        self.tab_btn_focus = _NotchTabPill("Fokus")
        self.tab_btn_focus.clicked.connect(lambda: self._switch_tab("focus"))

        self.tab_btn_util = _NotchTabPill("Alat")
        self.tab_btn_util.clicked.connect(lambda: self._switch_tab("utility"))

        for tb in (self.tab_btn_music, self.tab_btn_tray, self.tab_btn_clip, self.tab_btn_focus, self.tab_btn_util):
            tc_lay.addWidget(tb)
        self.tab_capsule.hide()
        center_lay.addWidget(self.tab_capsule)

        header_bar.addWidget(center_holder, stretch=1)

        # Sisi Kanan: Palette, Pin, Settings, Waveform
        self.right_header_widget = QWidget()
        right_box = QHBoxLayout(self.right_header_widget)
        right_box.setContentsMargins(0, 0, 0, 0)
        right_box.setSpacing(5)
        right_box.addStretch()

        self.expanded_clock = QLabel("15:00")
        self.expanded_clock.setFont(QFont(UI_FONT, 8, QFont.Weight.Bold))
        self.expanded_clock.setMinimumWidth(34)
        self.expanded_clock.setStyleSheet(f"color: rgba(255, 255, 255, 0.80); font-family: {FONT_FAMILY};")
        self.expanded_clock.hide()
        right_box.addWidget(self.expanded_clock)

        self.btn_palette = MediaIconButton("palette", size=16, parent=self)
        self.btn_palette.setToolTip(tr("palette_tooltip"))
        self.btn_palette.clicked.connect(self.open_command_palette)
        self.btn_palette.hide()
        right_box.addWidget(self.btn_palette)

        self.btn_pin = MediaIconButton("pin", size=17, parent=self)
        self.btn_pin.setToolTip(tr("pin_tooltip"))
        self.btn_pin.clicked.connect(self._toggle_pin)
        right_box.addWidget(self.btn_pin)

        self.btn_settings = MediaIconButton("settings", size=16, parent=self)
        self.btn_settings.setToolTip(tr("settings_tooltip"))
        self.btn_settings.clicked.connect(self.settings_requested.emit)
        self.btn_settings.hide()
        right_box.addWidget(self.btn_settings)

        self.waveform = AppleWaveform(self)
        right_box.addWidget(self.waveform)
        self.right_header_widget.setFixedWidth(74)
        header_bar.addWidget(self.right_header_widget)

        self.header_stack.addWidget(self.std_header)

        # --- Header Page 1: Interactive Hardware / Alert HUD Bar ---
        self.hud_header = QWidget()
        hud_lay = QHBoxLayout(self.hud_header)
        hud_lay.setContentsMargins(6, 0, 6, 0)
        hud_lay.setSpacing(8)

        self.hud_icon = MediaIconButton("volume_high", size=18, parent=self)
        self.hud_icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        hud_lay.addWidget(self.hud_icon)

        self.hud_label = QLabel("Volume")
        self.hud_label.setFont(QFont(UI_FONT, 8, QFont.Weight.DemiBold))
        self.hud_label.setStyleSheet(f"color: rgba(255, 255, 255, 0.90); font-family: {FONT_FAMILY};")
        hud_lay.addWidget(self.hud_label)

        self.hud_bar = SmoothProgressBar(self)
        self.hud_bar.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        hud_lay.addWidget(self.hud_bar, stretch=1)

        self.hud_action_btn = QPushButton(tr("hud_action"))
        self.hud_action_btn.setFixedHeight(19)
        self.hud_action_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.hud_action_btn.setStyleSheet(f"QPushButton {{ background: #0A84FF; color: #FFF; border: none; border-radius: 6px; padding: 0 8px; font-size: 9px; font-weight: 700; font-family: {FONT_FAMILY}; }}")
        self.hud_action_btn.clicked.connect(self._on_hud_action_clicked)
        self.hud_action_btn.hide()
        hud_lay.addWidget(self.hud_action_btn)

        self.hud_val = QLabel("50%")
        self.hud_val.setFont(QFont(UI_FONT, 8, QFont.Weight.Bold))
        self.hud_val.setStyleSheet(f"color: #FFFFFF; font-family: {FONT_FAMILY}; min-width: 36px;")
        self.hud_val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        hud_lay.addWidget(self.hud_val)

        self.header_stack.addWidget(self.hud_header)
        self.root_layout.addWidget(self.header_stack)

        # =====================================================================
        # 2. CONTAINER KONTEN EXPANDED (_DynamicStackedWidget bebas QGraphicsEffect bug!)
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
        self.m1_title = QLabel(tr("no_music"))
        self.m1_title.setFont(QFont(UI_FONT, 11, QFont.Weight.Bold))
        self.m1_title.setMinimumHeight(22)
        self.m1_title.setStyleSheet(f"color: #FFFFFF; font-family: {FONT_FAMILY}; font-weight: 700;")

        self.m1_artist = QLabel(tr("play_hint"))
        self.m1_artist.setFont(QFont(UI_FONT, 8))
        self.m1_artist.setMinimumHeight(16)
        self.m1_artist.setStyleSheet(f"color: rgba(255, 255, 255, 0.56); font-family: {FONT_FAMILY};")
        m1_col.addStretch()
        m1_col.addWidget(self.m1_title)
        m1_col.addWidget(self.m1_artist)
        m1_col.addStretch()
        top_row.addLayout(m1_col, stretch=1)

        self.btn_goto_mixer = MediaIconButton("mixer", size=22, parent=self, pill_bg=True)
        self.btn_goto_mixer.setToolTip(tr("mixer_tooltip"))
        self.btn_goto_mixer.clicked.connect(self._open_mixer_submode)
        top_row.addWidget(self.btn_goto_mixer)

        self.btn_goto_lyrics = MediaIconButton("arrow_right", size=24, parent=self)
        self.btn_goto_lyrics.setToolTip(tr("lyrics_tooltip"))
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
        ctl_row.setSpacing(14)

        # Wadah kiri & kanan berlebar identik (58px) agar tombol Play/Prev/Next tepat 100% di tengah simetris!
        ctl_left = QWidget()
        ctl_left.setFixedWidth(58)
        cl_lay = QHBoxLayout(ctl_left)
        cl_lay.setContentsMargins(0, 0, 0, 0)
        self.m1_btn_lyrics = MediaIconButton("lyrics_bubble", size=20, parent=self)
        self.m1_btn_lyrics.clicked.connect(self._toggle_lyrics_submode)
        cl_lay.addWidget(self.m1_btn_lyrics)
        cl_lay.addStretch()
        ctl_row.addWidget(ctl_left)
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

        ctl_right = QWidget()
        ctl_right.setFixedWidth(58)
        cr_lay = QHBoxLayout(ctl_right)
        cr_lay.setContentsMargins(0, 0, 0, 0)
        cr_lay.setSpacing(12)
        cr_lay.addStretch()
        self.m1_btn_mic = MediaIconButton("mic", size=19, parent=self)
        self.m1_btn_mic.setToolTip(tr("mic_tooltip"))
        self.m1_btn_mic.clicked.connect(self._toggle_global_mic_mute)
        cr_lay.addWidget(self.m1_btn_mic)

        self.m1_btn_mute = MediaIconButton("volume_mute" if self._last_muted else "volume_high", size=20, parent=self)
        self.m1_btn_mute.setToolTip(tr("mute_tooltip"))
        self.m1_btn_mute.clicked.connect(self._toggle_mute)
        cr_lay.addWidget(self.m1_btn_mute)
        ctl_row.addWidget(ctl_right)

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
        self.m2_title = QLabel(tr("no_music"))
        self.m2_title.setFont(QFont(UI_FONT, 10, QFont.Weight.Bold))
        self.m2_title.setStyleSheet(f"color: #FFFFFF; font-family: {FONT_FAMILY}; font-weight: 700;")
        self.m2_artist = QLabel(tr("play_hint"))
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

        # --- Page 2: Per-App Sound Mixer ---
        self.mixer_page = SoundMixerWidget(self.mixer_ctrl, self.win_manager, self)
        self.mixer_page.back_requested.connect(self._back_to_music_submode)
        self.mixer_page.island_notice.connect(self._emit_notice_hud)
        self.stack_container.addWidget(self.mixer_page)

        # --- Page 3: Super File & Screenshot Shelf ---
        self.tray_page = AirDropShelfWidget(initial_files=self.notch_cfg.get("shelf_files", []), parent=self)
        self.tray_page.files_changed.connect(self._on_shelf_files_changed)
        self.tray_page.capture_requested.connect(self._action_capture_area)
        self.tray_page.eyedropper_requested.connect(self._action_eyedropper)
        self.tray_page.pin_image_requested.connect(self._action_pin_capture_card)
        self.tray_page.island_notice.connect(self._emit_notice_hud)
        self.stack_container.addWidget(self.tray_page)

        # --- Page 4: Smart Clipboard History + Snippets + Search/Translate ---
        self.clip_page = ClipAndSnippetWidget(initial_snippets=self.notch_cfg.get("snippets", []), parent=self)
        self.clip_page.island_notice.connect(self._emit_notice_hud)
        self.clip_page.snippets_changed.connect(self._on_snippets_changed)
        self.stack_container.addWidget(self.clip_page)

        # --- Page 5: Focus (Pomodoro, Stopwatch, Keep Awake, Mic Mute, DND, Notes, Reminders, Teleprompter) ---
        self.focus_page = FocusProductivityWidget(
            initial_notes=self.notch_cfg.get("notes", ""),
            initial_reminders=self.notch_cfg.get("reminders", []),
            initial_mascot=self.notch_cfg.get("timer_mascot", "orb"),
            parent=self,
        )
        self.focus_page.timer_state_changed.connect(self._on_focus_timer_tick)
        self.focus_page.keep_awake_toggled.connect(self._on_keep_awake_toggled)
        self.focus_page.mic_mute_toggled.connect(self._toggle_global_mic_mute)
        self.focus_page.dnd_toggled.connect(self._on_dnd_toggled)
        self.focus_page.teleprompter_requested.connect(self._open_teleprompter)
        self.focus_page.mascot_changed.connect(lambda m: self._persist_notch_field("timer_mascot", m))
        self.focus_page.notes_changed.connect(lambda n: self._persist_notch_field("notes", n))
        self.focus_page.reminders_changed.connect(lambda r: self._persist_notch_field("reminders", r))
        self.stack_container.addWidget(self.focus_page)

        # --- Page 6: Alat & Kalender (Kalender + CPU/RAM + Vol/Bright + Net/Weather/AI + Window Snap + Kamera/Terminal/Clean) ---
        self.utility_page = QWidget()
        util_lay = QHBoxLayout(self.utility_page)
        util_lay.setContentsMargins(4, 2, 4, 2)
        util_lay.setSpacing(10)

        self.calendar_widget = MacCalendarWidget(self)
        self.calendar_widget.setFixedWidth(196)
        util_lay.addWidget(self.calendar_widget)

        v_div2 = QFrame()
        v_div2.setFixedWidth(1)
        v_div2.setStyleSheet("background-color: rgba(255, 255, 255, 0.12); border: none;")
        util_lay.addWidget(v_div2)

        right_util = QVBoxLayout()
        right_util.setContentsMargins(0, 2, 0, 2)
        right_util.setSpacing(6)

        stat_row = QHBoxLayout()
        stat_row.setSpacing(6)
        self.cpu_pill = QLabel("CPU  --%")
        self.cpu_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cpu_pill.setFixedHeight(22)
        self.cpu_pill.setStyleSheet(f"background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.12); border-radius: 7px; color: #38BDF8; font-family: {FONT_FAMILY}; font-size: 9px; font-weight: 700;")

        self.ram_pill = QLabel("RAM  --%")
        self.ram_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ram_pill.setFixedHeight(22)
        self.ram_pill.setStyleSheet(f"background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.12); border-radius: 7px; color: #A78BFA; font-family: {FONT_FAMILY}; font-size: 9px; font-weight: 700;")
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

        self.tools_subpanel = NotchToolsSubpanel(self)
        self.tools_subpanel.snap_requested.connect(self._snap_active_window)
        self.tools_subpanel.camera_requested.connect(self._toggle_camera_mirror)
        self.tools_subpanel.clean_lock_requested.connect(self._activate_clean_lock)
        self.tools_subpanel.terminal_requested.connect(self._open_terminal_submode)
        self.tools_subpanel.palette_requested.connect(self.open_command_palette)
        right_util.addWidget(self.tools_subpanel)

        util_lay.addLayout(right_util, stretch=1)
        self.stack_container.addWidget(self.utility_page)

        # --- Page 7: Embedded Notch Terminal ---
        self.terminal_page = NotchTerminalWidget(self)
        self.terminal_page.back_requested.connect(self._back_to_utility_submode)
        self.terminal_page.popout_requested.connect(lambda cwd: self.mac_terminal_requested.emit("powershell", cwd))
        self.stack_container.addWidget(self.terminal_page)

        self.stack_container.hide()
        self.root_layout.addWidget(self.stack_container, stretch=1)
        self._sync_mic_state_ui()

    def _sync_header_side_widths(self):
        """Menjaga keseimbangan simetris kiri-kanan agar jam/tab selalu 100% di tengah & teks tidak terpotong."""
        if self.is_expanded:
            self.left_header_widget.setFixedWidth(122)
            self.right_header_widget.setFixedWidth(122)
        elif self.mini_art.isVisible() or self.live_badge.isVisible():
            w = 116 if (self.mini_art.isVisible() and self.live_badge.isVisible()) else 104
            self.left_header_widget.setFixedWidth(w)
            self.right_header_widget.setFixedWidth(w)
        else:
            has_priv = self.privacy_cam_dot.isVisible() or self.privacy_mic_dot.isVisible()
            w = 88 if has_priv else 74
            self.left_header_widget.setFixedWidth(w)
            self.right_header_widget.setFixedWidth(w)

    # =========================================================================
    # Animasi & Timers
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
            curve.setOvershoot(0.40)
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
        self.hud_hide_timer.setInterval(1700)
        self.hud_hide_timer.timeout.connect(self._dismiss_hud)

        self.stats_timer = QTimer(self)
        self.stats_timer.setInterval(1100)
        self.stats_timer.timeout.connect(self._refresh_utility_stats)

        # Sensor Privasi (Kamera/Mic) + Removable USB Drive (tiap ~2 detik, sangat ringan)
        self.sensor_timer = QTimer(self)
        self.sensor_timer.setInterval(2000)
        self.sensor_timer.timeout.connect(self._poll_privacy_and_drives)
        self.sensor_timer.start()

        # Per-Monitor Tab Overlap & Fullscreen Watcher
        self.overlap_timer = QTimer(self)
        self.overlap_timer.setInterval(260)
        self.overlap_timer.timeout.connect(self._check_window_overlap_and_fullscreen)
        self.overlap_timer.start()

        # Top-Bezel Edge Summon Watcher
        self.top_edge_timer = QTimer(self)
        self.top_edge_timer.setInterval(80)
        self.top_edge_timer.timeout.connect(self._check_top_bezel_summon)
        self.top_edge_timer.start()

    # =========================================================================
    # Download Alerts & Removable USB Drive Watcher & Privacy Dots
    # =========================================================================

    def _init_download_watcher(self):
        dl_dir = os.path.expanduser(r"~\Downloads")
        if os.path.isdir(dl_dir):
            try:
                self._known_downloads = set(os.listdir(dl_dir))
                self.dl_watcher = QFileSystemWatcher([dl_dir], self)
                self.dl_watcher.directoryChanged.connect(lambda _: QTimer.singleShot(700, self._check_new_downloads))
            except Exception:
                self.dl_watcher = None

    def _check_new_downloads(self):
        if not self.notch_cfg.get("download_alerts", True):
            return
        dl_dir = os.path.expanduser(r"~\Downloads")
        if not os.path.isdir(dl_dir):
            return
        try:
            cur = set(os.listdir(dl_dir))
        except Exception:
            return
        new_files = cur - self._known_downloads
        self._known_downloads = cur
        for fn in sorted(new_files):
            low = fn.lower()
            if low.endswith((".crdownload", ".tmp", ".part", ".opdownload")) or fn.startswith("."):
                continue
            fpath = os.path.join(dl_dir, fn)
            if os.path.exists(fpath):
                self._pending_download_path = fpath
                self.tray_page.add_files([fpath])
                if not self._dnd_active:
                    short = fn if len(fn) <= 18 else fn[:15] + "..."
                    self._show_hud(
                        "tray_shelf",
                        tr("hud_download", name=short),
                        1.0,
                        tr("hud_done"),
                        QColor(52, 211, 153),
                        action_label=tr("open_btn"),
                        action_cb=lambda p=fpath: os.startfile(p),
                    )
                break

    def _poll_privacy_and_drives(self):
        # 1. Privacy Dots (Kamera / Mikrofon)
        mic_on, cam_on = get_privacy_indicator_state()
        changed = (mic_on != self.privacy_mic_dot.isVisible()) or (cam_on != self.privacy_cam_dot.isVisible())
        if changed:
            self.privacy_cam_dot.setVisible(cam_on)
            self.privacy_mic_dot.setVisible(mic_on)
            self._sync_header_side_widths()

        # 2. Removable USB Drives (One-Tap Eject)
        if self.notch_cfg.get("usb_eject_alerts", True):
            drives = list_removable_drives()
            cur_letters = {d["letter"] for d in drives}
            added = cur_letters - self._known_drives
            self._known_drives = cur_letters
            for lt in added:
                drv = next((d for d in drives if d["letter"] == lt), None)
                if drv and not self._dnd_active:
                    self._show_hud(
                        "lock",
                        f"USB ({lt}:) {drv['label'][:12]}",
                        1.0,
                        tr("hud_usb_ready"),
                        QColor(56, 189, 248),
                        action_label=tr("hud_eject"),
                        action_cb=lambda letter=lt: self._do_eject_drive(letter),
                    )

    def _do_eject_drive(self, letter: str):
        ok = eject_removable_drive(letter)
        if ok:
            self._show_hud("lock", tr("hud_usb_safe", lt=letter), 1.0, "OK", QColor(52, 211, 153))
        else:
            self._show_hud("lock", tr("hud_usb_busy", lt=letter), 1.0, tr("hud_busy"), QColor(255, 159, 10))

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

        excl_fs = bool(state.get("is_exclusive_fullscreen", False)) and self.notch_cfg.get("hide_in_fullscreen", True)
        if excl_fs != self.is_hidden_fullscreen and not self.is_expanded and not self.is_pinned:
            self.is_hidden_fullscreen = excl_fs
            self.setWindowOpacity(0.0 if excl_fs else 1.0)
            self._apply_tight_or_hidden_mask()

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
        self.is_tucked_up = True
        cw, ch = self._get_compact_target_size()
        self._animate_geometry(cw, ch, target_slide_y=-(ch + 6.0), duration=210, show_content=False)

    def _untuck_notch(self):
        self.is_tucked_up = False
        cw, ch = self._get_compact_target_size()
        self._animate_geometry(cw, ch, target_slide_y=0.0, duration=230, show_content=False)

    def _check_top_bezel_summon(self):
        if not self.is_tucked_up or self.is_expanded or self.is_hidden_fullscreen:
            self._edge_dwell_ticks = 0
            return
        scr = self._get_target_screen()
        if not scr:
            return
        geom = scr.geometry()
        cpos = QCursor.pos()
        center_x = geom.x() + geom.width() // 2

        at_top_center_lip = abs(cpos.x() - center_x) <= 130 and geom.y() <= cpos.y() <= (geom.y() + 2)
        if at_top_center_lip:
            self._edge_dwell_ticks += 1
            btn_held = QApplication.mouseButtons() != Qt.MouseButton.NoButton
            needed_ticks = 6 if btn_held else 3
            if self._edge_dwell_ticks >= needed_ticks:
                self._edge_dwell_ticks = 0
                self._expand_notch()
        else:
            self._edge_dwell_ticks = 0

    # =========================================================================
    # Hardware HUD Pop-ups (Volume, Brightness, Battery, Caps Lock, Spectrum)
    # =========================================================================

    def _poll_hardware_hud(self):
        # 1. Live Audio Spectrum peak feeding
        if self.is_playing and self.notch_cfg.get("live_audio_spectrum", True):
            pk = self.mixer_ctrl.get_master_peak()
            self.waveform.set_live_level(pk)
        else:
            self.waveform.set_live_level(None)

        if not self.notch_cfg.get("show_hud_popups", True) or self.is_hidden_fullscreen:
            return

        # 2. Volume HUD
        vol, muted = self.audio_ctrl.get_volume()
        if vol != self._last_vol or muted != self._last_muted:
            self._last_vol, self._last_muted = vol, muted
            self.m1_btn_mute.set_icon_type("volume_mute" if (muted or vol == 0) else "volume_high")
            self.util_vol_slider.set_value(vol, muted)
            if not self.is_expanded:
                if muted or vol == 0:
                    self._show_hud("volume_mute", tr("hud_muted"), 0.0, "Muted", QColor(255, 69, 58))
                else:
                    self._show_hud("volume_high", tr("hud_volume"), vol / 100.0, f"{vol}%", QColor(255, 255, 255))
            return

        # 3. Brightness HUD (di-throttle tiap >= 1.2 detik agar tidak membebani driver \\.\LCD)
        now_ts = time.monotonic()
        if (now_ts - self._last_bright_poll_ts) >= 1.2:
            self._last_bright_poll_ts = now_ts
            br = self.brightness_ctrl.get_brightness()
            if br is not None and self._last_bright is not None and br != self._last_bright:
                self._last_bright = br
                self.util_bright_slider.set_value(br)
                if not self.is_expanded:
                    self._show_hud("sun", tr("hud_brightness"), br / 100.0, f"{br}%", QColor(255, 214, 10))
                return

        # 4. Caps Lock HUD (Zero keyboard hook!)
        if self.notch_cfg.get("caps_lock_hud", True):
            caps_now = get_caps_lock_state()
            if caps_now != self._last_caps:
                self._last_caps = caps_now
                if not self.is_expanded and not self._dnd_active:
                    self._show_hud(
                        "lock",
                        tr("hud_caps_on") if caps_now else tr("hud_caps_off"),
                        1.0 if caps_now else 0.0,
                        "ABC" if caps_now else "abc",
                        QColor(10, 132, 255) if caps_now else QColor(148, 163, 184),
                    )

    def _show_hud(
        self,
        icon_type: str,
        label: str,
        ratio: float,
        val_txt: str,
        bar_color: QColor,
        action_label: str = "",
        action_cb=None,
    ):
        hud_style = self.notch_cfg.get("hud_style", "in_notch")
        if hud_style in ("edge_pill", "circular_gauge") and action_cb is None:
            self.edge_hud.show_hud(hud_style, label, ratio, val_txt, bar_color, self._get_target_screen())
            return

        self.is_hud_active = True
        self.hud_icon.set_icon_type(icon_type)
        self.hud_label.setText(label)
        self.hud_bar.set_fill_color(bar_color)
        self.hud_bar.set_progress(ratio)
        self.hud_val.setText(val_txt)

        if action_label and action_cb:
            self._hud_action_callback = action_cb
            self.hud_action_btn.setText(action_label)
            self.hud_action_btn.show()
            self.hud_bar.hide()
        else:
            self._hud_action_callback = None
            self.hud_action_btn.hide()
            self.hud_bar.show()

        self.header_stack.setCurrentWidget(self.hud_header)
        if not self.is_expanded:
            self._animate_geometry(HUD_W, HUD_H, target_slide_y=0.0, duration=210, show_content=False)
        self.hud_hide_timer.start()

    def _on_hud_action_clicked(self):
        cb = self._hud_action_callback
        self._dismiss_hud()
        if callable(cb):
            cb()

    def _emit_notice_hud(self, title: str, subtitle: str):
        if not self._dnd_active:
            self._show_hud("tray_shelf", f"{title}: {subtitle[:16]}", 1.0, "OK", QColor(52, 211, 153))

    def _dismiss_hud(self):
        if not self.is_hud_active:
            return
        self.is_hud_active = False
        self._hud_action_callback = None
        self.header_stack.setCurrentWidget(self.std_header)
        if not self.is_expanded:
            cw, ch = self._get_compact_target_size()
            should_tuck = (self.notch_cfg.get("auto_hide_mode", "intellihide") == "intellihide") and self.is_tabs_covered
            self.is_tucked_up = should_tuck
            target_y = -(ch + 6.0) if should_tuck else 0.0
            self._animate_geometry(cw, ch, target_slide_y=target_y, duration=230, show_content=False)

    # =========================================================================
    # Navigasi Tab, Live Activities, Notchy Actions, & Developer Local HTTP API
    # =========================================================================

    def _get_compact_target_size(self) -> tuple[float, float]:
        if self._peek_active and self.is_playing:
            return COMPACT_ACTIVITY_W, COMPACT_ACTIVITY_H
        if self.live_badge.isVisible() and (self.is_playing and self.has_media):
            return COMPACT_ACTIVITY_W, COMPACT_ACTIVITY_H
        if self.is_playing and self.has_media:
            return COMPACT_MUSIC_W, COMPACT_MUSIC_H
        if self.live_badge.isVisible():
            return COMPACT_MUSIC_W, COMPACT_MUSIC_H
        return COMPACT_W, COMPACT_H

    def _get_expanded_target_size(self) -> tuple[float, float]:
        if self.active_tab == "tray":
            return TRAY_W, TRAY_H
        elif self.active_tab == "clipboard":
            return CLIP_W, CLIP_H
        elif self.active_tab == "focus":
            return FOCUS_W, FOCUS_H
        elif self.active_tab == "utility":
            if self.util_submode == "terminal":
                return UTILITY_W, UTILITY_H
            return UTILITY_W, UTILITY_H
        else:
            if self.music_submode == "lyrics":
                return LYRICS_W, LYRICS_H
            if self.music_submode == "mixer":
                return MIXER_W, MIXER_H
            return MUSIC_W, MUSIC_H

    def _switch_tab(self, tab_name: str):
        self.active_tab = tab_name
        self.tab_btn_music.set_active(tab_name == "music")
        self.tab_btn_tray.set_active(tab_name == "tray")
        self.tab_btn_clip.set_active(tab_name == "clipboard")
        self.tab_btn_focus.set_active(tab_name == "focus")
        self.tab_btn_util.set_active(tab_name == "utility")

        if tab_name == "music":
            if self.music_submode == "lyrics":
                self.stack_container.setCurrentWidget(self.lyrics_page)
                self.lyrics_widget.sync_time(self.last_position)
            elif self.music_submode == "mixer":
                self.stack_container.setCurrentWidget(self.mixer_page)
                self.mixer_page.refresh_sessions()
            else:
                self.stack_container.setCurrentWidget(self.music_page)
            self.stats_timer.stop()
        elif tab_name == "tray":
            self.stack_container.setCurrentWidget(self.tray_page)
            self.stats_timer.stop()
        elif tab_name == "clipboard":
            self.stack_container.setCurrentWidget(self.clip_page)
            self.stats_timer.stop()
        elif tab_name == "focus":
            self.stack_container.setCurrentWidget(self.focus_page)
            self.stats_timer.stop()
        elif tab_name == "utility":
            if self.util_submode == "terminal":
                self.stack_container.setCurrentWidget(self.terminal_page)
                self.terminal_page.ensure_started()
                self.stats_timer.stop()
            else:
                self.stack_container.setCurrentWidget(self.utility_page)
                self._refresh_utility_stats()
                self.tools_subpanel.refresh_ai_badge()
                if not self.stats_timer.isActive():
                    self.stats_timer.start()

        if self.is_expanded:
            tw, th = self._get_expanded_target_size()
            self._animate_geometry(tw, th, target_slide_y=0.0, duration=260, show_content=True)

    def _toggle_lyrics_submode(self):
        self.music_submode = "lyrics" if self.music_submode != "lyrics" else "music"
        self._switch_tab("music")

    def _open_mixer_submode(self):
        self.music_submode = "mixer" if self.music_submode != "mixer" else "music"
        self.btn_goto_mixer.set_active(self.music_submode == "mixer")
        self._switch_tab("music")

    def _back_to_music_submode(self):
        self.music_submode = "music"
        self.btn_goto_mixer.set_active(False)
        self._switch_tab("music")

    def _open_terminal_submode(self):
        self.util_submode = "terminal"
        self._switch_tab("utility")

    def _back_to_utility_submode(self):
        self.util_submode = "main"
        self._switch_tab("utility")

    def _refresh_utility_stats(self):
        if not self.is_expanded or self.active_tab != "utility" or self.util_submode != "main":
            self.stats_timer.stop()
            return
        st = self.stats_monitor.sample()
        self.cpu_pill.setText(f"CPU  {st['cpu_pct']}%")
        self.ram_pill.setText(f"RAM  {st['ram_pct']}% ({st['ram_used_gb']:.1f}G)")
        rx, tx = self.net_monitor.sample_kbps()
        self.tools_subpanel.net_pill.setText(f"↓ {rx:.0f}  ↑ {tx:.0f} KB/s")
        self.tools_subpanel.weather_pill.setText(self._weather_text)
        vol, muted = self.audio_ctrl.get_volume()
        self.util_vol_slider.set_value(vol, muted)
        # Gunakan cache brightness terakhir agar perpindahan ke tab Alat 0ms tanpa IOCTL sinkron
        br = self._last_bright
        if br is not None:
            self.util_bright_slider.set_hw_supported(True)
            self.util_bright_slider.set_value(br)

    def _fetch_weather_async(self):
        def _run():
            try:
                req = urllib.request.Request(
                    "https://wttr.in/?format=%t+%C",
                    headers={"User-Agent": "GedsND/1.0"},
                )
                with urllib.request.urlopen(req, timeout=4.5) as resp:
                    txt = resp.read().decode("utf-8", errors="ignore").strip()
                if txt and len(txt) < 34:
                    self._weather_text = txt
            except Exception:
                self._weather_text = tr("weather_offline")
        threading.Thread(target=_run, daemon=True).start()

    # =========================================================================
    # Handlers Fitur Notchy (Mic Mute, Keep Awake, Mascot Timer, Capture, Tools)
    # =========================================================================

    def _persist_notch_field(self, key: str, value):
        self.notch_cfg[key] = value
        self.nusa_config["notch"] = self.notch_cfg
        save_config(self.nusa_config)

    def _on_snippets_changed(self, snippets: list):
        self._persist_notch_field("snippets", snippets)

    def _on_focus_timer_tick(self, txt: str):
        self._active_timer_text = txt
        if txt == "SELESAI!":
            self._refresh_live_badge()
            self._show_hud("sun", tr("hud_timer_done"), 1.0, "00:00", QColor(52, 211, 153))
            return
        self._refresh_live_badge()

    def _on_keep_awake_toggled(self, enabled: bool):
        self.keep_awake_ctrl.set_active(enabled)
        self._refresh_live_badge()
        self._emit_notice_hud("Keep Awake", tr("hud_on") if enabled else tr("hud_off"))

    def _on_dnd_toggled(self, enabled: bool):
        self._dnd_active = enabled
        self._refresh_live_badge()

    def _refresh_live_badge(self):
        mascot_map = {"orb": "●", "cat": "🐱", "rocket": "🚀", "spark": "✦"}
        m_sym = mascot_map.get(self.notch_cfg.get("timer_mascot", "orb"), "●")
        parts = []
        if self._active_timer_text:
            parts.append(f"{m_sym}{self._active_timer_text}")
        elif self.keep_awake_ctrl.active:
            parts.append("☕")
        if self._dnd_active:
            parts.append("☾")
        txt = " ".join(parts)
        self.live_badge.setText(txt)
        self.live_badge.setVisible(bool(txt))
        self._sync_header_side_widths()

    def _toggle_global_mic_mute(self):
        _, muted = self.mic_ctrl.toggle_mute()
        self._sync_mic_state_ui()
        if not self.is_expanded:
            self._show_hud(
                "mic_mute" if muted else "mic",
                tr("hud_mic_muted") if muted else tr("hud_mic_active"),
                0.0 if muted else 1.0,
                "Muted" if muted else "ON",
                QColor(255, 69, 58) if muted else QColor(52, 211, 153),
            )

    def _sync_mic_state_ui(self):
        _, muted = self.mic_ctrl.get_volume()
        self.m1_btn_mic.set_icon_type("mic_mute" if muted else "mic")
        self.m1_btn_mic.set_active(muted)
        self.focus_page.set_mic_muted_ui(muted)

    def _open_teleprompter(self, script_txt: str):
        self.teleprompter_popup.show_script(script_txt, self._get_target_screen())

    def _toggle_camera_mirror(self):
        self.camera_popup.toggle_at_screen(self._get_target_screen())

    def _activate_clean_lock(self):
        self._collapse_notch(force=True)
        self.clean_lock_overlay.activate_clean_mode(self._get_target_screen())

    def _action_capture_area(self):
        self._collapse_notch(force=True)
        QTimer.singleShot(140, lambda: self.capture_overlay.start_capture(self._get_target_screen()))

    def _on_screen_captured(self, img_path: str):
        self.tray_page.add_files([img_path])
        self._show_hud(
            "snip",
            tr("hud_capture_saved"),
            1.0,
            "PNG",
            QColor(56, 189, 248),
            action_label="Pin Float",
            action_cb=lambda p=img_path: self._action_pin_capture_card(p),
        )

    def _action_pin_capture_card(self, img_path: str):
        if os.path.exists(img_path):
            card = PinnedCaptureCard(img_path)
            scr = self._get_target_screen()
            if scr:
                g = scr.geometry()
                card.move(g.x() + g.width() - card.width() - 32, g.y() + 64)
            card.show()
            self._pinned_capture_cards.append(card)

    def _action_eyedropper(self):
        self._collapse_notch(force=True)
        QTimer.singleShot(140, lambda: self.eyedropper_overlay.start_capture(self._get_target_screen()))

    def _on_color_picked(self, hex_code: str):
        self._show_hud("palette", tr("hud_color_copied", hex=hex_code), 1.0, hex_code, QColor(hex_code))

    def _snap_active_window(self, zone: str):
        if not IS_WINDOWS:
            return
        running = self.win_manager.scan_running_apps(os.getpid())
        for _, data in running.items():
            for w in data.get("windows", []):
                if not w.get("minimized") and w.get("hwnd"):
                    snap_window(w["hwnd"], zone)
                    self._emit_notice_hud(tr("hud_snap"), zone.title())
                    return

    def _get_palette_context(self) -> dict:
        """Mengumpulkan snapshot real-time aplikasi aktif, shelf, unduhan, snippet, clipboard, & reminder."""
        running_windows: list[dict] = []
        if IS_WINDOWS:
            try:
                running = self.win_manager.scan_running_apps(os.getpid())
                for exe_name, data in running.items():
                    for w in data.get("windows", []):
                        title = w.get("title", "")
                        hwnd = w.get("hwnd", 0)
                        if hwnd and title:
                            running_windows.append({
                                "title": title,
                                "exe": exe_name,
                                "hwnd": hwnd,
                            })
                            if len(running_windows) >= 24:
                                break
                    if len(running_windows) >= 24:
                        break
            except Exception:
                pass

        recent_downloads: list[str] = []
        dl_dir = os.path.expanduser(r"~\Downloads")
        if os.path.isdir(dl_dir):
            try:
                entries: list[tuple[float, str]] = []
                with os.scandir(dl_dir) as it:
                    for entry in it:
                        if not entry.name.startswith(".") and not entry.name.endswith((".tmp", ".crdownload")):
                            try:
                                entries.append((entry.stat().st_mtime, entry.path))
                            except OSError:
                                pass
                entries.sort(key=lambda x: x[0], reverse=True)
                recent_downloads = [p for _, p in entries[:12]]
            except Exception:
                pass

        return {
            "running_windows": running_windows,
            "shelf_files": list(self.tray_page.staged_files),
            "recent_downloads": recent_downloads,
            "snippets": list(self.clip_page.snippets),
            "clipboard": [it.get("text", "") for it in self.clip_page.history[:15] if it.get("text")],
            "reminders": list(self.focus_page.reminders),
        }

    def open_command_palette(self):
        self.cmd_palette.show_palette(self._get_target_screen())

    def _handle_palette_command(self, code: str):
        if code.startswith("tab:"):
            t = code[4:]
            if t == "mixer":
                self.music_submode = "mixer"
                t = "music"
            self._expand_notch()
            self._switch_tab(t)
        elif code.startswith("hwnd:"):
            try:
                hwnd = int(code[5:])
                if hwnd:
                    self.win_manager.focus_window(hwnd, toggle_minimize=False)
            except Exception:
                pass
        elif code.startswith("win_action:"):
            execute_system_action(code[11:])
        elif code.startswith("notice:"):
            rest = code[7:]
            parts = rest.split(":", 1)
            t = parts[0] if parts else "Notch"
            s = parts[1] if len(parts) > 1 else ""
            self._emit_notice_hud(t, s)
        elif code.startswith("snap:"):
            self._snap_active_window(code[5:])
        elif code == "act:capture":
            self._action_capture_area()
        elif code == "act:eyedropper":
            self._action_eyedropper()
        elif code == "act:camera":
            self._toggle_camera_mirror()
        elif code == "act:caffeine":
            self.focus_page.b_caffeine.click()
        elif code == "act:dnd":
            self.focus_page.b_dnd.click()
        elif code == "act:teleprompter":
            self.focus_page.b_tele.click()
        elif code == "act:spotlight":
            self.spotlight_requested.emit()
        elif code == "act:mic_mute":
            self._toggle_global_mic_mute()
        elif code == "act:terminal":
            self._expand_notch()
            self._open_terminal_submode()
        elif code == "act:mac_terminal":
            self._collapse_notch(force=True)
            self.mac_terminal_requested.emit("powershell", "")
        elif code.startswith("act:mac_terminal:"):
            sh_mode = code.split(":", 2)[2].strip() or "powershell"
            self._collapse_notch(force=True)
            self.mac_terminal_requested.emit(sh_mode, "")
        elif code == "act:clean_lock":
            self._activate_clean_lock()
        elif code == "act:settings":
            self.settings_requested.emit()

    # =========================================================================
    # Local Developer HTTP API (127.0.0.1:9999 - Opt-In, Non-Blocking Daemon)
    # =========================================================================

    def _manage_dev_api_server(self):
        enabled = bool(self.notch_cfg.get("dev_api_enabled", False))
        if enabled and self._dev_http_server is None:
            notch_ref = self

            class _Handler(BaseHTTPRequestHandler):
                def log_message(self, format, *args):
                    pass

                def do_GET(self):
                    if self.path == "/status":
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        payload = json.dumps({
                            "battery": notch_ref.battery_pct,
                            "playing": notch_ref.is_playing,
                            "title": notch_ref.current_title,
                        }).encode("utf-8")
                        self.wfile.write(payload)
                    else:
                        self.send_response(404)
                        self.end_headers()

                def do_POST(self):
                    token = notch_ref.notch_cfg.get("dev_api_token", "geds-local-dev")
                    auth = self.headers.get("Authorization", "")
                    if token and auth != f"Bearer {token}":
                        self.send_response(401)
                        self.end_headers()
                        return
                    length = int(self.headers.get("Content-Length", 0) or 0)
                    raw = self.rfile.read(min(length, 16384))
                    try:
                        data = json.loads(raw.decode("utf-8"))
                        title = str(data.get("title", "Notch API"))[:36]
                        val_txt = str(data.get("text", "OK"))[:12]
                        prog = float(data.get("progress", 1.0))
                        notch_ref.external_island_signal.emit(title, val_txt, prog)
                        self.send_response(200)
                    except Exception:
                        self.send_response(400)
                    self.end_headers()

            try:
                srv = HTTPServer(("127.0.0.1", 9999), _Handler)
                self._dev_http_server = srv
                threading.Thread(target=srv.serve_forever, daemon=True).start()
            except Exception:
                self._dev_http_server = None
        elif (not enabled) and self._dev_http_server is not None:
            self._stop_dev_api_server()

    def _stop_dev_api_server(self):
        if self._dev_http_server is not None:
            try:
                self._dev_http_server.shutdown()
                self._dev_http_server.server_close()
            except Exception:
                pass
            self._dev_http_server = None

    def _on_external_island(self, title: str, val_txt: str, prog: float):
        self._show_hud("sun", title, max(0.0, min(1.0, prog)), val_txt, QColor(56, 189, 248))

    # =========================================================================
    # Media, Battery, Sliders, & Shelf Slots
    # =========================================================================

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
        self.tab_btn_tray.setText(f"Shelf ({count})" if count > 0 else "Shelf")
        self._persist_notch_field("shelf_files", list(self.tray_page.staged_files))

    def _on_accent_color_changed(self, color: QColor):
        self.accent_color = QColor(color)
        self.waveform.set_accent_color(self.accent_color)
        self.update()

    def _on_battery_changed(self, percent: int, is_charging: bool):
        self.battery_pct = percent
        chg_icon = "⚡" if is_charging else ""
        self.battery_label.setText(f"{chg_icon}{percent}%")

        target_full = int(self.notch_cfg.get("full_charge_target", 95))
        if not is_charging:
            self._full_charge_notified = False
        elif percent >= target_full and not self._full_charge_notified:
            self._full_charge_notified = True
            if self.notch_cfg.get("show_hud_popups", True) and not self.is_expanded:
                self._show_hud("sun", tr("hud_full_bat", pct=percent), percent / 100.0, tr("hud_unplug"), QColor(52, 211, 153))

        if self._prev_charging is not None and self._prev_charging != is_charging:
            if self.notch_cfg.get("show_hud_popups", True) and not self.is_expanded:
                if is_charging:
                    self._show_hud("sun", tr("hud_charging"), percent / 100.0, f"⚡ {percent}%", QColor(52, 211, 153))
                else:
                    self._show_hud("sun", tr("hud_battery_mode"), percent / 100.0, f"{percent}%", QColor(251, 191, 36))
        self._prev_charging = is_charging

    @staticmethod
    def _fmt_time(seconds: float) -> str:
        s = max(0, int(seconds))
        return f"{s // 60:02d}:{s % 60:02d}"

    def _update_clock(self):
        t_str = datetime.now().strftime("%H:%M")
        if t_str != self._last_clock_txt:
            self._last_clock_txt = t_str
            self.header_date_time.setText(f"<b>{t_str}</b>")
            self.expanded_clock.setText(t_str)

    def _on_media_updated(self, info: dict):
        self.has_media = bool(info.get("has_media", True)) and info.get("title") != "Tidak ada musik"
        self.is_playing = bool(info.get("is_playing", False))
        self.last_position = float(info.get("position", 0.0))
        self.track_duration = max(1.0, float(info.get("duration", 210.0)))
        if self.has_media:
            new_title = info.get("title", tr("no_music"))
            new_artist = info.get("artist", tr("play_hint"))
        else:
            new_title = tr("no_music")
            new_artist = tr("play_hint")

        self.waveform.set_playing(self.is_playing)
        self.mini_art.setVisible(self.is_playing and self.has_media and not self.is_expanded)
        self._sync_header_side_widths()

        if not self.is_expanded and not self.is_hud_active:
            cw, ch = self._get_compact_target_size()
            target_y = -(ch + 6.0) if self.is_tucked_up else 0.0
            if abs(self._notch_w - cw) > 0.5 or abs(self._notch_h - ch) > 0.5:
                self._animate_geometry(cw, ch, target_slide_y=target_y, duration=260, show_content=False)

        play_icon = "pause" if self.is_playing else "play"
        self.m1_btn_play.set_icon_type(play_icon)
        self.m2_btn_play.set_icon_type(play_icon)
        self.pk_play.set_icon_type(play_icon)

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
    # Expand / Collapse / Peek / Pin / Watchdog / Drag & Drop Events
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
        self._peek_active = False
        self.peek_bar.hide()
        self.header_stack.setCurrentWidget(self.std_header)

        self.is_tucked_up = False
        self.is_expanded = True
        self.mini_art.hide()
        self.header_date_time.hide()
        self.tab_capsule.show()
        self.expanded_clock.show()
        self.btn_palette.show()
        self.btn_settings.show()
        self._sync_header_side_widths()
        self.waveform.setVisible(self.is_playing)
        self.stack_container.show()

        if self.active_tab == "utility" and self.util_submode == "main":
            self._refresh_utility_stats()
            self.tools_subpanel.refresh_ai_badge()
            if not self.stats_timer.isActive():
                self.stats_timer.start()
        elif self.active_tab == "music":
            if self.music_submode == "lyrics":
                self.lyrics_widget.sync_time(self.last_position)
            elif self.music_submode == "mixer":
                self.mixer_page.refresh_sessions()

        tw, th = self._get_expanded_target_size()
        self._animate_geometry(tw, th, target_slide_y=0.0, duration=280, show_content=True)
        self.raise_()
        if not self.watchdog_timer.isActive():
            self.watchdog_timer.start()

    def _collapse_notch(self, force: bool = False):
        if self.is_pinned and not force:
            return
        if not self.is_expanded and not self._peek_active:
            return

        if not force:
            local_pos = self.mapFromGlobal(QCursor.pos())
            if self._get_pill_rect().adjusted(-4, -4, 4, 4).contains(QPointF(local_pos)):
                return

        self.is_expanded = False
        self._peek_active = False
        self.stats_timer.stop()
        self.watchdog_timer.stop()
        self.stack_container.hide()

        self.peek_bar.hide()
        self.tab_capsule.hide()
        self.header_date_time.show()
        self.expanded_clock.hide()
        self.btn_palette.hide()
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
        if (self.is_expanded or self._peek_active) and not self.is_pinned:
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
                    if not self.is_expanded:
                        self._expand_notch()
                    else:
                        self._toggle_pin()
                    return
        super().mousePressEvent(event)

    def enterEvent(self, event):
        if self.is_hidden_fullscreen or self.is_tucked_up:
            return
        self.collapse_timer.stop()
        if not self.is_expanded:
            if self.notch_cfg.get("peek_on_hover", True) and self.is_playing and self.has_media:
                # Peek-on-Hover: tampilkan kontrol playback inline, klik "Buka" / badan pill untuk expand penuh!
                self._peek_active = True
                self.header_date_time.hide()
                self.peek_bar.show()
                cw, ch = self._get_compact_target_size()
                self._animate_geometry(cw, ch, target_slide_y=0.0, duration=180, show_content=False)
                if not self.watchdog_timer.isActive():
                    self.watchdog_timer.start()
            else:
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
                background-color: #12141C; color: #FFFFFF;
                border: 1px solid rgba(255, 255, 255, 0.14); border-radius: 12px;
                padding: 6px; font-family: {FONT_FAMILY}; font-size: 11px;
            }}
            QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
            QMenu::item:selected {{ background-color: #0A84FF; }}
            QMenu::separator {{ height: 1px; background-color: rgba(255, 255, 255, 0.10); margin: 4px 8px; }}
        """)

        pin_act = QAction(tr("notch_unpin_act") if self.is_pinned else tr("notch_pin_act"), self)
        pin_act.triggered.connect(self._toggle_pin)
        menu.addAction(pin_act)

        pal_act = QAction(tr("palette_tooltip"), self)
        pal_act.triggered.connect(self.open_command_palette)
        menu.addAction(pal_act)

        menu.addSeparator()
        for title, tab in (
            (tr("notch_ctx_music"), "music"),
            (tr("notch_ctx_tray"), "tray"),
            (tr("notch_ctx_clip"), "clipboard"),
            (tr("notch_ctx_focus"), "focus"),
            (tr("notch_ctx_util"), "utility"),
        ):
            act = QAction(title, self)
            act.triggered.connect(lambda checked=False, t=tab: (self._switch_tab(t), self._expand_notch()))
            menu.addAction(act)

        menu.addSeparator()
        snip_act = QAction(tr("notch_ctx_snip"), self)
        snip_act.triggered.connect(self._action_capture_area)
        menu.addAction(snip_act)

        eye_act = QAction(tr("notch_ctx_eye"), self)
        eye_act.triggered.connect(self._action_eyedropper)
        menu.addAction(eye_act)

        cam_act = QAction(tr("notch_ctx_cam"), self)
        cam_act.triggered.connect(self._toggle_camera_mirror)
        menu.addAction(cam_act)

        clean_act = QAction(tr("notch_ctx_clean"), self)
        clean_act.triggered.connect(self._activate_clean_lock)
        menu.addAction(clean_act)

        menu.addSeparator()
        cfg_act = QAction(tr("dock_menu_settings"), self)
        cfg_act.triggered.connect(self.settings_requested.emit)
        menu.addAction(cfg_act)

        quit_act = QAction(tr("dock_menu_quit"), self)
        quit_act.triggered.connect(QApplication.instance().quit)
        menu.addAction(quit_act)

        menu.exec(event.globalPos())

    # =========================================================================
    # MacBook Pro Notch Vector Geometry & Rendering
    # =========================================================================

    @staticmethod
    def _build_mac_notch_path(x: float, y: float, w: float, h: float, ear_r: float, corner_r: float) -> QPainterPath:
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
