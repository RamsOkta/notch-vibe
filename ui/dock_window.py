"""
Geds N&D (Notch & Dock) — macOS Sequoia Dynamic Dock untuk Windows 10/11
========================================================================
Pengganti Taskbar Windows bergaya autentik macOS Sequoia / Sonoma:
- Siluet Dock kaca buram squircle (corner radius 18px) dengan 3 tema (Dark Glass, Frosted Light, OLED).
- Ikon vektor macOS 2x Retina: Finder (wajah biru ikonik), Launchpad (3x3 warna), Mission Control,
  Downloads Stack (flyout file terbaru + drag-out), Control Center (flyout Bento native), &
  Dynamic Trash (otomatis berubah Kosong vs Penuh + Drag-to-Trash + Empty Trash!).
- Fisika Magnifikasi & Slide berbasis Delta-Time (dt): Mulus identik di 45Hz, 60Hz, 120Hz, & 144Hz.
- Auto-Scaling Lebar Layar: Tidak pernah terpotong di layar 1280x720, 1366x768, 1080p, maupun 4K.
- Interaksi Langsung ala macOS:
  * Drag-to-Reorder ikon yang disematkan langsung di Dock & Drag-Out ke atas untuk Unpin.
  * Speech-Bubble Tooltip khas macOS (dengan panah segitiga ke bawah ▼).
  * Klik Tengah / Shift+Klik untuk membuka jendela baru.
  * Klik Kanan menampilkan daftar semua jendela terbuka (multi-window switcher) & opsi lengkap.
- Zero-Stutter DWM Masking & 0% CPU saat idle: Masking hanya diubah saat transisi state, bukan tiap frame!
- 3 Mode Auto-Hide: Intellihide Cerdas, Selalu Auto-Hide (macOS), Selalu Tampil.
"""

import sys
import os
import math
import time
import atexit
import subprocess
import ctypes
from ctypes import wintypes

from PyQt6.QtCore import (
    Qt, QTimer, QRectF, QPointF, QPoint, QRect, QFileInfo,
    pyqtSignal, QAbstractNativeEventFilter
)
from PyQt6.QtGui import (
    QColor, QPainter, QPainterPath, QFont, QAction, QCursor,
    QLinearGradient, QPen, QBrush, QPixmap, QRegion, QFontMetrics
)
from PyQt6.QtWidgets import (
    QApplication, QWidget, QMenu, QFileIconProvider
)

from core.config import (
    IS_WINDOWS,
    FONT_FAMILY,
    UI_FONT,
    DOCK_BASE_ICON_SIZE,
    DOCK_MAGNIFY_RADIUS,
    DOCK_SPACING,
    DOCK_PADDING_H,
    DOCK_PADDING_V,
    DOCK_BOTTOM_MARGIN,
    DOCK_CANVAS_H,
    get_theme,
)
from core.system_api import (
    SystemAudioController,
    SystemBrightnessController,
    WindowManagerWin32,
    compute_performance_profile,
    get_recycle_bin_info,
    empty_recycle_bin,
    send_files_to_recycle_bin,
    set_windows_taskbar_visible,
    set_window_click_through,
    TASKBAR_CONTROLLER,
    resolve_exe_from_path,
    load_config,
    save_config,
)
from ui.search_window import LivingSearch
from ui.control_center import ControlCenterPopup
from ui.stack_popup import DownloadsStackPopup
from ui.terminal_window import GedsTerminalWindow
from core.i18n import set_app_language, tr

if IS_WINDOWS:
    user32 = ctypes.windll.user32


class GlobalHotKeyFilter(QAbstractNativeEventFilter):
    """Menangkap Global HotKey resmi Windows (Spotlight Alt+Space & Command Palette Ctrl+Shift+K) tanpa keyboard hook."""

    def __init__(self, handlers: dict[int, object]):
        super().__init__()
        self.handlers = dict(handlers)

    def nativeEventFilter(self, eventType, message):
        if eventType == "windows_generic_MSG":
            try:
                msg = wintypes.MSG.from_address(message.__int__())
                if msg.message == 0x0312 and msg.wParam in self.handlers:  # WM_HOTKEY
                    self.handlers[msg.wParam]()
                    return True, 0
            except Exception:
                pass
        return False, 0


class LivingDock(QWidget):
    """macOS Sequoia Dynamic Dock dengan fitur lengkap & optimasi performa untuk semua laptop."""

    settings_requested = pyqtSignal()
    command_palette_requested = pyqtSignal()

    def __init__(
        self,
        config: dict | None = None,
        audio_ctrl: SystemAudioController | None = None,
        brightness_ctrl: SystemBrightnessController | None = None,
        win_manager: WindowManagerWin32 | None = None,
        media_worker=None,
        parent=None,
    ):
        super().__init__(parent)

        self.nusa_config = config if config is not None else load_config()
        self.dock_cfg = self.nusa_config.get("dock", {})
        self.theme_key = self.nusa_config.get("theme", "dark_glass")

        # Shared system controllers
        self._owns_audio = audio_ctrl is None
        self.audio_ctrl = audio_ctrl if audio_ctrl is not None else SystemAudioController()
        self.brightness_ctrl = brightness_ctrl if brightness_ctrl is not None else SystemBrightnessController()
        self.win_manager = win_manager if win_manager is not None else WindowManagerWin32()
        self.media_worker = media_worker

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        self.icon_provider = QFileIconProvider()
        self._icon_cache: dict[str, QPixmap] = {}

        # Parameter visual
        self.base_size = float(self.dock_cfg.get("base_size", DOCK_BASE_ICON_SIZE))
        self.magnify_strength = float(self.dock_cfg.get("magnify_strength", 1.42))
        self.magnify_radius = DOCK_MAGNIFY_RADIUS
        self.spacing = DOCK_SPACING
        self.padding_h = DOCK_PADDING_H
        self.padding_v = DOCK_PADDING_V
        self.bottom_margin = DOCK_BOTTOM_MARGIN
        self.canvas_h = DOCK_CANVAS_H

        # Behavior flags
        self.auto_hide_mode = self.dock_cfg.get("auto_hide_mode", "intellihide")
        self.hide_windows_taskbar = bool(self.dock_cfg.get("hide_windows_taskbar", True))
        self.magnification_enabled = bool(self.dock_cfg.get("magnification", True))
        self.show_running_apps = bool(self.dock_cfg.get("show_running_apps", True))
        self.show_downloads_stack = bool(self.dock_cfg.get("show_downloads_stack", True))

        # State interaksi, magnifikasi, auto-hide & drag-reorder
        self.hover_x: float | None = None
        self.hovered_item_idx: int = -1
        self.slide_y = 0.0
        self.target_slide_y = 0.0
        self.is_dock_revealed = True
        self.is_window_overlapping = False
        self._mask_mode = ""  # 'hidden', 'idle', 'active'
        self._last_anim_ts = time.monotonic()

        # State animasi pantulan (bounce)
        self._bouncing_items: dict[str, dict] = {}

        # State drag-to-reorder & drag-to-trash
        self._drag_press_pos: QPointF | None = None
        self._drag_item_id: str | None = None
        self._drag_active = False
        self._drag_current_pos: QPointF | None = None
        self._drag_unpin_ready = False
        self._trash_drop_hover = False
        self._trash_count = 0
        self._trash_bytes = 0

        # Struktur Item Dock
        self.pinned_apps: list[dict] = []
        self.running_unpinned_apps: list[dict] = []
        self.current_display_items: list[dict] = []
        self._finder_running = False
        self._finder_windows: list[dict] = []

        self._load_pinned_from_config()

        # Profil performa adaptif
        self.perf_profile = compute_performance_profile(
            self.nusa_config.get("performance_mode", "auto"), 60.0
        )

        # Popups macOS (Spotlight, Control Center, Downloads Stack)
        self.search_overlay = LivingSearch(theme_key=self.theme_key)
        self.search_overlay.terminal_requested.connect(self._on_spotlight_terminal_requested)
        self.control_center = ControlCenterPopup(
            self.audio_ctrl, self.brightness_ctrl,
            media_worker=self.media_worker, theme_key=self.theme_key
        )
        self.control_center.settings_requested.connect(self.settings_requested.emit)
        self.control_center.native_quick_settings_requested.connect(self._action_open_native_quick_settings)

        self.downloads_stack = DownloadsStackPopup(theme_key=self.theme_key)
        self._terminal_windows: list[GedsTerminalWindow] = []

        # Timers adaptif (split fast vs slow agar hemat CPU!)
        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self._on_anim_frame)

        # Fast Intellihide foreground check (1 Win32 call tiap ~250ms)
        self.fg_timer = QTimer(self)
        self.fg_timer.timeout.connect(self._check_foreground_intellihide)

        # Slow running apps scan (tiap ~1000ms, cached PID->exe)
        self.scan_timer = QTimer(self)
        self.scan_timer.timeout.connect(self._scan_running_apps)

        # Trash empty/full check (tiap ~4500ms)
        self.trash_timer = QTimer(self)
        self.trash_timer.timeout.connect(self._refresh_trash_state)

        # Debounce sebelum dock turun
        self.hide_debounce_timer = QTimer(self)
        self.hide_debounce_timer.setSingleShot(True)
        self.hide_debounce_timer.setInterval(300)
        self.hide_debounce_timer.timeout.connect(self._start_slide_down)

        # Edge trigger kursor (tepi bawah layar)
        self.cursor_watchdog = QTimer(self)
        self.cursor_watchdog.setInterval(85)
        self.cursor_watchdog.timeout.connect(self._check_cursor_edge_trigger)

        # Setup layar & posisi
        self._setup_screen_handling()
        self._rebuild_display_items()
        self._reposition()
        self._apply_performance_profile()

        self._refresh_trash_state()
        self._scan_running_apps()
        self._check_foreground_intellihide()

        self.fg_timer.start()
        self.scan_timer.start()
        self.trash_timer.start()
        self.cursor_watchdog.start()

        # Daftarkan Global HotKeys resmi (Alt+Space / Ctrl+Space -> Spotlight, Ctrl+Shift+K -> Command Palette)
        self.registered_hotkeys: list[int] = []
        self.hotkey_filter = None
        if IS_WINDOWS:
            MOD_ALT = 0x0001
            MOD_CONTROL = 0x0002
            MOD_SHIFT = 0x0004
            VK_SPACE = 0x20
            VK_K = 0x4B
            hk_handlers = {}
            if user32.RegisterHotKey(int(self.winId()), 1001, MOD_ALT, VK_SPACE):
                self.registered_hotkeys.append(1001)
                hk_handlers[1001] = self._action_open_spotlight
            if user32.RegisterHotKey(int(self.winId()), 1002, MOD_CONTROL, VK_SPACE):
                self.registered_hotkeys.append(1002)
                hk_handlers[1002] = self._action_open_spotlight
            if user32.RegisterHotKey(int(self.winId()), 1003, MOD_CONTROL | MOD_SHIFT, VK_K):
                self.registered_hotkeys.append(1003)
                hk_handlers[1003] = self.command_palette_requested.emit
            if hk_handlers:
                self.hotkey_filter = GlobalHotKeyFilter(hk_handlers)
                app = QApplication.instance()
                if app:
                    app.installNativeEventFilter(self.hotkey_filter)

        # Sembunyikan taskbar Windows jika dipilih + jaminan pulih otomatis saat exit/crash
        for tw in list(self._terminal_windows):
            try:
                tw.apply_theme(cfg.get("terminal_theme", "macos_dark"))
            except Exception:
                pass

        self._apply_windows_taskbar_state()
        atexit.register(self._safe_restore_taskbar_atexit)
        app = QApplication.instance()
        if app:
            app.aboutToQuit.connect(self._cleanup_on_quit)

        self._apply_mask_mode("idle", force=True)
        self.search_overlay.apply_language()
        self.control_center.apply_language()
        self.downloads_stack.apply_language()

    # =========================================================================
    # Konfigurasi & Profil Performa
    # =========================================================================

    def _load_pinned_from_config(self):
        raw = self.dock_cfg.get("items", [])
        self.pinned_apps = []
        for it in raw:
            if it.get("type") == "app":
                copy_it = dict(it)
                if not copy_it.get("match_exe") and copy_it.get("path"):
                    copy_it["match_exe"] = resolve_exe_from_path(copy_it["path"])
                copy_it["scale"] = 1.0
                copy_it["target_scale"] = 1.0
                copy_it["bounce_y"] = 0.0
                copy_it["is_running"] = False
                copy_it["hwnd"] = 0
                copy_it["windows"] = []
                self.pinned_apps.append(copy_it)

    def _save_current_config(self):
        self.nusa_config["theme"] = self.theme_key
        dock = self.nusa_config.setdefault("dock", {})
        dock["auto_hide_mode"] = self.auto_hide_mode
        dock["hide_windows_taskbar"] = self.hide_windows_taskbar
        dock["magnification"] = self.magnification_enabled
        dock["magnify_strength"] = self.magnify_strength
        dock["show_running_apps"] = self.show_running_apps
        dock["show_downloads_stack"] = self.show_downloads_stack
        dock["base_size"] = self.base_size
        dock["items"] = self.pinned_apps
        save_config(self.nusa_config)

    def apply_config(self, cfg: dict):
        """Menerapkan pengaturan baru dari dialog macOS Settings secara langsung."""
        self.nusa_config = cfg
        self.dock_cfg = cfg.get("dock", {})
        old_theme = self.theme_key
        self.theme_key = cfg.get("theme", "dark_glass")

        set_app_language(cfg.get("language", "auto"))
        self.search_overlay.apply_language()
        self.control_center.apply_language()
        self.downloads_stack.apply_language()

        self.auto_hide_mode = self.dock_cfg.get("auto_hide_mode", "intellihide")
        self.hide_windows_taskbar = bool(self.dock_cfg.get("hide_windows_taskbar", True))
        self.magnification_enabled = bool(self.dock_cfg.get("magnification", True))
        self.magnify_strength = float(self.dock_cfg.get("magnify_strength", 1.42))
        self.show_running_apps = bool(self.dock_cfg.get("show_running_apps", True))
        self.show_downloads_stack = bool(self.dock_cfg.get("show_downloads_stack", True))
        self.base_size = float(self.dock_cfg.get("base_size", DOCK_BASE_ICON_SIZE))

        self._load_pinned_from_config()

        if old_theme != self.theme_key:
            self._icon_cache.clear()
            self.search_overlay.apply_theme(self.theme_key)
            self.control_center.apply_theme(self.theme_key)
            self.downloads_stack.apply_theme(self.theme_key)

        for tw in list(self._terminal_windows):
            try:
                tw.apply_theme(cfg.get("terminal_theme", "macos_dark"))
            except Exception:
                pass

        self._apply_windows_taskbar_state()
        self._apply_performance_profile()
        self._rebuild_display_items()
        self._reposition()
        self._scan_running_apps()
        self._check_foreground_intellihide()

        if self.auto_hide_mode == "always_show":
            self._reveal_dock()
        elif self.auto_hide_mode == "always_hide" and self.hover_x is None:
            self._start_slide_down(force=True)

        self._apply_mask_mode("idle" if self.is_dock_revealed else "hidden", force=True)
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
        self.anim_timer.setInterval(self.perf_profile["anim_ms"])
        self.fg_timer.setInterval(self.perf_profile["fg_poll_ms"])
        self.scan_timer.setInterval(self.perf_profile["win_scan_ms"])
        self.trash_timer.setInterval(self.perf_profile["trash_poll_ms"])

    def _apply_windows_taskbar_state(self):
        notch_cfg = self.nusa_config.get("notch", {})
        reserve_top = 0
        if notch_cfg.get("enabled", True) and notch_cfg.get("auto_hide_mode") == "bezel_reserve":
            scr = self._get_target_screen()
            dpr = float(scr.devicePixelRatio() if scr else 1.0)
            reserve_top = int(round(35.0 * dpr))
        TASKBAR_CONTROLLER.configure(hide_taskbar=self.hide_windows_taskbar, reserve_top_px=reserve_top)

    @staticmethod
    def _safe_restore_taskbar_atexit():
        TASKBAR_CONTROLLER.restore_all()

    def _cleanup_on_quit(self):
        if IS_WINDOWS:
            for h_id in self.registered_hotkeys:
                try:
                    user32.UnregisterHotKey(int(self.winId()), h_id)
                except Exception:
                    pass
        if self._owns_audio and self.audio_ctrl:
            self.audio_ctrl.close()
        TASKBAR_CONTROLLER.restore_all()

    # =========================================================================
    # Ukuran Dinamis & Anti-Overflow untuk Semua Resolusi Layar
    # =========================================================================

    @property
    def effective_base_size(self) -> float:
        """
        Otomatis menyesuaikan ukuran ikon jika aplikasi yang terbuka sangat banyak,
        agar Dock TIDAK PERNAH meluber keluar layar (baik di 1280x720, 1366x768, maupun 4K).
        """
        screen = self._get_target_screen()
        max_w = (screen.geometry().width() - 48.0) if screen else 1200.0
        app_cnt = sum(1 for it in self.current_display_items if it.get("type") != "separator")
        sep_cnt = sum(1 for it in self.current_display_items if it.get("type") == "separator")
        if app_cnt <= 0:
            return self.base_size
        fixed_overhead = self.padding_h * 2.0 + sep_cnt * 12.0 + max(0, len(self.current_display_items) - 1) * self.spacing
        avail_for_icons = max(240.0, max_w - fixed_overhead)
        fit_size = avail_for_icons / float(app_cnt)
        return max(26.0, min(self.base_size, fit_size))

    @property
    def max_icon_size(self) -> float:
        return self.effective_base_size * self.magnify_strength

    @property
    def hide_distance(self) -> float:
        pill_h = self.effective_base_size + self.padding_v * 2.0 + 8.0
        return pill_h + self.bottom_margin + 14.0

    def _setup_screen_handling(self):
        app = QApplication.instance()
        if app:
            app.primaryScreenChanged.connect(self._on_screen_changed)
            app.screenAdded.connect(self._on_screen_changed)
            app.screenRemoved.connect(self._on_screen_changed)

    def _on_screen_changed(self, *args):
        self._reposition()
        self._apply_performance_profile()
        QTimer.singleShot(180, self._reposition)

    def _calculate_pill_width(self) -> float:
        eff_base = self.effective_base_size
        total_w = 0.0
        for i, item in enumerate(self.current_display_items):
            if item.get("type") == "separator":
                w = 12.0
            else:
                w = eff_base * item.get("scale", 1.0)
            total_w += w
            if i < len(self.current_display_items) - 1:
                total_w += self.spacing
        return total_w + self.padding_h * 2.0

    def _reposition(self):
        screen = self._get_target_screen()
        if not screen:
            return
        handle = self.windowHandle()
        if handle and handle.screen() != screen:
            handle.setScreen(screen)
        geom = screen.geometry()
        # Kanvas selebar layar (maksimum) agar efek pembesaran & tooltip tidak pernah terpotong
        canvas_w = int(geom.width())
        canvas_h = int(self.canvas_h)
        self.setGeometry(geom.x(), geom.y() + geom.height() - canvas_h, canvas_w, canvas_h)
        self._apply_mask_mode(self._mask_mode or "idle", force=True)

    def _get_pill_rect(self) -> QRectF:
        eff_base = self.effective_base_size
        pill_w = self._calculate_pill_width()
        pill_h = eff_base + self.padding_v * 2.0 + 8.0
        pill_x = (self.width() - pill_w) / 2.0
        normal_pill_y = self.height() - pill_h - self.bottom_margin
        return QRectF(pill_x, normal_pill_y + self.slide_y, pill_w, pill_h)

    def _apply_mask_mode(self, mode: str, force: bool = False):
        """
        Zero-Stutter State-Based DWM Masking:
        - 'hidden': Hanya strip 12px di tepi bawah layar (trigger geser kursor).
        - 'idle': Hanya kapsul Dock! Area di atas Dock 100% tembus klik ke aplikasi belakang.
        - 'active': Cukup luas untuk kapsul + ikon magnifikasi + speech bubble tooltip (tanpa panggil setMask tiap frame!).
        """
        if not force and mode == self._mask_mode:
            return
        self._mask_mode = mode

        if mode == "hidden":
            # WS_EX_TRANSPARENT + 1x1 pojok saat tersembunyi -> 0% menghalangi klik status bar aplikasi di bawah layar!
            set_window_click_through(int(self.winId()), True)
            self.setMask(QRegion(QRect(0, int(self.height() - 1), 1, 1)))
            return

        set_window_click_through(int(self.winId()), False)
        pill = self._get_pill_rect()
        if mode == "idle":
            top_y = max(0.0, pill.y() - 6.0)
            rect = QRect(
                int(max(0.0, pill.x() - 12.0)),
                int(top_y),
                int(min(float(self.width()), pill.width() + 24.0)),
                int(max(1.0, float(self.height()) - top_y)),
            )
            self.setMask(QRegion(rect))
            return

        # mode == 'active' (hover / animating / drag)
        extra_x = 180.0
        left = max(0.0, pill.x() - extra_x)
        right = min(float(self.width()), pill.right() + extra_x)
        self.setMask(QRegion(QRect(int(left), 0, int(max(10.0, right - left)), int(self.height()))))

    # =========================================================================
    # Susunan Item Dock & Pemindaian Aplikasi Berjalan
    # =========================================================================

    def _get_left_system_items(self) -> list[dict]:
        return [
            {
                "id": "sys_finder",
                "name": "Finder",
                "type": "system_action",
                "action": "finder",
                "match_exe": "explorer.exe",
                "is_running": self._finder_running,
                "windows": self._finder_windows,
                "hwnd": self._finder_windows[0]["hwnd"] if self._finder_windows else 0,
                "scale": 1.0, "target_scale": 1.0, "bounce_y": 0.0,
            },
            {
                "id": "sys_launchpad",
                "name": "Launchpad & Spotlight",
                "type": "system_action",
                "action": "spotlight",
                "scale": 1.0, "target_scale": 1.0, "bounce_y": 0.0,
            },
            {
                "id": "sys_mission_control",
                "name": "Mission Control",
                "type": "system_action",
                "action": "mission_control",
                "scale": 1.0, "target_scale": 1.0, "bounce_y": 0.0,
            },
        ]

    def _get_right_system_items(self) -> list[dict]:
        items = []
        if self.show_downloads_stack:
            items.append({
                "id": "sys_downloads",
                "name": tr("dock_downloads"),
                "type": "system_action",
                "action": "downloads_stack",
                "scale": 1.0, "target_scale": 1.0, "bounce_y": 0.0,
            })
        items.append({
            "id": "sys_control_center",
            "name": tr("cc_title"),
            "type": "system_action",
            "action": "control_center",
            "scale": 1.0, "target_scale": 1.0, "bounce_y": 0.0,
        })
        trash_label = (
            tr("dock_trash_items", n=self._trash_count)
            if self._trash_count > 0
            else tr("dock_trash_empty")
        )
        items.append({
            "id": "sys_trash",
            "name": trash_label,
            "type": "action",
            "action": "recycle_bin",
            "scale": 1.0, "target_scale": 1.0, "bounce_y": 0.0,
        })
        return items

    def _rebuild_display_items(self):
        # Pertahankan animasi scale & bounce yang sedang berlangsung saat rebuild!
        prev_scales = {it.get("id"): (it.get("scale", 1.0), it.get("target_scale", 1.0), it.get("bounce_y", 0.0))
                       for it in self.current_display_items if it.get("id")}

        combined = []
        combined.extend(self._get_left_system_items())
        combined.extend(self.pinned_apps)

        if self.running_unpinned_apps:
            combined.append({"id": "sep_running", "type": "separator"})
            combined.extend(self.running_unpinned_apps)

        combined.append({"id": "sep_right", "type": "separator"})
        combined.extend(self._get_right_system_items())

        for it in combined:
            iid = it.get("id")
            if iid in prev_scales:
                sc, tsc, by = prev_scales[iid]
                it["scale"], it["target_scale"], it["bounce_y"] = sc, tsc, by

        self.current_display_items = combined

    def _refresh_trash_state(self):
        cnt, total_b = get_recycle_bin_info()
        was_full = self._trash_count > 0
        now_full = cnt > 0
        self._trash_count = cnt
        self._trash_bytes = total_b

        # Update label tooltip item Trash
        for it in self.current_display_items:
            if it.get("id") == "sys_trash":
                it["name"] = f"Tempat Sampah ({cnt} item)" if cnt > 0 else "Tempat Sampah (Kosong)"
                break

        if was_full != now_full:
            self._icon_cache.pop("sys_trash", None)
            self.update()

    def _scan_running_apps(self):
        if not IS_WINDOWS:
            return
        found_windows = self.win_manager.scan_running_apps(os.getpid())

        # Update Finder (explorer.exe)
        if "explorer.exe" in found_windows:
            self._finder_running = True
            self._finder_windows = found_windows["explorer.exe"]["windows"]
        else:
            self._finder_running = False
            self._finder_windows = []

        for it in self.current_display_items:
            if it.get("id") == "sys_finder":
                it["is_running"] = self._finder_running
                it["windows"] = self._finder_windows
                it["hwnd"] = self._finder_windows[0]["hwnd"] if self._finder_windows else 0
                break

        # Update Pinned Apps
        self._prune_terminal_windows()
        running_changed = False
        for app in self.pinned_apps:
            match = app.get("match_exe", "").lower()
            term_shell = self._terminal_shell_for_item(app)
            has_term_match = bool(
                term_shell and any(w.active_shell_mode() == term_shell for w in self._terminal_windows)
            )
            if match and match in found_windows:
                if not app.get("is_running"):
                    running_changed = True
                app["is_running"] = True
                app["hwnd"] = found_windows[match]["hwnd"]
                app["windows"] = found_windows[match]["windows"]
            elif has_term_match:
                if not app.get("is_running"):
                    running_changed = True
                app["is_running"] = True
                app["hwnd"] = 0
                app["windows"] = []
            else:
                if app.get("is_running"):
                    running_changed = True
                app["is_running"] = False
                app["hwnd"] = 0
                app["windows"] = []

        # Update Unpinned Running Apps (kecuali explorer.exe yg diwakili Finder)
        pinned_exes = {app.get("match_exe", "").lower() for app in self.pinned_apps if app.get("match_exe")}
        pinned_exes.add("explorer.exe")

        new_unpinned = []
        if self.show_running_apps:
            pretty_names = {
                "brave.exe": "Brave Browser",
                "chrome.exe": "Google Chrome",
                "msedge.exe": "Microsoft Edge",
                "code.exe": "Visual Studio Code",
                "spotify.exe": "Spotify",
                "discord.exe": "Discord",
                "whatsapp.exe": "WhatsApp",
                "telegram.exe": "Telegram",
                "winbox64.exe": "WinBox",
                "winbox.exe": "WinBox",
                "snippingtool.exe": "Snipping Tool",
                "antigravity.exe": "Antigravity",
                "notepad.exe": "Notepad",
                "windowsterminal.exe": "Terminal",
            }
            for exe_name, data in found_windows.items():
                if exe_name in pinned_exes:
                    continue
                if exe_name in pretty_names:
                    clean_name = pretty_names[exe_name]
                elif exe_name.startswith("uwp_"):
                    clean_name = data["title"]
                else:
                    clean_name = os.path.splitext(exe_name)[0].replace("-", " ").replace("_", " ").title()

                new_unpinned.append({
                    "id": f"running_{exe_name}",
                    "name": clean_name,
                    "path": data["path"],
                    "match_exe": exe_name,
                    "type": "running_app",
                    "is_running": True,
                    "hwnd": data["hwnd"],
                    "windows": data["windows"],
                    "scale": 1.0, "target_scale": 1.0, "bounce_y": 0.0,
                })

        old_ids = [it["id"] for it in self.running_unpinned_apps]
        new_ids = [it["id"] for it in new_unpinned]

        if old_ids != new_ids:
            self.running_unpinned_apps = new_unpinned
            self._rebuild_display_items()
            self._apply_mask_mode("active" if self.hover_x is not None else ("idle" if self.is_dock_revealed else "hidden"), force=True)
            self.update()
        else:
            # Tetap sinkronkan daftar windows terbaru (jika user buka/tutup tab jendela kedua)
            by_id = {it["id"]: it for it in new_unpinned}
            for cur in self.running_unpinned_apps:
                upd = by_id.get(cur["id"])
                if upd:
                    cur["hwnd"] = upd["hwnd"]
                    cur["windows"] = upd["windows"]
            if running_changed:
                self.update()

    # =========================================================================
    # Intellihide & Auto-Hide Engine
    # =========================================================================

    def _should_auto_hide_now(self) -> bool:
        if self.auto_hide_mode == "always_show":
            return False
        if self.auto_hide_mode == "always_hide":
            return True
        return self.is_window_overlapping

    def _check_foreground_intellihide(self):
        # Jaga agar Taskbar Windows tidak pernah bocor muncul kembali di belakang Dock!
        TASKBAR_CONTROLLER.enforce_periodic()

        if self.auto_hide_mode == "always_show":
            self.is_window_overlapping = False
            if not self.is_dock_revealed:
                self._reveal_dock()
            return

        screen = self._get_target_screen()
        if not screen:
            return

        if self.auto_hide_mode == "intellihide":
            # Evaluasi jendela teratas KHUSUS di monitor tempat Dock berada (anti-bug dual monitor!)
            mon_state = self.win_manager.check_monitor_window_state(int(self.winId()), os.getpid())
            self.is_window_overlapping = bool(mon_state["dock_fullscreen_active"])

        should_hide = self._should_auto_hide_now()
        cursor_pos = QCursor.pos()
        geom = screen.geometry()
        popup_open = (
            self.control_center.isVisible()
            or self.downloads_stack.isVisible()
            or self.search_overlay.isVisible()
            or self._drag_active
        )

        pill = self._get_pill_rect()
        pill_top_global = self.y() + pill.y() - 32
        near_dock = (
            (geom.x() <= cursor_pos.x() <= geom.x() + geom.width())
            and (cursor_pos.y() >= pill_top_global)
        )

        if should_hide:
            if not near_dock and not popup_open and self.is_dock_revealed:
                self._start_slide_down()
        else:
            if not self.is_dock_revealed:
                self._reveal_dock()

    def _check_cursor_edge_trigger(self):
        if self.auto_hide_mode == "always_show":
            return
        screen = self._get_target_screen()
        if not screen:
            return
        geom = screen.geometry()
        cursor_pos = QCursor.pos()

        # Pastikan kursor berada pada monitor target
        if not (geom.x() <= cursor_pos.x() <= geom.x() + geom.width()):
            return

        margin_x = int(geom.width() * 0.08)
        in_center_band = (geom.x() + margin_x) <= cursor_pos.x() <= (geom.x() + geom.width() - margin_x)
        at_bottom_edge = in_center_band and (cursor_pos.y() >= (geom.y() + geom.height() - 4))

        if at_bottom_edge:
            if not self.is_dock_revealed:
                self._reveal_dock()
            self.hide_debounce_timer.stop()
        elif self.is_dock_revealed and self._should_auto_hide_now():
            popup_open = (
                self.control_center.isVisible()
                or self.downloads_stack.isVisible()
                or self.search_overlay.isVisible()
                or self._drag_active
            )
            if popup_open:
                return
            pill = self._get_pill_rect()
            pill_left_g = self.x() + pill.x() - 28
            pill_right_g = self.x() + pill.right() + 28
            pill_top_g = self.y() + pill.y() - 36
            outside_dock = (
                cursor_pos.y() < pill_top_g
                or cursor_pos.x() < pill_left_g
                or cursor_pos.x() > pill_right_g
            )
            if outside_dock:
                if not self.hide_debounce_timer.isActive():
                    self.hide_debounce_timer.start()

    def _reveal_dock(self):
        self.hide_debounce_timer.stop()
        self.is_dock_revealed = True
        self.target_slide_y = 0.0
        self._apply_mask_mode("active")
        self.raise_()
        self._ensure_anim_running()

    def _start_slide_down(self, force: bool = False):
        if not force and not self._should_auto_hide_now():
            return
        if not force:
            screen = self._get_target_screen()
            if screen:
                geom = screen.geometry()
                if QCursor.pos().y() >= (geom.y() + geom.height() - int(self.canvas_h * 0.65)):
                    return
        self.is_dock_revealed = False
        self.hover_x = None
        self.hovered_item_idx = -1
        self._calculate_target_scales()
        self.target_slide_y = self.hide_distance
        self._apply_mask_mode("active")
        self._ensure_anim_running()

    def _ensure_anim_running(self):
        if not self.anim_timer.isActive():
            self._last_anim_ts = time.monotonic()
            self.anim_timer.start()

    # =========================================================================
    # Mouse Physics, Delta-Time Animations, Drag-to-Reorder & Drag-Out Unpin
    # =========================================================================

    def enterEvent(self, event):
        self.hide_debounce_timer.stop()
        if not self.is_dock_revealed:
            self._reveal_dock()
        else:
            self._apply_mask_mode("active")

        self.hover_x = event.position().x()
        self._calculate_target_scales()
        self._ensure_anim_running()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if not self._drag_active:
            self.hover_x = None
            self.hovered_item_idx = -1
            self._calculate_target_scales()
            if self._should_auto_hide_now():
                self.hide_debounce_timer.start()
            self._ensure_anim_running()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event):
        pos = event.position()
        self.hide_debounce_timer.stop()
        if not self.is_dock_revealed:
            self._reveal_dock()

        # Penanganan Drag-to-Reorder / Drag-Out-to-Unpin ikon Pinned
        if self._drag_press_pos is not None and self._drag_item_id is not None:
            dist = (pos - self._drag_press_pos).manhattanLength()
            if not self._drag_active and dist >= 14.0:
                self._drag_active = True
                self.setCursor(QCursor(Qt.CursorShape.ClosedHandCursor))
                self._apply_mask_mode("active", force=True)

            if self._drag_active:
                self._drag_current_pos = pos
                pill = self._get_pill_rect()
                self._drag_unpin_ready = pos.y() < (pill.y() - 62.0)

                # Live reorder antar ikon pinned jika masih di sekitar horizontal Dock
                if not self._drag_unpin_ready:
                    self._live_reorder_dragged_pinned(pos.x())
                self.update()
                return

        self.hover_x = pos.x()
        self._calculate_target_scales()
        self._ensure_anim_running()
        super().mouseMoveEvent(event)

    def _live_reorder_dragged_pinned(self, cursor_x: float):
        if not self._drag_item_id:
            return
        pinned_indices = [
            i for i, it in enumerate(self.current_display_items)
            if it.get("type") == "app"
        ]
        if len(pinned_indices) < 2:
            return

        cur_pin_idx = next((idx for idx, a in enumerate(self.pinned_apps) if a.get("id") == self._drag_item_id), -1)
        if cur_pin_idx < 0:
            return

        # Hitung posisi tengah setiap ikon pinned pada dock
        pill = self._get_pill_rect()
        eff_base = self.effective_base_size
        cur_x = pill.x() + self.padding_h
        centers = []
        for it in self.current_display_items:
            if it.get("type") == "separator":
                cur_x += 12.0 + self.spacing
                continue
            w = eff_base * it.get("scale", 1.0)
            if it.get("type") == "app":
                centers.append(cur_x + w / 2.0)
            cur_x += w + self.spacing

        if len(centers) != len(self.pinned_apps):
            return

        target_idx = cur_pin_idx
        for idx, cx in enumerate(centers):
            if idx < cur_pin_idx and cursor_x < cx:
                target_idx = idx
                break
            elif idx > cur_pin_idx and cursor_x > cx:
                target_idx = idx

        if target_idx != cur_pin_idx:
            moved = self.pinned_apps.pop(cur_pin_idx)
            self.pinned_apps.insert(target_idx, moved)
            self._rebuild_display_items()

    def mousePressEvent(self, event):
        pos = event.position()
        clicked_idx = self._get_item_at_pos(pos)

        # Klik tengah pada aplikasi -> Buka jendela/instance baru (khas power user macOS!)
        if event.button() == Qt.MouseButton.MiddleButton:
            if clicked_idx is not None and clicked_idx < len(self.current_display_items):
                item = self.current_display_items[clicked_idx]
                self._start_bounce(item.get("id", ""))
                self._launch_new_instance(item)
                return

        if event.button() == Qt.MouseButton.LeftButton:
            if clicked_idx is not None and clicked_idx < len(self.current_display_items):
                item = self.current_display_items[clicked_idx]
                # Jika item adalah pinned app, siapkan drag-to-reorder / drag-out-to-unpin
                if item.get("type") == "app":
                    self._drag_press_pos = pos
                    self._drag_item_id = item.get("id")
                    self._drag_active = False
                    self._drag_unpin_ready = False
                    return

                self._start_bounce(item.get("id", ""))
                self._trigger_item_action(item, clicked_idx, force_new=bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
                return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._drag_item_id is not None:
            drag_id = self._drag_item_id
            was_drag = self._drag_active
            unpin = self._drag_unpin_ready

            self._drag_press_pos = None
            self._drag_item_id = None
            self._drag_active = False
            self._drag_current_pos = None
            self._drag_unpin_ready = False
            self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

            if was_drag:
                if unpin:
                    self.pinned_apps = [a for a in self.pinned_apps if a.get("id") != drag_id]
                    self._rebuild_display_items()
                self._save_current_config()
                self._scan_running_apps()
                self.update()
            else:
                # Bukan drag -> klik biasa!
                idx = next((i for i, it in enumerate(self.current_display_items) if it.get("id") == drag_id), None)
                if idx is not None:
                    item = self.current_display_items[idx]
                    self._start_bounce(drag_id)
                    self._trigger_item_action(item, idx, force_new=bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            return
        super().mouseReleaseEvent(event)

    def _start_bounce(self, item_id: str):
        if item_id:
            self._bouncing_items[item_id] = {"t": 0.0}
            self._apply_mask_mode("active")
            self._ensure_anim_running()

    def _calculate_target_scales(self):
        pill = self._get_pill_rect()
        eff_base = self.effective_base_size
        cur_x = pill.x() + self.padding_h
        self.hovered_item_idx = -1

        for idx, item in enumerate(self.current_display_items):
            if item.get("type") == "separator":
                item["target_scale"] = 1.0
                cur_x += 12.0 + self.spacing
                continue

            item_w = eff_base * item.get("scale", 1.0)
            center_x = cur_x + item_w / 2.0

            if self.hover_x is not None:
                if self.magnification_enabled:
                    dist = abs(self.hover_x - center_x)
                    if dist < self.magnify_radius:
                        factor = math.cos((dist / self.magnify_radius) * (math.pi / 2.0)) ** 2
                        item["target_scale"] = 1.0 + (self.magnify_strength - 1.0) * factor
                    else:
                        item["target_scale"] = 1.0
                else:
                    item["target_scale"] = 1.0

                if abs(self.hover_x - center_x) <= (item_w / 2.0 + self.spacing * 0.45):
                    self.hovered_item_idx = idx
            else:
                item["target_scale"] = 1.0

            cur_x += item_w + self.spacing

    def _on_anim_frame(self):
        """Loop animasi fisika delta-time (dt): mulus identik di 45Hz, 60Hz, 120Hz, & 144Hz."""
        now = time.monotonic()
        dt = max(0.004, min(0.05, now - self._last_anim_ts))
        self._last_anim_ts = now

        # Koefisien exponential smoothing tidak bergantung refresh rate!
        slide_alpha = 1.0 - math.exp(-15.5 * dt)
        scale_alpha = 1.0 - math.exp(-18.0 * dt)
        needs_continue = False

        # 1. Slide Auto-Hide / Reveal
        slide_diff = self.target_slide_y - self.slide_y
        if abs(slide_diff) > 0.35:
            self.slide_y += slide_diff * slide_alpha
            needs_continue = True
        else:
            self.slide_y = self.target_slide_y

        # 2. Magnifikasi Ikon
        if self.hover_x is not None and not self._drag_active:
            self._calculate_target_scales()
        for item in self.current_display_items:
            cur = item.get("scale", 1.0)
            target = item.get("target_scale", 1.0)
            diff = target - cur
            if abs(diff) > 0.0025:
                item["scale"] = cur + diff * scale_alpha
                needs_continue = True
            else:
                item["scale"] = target

        # 3. Pantulan Peluncuran (macOS Launch Bounce)
        done_bounces = []
        for item_id, b in list(self._bouncing_items.items()):
            b["t"] += dt * 1.45
            t = b["t"]
            target_item = next((it for it in self.current_display_items if it.get("id") == item_id), None)
            if t < 1.0:
                decay = math.exp(-t * 3.0)
                val = -abs(math.sin(t * math.pi * 2.5)) * 22.0 * decay
                if target_item is not None:
                    target_item["bounce_y"] = val
                needs_continue = True
            else:
                if target_item is not None:
                    target_item["bounce_y"] = 0.0
                done_bounces.append(item_id)

        for iid in done_bounces:
            self._bouncing_items.pop(iid, None)

        self.update()

        # Jika semua animasi selesai & kursor tidak sedang hover -> STOP TIMER (0% CPU!) & ketatkan mask!
        if not needs_continue and self.hover_x is None and not self._bouncing_items and not self._drag_active:
            self.anim_timer.stop()
            if not self.is_dock_revealed:
                self._apply_mask_mode("hidden", force=True)
            else:
                self._apply_mask_mode("idle", force=True)
        self.search_overlay.apply_language()
        self.control_center.apply_language()
        self.downloads_stack.apply_language()

    # =========================================================================
    # Item Geometry Helper & Actions
    # =========================================================================

    def _get_item_rect(self, target_idx: int) -> QRectF | None:
        pill = self._get_pill_rect()
        eff_base = self.effective_base_size
        cur_x = pill.x() + self.padding_h
        baseline_y = pill.bottom() - self.padding_v - 5.0

        for idx, item in enumerate(self.current_display_items):
            if item.get("type") == "separator":
                cur_x += 12.0 + self.spacing
                continue
            item_size = eff_base * item.get("scale", 1.0)
            if idx == target_idx:
                return QRectF(cur_x, baseline_y - item_size + item.get("bounce_y", 0.0), item_size, item_size)
            cur_x += item_size + self.spacing
        return None

    def _get_item_at_pos(self, pos: QPointF | QPoint) -> int | None:
        p = QPointF(pos)
        pill = self._get_pill_rect()
        if p.y() < (pill.y() - 36.0) or p.y() > (pill.bottom() + 12.0):
            return None

        eff_base = self.effective_base_size
        cur_x = pill.x() + self.padding_h
        for idx, item in enumerate(self.current_display_items):
            if item.get("type") == "separator":
                cur_x += 12.0 + self.spacing
                continue
            item_w = eff_base * item.get("scale", 1.0)
            if cur_x <= p.x() <= (cur_x + item_w):
                return idx
            cur_x += item_w + self.spacing
        return None

    def _focus_or_cycle_windows(self, windows: list[dict]):
        """
        Logika autentik macOS Dock:
        - 1 jendela: toggle fokus / minimize.
        - Banyak jendela (misal 2-3 jendela VS Code / Browser):
          * Jika aplikasi TIDAK sedang aktif di depan (atau semua jendela minimized):
            angkat SELURUH jendela terbuka aplikasi tersebut ke depan bersama-sama (seperti macOS!).
          * Jika aplikasi SUDAH aktif di depan lalu diklik lagi:
            berpindah (cycle) secara deterministik ke jendela berikutnya (termasuk memulihkan yg minimized)!
        """
        if not windows or not IS_WINDOWS:
            return
        valid = [w for w in windows if w.get("hwnd")]
        if not valid:
            return
        if len(valid) == 1:
            self.win_manager.focus_window(valid[0]["hwnd"], toggle_minimize=True)
            return

        fg = user32.GetForegroundWindow()
        # Urutan stabil berdasar HWND agar tidak berbalik arah saat Z-order berubah
        stable = sorted(valid, key=lambda w: w["hwnd"])
        hwnds = [w["hwnd"] for w in stable]

        if fg in hwnds:
            next_idx = (hwnds.index(fg) + 1) % len(hwnds)
            self.win_manager.focus_window(hwnds[next_idx], toggle_minimize=False)
        else:
            self.win_manager.bring_app_windows_to_front(stable, restore_minimized=False)

    @staticmethod
    def _terminal_shell_for_item(item: dict) -> str | None:
        m = (item.get("match_exe") or "").lower()
        if m == "cmd.exe":
            return "cmd"
        if item.get("id") == "terminal" or m in ("powershell.exe", "windowsterminal.exe"):
            return "powershell"
        return None

    def _prune_terminal_windows(self):
        self._terminal_windows = [w for w in self._terminal_windows if w is not None and w.isVisible()]

    def _on_spotlight_terminal_requested(self, shell_mode: str):
        if self.nusa_config.get("use_macos_terminal", True):
            self.open_macos_terminal(shell_mode, start_dir="", new_window=True)
        else:
            exe = "cmd.exe" if shell_mode == "cmd" else "powershell.exe"
            try:
                subprocess.Popen([exe], cwd=os.path.expanduser("~"))
            except Exception:
                pass

    def open_macos_terminal(self, shell_mode: str = "powershell", start_dir: str = "", new_window: bool = True):
        self._prune_terminal_windows()
        target_shell = "cmd" if shell_mode == "cmd" else "powershell"
        matching = [w for w in self._terminal_windows if w.active_shell_mode() == target_shell]
        if not new_window and matching:
            active_w = QApplication.activeWindow()
            if active_w in matching and len(matching) > 1:
                idx = (matching.index(active_w) + 1) % len(matching)
                target_w = matching[idx]
            else:
                target_w = matching[0]
            if target_w.isMinimized():
                target_w.showNormal()
            target_w.show()
            target_w.raise_()
            target_w.activateWindow()
            return target_w

        term_theme = self.nusa_config.get("terminal_theme", "macos_dark")
        tw = GedsTerminalWindow(theme_key=term_theme, initial_shell=shell_mode, start_dir=start_dir)
        scr = self._get_target_screen()
        if scr:
            g = scr.availableGeometry()
            off = (len(self._terminal_windows) % 5) * 24
            tw.move(g.x() + max(20, (g.width() - tw.width()) // 2 + off), g.y() + max(42, (g.height() - tw.height()) // 2 + off))
        tw.show()
        tw.raise_()
        tw.activateWindow()
        self._terminal_windows.append(tw)
        self._scan_running_apps()
        return tw

    def _launch_new_instance(self, item: dict):
        action = item.get("action")
        if action == "finder":
            subprocess.Popen(["explorer.exe"])
            return
        sh_mode = self._terminal_shell_for_item(item)
        if sh_mode and self.nusa_config.get("use_macos_terminal", True):
            self.open_macos_terminal(sh_mode, new_window=True)
            return
        path = item.get("path")
        if path:
            try:
                subprocess.Popen([path])
            except Exception:
                try:
                    os.startfile(path)
                except Exception:
                    pass

    def _trigger_item_action(self, item: dict, item_idx: int = -1, force_new: bool = False):
        item_type = item.get("type")
        action = item.get("action")
        screen = self._get_target_screen()
        s_geom = screen.geometry() if screen else QRect(0, 0, 1280, 720)

        # Anchor global untuk flyout popup tepat di atas ikon
        rect = self._get_item_rect(item_idx) if item_idx >= 0 else None
        anchor_local = QPoint(int(rect.center().x()), int(rect.top())) if rect else QPoint(self.width() // 2, 40)
        anchor_global = self.mapToGlobal(anchor_local)

        if item_type == "system_action":
            if action == "finder":
                if not force_new and self._finder_windows:
                    self._focus_or_cycle_windows(self._finder_windows)
                else:
                    subprocess.Popen(["explorer.exe"])
                return
            elif action == "spotlight":
                self._action_open_spotlight()
                return
            elif action == "mission_control":
                self._action_open_mission_control()
                return
            elif action == "downloads_stack":
                self.control_center.hide()
                self.downloads_stack.toggle_at(anchor_global, s_geom)
                return
            elif action == "control_center":
                self.downloads_stack.hide()
                self.control_center.toggle_at(anchor_global, s_geom)
                return

        if item_type == "action" and action == "recycle_bin":
            os.startfile("shell:RecycleBinFolder")
            return

        if not force_new:
            windows = item.get("windows", [])
            if windows and IS_WINDOWS:
                self._focus_or_cycle_windows(windows)
                return
            hwnd = item.get("hwnd", 0)
            if hwnd and IS_WINDOWS:
                self.win_manager.focus_window(hwnd, toggle_minimize=True)
                return

        sh_mode = self._terminal_shell_for_item(item)
        if sh_mode and self.nusa_config.get("use_macos_terminal", True):
            self.open_macos_terminal(sh_mode, new_window=bool(force_new))
            return

        target_path = item.get("path")
        if target_path:
            try:
                if force_new:
                    subprocess.Popen([target_path])
                else:
                    os.startfile(target_path)
            except Exception:
                try:
                    subprocess.Popen(target_path, shell=True)
                except Exception as e:
                    print(f"[Dock] Gagal membuka {target_path}: {e}")
        QTimer.singleShot(650, self._scan_running_apps)

    def _action_open_spotlight(self):
        self.control_center.hide()
        self.downloads_stack.hide()
        self.search_overlay.toggle_search(self._get_target_screen())

    def _send_win_combo(self, vk: int):
        if not IS_WINDOWS:
            return
        VK_LWIN = 0x5B
        KEYEVENTF_KEYUP = 0x0002
        user32.keybd_event(VK_LWIN, 0, 0, 0)
        if vk:
            user32.keybd_event(vk, 0, 0, 0)
            user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_LWIN, 0, KEYEVENTF_KEYUP, 0)

    def _action_open_mission_control(self):
        self._send_win_combo(0x09)  # Win + Tab

    def _action_open_native_quick_settings(self):
        self._send_win_combo(0x41)  # Win + A

    def _action_open_notifications(self):
        self._send_win_combo(0x4E)  # Win + N

    def _action_toggle_desktop(self):
        self._send_win_combo(0x44)  # Win + D

    # =========================================================================
    # Rich macOS Context Menu (Multi-Window Switcher + Empty Trash + Opsi)
    # =========================================================================

    def contextMenuEvent(self, event):
        item_idx = self._get_item_at_pos(event.pos())
        th = get_theme(self.theme_key)
        menu = QMenu(self)
        menu.setStyleSheet(f"""
            QMenu {{
                background-color: {th['panel_bg']};
                color: {th['panel_text']};
                border: 1px solid {th['panel_border']};
                border-radius: 12px;
                padding: 6px;
                font-family: {FONT_FAMILY};
                font-size: 11px;
            }}
            QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
            QMenu::item:selected {{ background-color: {th['accent']}; color: #FFFFFF; }}
            QMenu::separator {{ height: 1px; background-color: {th['panel_border']}; margin: 4px 8px; }}
        """)

        if item_idx is not None and item_idx < len(self.current_display_items):
            target = self.current_display_items[item_idx]
            name = target.get("name", "Aplikasi")
            itype = target.get("type")
            action = target.get("action")

            # Daftar multi-jendela terbuka (persis seperti Klik Kanan Dock macOS!)
            windows = target.get("windows", [])
            if windows:
                for w_info in windows[:8]:
                    w_title = w_info["title"]
                    short_t = w_title if len(w_title) <= 34 else w_title[:31] + "..."
                    prefix = "▾ " if w_info.get("minimized") else "• "
                    w_act = QAction(f"{prefix}{short_t}", self)
                    hwnd_val = w_info["hwnd"]
                    w_act.triggered.connect(lambda checked=False, h=hwnd_val: self.win_manager.focus_window(h, toggle_minimize=False))
                    menu.addAction(w_act)
                menu.addSeparator()

            if action == "recycle_bin":
                open_bin = QAction(tr("dock_menu_open_bin"), self)
                open_bin.triggered.connect(lambda: os.startfile("shell:RecycleBinFolder"))
                menu.addAction(open_bin)

                empty_bin = QAction(tr("dock_menu_empty_bin", n=self._trash_count), self)
                empty_bin.setEnabled(self._trash_count > 0)
                empty_bin.triggered.connect(self._on_empty_trash)
                menu.addAction(empty_bin)
            elif action == "control_center":
                cc_act = QAction(tr("dock_menu_open_cc"), self)
                cc_act.triggered.connect(lambda: self._trigger_item_action(target, item_idx))
                menu.addAction(cc_act)
                qs_act = QAction(tr("dock_menu_win_qs"), self)
                qs_act.triggered.connect(self._action_open_native_quick_settings)
                menu.addAction(qs_act)
                nt_act = QAction(tr("dock_menu_win_notif"), self)
                nt_act.triggered.connect(self._action_open_notifications)
                menu.addAction(nt_act)
                dt_act = QAction(tr("dock_menu_desktop"), self)
                dt_act.triggered.connect(self._action_toggle_desktop)
                menu.addAction(dt_act)
            elif action == "spotlight":
                sp_act = QAction(tr("dock_menu_spotlight"), self)
                sp_act.triggered.connect(self._action_open_spotlight)
                menu.addAction(sp_act)
                st_act = QAction(tr("dock_menu_start"), self)
                st_act.triggered.connect(lambda: self._send_win_combo(0))
                menu.addAction(st_act)
                wx_act = QAction(tr("dock_menu_poweruser"), self)
                wx_act.triggered.connect(lambda: self._send_win_combo(0x58))
                menu.addAction(wx_act)
            elif action == "finder":
                nf_act = QAction(tr("dock_menu_new_finder"), self)
                nf_act.triggered.connect(lambda: os.startfile("explorer.exe"))
                menu.addAction(nf_act)
                dl_act = QAction(tr("dock_menu_open_dl"), self)
                dl_act.triggered.connect(lambda: os.startfile("shell:Downloads"))
                menu.addAction(dl_act)
            elif action == "downloads_stack":
                of_act = QAction(tr("dock_menu_open_dl_exp"), self)
                of_act.triggered.connect(lambda: os.startfile("shell:Downloads"))
                menu.addAction(of_act)
            else:
                new_win = QAction(tr("dock_menu_new_win", name=name), self)
                new_win.triggered.connect(lambda: self._launch_new_instance(target))
                menu.addAction(new_win)

                sh_mode = self._terminal_shell_for_item(target)
                if sh_mode:
                    mac_term_act = QAction(tr("dock_menu_mac_term"), self)
                    mac_term_act.triggered.connect(lambda checked=False, m=sh_mode: self.open_macos_terminal(m, new_window=True))
                    menu.addAction(mac_term_act)
                    if target.get("path") and os.path.exists(target["path"]):
                        cls_term_act = QAction(tr("dock_menu_classic_term"), self)
                        cls_term_act.triggered.connect(lambda checked=False, p=target["path"]: subprocess.Popen([p]))
                        menu.addAction(cls_term_act)

                t_path = target.get("path")
                if t_path and os.path.exists(t_path):
                    loc_act = QAction(tr("dock_menu_show_exp"), self)
                    loc_act.triggered.connect(lambda checked=False, p=t_path: subprocess.Popen(["explorer", "/select,", os.path.normpath(p)]))
                    menu.addAction(loc_act)

                    adm_act = QAction(tr("dock_menu_admin"), self)
                    adm_act.triggered.connect(lambda checked=False, p=t_path: self._run_as_admin(p))
                    menu.addAction(adm_act)

                if itype == "running_app":
                    pin_act = QAction(tr("dock_menu_pin"), self)
                    pin_act.triggered.connect(lambda: self._pin_running_app(target))
                    menu.addAction(pin_act)
                elif itype == "app":
                    unpin_act = QAction(tr("dock_menu_unpin"), self)
                    unpin_act.triggered.connect(lambda: self._unpin_app(target))
                    menu.addAction(unpin_act)

                if windows:
                    quit_app = QAction(tr("dock_menu_quit_app", name=name), self)
                    quit_app.triggered.connect(lambda checked=False, ws=list(windows): [self.win_manager.close_window(w["hwnd"]) for w in ws])
                    menu.addAction(quit_app)

            menu.addSeparator()

        # Menu Dock & Pengaturan Utama
        cfg_act = QAction(tr("dock_menu_settings"), self)
        cfg_act.setFont(QFont(UI_FONT, 9, QFont.Weight.Bold))
        cfg_act.triggered.connect(self.settings_requested.emit)
        menu.addAction(cfg_act)

        mag_act = QAction(tr("dock_menu_mag"), self)
        mag_act.setCheckable(True)
        mag_act.setChecked(self.magnification_enabled)
        mag_act.triggered.connect(self._toggle_quick_magnify)
        menu.addAction(mag_act)

        tb_act = QAction(tr("dock_menu_hidetb"), self)
        tb_act.setCheckable(True)
        tb_act.setChecked(self.hide_windows_taskbar)
        tb_act.triggered.connect(self._toggle_quick_taskbar)
        menu.addAction(tb_act)

        menu.addSeparator()
        quit_all = QAction(tr("dock_menu_quit"), self)
        quit_all.triggered.connect(QApplication.instance().quit)
        menu.addAction(quit_all)

        menu.exec(event.globalPos())

    def _on_empty_trash(self):
        empty_recycle_bin(int(self.winId()))
        QTimer.singleShot(700, self._refresh_trash_state)

    def _pin_running_app(self, item: dict):
        new_app = {
            "id": f"pin_{item.get('match_exe', 'app')}",
            "name": item.get("name", "Aplikasi"),
            "path": item.get("path", ""),
            "match_exe": item.get("match_exe", ""),
            "type": "app",
            "scale": 1.0, "target_scale": 1.0, "bounce_y": 0.0,
            "is_running": True,
            "hwnd": item.get("hwnd", 0),
            "windows": item.get("windows", []),
        }
        self.pinned_apps.append(new_app)
        self._save_current_config()
        self._scan_running_apps()

    def _unpin_app(self, item: dict):
        self.pinned_apps = [a for a in self.pinned_apps if a.get("id") != item.get("id")]
        self._save_current_config()
        self._rebuild_display_items()
        self._scan_running_apps()
        self.update()

    def _run_as_admin(self, path: str):
        if IS_WINDOWS and path:
            try:
                ctypes.windll.shell32.ShellExecuteW(None, "runas", path, None, None, 1)
            except Exception:
                pass

    def _toggle_quick_taskbar(self):
        self.hide_windows_taskbar = not self.hide_windows_taskbar
        for tw in list(self._terminal_windows):
            try:
                tw.apply_theme(cfg.get("terminal_theme", "macos_dark"))
            except Exception:
                pass

        self._apply_windows_taskbar_state()
        self._save_current_config()

    def _toggle_quick_magnify(self):
        self.magnification_enabled = not self.magnification_enabled
        self._calculate_target_scales()
        self._ensure_anim_running()
        self._save_current_config()

    # =========================================================================
    # External Drag & Drop (Pin Aplikasi ATAU Buang File ke Trash!)
    # =========================================================================

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            if not self.is_dock_revealed:
                self._reveal_dock()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            idx = self._get_item_at_pos(event.position())
            over_trash = (
                idx is not None
                and idx < len(self.current_display_items)
                and self.current_display_items[idx].get("action") == "recycle_bin"
            )
            if over_trash != self._trash_drop_hover:
                self._trash_drop_hover = over_trash
                self.update()
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dragLeaveEvent(self, event):
        if self._trash_drop_hover:
            self._trash_drop_hover = False
            self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        was_trash = self._trash_drop_hover
        self._trash_drop_hover = False

        if urls:
            paths = [u.toLocalFile() for u in urls if u.isLocalFile() and os.path.exists(u.toLocalFile())]
            if was_trash and paths:
                # Tarik file ke ikon Trash -> Buang ke Recycle Bin Windows!
                send_files_to_recycle_bin(paths)
                self._start_bounce("sys_trash")
                QTimer.singleShot(500, self._refresh_trash_state)
            else:
                # Pin aplikasi/shortcut baru ke Dock
                for fpath in paths:
                    bname = os.path.splitext(os.path.basename(fpath))[0]
                    match_exe = resolve_exe_from_path(fpath)
                    self.pinned_apps.append({
                        "id": f"drop_{bname}_{int(time.time())}",
                        "name": bname.replace("_", " ").title(),
                        "path": fpath,
                        "match_exe": match_exe,
                        "type": "app",
                        "scale": 1.0, "target_scale": 1.0, "bounce_y": 0.0,
                        "is_running": False, "hwnd": 0, "windows": [],
                    })
                self._save_current_config()
                self._rebuild_display_items()
                self._scan_running_apps()
            event.acceptProposedAction()
            self.update()
            return
        super().dropEvent(event)

    # =========================================================================
    # Authentic macOS 2x Retina Vector Icons
    # =========================================================================

    def _get_item_pixmap(self, item: dict) -> QPixmap:
        item_id = item.get("id", "")
        if item_id in self._icon_cache:
            return self._icon_cache[item_id]

        target_path = item.get("path", "")
        pix = None

        if item.get("type") in ("app", "running_app") and target_path and os.path.exists(target_path):
            try:
                q_icon = self.icon_provider.icon(QFileInfo(target_path))
                pix = q_icon.pixmap(128, 128)
            except Exception:
                pix = None

        if pix is None or pix.isNull():
            pix = self._draw_macos_vector_icon(item)

        self._icon_cache[item_id] = pix
        return pix

    def _draw_macos_vector_icon(self, item: dict) -> QPixmap:
        """Menggambar ikon vektor autentik macOS Sequoia pada resolusi 2x Retina (192x192)."""
        pix = QPixmap(192, 192)
        pix.setDevicePixelRatio(2.0)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        action = item.get("action")
        # Koordinat logis 96x96 (dirender tajam pada 192x192 fisik!)
        sq = QRectF(8, 8, 80, 80)
        r = 18.5

        if action == "finder":
            # Ikonik macOS Finder Face (Dua warna biru cerah & putih gading dengan senyum khas Apple!)
            clip = QPainterPath()
            clip.addRoundedRect(sq, r, r)
            painter.save()
            painter.setClipPath(clip)

            # Sisi Kiri Biru Cerah Apple
            left_grad = QLinearGradient(8, 8, 8, 88)
            left_grad.setColorAt(0.0, QColor(71, 178, 255))
            left_grad.setColorAt(1.0, QColor(14, 114, 240))
            painter.fillRect(sq, left_grad)

            # Sisi Kanan Putih-Perak melengkung (hidung Finder)
            face_right = QPainterPath()
            face_right.moveTo(52, 8)
            face_right.quadTo(44, 34, 43, 52)
            face_right.lineTo(52, 52)
            face_right.quadTo(48, 70, 52, 88)
            face_right.lineTo(88, 88)
            face_right.lineTo(88, 8)
            face_right.closeSubpath()

            right_grad = QLinearGradient(44, 8, 88, 88)
            right_grad.setColorAt(0.0, QColor(246, 250, 255))
            right_grad.setColorAt(1.0, QColor(214, 228, 248))
            painter.fillPath(face_right, right_grad)

            # Garis pemisah hidung lembut
            nose_line = QPainterPath()
            nose_line.moveTo(52, 8)
            nose_line.quadTo(44, 34, 43, 52)
            nose_line.lineTo(52, 52)
            nose_line.quadTo(48, 70, 52, 88)
            painter.setPen(QPen(QColor(12, 80, 180, 75), 1.8))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(nose_line)

            # Dua mata vertikal oval
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(22, 34, 58, 225))
            painter.drawRoundedRect(QRectF(27, 30, 5.2, 12.0), 2.6, 2.6)
            painter.drawRoundedRect(QRectF(63.5, 30, 5.2, 12.0), 2.6, 2.6)

            # Senyum lebar melengkung khas Finder
            smile = QPainterPath()
            smile.moveTo(24, 62)
            smile.quadTo(48, 77, 72, 62)
            pen = QPen(QColor(22, 34, 58, 225), 3.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(smile)
            painter.restore()

            # Rim 1px squircle
            painter.setPen(QPen(QColor(255, 255, 255, 70), 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(sq, r, r)

        elif action == "spotlight":
            # Ikonik macOS Launchpad (Squircle perak/gelap elegan dengan 3x3 kotak warna pastel Apple!)
            bg = QLinearGradient(8, 8, 88, 88)
            bg.setColorAt(0.0, QColor(56, 62, 78))
            bg.setColorAt(1.0, QColor(28, 32, 44))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(sq, r, r)

            palette = [
                QColor(255, 95, 86),  QColor(255, 189, 46), QColor(52, 199, 89),
                QColor(50, 173, 230), QColor(10, 132, 255), QColor(94, 92, 230),
                QColor(191, 90, 242), QColor(255, 55, 95),  QColor(172, 142, 104),
            ]
            for row in range(3):
                for col in range(3):
                    gx = 20.5 + col * 19.5
                    gy = 20.5 + row * 19.5
                    painter.setBrush(palette[row * 3 + col])
                    painter.drawRoundedRect(QRectF(gx, gy, 15.5, 15.5), 4.2, 4.2)

            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 55), 1.0))
            painter.drawRoundedRect(sq, r, r)

        elif action == "mission_control":
            bg = QLinearGradient(8, 8, 88, 88)
            bg.setColorAt(0.0, QColor(44, 52, 74))
            bg.setColorAt(1.0, QColor(18, 22, 34))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(sq, r, r)

            # 3 jendela desktop mengambang khas macOS Mission Control
            painter.setBrush(QColor(56, 189, 248, 215))
            painter.drawRoundedRect(QRectF(18, 22, 32, 22), 4.5, 4.5)
            painter.setBrush(QColor(168, 85, 247, 220))
            painter.drawRoundedRect(QRectF(46, 32, 32, 22), 4.5, 4.5)
            painter.setBrush(QColor(52, 211, 153, 220))
            painter.drawRoundedRect(QRectF(26, 52, 36, 22), 4.5, 4.5)

            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 55), 1.0))
            painter.drawRoundedRect(sq, r, r)

        elif action == "downloads_stack":
            # Ikonik macOS Blue Folder + Panah Unduhan putih melingkar!
            # Tab folder belakang
            back_folder = QPainterPath()
            back_folder.addRoundedRect(QRectF(10, 18, 34, 18), 6, 6)
            back_folder.addRoundedRect(QRectF(10, 24, 76, 58), 10, 10)
            b_grad = QLinearGradient(10, 18, 10, 82)
            b_grad.setColorAt(0.0, QColor(90, 190, 255))
            b_grad.setColorAt(1.0, QColor(28, 134, 238))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(b_grad)
            painter.drawPath(back_folder)

            # Badan folder depan
            f_grad = QLinearGradient(10, 30, 10, 84)
            f_grad.setColorAt(0.0, QColor(110, 206, 255))
            f_grad.setColorAt(1.0, QColor(36, 150, 248))
            painter.setBrush(f_grad)
            painter.drawRoundedRect(QRectF(10, 30, 76, 54), 10, 10)

            # Lingkaran & panah unduhan timbul halus
            painter.setBrush(QColor(20, 105, 195, 110))
            painter.drawEllipse(QPointF(48, 57), 16.5, 16.5)
            pen = QPen(QColor(255, 255, 255, 235), 3.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawLine(QPointF(48, 47), QPointF(48, 65))
            painter.drawLine(QPointF(41, 59), QPointF(48, 66))
            painter.drawLine(QPointF(55, 59), QPointF(48, 66))

        elif action == "control_center":
            # Ikonik macOS Sequoia Control Center (Dual Toggle Capsules)
            bg = QLinearGradient(8, 8, 88, 88)
            bg.setColorAt(0.0, QColor(58, 64, 78))
            bg.setColorAt(1.0, QColor(28, 31, 40))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(sq, r, r)

            # Toggle atas (Aktif Biru Apple)
            painter.setBrush(QColor(10, 132, 255))
            painter.drawRoundedRect(QRectF(22, 26, 52, 18), 9, 9)
            painter.setBrush(QColor(255, 255, 255))
            painter.drawEllipse(QPointF(64, 35), 7.2, 7.2)

            # Toggle bawah (Kaca abu-abu)
            painter.setBrush(QColor(255, 255, 255, 48))
            painter.drawRoundedRect(QRectF(22, 52, 52, 18), 9, 9)
            painter.setBrush(QColor(255, 255, 255, 235))
            painter.drawEllipse(QPointF(32, 61), 7.2, 7.2)

            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 55), 1.0))
            painter.drawRoundedRect(sq, r, r)

        elif action == "recycle_bin":
            # Ikonik macOS Metallic/Glass Trash Can (Dinamis: Kosong vs Penuh Kertas!)
            is_full = self._trash_count > 0

            # Jika penuh, gambar gumpalan kertas putih di dalam keranjang!
            if is_full:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(242, 245, 250, 235))
                painter.drawEllipse(QPointF(38, 30), 12, 10)
                painter.setBrush(QColor(220, 226, 236, 240))
                painter.drawEllipse(QPointF(56, 28), 13, 11)
                painter.setBrush(QColor(255, 255, 255, 245))
                painter.drawEllipse(QPointF(47, 25), 11, 9)

            # Badan keranjang trapesium kaca perak khas macOS
            body = QPainterPath()
            body.moveTo(22, 26)
            body.lineTo(29, 82)
            body.quadTo(30, 86, 36, 86)
            body.lineTo(60, 86)
            body.quadTo(66, 86, 67, 82)
            body.lineTo(74, 26)
            body.closeSubpath()

            t_grad = QLinearGradient(22, 26, 74, 86)
            t_grad.setColorAt(0.0, QColor(225, 232, 244, 185))
            t_grad.setColorAt(0.5, QColor(170, 180, 198, 170))
            t_grad.setColorAt(1.0, QColor(125, 136, 156, 195))
            painter.setBrush(t_grad)
            painter.setPen(QPen(QColor(255, 255, 255, 130), 1.6))
            painter.drawPath(body)

            # Garis kisi-kisi vertikal elegan di keranjang
            painter.setPen(QPen(QColor(70, 80, 100, 105), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(36, 35), QPointF(39, 77))
            painter.drawLine(QPointF(48, 35), QPointF(48, 77))
            painter.drawLine(QPointF(60, 35), QPointF(57, 77))

            # Bibir elips atas keranjang
            painter.setBrush(QColor(235, 240, 250, 95))
            painter.setPen(QPen(QColor(255, 255, 255, 175), 1.6))
            painter.drawEllipse(QRectF(21, 20, 54, 11))

        else:
            grad = QLinearGradient(8, 8, 88, 88)
            grad.setColorAt(0.0, QColor(10, 132, 255))
            grad.setColorAt(1.0, QColor(94, 92, 230))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grad)
            painter.drawRoundedRect(sq, r, r)

            name = item.get("name", "A")
            painter.setPen(QColor(255, 255, 255, 245))
            painter.setFont(QFont(UI_FONT, 30, QFont.Weight.Bold))
            painter.drawText(sq, Qt.AlignmentFlag.AlignCenter, name[0].upper() if name else "A")

        painter.end()
        return pix

    # =========================================================================
    # Painting & Rendering (Authentic macOS Sequoia Glass & Speech-Bubble Tooltip)
    # =========================================================================

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        pill = self._get_pill_rect()
        if pill.y() >= self.height():
            return

        th = get_theme(self.theme_key)
        # Sudut squircle autentik macOS Sequoia (18px, bukan kapsul setengah lingkaran!)
        corner_r = min(19.0, pill.height() * 0.30)

        # 1. Bayangan Ambient Drop Shadow (adaptif sesuai profil performa)
        layers = self.perf_profile.get("shadow_layers", 3)
        for i in range(1, layers + 1):
            spread = float(i * 2.4)
            alpha = max(4, int(24 - i * 5))
            sr = pill.adjusted(-spread * 0.45, -spread * 0.1, spread * 0.45, spread * 0.85)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(sr, corner_r + 1.5, corner_r + 1.5)

        # 2. Bodi Kaca Buram macOS (Frosted Multi-Stop Gradient)
        bg_grad = QLinearGradient(pill.x(), pill.y(), pill.x(), pill.bottom())
        bg_grad.setColorAt(0.0, QColor(*th["dock_bg_top"]))
        bg_grad.setColorAt(1.0, QColor(*th["dock_bg_bottom"]))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg_grad)
        painter.drawRoundedRect(pill, corner_r, corner_r)

        # 3. Outer Dark Hairline + Inner Specular Glass Rim (rahasia tampilan kaca asli macOS!)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(*th["dock_border_outer"]), 1.0))
        painter.drawRoundedRect(pill.adjusted(0.0, 0.0, 0.0, 0.0), corner_r, corner_r)

        rim_grad = QLinearGradient(pill.x(), pill.y(), pill.x(), pill.bottom())
        rim_grad.setColorAt(0.0, QColor(*th["dock_border_inner_top"]))
        rim_grad.setColorAt(1.0, QColor(*th["dock_border_inner_bottom"]))
        painter.setPen(QPen(QBrush(rim_grad), 1.0))
        painter.drawRoundedRect(pill.adjusted(1.0, 1.0, -1.0, -1.0), max(2.0, corner_r - 1.0), max(2.0, corner_r - 1.0))

        # 4. Gambar Ikon, Divider, & Running Dot
        eff_base = self.effective_base_size
        cur_x = pill.x() + self.padding_h
        baseline_y = pill.bottom() - self.padding_v - 5.0

        hovered_rect = None
        hovered_name = None

        for idx, item in enumerate(self.current_display_items):
            itype = item.get("type")

            if itype == "separator":
                sep_x = cur_x + 6.0
                painter.setPen(QPen(QColor(*th["dock_divider"]), 1.0))
                painter.drawLine(
                    QPointF(sep_x, pill.y() + self.padding_v + 5.0),
                    QPointF(sep_x, pill.bottom() - self.padding_v - 7.0),
                )
                cur_x += 12.0 + self.spacing
                continue

            scale = item.get("scale", 1.0)
            bounce_y = item.get("bounce_y", 0.0)
            item_size = eff_base * scale
            item_y = baseline_y - item_size + bounce_y
            icon_rect = QRectF(cur_x, item_y, item_size, item_size)

            # Sorotan lembut saat drag file ke Trash
            if item.get("action") == "recycle_bin" and self._trash_drop_hover:
                painter.setPen(QPen(QColor(255, 69, 58, 220), 2.0))
                painter.setBrush(QColor(255, 69, 58, 55))
                painter.drawRoundedRect(icon_rect.adjusted(-4, -4, 4, 4), 12, 12)

            # Ikon yang sedang di-drag untuk reorder/unpin dibuat sedikit transparan di slot asalnya
            is_being_dragged = self._drag_active and (item.get("id") == self._drag_item_id)
            if is_being_dragged:
                painter.setOpacity(0.32 if self._drag_unpin_ready else 0.72)

            pix = self._get_item_pixmap(item)
            if pix and not pix.isNull():
                painter.drawPixmap(icon_rect.toRect(), pix)

            if is_being_dragged:
                painter.setOpacity(1.0)

            # Titik Indikator Aplikasi Aktif (Luminous Running Dot khas macOS)
            if item.get("is_running", False):
                dot_r = 2.0
                dot_cx = cur_x + item_size / 2.0
                dot_cy = pill.bottom() - 4.5
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(*th["dock_dot"]))
                painter.drawEllipse(QPointF(dot_cx, dot_cy), dot_r, dot_r)

            if idx == self.hovered_item_idx and not self._drag_active:
                hovered_rect = icon_rect
                hovered_name = item.get("name", "")

            cur_x += item_size + self.spacing

        # 5. Badge "Lepas dari Dock" saat user menyeret ikon keluar ke atas
        if self._drag_active and self._drag_unpin_ready and self._drag_current_pos is not None:
            self._draw_speech_tooltip(
                painter,
                QRectF(self._drag_current_pos.x() - 20, self._drag_current_pos.y(), 40, 40),
                tr("dock_unpin_drag"),
                danger=True,
            )
        # 6. Authentic macOS Speech-Bubble Tooltip (dengan segitiga ▼)
        elif hovered_rect is not None and hovered_name:
            wins = self.current_display_items[self.hovered_item_idx].get("windows", [])
            tt_text = f"{hovered_name} ({len(wins)})" if len(wins) > 1 else hovered_name
            self._draw_speech_tooltip(painter, hovered_rect, tt_text, danger=False)

    def _draw_speech_tooltip(self, painter: QPainter, target_rect: QRectF, text: str, danger: bool = False):
        """Tooltip khas macOS Dock lengkap dengan segitiga penunjuk ▼ di tengah bawah."""
        th = get_theme(self.theme_key)
        font = QFont(UI_FONT, 9, QFont.Weight.DemiBold)
        painter.setFont(font)
        fm = QFontMetrics(font)

        text_w = fm.horizontalAdvance(text) + 22.0
        text_h = 25.0
        arrow_h = 5.5

        tt_cx = target_rect.center().x()
        tt_left = max(10.0, min(float(self.width()) - text_w - 10.0, tt_cx - text_w / 2.0))
        tt_top = max(4.0, target_rect.top() - text_h - arrow_h - 6.0)
        tt_rect = QRectF(tt_left, tt_top, text_w, text_h)

        # Gabungkan kapsul tooltip dengan segitiga penunjuk ▼ (QPainterPath smooth)
        bubble = QPainterPath()
        bubble.addRoundedRect(tt_rect, 7.5, 7.5)

        ax = max(tt_left + 10.0, min(tt_left + text_w - 10.0, tt_cx))
        ay = tt_rect.bottom()
        tri = QPainterPath()
        tri.moveTo(ax - 5.5, ay - 0.5)
        tri.lineTo(ax, ay + arrow_h)
        tri.lineTo(ax + 5.5, ay - 0.5)
        tri.closeSubpath()

        full_shape = bubble.united(tri)

        bg_col = QColor(220, 38, 38, 240) if danger else QColor(*th["tooltip_bg"])
        bd_col = QColor(255, 160, 160, 120) if danger else QColor(*th["tooltip_border"])
        fg_col = QColor(255, 255, 255) if danger else QColor(*th["tooltip_text"])

        painter.setPen(QPen(bd_col, 1.0))
        painter.setBrush(bg_col)
        painter.drawPath(full_shape)

        painter.setPen(fg_col)
        painter.drawText(tt_rect, Qt.AlignmentFlag.AlignCenter, text)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    dock = LivingDock()
    dock.show()
    sys.exit(app.exec())
