"""
Geds N&D (Notch & Dock) — Control Center Flyout
================================================
Panel Pusat Kontrol bergaya Bento Grid kaca khas macOS Sequoia/Sonoma:
- Konektivitas: Wi-Fi (SSID real-time via native wlanapi) & Bluetooth.
- Display Brightness Slider: Kontrol langsung kecerahan layar laptop via \\\\.\\LCD IOCTL.
- Sound Volume Slider: Kontrol langsung Master Volume & Mute via CoreAudio COM.
- Now Playing Card: Tersinkronisasi dengan MediaWorker (Album Art + Play/Pause/Next).
- Quick Actions: Screenshot, Lock PC, Windows Quick Settings, Pengaturan Geds N&D.
"""

import os
import time
import subprocess
import ctypes

from PyQt6.QtCore import Qt, QPoint, QRectF, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QCursor, QKeyEvent, QPainter
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame
)

from core.config import IS_WINDOWS, FONT_FAMILY, UI_FONT, get_theme
from core.i18n import tr
from widgets import AppleAlbumArtWidget, MediaIconButton, MacCapsuleSlider
from widgets.macos_components import paint_layered_shadow
from core.system_api import (
    SystemAudioController,
    SystemBrightnessController,
    get_battery_details,
    get_wifi_ssid,
)


class _BentoTileButton(QPushButton):
    """Tombol kotak/tile kaca khas macOS Control Center."""
    def __init__(self, title: str, subtitle: str = "", active_blue: bool = False, parent=None):
        super().__init__(parent)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._active = active_blue
        self._title = title
        self._subtitle = subtitle
        self.setFixedHeight(50)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(8)

        self.dot = QLabel("●")
        self.dot.setFixedSize(26, 26)
        self.dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.dot)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(0)

        self.lbl_title = QLabel(title)
        self.lbl_title.setFont(QFont(UI_FONT, 9, QFont.Weight.Bold))
        self.lbl_sub = QLabel(subtitle)
        self.lbl_sub.setFont(QFont(UI_FONT, 7))
        text_col.addWidget(self.lbl_title)
        if subtitle:
            text_col.addWidget(self.lbl_sub)
        else:
            self.lbl_sub.hide()
        lay.addLayout(text_col, stretch=1)

        self.apply_theme("dark_glass")

    def set_status(self, subtitle: str, active: bool):
        self._active = active
        self.lbl_sub.setText(subtitle)
        self.lbl_sub.setVisible(bool(subtitle))
        self.apply_theme(getattr(self, "_theme_key", "dark_glass"))

    def set_badge_glyph(self, glyph: str):
        self.dot.setText(glyph)

    def apply_theme(self, theme_key: str):
        self._theme_key = theme_key
        th = get_theme(theme_key)
        is_light = (theme_key == "light_glass")
        hover_bg = "rgba(0, 0, 0, 0.10)" if is_light else "rgba(255, 255, 255, 0.13)"

        self.setStyleSheet(f"""
            _BentoTileButton {{
                background-color: {th['panel_card']};
                border: 1px solid {th['panel_border']};
                border-radius: 13px;
                text-align: left;
            }}
            _BentoTileButton:hover {{
                background-color: {hover_bg};
            }}
        """)
        dot_bg = th["accent"] if self._active else ("rgba(0,0,0,0.14)" if is_light else "rgba(255,255,255,0.14)")
        dot_fg = "#FFFFFF" if self._active else th["panel_text"]
        self.dot.setStyleSheet(f"""
            background-color: {dot_bg};
            color: {dot_fg};
            border-radius: 13px;
            font-size: 12px;
            font-weight: 700;
            border: none;
        """)
        self.lbl_title.setStyleSheet(f"color: {th['panel_text']}; font-family: {FONT_FAMILY}; background: transparent; border: none;")
        self.lbl_sub.setStyleSheet(f"color: {th['panel_subtext']}; font-family: {FONT_FAMILY}; background: transparent; border: none;")


class ControlCenterPopup(QWidget):
    """Pusat Kontrol (Control Center) bergaya macOS Sequoia."""

    settings_requested = pyqtSignal()
    native_quick_settings_requested = pyqtSignal()

    def __init__(
        self,
        audio_ctrl: SystemAudioController,
        brightness_ctrl: SystemBrightnessController,
        media_worker=None,
        theme_key: str = "dark_glass",
        parent=None,
    ):
        super().__init__(parent)
        self.audio_ctrl = audio_ctrl
        self.brightness_ctrl = brightness_ctrl
        self.media_worker = media_worker
        self.theme_key = theme_key
        self._opened_time = 0.0

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(344, 444)

        self._init_ui()
        self.apply_theme(theme_key)

    def _init_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)

        self.card = QFrame(self)
        self.card.setObjectName("ccCard")

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)

        # 1. Header mini + Baterai
        top_hdr = QHBoxLayout()
        top_hdr.setContentsMargins(2, 0, 2, 0)
        self.lbl_cc_title = QLabel(tr("cc_title"))
        self.lbl_cc_title.setFont(QFont(UI_FONT, 10, QFont.Weight.Bold))
        top_hdr.addWidget(self.lbl_cc_title)
        top_hdr.addStretch()

        self.lbl_bat = QLabel("100%")
        self.lbl_bat.setFont(QFont(UI_FONT, 8, QFont.Weight.DemiBold))
        top_hdr.addWidget(self.lbl_bat)
        lay.addLayout(top_hdr)

        # 2. Bento Row: Connectivity (Kiri) + Quick Toggles (Kanan)
        bento_top = QHBoxLayout()
        bento_top.setSpacing(8)

        left_conn = QVBoxLayout()
        left_conn.setSpacing(8)
        self.tile_wifi = _BentoTileButton("Wi-Fi", tr("cc_checking"), active_blue=True)
        self.tile_wifi.set_badge_glyph("W")
        self.tile_wifi.clicked.connect(lambda: self._open_uri("ms-settings:network-wifi"))

        self.tile_bt = _BentoTileButton("Bluetooth", tr("cc_bt_devices"), active_blue=True)
        self.tile_bt.set_badge_glyph("B")
        self.tile_bt.clicked.connect(lambda: self._open_uri("ms-settings:bluetooth"))

        left_conn.addWidget(self.tile_wifi)
        left_conn.addWidget(self.tile_bt)
        bento_top.addLayout(left_conn, stretch=1)

        right_quick = QVBoxLayout()
        right_quick.setSpacing(8)
        self.tile_win_qs = _BentoTileButton("Quick Panel", "Win + A", active_blue=False)
        self.tile_win_qs.set_badge_glyph("≡")
        self.tile_win_qs.clicked.connect(self._open_native_qs)

        self.tile_cfg = _BentoTileButton(tr("cc_settings"), "Geds N&D", active_blue=False)
        self.tile_cfg.set_badge_glyph("⚙")
        self.tile_cfg.clicked.connect(self._open_settings)

        right_quick.addWidget(self.tile_win_qs)
        right_quick.addWidget(self.tile_cfg)
        bento_top.addLayout(right_quick, stretch=1)
        lay.addLayout(bento_top)

        # 3. Display Brightness Card
        self.disp_box = QFrame()
        self.disp_box.setObjectName("bentoSubCard")
        dl = QVBoxLayout(self.disp_box)
        dl.setContentsMargins(10, 8, 10, 9)
        dl.setSpacing(6)
        dh = QHBoxLayout()
        self.lbl_disp = QLabel(tr("cc_display"))
        self.lbl_disp.setFont(QFont(UI_FONT, 8, QFont.Weight.Bold))
        self.lbl_disp_val = QLabel("50%")
        self.lbl_disp_val.setFont(QFont(UI_FONT, 8, QFont.Weight.Medium))
        dh.addWidget(self.lbl_disp)
        dh.addStretch()
        dh.addWidget(self.lbl_disp_val)
        dl.addLayout(dh)

        self.slider_bright = MacCapsuleSlider("brightness", 50, self)
        self.slider_bright.value_changed.connect(self._on_bright_changed)
        dl.addWidget(self.slider_bright)
        lay.addWidget(self.disp_box)

        # 4. Sound Volume Card
        self.snd_box = QFrame()
        self.snd_box.setObjectName("bentoSubCard")
        sl = QVBoxLayout(self.snd_box)
        sl.setContentsMargins(10, 8, 10, 9)
        sl.setSpacing(6)
        sh = QHBoxLayout()
        self.lbl_snd = QLabel(tr("cc_sound"))
        self.lbl_snd.setFont(QFont(UI_FONT, 8, QFont.Weight.Bold))
        self.lbl_snd_val = QLabel("50%")
        self.lbl_snd_val.setFont(QFont(UI_FONT, 8, QFont.Weight.Medium))
        sh.addWidget(self.lbl_snd)
        sh.addStretch()
        sh.addWidget(self.lbl_snd_val)
        sl.addLayout(sh)

        self.slider_vol = MacCapsuleSlider("volume", 50, self)
        self.slider_vol.value_changed.connect(self._on_vol_changed)
        self.slider_vol.icon_clicked.connect(self._on_mute_clicked)
        sl.addWidget(self.slider_vol)
        lay.addWidget(self.snd_box)

        # 5. Now Playing Mini Bento Card
        self.media_box = QFrame()
        self.media_box.setObjectName("bentoSubCard")
        ml = QHBoxLayout(self.media_box)
        ml.setContentsMargins(10, 8, 10, 8)
        ml.setSpacing(10)

        self.cc_art = AppleAlbumArtWidget(self, size=36, corner_radius=8.0)
        ml.addWidget(self.cc_art)

        m_col = QVBoxLayout()
        m_col.setSpacing(1)
        self.lbl_m_title = QLabel(tr("no_music"))
        self.lbl_m_title.setFont(QFont(UI_FONT, 9, QFont.Weight.Bold))
        self.lbl_m_artist = QLabel(tr("play_hint"))
        self.lbl_m_artist.setFont(QFont(UI_FONT, 7))
        m_col.addWidget(self.lbl_m_title)
        m_col.addWidget(self.lbl_m_artist)
        ml.addLayout(m_col, stretch=1)

        self.btn_m_play = MediaIconButton("play", size=24, parent=self)
        self.btn_m_play.clicked.connect(self._on_media_play_pause)
        self.btn_m_next = MediaIconButton("next", size=20, parent=self)
        self.btn_m_next.clicked.connect(self._on_media_next)
        ml.addWidget(self.btn_m_play)
        ml.addWidget(self.btn_m_next)
        lay.addWidget(self.media_box)

        # 6. Bottom Action Buttons (Screenshot & Lock PC)
        bot = QHBoxLayout()
        bot.setSpacing(8)
        self.btn_snip = QPushButton(tr("cc_snip"))
        self.btn_snip.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_snip.setFixedHeight(28)
        self.btn_snip.clicked.connect(self._action_snip)

        self.btn_lock = QPushButton(tr("cc_lock"))
        self.btn_lock.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_lock.setFixedHeight(28)
        self.btn_lock.clicked.connect(self._action_lock)

        bot.addWidget(self.btn_snip, stretch=1)
        bot.addWidget(self.btn_lock, stretch=1)
        lay.addLayout(bot)

        root.addWidget(self.card)

    def apply_theme(self, theme_key: str):
        self.theme_key = theme_key
        th = get_theme(theme_key)
        is_light = (theme_key == "light_glass")

        self.card.setStyleSheet(f"""
            #ccCard {{
                background-color: {th['panel_bg']};
                border: 1px solid {th['panel_border']};
                border-radius: 20px;
            }}
            #bentoSubCard {{
                background-color: {th['panel_card']};
                border: 1px solid {th['panel_border']};
                border-radius: 13px;
            }}
        """)

        for lbl in (self.lbl_cc_title, self.lbl_disp, self.lbl_snd, self.lbl_m_title):
            lbl.setStyleSheet(f"color: {th['panel_text']}; font-family: {FONT_FAMILY}; background: transparent; border: none;")
        for sub in (self.lbl_bat, self.lbl_disp_val, self.lbl_snd_val, self.lbl_m_artist):
            sub.setStyleSheet(f"color: {th['panel_subtext']}; font-family: {FONT_FAMILY}; background: transparent; border: none;")

        btn_hover = "rgba(0,0,0,0.10)" if is_light else "rgba(255,255,255,0.16)"
        btn_style = f"""
            QPushButton {{
                background-color: {th['panel_card']};
                border: 1px solid {th['panel_border']};
                border-radius: 9px;
                color: {th['panel_text']};
                font-family: {FONT_FAMILY};
                font-size: 10px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: {btn_hover};
            }}
        """
        self.btn_snip.setStyleSheet(btn_style)
        self.btn_lock.setStyleSheet(btn_style)

        for tile in (self.tile_wifi, self.tile_bt, self.tile_win_qs, self.tile_cfg):
            tile.apply_theme(theme_key)

    def refresh_state(self):
        # 1. Volume
        vol, muted = self.audio_ctrl.get_volume()
        self.slider_vol.set_value(vol, muted)
        self.lbl_snd_val.setText("Muted" if muted else f"{vol}%")

        # 2. Brightness
        br = self.brightness_ctrl.get_brightness()
        if br is not None:
            self.slider_bright.set_hw_supported(True)
            self.slider_bright.set_value(br)
            self.lbl_disp_val.setText(f"{br}%")
        else:
            self.slider_bright.set_hw_supported(False)
            self.lbl_disp_val.setText(tr("cc_ext_monitor"))

        # 3. Battery
        pct, chg, _ = get_battery_details()
        self.lbl_bat.setText(f"{'⚡ ' if chg else ''}{pct}%")

        # 4. Wi-Fi SSID
        ssid, connected = get_wifi_ssid()
        short_ssid = ssid if len(ssid) <= 13 else ssid[:11] + ".."
        self.tile_wifi.set_status(short_ssid, connected)

        # 5. Media Now Playing
        if self.media_worker:
            snap = self.media_worker.get_snapshot()
            title = snap["title"]
            artist = snap["artist"]
            if title in ("", "Tidak ada musik"):
                title = tr("no_music")
                artist = tr("play_hint")
            self.lbl_m_title.setText(title if len(title) <= 22 else title[:20] + "...")
            self.lbl_m_artist.setText(artist if len(artist) <= 26 else artist[:24] + "...")
            self.btn_m_play.set_icon_type("pause" if snap["is_playing"] else "play")
            self.cc_art.set_artwork(snap.get("art_bytes", b""), title)

    def apply_language(self):
        self.lbl_cc_title.setText(tr("cc_title"))
        self.tile_bt.lbl_sub.setText(tr("cc_bt_devices"))
        self.tile_cfg.lbl_title.setText(tr("cc_settings"))
        self.lbl_disp.setText(tr("cc_display"))
        self.lbl_snd.setText(tr("cc_sound"))
        self.btn_snip.setText(tr("cc_snip"))
        self.btn_lock.setText(tr("cc_lock"))
        if self.lbl_disp_val.text() in ("Monitor Eksternal", "External Monitor", "外部モニター"):
            self.lbl_disp_val.setText(tr("cc_ext_monitor"))
        if not self.media_worker or self.media_worker.get_snapshot().get("title") in ("", "Tidak ada musik"):
            self.lbl_m_title.setText(tr("no_music"))
            self.lbl_m_artist.setText(tr("play_hint"))

    def toggle_at(self, anchor_global: QPoint, screen_geom):
        if self.isVisible():
            self.hide()
            return
        self.refresh_state()

        x = anchor_global.x() - self.width() // 2
        y = anchor_global.y() - self.height() - 10
        x = max(screen_geom.x() + 10, min(screen_geom.x() + screen_geom.width() - self.width() - 10, x))
        y = max(screen_geom.y() + 10, y)
        self.move(x, y)

        self._opened_time = time.time()
        self.show()
        self.raise_()
        self.activateWindow()

    def _on_vol_changed(self, pct: int):
        self.audio_ctrl.set_volume(pct)
        self.lbl_snd_val.setText(f"{pct}%")

    def _on_mute_clicked(self):
        vol, muted = self.audio_ctrl.toggle_mute()
        self.slider_vol.set_value(vol, muted)
        self.lbl_snd_val.setText("Muted" if muted else f"{vol}%")

    def _on_bright_changed(self, pct: int):
        self.brightness_ctrl.set_brightness(pct)
        self.lbl_disp_val.setText(f"{pct}%")

    def _on_media_play_pause(self):
        if self.media_worker:
            self.media_worker.send_command("play_pause")

    def _on_media_next(self):
        if self.media_worker:
            self.media_worker.send_command("next")

    def _open_uri(self, uri: str):
        self.hide()
        try:
            os.startfile(uri)
        except Exception:
            pass

    def _open_native_qs(self):
        self.hide()
        self.native_quick_settings_requested.emit()

    def _open_settings(self):
        self.hide()
        self.settings_requested.emit()

    def _action_snip(self):
        self.hide()
        try:
            os.startfile("ms-screenclip:")
        except Exception:
            try:
                subprocess.Popen("snippingtool.exe", shell=True)
            except Exception:
                pass

    def _action_lock(self):
        self.hide()
        if IS_WINDOWS:
            ctypes.windll.user32.LockWorkStation()

    def paintEvent(self, event):
        p = QPainter(self)
        paint_layered_shadow(p, QRectF(self.card.geometry()), radius=20.0, spread=12, max_alpha=44)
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
