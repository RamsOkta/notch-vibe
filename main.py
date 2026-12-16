"""
Geds N&D (Notch & Dock) — MacBook Pro Dynamic Notch + macOS Sequoia Dock Suite
================================================================================
Entry point terpadu yang dioptimalkan untuk berjalan super ringan & mulus di semua spek laptop:
- HiDPI PassThrough scaling (razor-sharp di layar 100%, 125%, 150%, 200%).
- Single-Instance Mutex Guard agar tidak pernah berjalan ganda secara tidak sengaja.
- Berbagi 1 instance MediaWorker, AudioController, BrightnessController, & WindowManager
  di antara Notch, Dock, dan Control Center (memangkas pemakaian RAM & CPU).
- Ikon System Tray Windows untuk akses cepat Pengaturan / Pulihkan Taskbar / Keluar.
- Jaminan pemulihan Taskbar Windows 100% aman saat keluar maupun Ctrl+C.
"""

import os
import sys
import signal
import ctypes

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor, QLinearGradient, QAction
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu

from core.config import IS_WINDOWS
from core.i18n import tr, set_app_language
from core.system_api import (
    SystemAudioController,
    SystemBrightnessController,
    SystemStatsMonitor,
    WindowManagerWin32,
    load_config,
    save_config,
    set_windows_taskbar_visible,
)
from media import MediaWorker
from ui.notch_window import LivingNotch
from ui.dock_window import LivingDock
from ui.settings_dialog import GedsSettingsDialog


def _acquire_single_instance_mutex():
    """Mencegah duplikasi proses Geds N&D berjalan bersamaan (Windows Named Mutex)."""
    if not IS_WINDOWS:
        return None
    try:
        kernel32 = ctypes.windll.kernel32
        ERROR_ALREADY_EXISTS = 183
        h_mutex = kernel32.CreateMutexW(None, True, "Global\\GedsND_NotchAndDock_Mutex_v1")
        if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
            if h_mutex:
                kernel32.CloseHandle(h_mutex)
            return False
        return h_mutex
    except Exception:
        return None


def _build_tray_icon() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QLinearGradient(0, 0, 64, 64)
    g.setColorAt(0.0, QColor(56, 189, 248))
    g.setColorAt(1.0, QColor(10, 132, 255))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(4, 4, 56, 56, 16, 16)
    p.setBrush(QColor(0, 0, 0, 220))
    p.drawRoundedRect(14, 10, 36, 12, 6, 6)
    p.setBrush(QColor(255, 255, 255, 235))
    p.drawRoundedRect(12, 42, 40, 10, 5, 5)
    p.end()
    return QIcon(pix)


def main():
    # Aktifkan HiDPI PassThrough agar 125% / 150% DPI laptop tampil tajam sempurna!
    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:
        pass

    mutex = _acquire_single_instance_mutex()
    if mutex is False:
        print("[Geds N&D] Aplikasi sudah berjalan di latar belakang.")
        sys.exit(0)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    # Muat konfigurasi terpadu (auto-migrasi otomatis dari konfigurasi lama)
    config = load_config()
    set_app_language(config.get("language", "auto"))

    # Shared Core Engines (1 instance untuk seluruh suite -> hemat RAM & CPU!)
    audio_ctrl = SystemAudioController()
    brightness_ctrl = SystemBrightnessController()
    stats_monitor = SystemStatsMonitor()
    win_manager = WindowManagerWin32()
    media_worker = MediaWorker()
    media_worker.start_worker()

    # 1. MacBook Pro Dynamic Notch
    notch = LivingNotch(
        config=config,
        audio_ctrl=audio_ctrl,
        brightness_ctrl=brightness_ctrl,
        stats_monitor=stats_monitor,
        win_manager=win_manager,
        shared_worker=media_worker,
    )

    # 2. macOS Sequoia Dynamic Dock (termasuk Spotlight, Control Center, & Downloads Stack)
    dock = LivingDock(
        config=config,
        audio_ctrl=audio_ctrl,
        brightness_ctrl=brightness_ctrl,
        win_manager=win_manager,
        media_worker=media_worker,
    )

    # 3. Unified macOS System Settings Dialog (live-apply ke Notch & Dock sekaligus!)
    active_dialog = {"ref": None}
    tray_refresh_cb = {"fn": None}

    def open_unified_settings():
        if active_dialog["ref"] is not None:
            active_dialog["ref"].raise_()
            active_dialog["ref"].activateWindow()
            return
        dlg = GedsSettingsDialog(config)
        active_dialog["ref"] = dlg

        def on_saved(new_cfg: dict):
            config.clear()
            config.update(new_cfg)
            set_app_language(config.get("language", "auto"))
            save_config(config)
            dock.apply_config(config)
            notch.apply_config(config)
            if callable(tray_refresh_cb["fn"]):
                tray_refresh_cb["fn"]()

        dlg.config_saved.connect(on_saved)
        dlg.finished.connect(lambda _: active_dialog.__setitem__("ref", None))
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    notch.settings_requested.connect(open_unified_settings)
    notch.spotlight_requested.connect(dock._action_open_spotlight)
    notch.mac_terminal_requested.connect(lambda m, d: dock.open_macos_terminal(m, d, new_window=True))
    dock.settings_requested.connect(open_unified_settings)
    dock.command_palette_requested.connect(notch.open_command_palette)

    # 4. System Tray Icon (Akses Darurat & Cepat di Notification Area)
    tray = QSystemTrayIcon(_build_tray_icon(), app)
    tray.setToolTip(tr("tray_tooltip"))
    tray_menu = QMenu()

    act_spot = QAction(tr("tray_open_spotlight"), app)
    act_spot.triggered.connect(dock._action_open_spotlight)
    tray_menu.addAction(act_spot)

    act_pal = QAction(tr("tray_open_palette"), app)
    act_pal.triggered.connect(notch.open_command_palette)
    tray_menu.addAction(act_pal)

    act_cfg = QAction(tr("tray_settings"), app)
    act_cfg.triggered.connect(open_unified_settings)
    tray_menu.addAction(act_cfg)

    act_restore_tb = QAction(tr("tray_restore_taskbar"), app)
    act_restore_tb.triggered.connect(lambda: set_windows_taskbar_visible(True))
    tray_menu.addAction(act_restore_tb)

    tray_menu.addSeparator()
    act_quit = QAction(tr("tray_quit"), app)
    act_quit.triggered.connect(app.quit)
    tray_menu.addAction(act_quit)

    def refresh_tray_language():
        tray.setToolTip(tr("tray_tooltip"))
        act_spot.setText(tr("tray_open_spotlight"))
        act_pal.setText(tr("tray_open_palette"))
        act_cfg.setText(tr("tray_settings"))
        act_restore_tb.setText(tr("tray_restore_taskbar"))
        act_quit.setText(tr("tray_quit"))

    tray_refresh_cb["fn"] = refresh_tray_language

    tray.setContextMenu(tray_menu)
    tray.show()

    # Tampilkan komponen sesuai konfigurasi
    if config.get("notch", {}).get("enabled", True):
        notch.show()
    dock.show()

    # Shutdown bersih (hentikan MediaWorker, tutup COM, pulihkan Taskbar Windows)
    def cleanup_all():
        media_worker.stop_worker()
        audio_ctrl.close()
        set_windows_taskbar_visible(True)
        tray.hide()

    app.aboutToQuit.connect(cleanup_all)

    # Tangani Ctrl+C dengan bersih agar Taskbar Windows selalu dipulihkan
    signal.signal(signal.SIGINT, lambda *_: app.quit())

    print("[Geds N&D (Notch & Dock)] Siap! Tekan Alt+Space (Spotlight) atau Ctrl+Shift+K (Command Palette).")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
