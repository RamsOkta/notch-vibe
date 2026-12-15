"""
Nusa macOS Suite (MacBook Pro Dynamic Notch + macOS Sequoia Dock + Spotlight + Control Center)
==============================================================================================
Entry point terpadu yang dioptimalkan untuk berjalan super ringan & mulus di semua spek laptop:
- HiDPI PassThrough scaling (razor-sharp di layar 100%, 125%, 150%, 200%).
- Single-Instance Mutex Guard agar tidak pernah berjalan ganda secara tidak sengaja.
- Berbagi 1 instance MediaWorker, AudioController, BrightnessController, & WindowManager
  di antara Notch, Dock, dan Control Center (memangkas pemakaian RAM & CPU).
- Ikon System Tray Windows untuk akses cepat Pengaturan / Pulihkan Taskbar / Keluar.
- Jaminan pemulihan Taskbar Windows 100% aman saat keluar maupun Ctrl+C.
"""

import sys
import signal
import ctypes

from PyQt6.QtCore import Qt, QPointF
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor, QLinearGradient, QAction
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu

from config import IS_WINDOWS
from system_api import (
    SystemAudioController,
    SystemBrightnessController,
    SystemStatsMonitor,
    WindowManagerWin32,
    load_nusa_config,
    save_nusa_config,
    set_windows_taskbar_visible,
)
from media import MediaWorker
from notch_window import LivingNotch
from dock_window import LivingDock
from dock_settings import NusaSettingsDialog


def _acquire_single_instance_mutex():
    """Mencegah duplikasi proses Nusa berjalan bersamaan (Windows Named Mutex)."""
    if not IS_WINDOWS:
        return None
    try:
        kernel32 = ctypes.windll.kernel32
        ERROR_ALREADY_EXISTS = 183
        h_mutex = kernel32.CreateMutexW(None, True, "Global\\NusaMacOS_LivingSuite_Mutex_v2")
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
        print("[Nusa macOS] Aplikasi sudah berjalan di latar belakang.")
        sys.exit(0)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    # Muat konfigurasi terpadu (auto-migrasi dari dock_config.json jika ada)
    config = load_nusa_config()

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

    def open_unified_settings():
        if active_dialog["ref"] is not None:
            active_dialog["ref"].raise_()
            active_dialog["ref"].activateWindow()
            return
        dlg = NusaSettingsDialog(config)
        active_dialog["ref"] = dlg

        def on_saved(new_cfg: dict):
            config.clear()
            config.update(new_cfg)
            save_nusa_config(config)
            dock.apply_config(config)
            notch.apply_config(config)

        dlg.config_saved.connect(on_saved)
        dlg.finished.connect(lambda _: active_dialog.__setitem__("ref", None))
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    notch.settings_requested.connect(open_unified_settings)
    dock.settings_requested.connect(open_unified_settings)
    dock.command_palette_requested.connect(notch.open_command_palette)

    # 4. System Tray Icon (Akses Darurat & Cepat di Notification Area)
    tray = QSystemTrayIcon(_build_tray_icon(), app)
    tray.setToolTip("Nusa macOS Suite (Alt+Space Spotlight • Ctrl+Shift+K Palette)")
    tray_menu = QMenu()

    act_spot = QAction("Buka Spotlight Search (Alt + Space)", app)
    act_spot.triggered.connect(dock._action_open_spotlight)
    tray_menu.addAction(act_spot)

    act_pal = QAction("Buka Notch Command Palette (Ctrl + Shift + K)", app)
    act_pal.triggered.connect(notch.open_command_palette)
    tray_menu.addAction(act_pal)

    act_cfg = QAction("Pengaturan Nusa macOS...", app)
    act_cfg.triggered.connect(open_unified_settings)
    tray_menu.addAction(act_cfg)

    act_restore_tb = QAction("Pulihkan Taskbar Windows", app)
    act_restore_tb.triggered.connect(lambda: set_windows_taskbar_visible(True))
    tray_menu.addAction(act_restore_tb)

    tray_menu.addSeparator()
    act_quit = QAction("Keluar dari Nusa macOS", app)
    act_quit.triggered.connect(app.quit)
    tray_menu.addAction(act_quit)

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

    print("[Nusa macOS] Siap! Tekan Alt+Space (Spotlight) atau Ctrl+Shift+K (Notch Command Palette).")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
