"""
Geds N&D Notchy Ecosystem Widgets & Overlays (macOS Sequoia / Notchy Edition)
=========================================================================
Kumpulan modul lengkap terinspirasi penuh dari Notchy dengan kompatibilitas 100% Windows:
- Clipboard History & Smart Actions (URL, Hex Color, Email, Pin Favorit) + Snippets + Search/Translate 9 Mesin
- Drift-Free Pomodoro Timer & Stopwatch (+ Mascots), Keep Awake, Mic Mute, DND Focus, Quick Notes, Reminders
- Sound Mixer Per-Aplikasi (CoreAudio IAudioSessionManager2) & Output Switcher
- Window Snapping, Quick App Launcher, Terminal Tertanam, AI Usage Tracker, Cuaca & Speed Jaringan
- Command Palette (Alt+K / Ctrl+Shift+K), Camera Mirror (QtMultimedia), Teleprompter (Cuely),
  Color Eyedropper, Screen Capture + Pin Float, Safe Clean Lock, & Alt Floating HUD Styles.
"""

import os
import re
import time
import json
import threading
import urllib.request
import urllib.parse
import webbrowser
import subprocess

from PyQt6.QtCore import (
    Qt, QTimer, QRectF, QRect, QPoint, QPointF, QProcess, pyqtSignal, QFileInfo, QSize
)
from PyQt6.QtGui import (
    QColor, QPainter, QFont, QCursor, QPixmap, QPen, QKeyEvent, QGuiApplication, QPainterPath, QIcon
)
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QTextEdit, QListWidget, QListWidgetItem, QFrame, QApplication, QSlider,
    QScrollArea, QStackedWidget, QFileDialog, QComboBox, QCheckBox, QFileIconProvider
)

from core.config import FONT_FAMILY, UI_FONT, IS_WINDOWS
from widgets.macos_components import paint_layered_shadow
from core.system_api import (
    WindowManagerWin32,
    AudioPeakAndMixerController,
    APP_CATALOG,
    try_evaluate_math,
    URL_PATTERN,
    snap_window,
    get_cached_ai_usage,
    score_search_match,
    launch_catalog_item,
    detect_terminal_shell_from_path,
    TERMINAL_THEMES,
)
from core.i18n import tr
from widgets.icon_buttons import MediaIconButton


_BTN_GLASS = f"""
    QPushButton {{
        background-color: rgba(255, 255, 255, 0.09);
        border: 1px solid rgba(255, 255, 255, 0.13);
        border-radius: 7px;
        color: rgba(255, 255, 255, 0.90);
        font-family: {FONT_FAMILY};
        font-size: 10px;
        font-weight: 600;
        padding: 3px 8px;
    }}
    QPushButton:hover {{
        background-color: rgba(10, 132, 255, 0.78);
        border-color: rgba(10, 132, 255, 0.95);
        color: #FFFFFF;
    }}
"""

_BTN_ACTIVE = f"""
    QPushButton {{
        background-color: rgba(10, 132, 255, 0.85);
        border: 1px solid rgba(56, 189, 248, 0.90);
        border-radius: 7px;
        color: #FFFFFF;
        font-family: {FONT_FAMILY};
        font-size: 10px;
        font-weight: 700;
        padding: 3px 8px;
    }}
"""

_INPUT_GLASS = f"""
    QLineEdit, QTextEdit {{
        background-color: rgba(255, 255, 255, 0.07);
        border: 1px solid rgba(255, 255, 255, 0.12);
        border-radius: 8px;
        color: #FFFFFF;
        font-family: {FONT_FAMILY};
        font-size: 11px;
        padding: 4px 8px;
    }}
    QLineEdit:focus, QTextEdit:focus {{
        border-color: #0A84FF;
    }}
"""

SEARCH_ENGINES = [
    ("Google", "https://www.google.com/search?q="),
    ("Google Translate (ID)", "https://translate.google.com/?sl=auto&tl=id&text="),
    ("Google Translate (EN)", "https://translate.google.com/?sl=auto&tl=en&text="),
    ("YouTube", "https://www.youtube.com/results?search_query="),
    ("GitHub", "https://github.com/search?q="),
    ("ChatGPT", "https://chatgpt.com/?q="),
    ("Perplexity", "https://www.perplexity.ai/search?q="),
    ("StackOverflow", "https://stackoverflow.com/search?q="),
    ("DuckDuckGo", "https://duckduckgo.com/?q="),
]


# =============================================================================
# 1. Sound Mixer Per-Aplikasi + Output Device Switcher
# =============================================================================

class SoundMixerWidget(QWidget):
    """Pengatur volume per-aplikasi real-time via CoreAudio IAudioSessionManager2 (non-blocking)."""

    back_requested = pyqtSignal()
    island_notice = pyqtSignal(str, str)
    _sessions_loaded = pyqtSignal(list)

    def __init__(self, mixer_ctrl: AudioPeakAndMixerController, win_manager: WindowManagerWin32, parent=None):
        super().__init__(parent)
        self.mixer_ctrl = mixer_ctrl
        self.win_manager = win_manager
        self._scan_busy = False
        self._sessions_loaded.connect(self._render_sessions)

        root = QVBoxLayout(self)
        root.setContentsMargins(4, 2, 4, 2)
        root.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        self.btn_back = QPushButton(tr("back_music"))
        self.btn_back.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_back.setFixedHeight(22)
        self.btn_back.setStyleSheet(_BTN_GLASS)
        self.btn_back.clicked.connect(self.back_requested.emit)
        hdr.addWidget(self.btn_back)

        self.title_lbl = QLabel(tr("mixer_title"))
        self.title_lbl.setFont(QFont(UI_FONT, 9, QFont.Weight.Bold))
        self.title_lbl.setStyleSheet(f"color: #FFFFFF; font-family: {FONT_FAMILY};")
        hdr.addWidget(self.title_lbl)
        hdr.addStretch()

        self.btn_out = QPushButton(tr("switch_output"))
        self.btn_out.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_out.setFixedHeight(22)
        self.btn_out.setStyleSheet(_BTN_GLASS)
        self.btn_out.clicked.connect(self._open_audio_switcher)
        hdr.addWidget(self.btn_out)

        btn_ref = QPushButton("↻")
        btn_ref.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_ref.setFixedSize(24, 22)
        btn_ref.setStyleSheet(_BTN_GLASS)
        btn_ref.clicked.connect(self.refresh_sessions)
        hdr.addWidget(btn_ref)
        root.addLayout(hdr)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical { background: transparent; width: 4px; }
            QScrollBar::handle:vertical { background: rgba(255,255,255,0.25); border-radius: 2px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        """)
        self.list_host = QWidget()
        self.list_host.setStyleSheet("background: transparent;")
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 0, 4, 0)
        self.list_lay.setSpacing(5)
        self.scroll.setWidget(self.list_host)
        root.addWidget(self.scroll, stretch=1)

    def apply_language(self):
        self.btn_back.setText(tr("back_music"))
        self.title_lbl.setText(tr("mixer_title"))
        self.btn_out.setText(tr("switch_output"))

    @staticmethod
    def _open_audio_switcher():
        try:
            os.startfile("ms-settings:sound")
        except Exception:
            pass

    def refresh_sessions(self):
        """Memindai sesi audio secara asinkron agar transisi ke tab Mixer 0ms bebas lag."""
        if self._scan_busy:
            return
        self._scan_busy = True

        def _worker():
            try:
                sessions = self.mixer_ctrl.list_app_sessions(self.win_manager)
            except Exception:
                sessions = []
            finally:
                self._scan_busy = False
            self._sessions_loaded.emit(sessions)

        threading.Thread(target=_worker, daemon=True).start()

    def _render_sessions(self, sessions: list):
        while self.list_lay.count():
            it = self.list_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

        if not sessions:
            lbl = QLabel(tr("no_audio_apps"))
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet(f"color: rgba(255,255,255,0.48); font-size: 11px; padding: 24px; font-family: {FONT_FAMILY};")
            self.list_lay.addWidget(lbl)
            return

        for s in sessions:
            row = QFrame()
            row.setStyleSheet("background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.10); border-radius: 9px;")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(8, 5, 8, 5)
            rl.setSpacing(8)

            dot_col = "#34D399" if s["active"] else "rgba(255,255,255,0.28)"
            dot = QLabel("●")
            dot.setStyleSheet(f"color: {dot_col}; font-size: 9px; background: transparent; border: none;")
            rl.addWidget(dot)

            name_lbl = QLabel(s["name"][:20])
            name_lbl.setFixedWidth(132)
            name_lbl.setStyleSheet(f"color: #FFFFFF; font-size: 11px; font-weight: 600; background: transparent; border: none; font-family: {FONT_FAMILY};")
            rl.addWidget(name_lbl)

            sld = QSlider(Qt.Orientation.Horizontal)
            sld.setRange(0, 100)
            sld.setValue(s["volume"])
            sld.setStyleSheet("""
                QSlider { background: transparent; border: none; }
                QSlider::groove:horizontal { height: 4px; background: rgba(255,255,255,0.16); border-radius: 2px; border: none; }
                QSlider::sub-page:horizontal { background: #0A84FF; border-radius: 2px; }
                QSlider::handle:horizontal { background: #FFFFFF; width: 12px; height: 12px; margin-top: -4px; margin-bottom: -4px; border-radius: 6px; }
            """)

            val_lbl = QLabel(f"{s['volume']}%")
            val_lbl.setFixedWidth(34)
            val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            val_lbl.setStyleSheet("color: rgba(255,255,255,0.72); font-size: 10px; font-weight: 600; background: transparent; border: none;")

            pid = s["pid"]
            sld.valueChanged.connect(lambda v, p=pid, vl=val_lbl: (vl.setText(f"{v}%"), self.mixer_ctrl.set_app_volume(self.win_manager, p, v)))
            rl.addWidget(sld, stretch=1)
            rl.addWidget(val_lbl)

            mute_btn = QPushButton(tr("btn_muted_app") if s["muted"] else tr("btn_mute_app"))
            mute_btn.setCheckable(True)
            mute_btn.setChecked(s["muted"])
            mute_btn.setFixedWidth(56)
            mute_btn.setFixedHeight(22)
            mute_btn.setStyleSheet(_BTN_ACTIVE if s["muted"] else _BTN_GLASS)
            mute_btn.clicked.connect(lambda chk, p=pid, b=mute_btn: self._toggle_app_mute(p, chk, b))
            rl.addWidget(mute_btn)

            self.list_lay.addWidget(row)
        self.list_lay.addStretch()

    def _toggle_app_mute(self, pid: int, muted: bool, btn: QPushButton):
        self.mixer_ctrl.set_app_mute(self.win_manager, pid, muted)
        btn.setText(tr("btn_muted_app") if muted else tr("btn_mute_app"))
        btn.setStyleSheet(_BTN_ACTIVE if muted else _BTN_GLASS)


# =============================================================================
# 2. Smart Clipboard History + Snippets + Quick Search & Translate (9 Engines)
# =============================================================================

_HEX_RE = re.compile(r"^#?[0-9a-fA-F]{6}$")
_EMAIL_RE = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


class ClipAndSnippetWidget(QWidget):
    """Riwayat Clipboard cerdas (Smart Actions & Pin), Text Snippets, & Pencarian/Terjemahan 9 Mesin."""

    island_notice = pyqtSignal(str, str)
    snippets_changed = pyqtSignal(list)

    def __init__(self, initial_snippets: list[dict] | None = None, parent=None):
        super().__init__(parent)
        self.history: list[dict] = []  # {"text": str, "pinned": bool, "ts": str}
        self.snippets: list[dict] = list(initial_snippets or [])
        self._ignore_next_cb = False
        self._submode = "clipboard"  # 'clipboard' | 'snippets' | 'search'

        self._init_ui()
        self._bind_clipboard()

    def _init_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 2, 4, 2)
        root.setSpacing(6)

        # Header Sub-Nav + Filter
        hdr = QHBoxLayout()
        hdr.setSpacing(5)
        self.btn_sub_cb = QPushButton(tr("sub_clipboard"))
        self.btn_sub_sn = QPushButton(tr("sub_snippets"))
        self.btn_sub_tr = QPushButton(tr("sub_translate"))
        for b, mode in ((self.btn_sub_cb, "clipboard"), (self.btn_sub_sn, "snippets"), (self.btn_sub_tr, "search")):
            b.setFixedHeight(22)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.clicked.connect(lambda checked=False, m=mode: self._switch_sub(m))
            hdr.addWidget(b)

        hdr.addStretch()
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText(tr("ph_clip_filter"))
        self.search_box.setFixedSize(145, 22)
        self.search_box.setStyleSheet(_INPUT_GLASS)
        self.search_box.textChanged.connect(self._render_clipboard)
        hdr.addWidget(self.search_box)

        self.btn_clear_cb = QPushButton(tr("btn_clear_short"))
        self.btn_clear_cb.setFixedHeight(22)
        self.btn_clear_cb.setStyleSheet(_BTN_GLASS)
        self.btn_clear_cb.clicked.connect(self._clear_unpinned)
        hdr.addWidget(self.btn_clear_cb)
        root.addLayout(hdr)

        self.stack = QStackedWidget()

        # Page 0: Clipboard List
        self.cb_list = QListWidget()
        self.cb_list.setStyleSheet("""
            QListWidget { background: transparent; border: none; outline: none; }
            QListWidget::item { background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.09); border-radius: 8px; margin-bottom: 4px; padding: 2px; }
            QScrollBar:vertical { background: transparent; width: 4px; }
            QScrollBar::handle:vertical { background: rgba(255,255,255,0.25); border-radius: 2px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        """)
        self.stack.addWidget(self.cb_list)

        # Page 1: Reusable Snippets
        sn_page = QWidget()
        sn_lay = QVBoxLayout(sn_page)
        sn_lay.setContentsMargins(0, 0, 0, 0)
        sn_lay.setSpacing(5)
        add_row = QHBoxLayout()
        add_row.setSpacing(4)
        self.sn_title_in = QLineEdit()
        self.sn_title_in.setPlaceholderText(tr("ph_sn_title"))
        self.sn_title_in.setFixedWidth(120)
        self.sn_title_in.setStyleSheet(_INPUT_GLASS)
        self.sn_text_in = QLineEdit()
        self.sn_text_in.setPlaceholderText(tr("ph_sn_text"))
        self.sn_text_in.setStyleSheet(_INPUT_GLASS)
        self.btn_add_sn = QPushButton(tr("btn_save_short"))
        self.btn_add_sn.setStyleSheet(_BTN_ACTIVE)
        self.btn_add_sn.clicked.connect(self._add_snippet)
        add_row.addWidget(self.sn_title_in)
        add_row.addWidget(self.sn_text_in, stretch=1)
        add_row.addWidget(self.btn_add_sn)
        sn_lay.addLayout(add_row)

        self.sn_list = QListWidget()
        self.sn_list.setStyleSheet(self.cb_list.styleSheet())
        sn_lay.addWidget(self.sn_list, stretch=1)
        self.stack.addWidget(sn_page)

        # Page 2: Search & Translate (9 Engines + Quick Calc)
        tr_page = QWidget()
        tr_lay = QVBoxLayout(tr_page)
        tr_lay.setContentsMargins(0, 0, 0, 0)
        tr_lay.setSpacing(6)
        q_row = QHBoxLayout()
        q_row.setSpacing(6)
        self.tr_query = QLineEdit()
        self.tr_query.setPlaceholderText(tr("ph_tr_query"))
        self.tr_query.setStyleSheet(_INPUT_GLASS)
        self.tr_engine = QComboBox()
        for ename, _ in SEARCH_ENGINES:
            self.tr_engine.addItem(ename)
        self.tr_engine.setStyleSheet(f"""
            QComboBox {{ background: rgba(255,255,255,0.09); border: 1px solid rgba(255,255,255,0.14); border-radius: 7px; color: #FFFFFF; padding: 3px 8px; font-family: {FONT_FAMILY}; font-size: 10px; }}
            QComboBox QAbstractItemView {{ background: #141720; color: #FFFFFF; selection-background-color: #0A84FF; }}
        """)
        self.btn_go = QPushButton(tr("btn_send"))
        self.btn_go.setStyleSheet(_BTN_ACTIVE)
        self.btn_go.clicked.connect(self._run_web_query)
        self.tr_query.returnPressed.connect(self._run_web_query)
        q_row.addWidget(self.tr_query, stretch=1)
        q_row.addWidget(self.tr_engine)
        q_row.addWidget(self.btn_go)
        tr_lay.addLayout(q_row)

        self.tr_hint_lbl = QLabel(tr("tr_hint"))
        self.tr_hint_lbl.setWordWrap(True)
        self.tr_hint_lbl.setStyleSheet(f"color: rgba(255,255,255,0.52); font-size: 10px; font-family: {FONT_FAMILY};")
        tr_lay.addWidget(self.tr_hint_lbl)
        tr_lay.addStretch()
        self.stack.addWidget(tr_page)

        root.addWidget(self.stack, stretch=1)
        self._switch_sub("clipboard")
        self._render_snippets()

    def apply_language(self):
        self.btn_sub_cb.setText(tr("sub_clipboard"))
        self.btn_sub_sn.setText(tr("sub_snippets"))
        self.btn_sub_tr.setText(tr("sub_translate"))
        self.search_box.setPlaceholderText(tr("ph_clip_filter"))
        self.btn_clear_cb.setText(tr("btn_clear_short"))
        self.sn_title_in.setPlaceholderText(tr("ph_sn_title"))
        self.sn_text_in.setPlaceholderText(tr("ph_sn_text"))
        self.btn_add_sn.setText(tr("btn_save_short"))
        self.tr_query.setPlaceholderText(tr("ph_tr_query"))
        self.btn_go.setText(tr("btn_send"))
        self.tr_hint_lbl.setText(tr("tr_hint"))
        self._render_clipboard()
        self._render_snippets()

    def _switch_sub(self, mode: str):
        self._submode = mode
        self.btn_sub_cb.setStyleSheet(_BTN_ACTIVE if mode == "clipboard" else _BTN_GLASS)
        self.btn_sub_sn.setStyleSheet(_BTN_ACTIVE if mode == "snippets" else _BTN_GLASS)
        self.btn_sub_tr.setStyleSheet(_BTN_ACTIVE if mode == "search" else _BTN_GLASS)
        self.search_box.setVisible(mode == "clipboard")
        self.btn_clear_cb.setVisible(mode == "clipboard")
        idx = {"clipboard": 0, "snippets": 1, "search": 2}.get(mode, 0)
        self.stack.setCurrentIndex(idx)

    def _bind_clipboard(self):
        cb = QApplication.clipboard()
        if cb:
            cb.dataChanged.connect(self._on_clipboard_changed)
            initial = (cb.text() or "").strip()
            if initial:
                self._push_clip(initial)

    def _on_clipboard_changed(self):
        if self._ignore_next_cb:
            self._ignore_next_cb = False
            return
        cb = QApplication.clipboard()
        if not cb:
            return
        txt = (cb.text() or "").strip()
        if txt:
            self._push_clip(txt)

    def _push_clip(self, txt: str):
        ts = time.strftime("%H:%M")
        existing_pin = False
        for it in list(self.history):
            if it["text"] == txt:
                existing_pin = it["pinned"]
                self.history.remove(it)
                break
        self.history.insert(0, {"text": txt, "pinned": existing_pin, "ts": ts})
        # Simpan maksimal 35 item + pertahankan seluruh item yang di-pin
        pinned = [it for it in self.history if it["pinned"]]
        unpinned = [it for it in self.history if not it["pinned"]][:30]
        self.history = pinned + [u for u in unpinned if not u["pinned"]]
        self._render_clipboard()

    def _clear_unpinned(self):
        self.history = [it for it in self.history if it["pinned"]]
        self._render_clipboard()

    def _copy_text(self, txt: str, notice_title: str = "Disalin"):
        cb = QApplication.clipboard()
        if cb:
            self._ignore_next_cb = True
            cb.setText(txt)
        self.island_notice.emit(notice_title, txt[:28])

    @staticmethod
    def _detect_smart_action(txt: str) -> tuple[str, str, str] | None:
        s = txt.strip()
        if s.startswith(("http://", "https://")) and " " not in s:
            return tr("btn_open_url"), "url", s
        if _HEX_RE.match(s):
            hx = s if s.startswith("#") else f"#{s}"
            return tr("clip_color", hx=hx.upper()), "color", hx.upper()
        if _EMAIL_RE.match(s):
            return tr("btn_send_email"), "email", f"mailto:{s}"
        return None

    def _render_clipboard(self):
        self.cb_list.clear()
        filt = self.search_box.text().strip().lower()
        shown = [
            it for it in self.history
            if (not filt) or (filt in it["text"].lower())
        ]
        # Urutkan pin di atas
        shown.sort(key=lambda x: not x["pinned"])

        if not shown:
            empty = QListWidgetItem(tr("clip_empty"))
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.cb_list.addItem(empty)
            return

        for entry in shown[:24]:
            txt = entry["text"]
            preview = txt.replace("\r", " ").replace("\n", " ")
            if len(preview) > 48:
                preview = preview[:45] + "..."
            words = len(txt.split())

            row_w = QWidget()
            rl = QHBoxLayout(row_w)
            rl.setContentsMargins(6, 4, 6, 4)
            rl.setSpacing(6)

            smart = self._detect_smart_action(txt)
            if smart and smart[1] == "color":
                sw = QLabel()
                sw.setFixedSize(14, 14)
                sw.setStyleSheet(f"background-color: {smart[2]}; border: 1px solid rgba(255,255,255,0.45); border-radius: 4px;")
                rl.addWidget(sw)

            col = QVBoxLayout()
            col.setSpacing(1)
            lbl = QLabel(preview)
            lbl.setStyleSheet(f"color: #FFFFFF; font-size: 11px; font-weight: 500; background: transparent; font-family: {FONT_FAMILY};")
            meta = QLabel(tr("clip_meta", ts=entry['ts'], chars=len(txt), words=words) + ("  •  📌" if entry["pinned"] else ""))
            meta.setStyleSheet("color: rgba(255,255,255,0.45); font-size: 9px; background: transparent;")
            col.addWidget(lbl)
            col.addWidget(meta)
            rl.addLayout(col, stretch=1)

            if smart:
                act_b = QPushButton(smart[0])
                act_b.setFixedHeight(20)
                act_b.setStyleSheet(_BTN_ACTIVE)
                if smart[1] in ("url", "email"):
                    act_b.clicked.connect(lambda checked=False, u=smart[2]: webbrowser.open(u))
                else:
                    act_b.clicked.connect(lambda checked=False, hx=smart[2]: self._copy_text(hx, tr("hud_copied")))
                rl.addWidget(act_b)

            btn_cp = QPushButton(tr("btn_copy"))
            btn_cp.setFixedHeight(20)
            btn_cp.setStyleSheet(_BTN_GLASS)
            btn_cp.clicked.connect(lambda checked=False, t=txt: self._copy_text(t))
            rl.addWidget(btn_cp)

            btn_pin = QPushButton("★" if entry["pinned"] else "☆")
            btn_pin.setFixedSize(22, 20)
            btn_pin.setStyleSheet(_BTN_ACTIVE if entry["pinned"] else _BTN_GLASS)
            btn_pin.clicked.connect(lambda checked=False, e=entry: self._toggle_pin_entry(e))
            rl.addWidget(btn_pin)

            item = QListWidgetItem()
            item.setSizeHint(row_w.sizeHint())
            self.cb_list.addItem(item)
            self.cb_list.setItemWidget(item, row_w)

    def _toggle_pin_entry(self, entry: dict):
        entry["pinned"] = not entry["pinned"]
        self._render_clipboard()

    def _add_snippet(self):
        title = self.sn_title_in.text().strip() or "Snippet"
        txt = self.sn_text_in.text().strip()
        if not txt:
            return
        self.snippets.append({"title": title, "text": txt})
        self.sn_title_in.clear()
        self.sn_text_in.clear()
        self._render_snippets()
        self.snippets_changed.emit(self.snippets)

    def _render_snippets(self):
        self.sn_list.clear()
        for idx, sn in enumerate(self.snippets):
            row_w = QWidget()
            rl = QHBoxLayout(row_w)
            rl.setContentsMargins(6, 4, 6, 4)
            rl.setSpacing(6)

            t_lbl = QLabel(sn.get("title", "Snippet"))
            t_lbl.setFixedWidth(105)
            t_lbl.setStyleSheet(f"color: #38BDF8; font-size: 11px; font-weight: 700; font-family: {FONT_FAMILY};")
            txt = sn.get("text", "")
            p_lbl = QLabel(txt if len(txt) <= 36 else txt[:33] + "...")
            p_lbl.setStyleSheet(f"color: rgba(255,255,255,0.85); font-size: 10px; font-family: {FONT_FAMILY};")
            rl.addWidget(t_lbl)
            rl.addWidget(p_lbl, stretch=1)

            b_use = QPushButton(tr("btn_copy"))
            b_use.setFixedHeight(20)
            b_use.setStyleSheet(_BTN_GLASS)
            b_use.clicked.connect(lambda checked=False, t=txt: self._copy_text(t, tr("hud_copied")))
            b_del = QPushButton("✕")
            b_del.setFixedSize(22, 20)
            b_del.setStyleSheet(_BTN_GLASS)
            b_del.clicked.connect(lambda checked=False, i=idx: self._del_snippet(i))
            rl.addWidget(b_use)
            rl.addWidget(b_del)

            item = QListWidgetItem()
            item.setSizeHint(row_w.sizeHint())
            self.sn_list.addItem(item)
            self.sn_list.setItemWidget(item, row_w)

    def _del_snippet(self, idx: int):
        if 0 <= idx < len(self.snippets):
            self.snippets.pop(idx)
            self._render_snippets()
            self.snippets_changed.emit(self.snippets)

    def _run_web_query(self):
        q = self.tr_query.text().strip()
        if not q:
            return
        idx = self.tr_engine.currentIndex()
        _, base_url = SEARCH_ENGINES[max(0, min(idx, len(SEARCH_ENGINES) - 1))]
        webbrowser.open(base_url + urllib.parse.quote_plus(q))


# =============================================================================
# 3. Focus Tab: Drift-Free Pomodoro, Stopwatch (+ Mascots), Notes, Reminders
# =============================================================================

class FocusProductivityWidget(QWidget):
    """
    Pusat Produktivitas Notchy:
    - Drift-free Pomodoro Timer (25m / 15m / 5m) & Count-Up Stopwatch (time.monotonic).
    - Timer Mascots di pill atas ('orb', 'cat', 'rocket', 'spark').
    - Sakelar instan Keep Awake (Caffeine), Mic Mute (eCapture), Mode Fokus (DND), & Teleprompter!
    - Catatan Cepat (Quick Notes) & Pengingat (Reminders Checklist) tersimpan otomatis.
    """

    timer_state_changed = pyqtSignal(str)  # text like "24:59" or ""
    keep_awake_toggled = pyqtSignal(bool)
    mic_mute_toggled = pyqtSignal()
    dnd_toggled = pyqtSignal(bool)
    teleprompter_requested = pyqtSignal(str)
    mascot_changed = pyqtSignal(str)
    notes_changed = pyqtSignal(str)
    reminders_changed = pyqtSignal(list)

    def __init__(
        self,
        initial_notes: str = "",
        initial_reminders: list | None = None,
        initial_mascot: str = "orb",
        parent=None,
    ):
        super().__init__(parent)
        self.mode = "pomodoro"  # 'pomodoro' | 'stopwatch'
        self.running = False
        self.pomo_total_sec = 25 * 60.0
        self.pomo_remaining = 25 * 60.0
        self.sw_elapsed = 0.0
        self._last_mono = 0.0
        self.keep_awake = False
        self.mic_muted = False
        self.dnd_active = False
        self.reminders: list[dict] = list(initial_reminders or [])

        self.tick_timer = QTimer(self)
        self.tick_timer.setInterval(250)
        self.tick_timer.timeout.connect(self._on_tick)

        self._init_ui(initial_notes, initial_mascot)

    def _init_ui(self, initial_notes: str, initial_mascot: str):
        root = QHBoxLayout(self)
        root.setContentsMargins(4, 2, 4, 2)
        root.setSpacing(10)

        # Kolom Kiri: Timer + Mascot + Toggles Cepat
        left = QVBoxLayout()
        left.setSpacing(6)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(4)
        self.b_pomo = QPushButton(tr("mode_pomodoro"))
        self.b_sw = QPushButton(tr("mode_stopwatch"))
        for b, m in ((self.b_pomo, "pomodoro"), (self.b_sw, "stopwatch")):
            b.setFixedHeight(20)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.clicked.connect(lambda checked=False, md=m: self._set_mode(md))
            mode_row.addWidget(b)

        self.cmb_mascot = QComboBox()
        for key, tr_k in (("orb", "mascot_orb"), ("cat", "mascot_cat"), ("rocket", "mascot_rocket"), ("spark", "mascot_spark")):
            self.cmb_mascot.addItem(tr(tr_k), key)
        idx = self.cmb_mascot.findData(initial_mascot)
        if idx >= 0:
            self.cmb_mascot.setCurrentIndex(idx)
        self.cmb_mascot.setFixedHeight(20)
        self.cmb_mascot.setStyleSheet(f"QComboBox {{ background: rgba(255,255,255,0.08); color: #FFF; border: 1px solid rgba(255,255,255,0.12); border-radius: 6px; padding: 0 6px; font-size: 9px; font-family: {FONT_FAMILY}; }} QComboBox QAbstractItemView {{ background: #141720; color: #FFF; }}")
        self.cmb_mascot.currentIndexChanged.connect(lambda _: self.mascot_changed.emit(self.cmb_mascot.currentData()))
        mode_row.addWidget(self.cmb_mascot)
        left.addLayout(mode_row)

        self.lbl_clock = QLabel("25:00")
        self.lbl_clock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_clock.setFont(QFont(UI_FONT, 22, QFont.Weight.Bold))
        self.lbl_clock.setStyleSheet(f"color: #FFFFFF; font-family: {FONT_FAMILY}; padding: 2px;")
        left.addWidget(self.lbl_clock)

        ctl_row = QHBoxLayout()
        ctl_row.setSpacing(5)
        self.b_start = QPushButton(tr("btn_start"))
        self.b_start.setStyleSheet(_BTN_ACTIVE)
        self.b_start.setFixedHeight(22)
        self.b_start.clicked.connect(self.toggle_timer)
        self.b_reset = QPushButton(tr("btn_reset"))
        self.b_reset.setStyleSheet(_BTN_GLASS)
        self.b_reset.setFixedHeight(22)
        self.b_reset.clicked.connect(self.reset_timer)
        self.b_15 = QPushButton("15m")
        self.b_15.setStyleSheet(_BTN_GLASS)
        self.b_15.setFixedHeight(22)
        self.b_15.clicked.connect(lambda: self._set_pomo_mins(15))
        self.b_25 = QPushButton("25m")
        self.b_25.setStyleSheet(_BTN_GLASS)
        self.b_25.setFixedHeight(22)
        self.b_25.clicked.connect(lambda: self._set_pomo_mins(25))
        for b in (self.b_start, self.b_reset, self.b_15, self.b_25):
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            ctl_row.addWidget(b)
        left.addLayout(ctl_row)

        # Quick System Toggles (Keep Awake, Mic Mute, DND Focus, Teleprompter)
        t_row = QHBoxLayout()
        t_row.setSpacing(5)
        self.b_caffeine = QPushButton(tr("btn_keep_awake"))
        self.b_caffeine.setCheckable(True)
        self.b_caffeine.setFixedHeight(24)
        self.b_caffeine.setStyleSheet(_BTN_GLASS)
        self.b_caffeine.clicked.connect(self._on_caffeine)

        self.b_mic = QPushButton(tr("btn_mic_active"))
        self.b_mic.setCheckable(True)
        self.b_mic.setFixedHeight(24)
        self.b_mic.setStyleSheet(_BTN_GLASS)
        self.b_mic.clicked.connect(lambda: self.mic_mute_toggled.emit())

        self.b_dnd = QPushButton(tr("btn_dnd"))
        self.b_dnd.setCheckable(True)
        self.b_dnd.setFixedHeight(24)
        self.b_dnd.setStyleSheet(_BTN_GLASS)
        self.b_dnd.clicked.connect(self._on_dnd)

        self.b_tele = QPushButton(tr("btn_tele"))
        self.b_tele.setFixedHeight(24)
        self.b_tele.setStyleSheet(_BTN_GLASS)
        self.b_tele.clicked.connect(lambda: self.teleprompter_requested.emit(self.notes_edit.toPlainText()))

        for b in (self.b_caffeine, self.b_mic, self.b_dnd, self.b_tele):
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            t_row.addWidget(b)
        left.addLayout(t_row)

        root.addLayout(left, stretch=5)

        div = QFrame()
        div.setFixedWidth(1)
        div.setStyleSheet("background-color: rgba(255,255,255,0.12);")
        root.addWidget(div)

        # Kolom Kanan: Quick Notes & Reminders Tabs
        right = QVBoxLayout()
        right.setSpacing(5)
        rn_hdr = QHBoxLayout()
        self.b_notes_tab = QPushButton(tr("tab_notes"))
        self.b_rem_tab = QPushButton(tr("tab_reminders"))
        for b, idx in ((self.b_notes_tab, 0), (self.b_rem_tab, 1)):
            b.setFixedHeight(20)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.clicked.connect(lambda checked=False, i=idx: self._switch_right_tab(i))
            rn_hdr.addWidget(b)
        right.addLayout(rn_hdr)

        self.r_stack = QStackedWidget()
        self.notes_edit = QTextEdit()
        self.notes_edit.setPlaceholderText(tr("ph_notes"))
        self.notes_edit.setPlainText(initial_notes)
        self.notes_edit.setStyleSheet(_INPUT_GLASS)
        self.notes_edit.textChanged.connect(lambda: self.notes_changed.emit(self.notes_edit.toPlainText()))
        self.r_stack.addWidget(self.notes_edit)

        rem_w = QWidget()
        rem_l = QVBoxLayout(rem_w)
        rem_l.setContentsMargins(0, 0, 0, 0)
        rem_l.setSpacing(4)
        r_in_row = QHBoxLayout()
        self.rem_input = QLineEdit()
        self.rem_input.setPlaceholderText(tr("ph_reminder"))
        self.rem_input.setStyleSheet(_INPUT_GLASS)
        self.rem_input.returnPressed.connect(self._add_reminder)
        r_in_row.addWidget(self.rem_input)
        rem_l.addLayout(r_in_row)

        self.rem_list = QListWidget()
        self.rem_list.setStyleSheet("""
            QListWidget { background: transparent; border: none; outline: none; }
            QListWidget::item { color: #FFF; padding: 2px; }
        """)
        rem_l.addWidget(self.rem_list, stretch=1)
        self.r_stack.addWidget(rem_w)

        right.addWidget(self.r_stack, stretch=1)
        root.addLayout(right, stretch=5)

        self._set_mode("pomodoro")
        self._switch_right_tab(0)
        self._render_reminders()

    def apply_language(self):
        self.b_pomo.setText(tr("mode_pomodoro"))
        self.b_sw.setText(tr("mode_stopwatch"))
        self.b_start.setText(tr("btn_pause") if self.running else tr("btn_start"))
        self.b_reset.setText(tr("btn_reset"))
        self.b_caffeine.setText(tr("btn_keep_awake"))
        self.b_mic.setText(tr("btn_mic_muted") if self.mic_muted else tr("btn_mic_active"))
        self.b_dnd.setText(tr("btn_dnd"))
        self.b_tele.setText(tr("btn_tele"))
        self.b_notes_tab.setText(tr("tab_notes"))
        self.b_rem_tab.setText(tr("tab_reminders"))
        self.notes_edit.setPlaceholderText(tr("ph_notes"))
        self.rem_input.setPlaceholderText(tr("ph_reminder"))
        mascot_keys = ("mascot_orb", "mascot_cat", "mascot_rocket", "mascot_spark")
        for i, mk in enumerate(mascot_keys):
            if i < self.cmb_mascot.count():
                self.cmb_mascot.setItemText(i, tr(mk))

    def _switch_right_tab(self, idx: int):
        self.r_stack.setCurrentIndex(idx)
        self.b_notes_tab.setStyleSheet(_BTN_ACTIVE if idx == 0 else _BTN_GLASS)
        self.b_rem_tab.setStyleSheet(_BTN_ACTIVE if idx == 1 else _BTN_GLASS)

    def _set_mode(self, mode: str):
        self.mode = mode
        self.running = False
        self.tick_timer.stop()
        self.b_pomo.setStyleSheet(_BTN_ACTIVE if mode == "pomodoro" else _BTN_GLASS)
        self.b_sw.setStyleSheet(_BTN_ACTIVE if mode == "stopwatch" else _BTN_GLASS)
        self.b_15.setVisible(mode == "pomodoro")
        self.b_25.setVisible(mode == "pomodoro")
        self._refresh_clock_label()

    def _set_pomo_mins(self, mins: int):
        self.running = False
        self.tick_timer.stop()
        self.pomo_total_sec = mins * 60.0
        self.pomo_remaining = self.pomo_total_sec
        self.b_start.setText(tr("btn_start"))
        self._refresh_clock_label()
        self.timer_state_changed.emit("")

    def toggle_timer(self):
        if self.running:
            self.running = False
            self.tick_timer.stop()
            self.b_start.setText(tr("btn_resume"))
        else:
            self.running = True
            self._last_mono = time.monotonic()
            self.tick_timer.start()
            self.b_start.setText(tr("btn_pause"))
            self._refresh_clock_label()

    def reset_timer(self):
        self.running = False
        self.tick_timer.stop()
        self.pomo_remaining = self.pomo_total_sec
        self.sw_elapsed = 0.0
        self.b_start.setText(tr("btn_start"))
        self._refresh_clock_label()
        self.timer_state_changed.emit("")

    def _on_tick(self):
        now = time.monotonic()
        dt = max(0.0, now - self._last_mono)
        self._last_mono = now
        if self.mode == "pomodoro":
            self.pomo_remaining = max(0.0, self.pomo_remaining - dt)
            if self.pomo_remaining <= 0.0:
                self.running = False
                self.tick_timer.stop()
                self.b_start.setText(tr("btn_start"))
                self.timer_state_changed.emit("SELESAI!")
                self._refresh_clock_label()
                return
        else:
            self.sw_elapsed += dt
        txt = self._refresh_clock_label()
        self.timer_state_changed.emit(txt)

    def _refresh_clock_label(self) -> str:
        secs = int(round(self.pomo_remaining if self.mode == "pomodoro" else self.sw_elapsed))
        txt = f"{secs // 60:02d}:{secs % 60:02d}"
        self.lbl_clock.setText(txt)
        return txt

    def _on_caffeine(self, checked: bool):
        self.keep_awake = checked
        self.b_caffeine.setStyleSheet(_BTN_ACTIVE if checked else _BTN_GLASS)
        self.keep_awake_toggled.emit(checked)

    def set_mic_muted_ui(self, muted: bool):
        self.mic_muted = muted
        self.b_mic.setChecked(muted)
        self.b_mic.setText(tr("btn_mic_muted") if muted else tr("btn_mic_active"))
        self.b_mic.setStyleSheet(_BTN_ACTIVE if muted else _BTN_GLASS)

    def _on_dnd(self, checked: bool):
        self.dnd_active = checked
        self.b_dnd.setStyleSheet(_BTN_ACTIVE if checked else _BTN_GLASS)
        self.dnd_toggled.emit(checked)

    def _add_reminder(self):
        t = self.rem_input.text().strip()
        if not t:
            return
        self.reminders.append({"text": t, "done": False})
        self.rem_input.clear()
        self._render_reminders()
        self.reminders_changed.emit(self.reminders)

    def _render_reminders(self):
        self.rem_list.clear()
        for idx, r in enumerate(self.reminders):
            rw = QWidget()
            rl = QHBoxLayout(rw)
            rl.setContentsMargins(2, 1, 2, 1)
            chk = QCheckBox(r.get("text", ""))
            chk.setChecked(bool(r.get("done", False)))
            chk.setStyleSheet(f"color: {'rgba(255,255,255,0.42)' if r.get('done') else '#FFFFFF'}; font-size: 10px; font-family: {FONT_FAMILY};")
            chk.toggled.connect(lambda v, i=idx: self._toggle_rem(i, v))
            b_del = QPushButton("✕")
            b_del.setFixedSize(18, 18)
            b_del.setStyleSheet(_BTN_GLASS)
            b_del.clicked.connect(lambda checked=False, i=idx: self._del_rem(i))
            rl.addWidget(chk, stretch=1)
            rl.addWidget(b_del)
            it = QListWidgetItem()
            it.setSizeHint(rw.sizeHint())
            self.rem_list.addItem(it)
            self.rem_list.setItemWidget(it, rw)

    def _toggle_rem(self, idx: int, val: bool):
        if 0 <= idx < len(self.reminders):
            self.reminders[idx]["done"] = val
            self._render_reminders()
            self.reminders_changed.emit(self.reminders)

    def _del_rem(self, idx: int):
        if 0 <= idx < len(self.reminders):
            self.reminders.pop(idx)
            self._render_reminders()
            self.reminders_changed.emit(self.reminders)


# =============================================================================
# 4. Terminal Tertanam (Notch Terminal) & AI Usage / Window Snap / Launcher
# =============================================================================

class NotchTerminalWidget(QWidget):
    """Terminal PowerShell persisten di dalam Notch — pindah tab tidak mematikan shell."""

    back_requested = pyqtSignal()
    popout_requested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._on_output)

        root = QVBoxLayout(self)
        root.setContentsMargins(4, 2, 4, 2)
        root.setSpacing(5)

        hdr = QHBoxLayout()
        self.btn_back = QPushButton(tr("btn_back_tools"))
        self.btn_back.setFixedHeight(20)
        self.btn_back.setStyleSheet(_BTN_GLASS)
        self.btn_back.clicked.connect(self.back_requested.emit)
        hdr.addWidget(self.btn_back)

        self.lbl_term_title = QLabel(tr("term_title"))
        self.lbl_term_title.setStyleSheet(f"color: #34D399; font-size: 10px; font-weight: 700; font-family: {FONT_FAMILY};")
        hdr.addWidget(self.lbl_term_title)
        hdr.addStretch()

        self.btn_popout = QPushButton(tr("term_popout"))
        self.btn_popout.setFixedHeight(20)
        self.btn_popout.setStyleSheet(_BTN_GLASS)
        self.btn_popout.clicked.connect(lambda: self.popout_requested.emit(os.getcwd()))
        hdr.addWidget(self.btn_popout)

        self.btn_clr = QPushButton(tr("btn_clear"))
        self.btn_clr.setFixedHeight(20)
        self.btn_clr.setStyleSheet(_BTN_GLASS)
        self.btn_clr.clicked.connect(lambda: self.out_box.clear())
        hdr.addWidget(self.btn_clr)
        root.addLayout(hdr)

        self.out_box = QTextEdit()
        self.out_box.setReadOnly(True)
        self.out_box.setStyleSheet("background: rgba(0,0,0,0.65); color: #E2E8F0; border: 1px solid rgba(255,255,255,0.12); border-radius: 8px; font-family: Consolas, monospace; font-size: 10px; padding: 4px;")
        root.addWidget(self.out_box, stretch=1)

        in_row = QHBoxLayout()
        self.cmd_in = QLineEdit()
        self.cmd_in.setPlaceholderText(tr("ph_term_cmd"))
        self.cmd_in.setStyleSheet("background: rgba(255,255,255,0.08); color: #FFFFFF; border: 1px solid rgba(255,255,255,0.14); border-radius: 7px; font-family: Consolas, monospace; font-size: 10px; padding: 3px 8px;")
        self.cmd_in.returnPressed.connect(self._send_cmd)
        in_row.addWidget(self.cmd_in)
        root.addLayout(in_row)

    def apply_language(self):
        self.btn_back.setText(tr("btn_back_tools"))
        self.lbl_term_title.setText(tr("term_title"))
        self.btn_popout.setText(tr("term_popout"))
        self.btn_clr.setText(tr("btn_clear"))
        self.cmd_in.setPlaceholderText(tr("ph_term_cmd"))

    def apply_terminal_theme(self, preset_key: str):
        preset = TERMINAL_THEMES.get(preset_key, TERMINAL_THEMES["macos_dark"])
        bg = preset["bg"]
        fg = preset["fg"]
        acc = preset["accent"]
        self.lbl_term_title.setStyleSheet(f"color: {acc}; font-size: 10px; font-weight: 700; font-family: {FONT_FAMILY};")
        self.out_box.setStyleSheet(
            f"background: {bg}; color: {fg}; border: 1px solid rgba(255,255,255,0.14); "
            f"border-radius: 8px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px; padding: 5px;"
        )
        self.cmd_in.setStyleSheet(
            f"background: rgba(255,255,255,0.08); color: {fg}; border: 1px solid {acc}; "
            f"border-radius: 7px; font-family: 'Cascadia Mono', Consolas, monospace; font-size: 10px; padding: 3px 8px;"
        )

    def ensure_started(self):
        if self.proc.state() == QProcess.ProcessState.NotRunning:
            shell = "powershell.exe" if IS_WINDOWS else "/bin/bash"
            args = ["-NoLogo"] if IS_WINDOWS else []
            self.proc.start(shell, args)

    def _on_output(self):
        data = bytes(self.proc.readAllStandardOutput()).decode("utf-8", errors="replace")
        if data:
            self.out_box.insertPlainText(data)
            sb = self.out_box.verticalScrollBar()
            sb.setValue(sb.maximum())

    def _send_cmd(self):
        txt = self.cmd_in.text()
        if not txt.strip():
            return
        self.ensure_started()
        self.cmd_in.clear()
        self.proc.write((txt + "\r\n").encode("utf-8"))

    def cleanup(self):
        if self.proc.state() != QProcess.ProcessState.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(400)


class NotchToolsSubpanel(QWidget):
    """Sub-panel canggih di Tab Alat: Window Snapping, Camera Mirror, Clean Lock, Terminal, AI Usage."""

    snap_requested = pyqtSignal(str)
    camera_requested = pyqtSignal()
    clean_lock_requested = pyqtSignal()
    terminal_requested = pyqtSignal()
    eyedropper_requested = pyqtSignal()
    palette_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)

        # Row 1: Network + Weather + AI Usage badge
        info_row = QHBoxLayout()
        info_row.setSpacing(6)
        self.net_pill = QLabel("↓ 0 KB/s  ↑ 0 KB/s")
        self.net_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.net_pill.setFixedHeight(22)
        self.net_pill.setStyleSheet(f"background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.11); border-radius: 7px; color: #34D399; font-size: 9px; font-weight: 700; font-family: {FONT_FAMILY}; padding: 0 6px;")

        self.weather_pill = QLabel(tr("weather_local"))
        self.weather_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.weather_pill.setFixedHeight(22)
        self.weather_pill.setStyleSheet(f"background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.11); border-radius: 7px; color: #FBBF24; font-size: 9px; font-weight: 700; font-family: {FONT_FAMILY}; padding: 0 6px;")

        self.ai_pill = QLabel(tr("ai_local"))
        self.ai_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ai_pill.setFixedHeight(22)
        self.ai_pill.setStyleSheet(f"background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.11); border-radius: 7px; color: #A78BFA; font-size: 9px; font-weight: 700; font-family: {FONT_FAMILY}; padding: 0 6px;")

        info_row.addWidget(self.net_pill, stretch=1)
        info_row.addWidget(self.weather_pill, stretch=1)
        info_row.addWidget(self.ai_pill, stretch=1)
        root.addLayout(info_row)

        snap_row = QHBoxLayout()
        snap_row.setSpacing(4)
        self.snap_lbl = QLabel(tr("snap_lbl"))
        self.snap_lbl.setStyleSheet("color: rgba(255,255,255,0.52); font-size: 9px; font-weight: 600;")
        snap_row.addWidget(self.snap_lbl)
        self._snap_btns: list[tuple[QPushButton, str]] = []
        for key, zone in (("snap_left", "left"), ("snap_right", "right"), ("snap_top", "top"), ("snap_center", "center"), ("snap_max", "maximize")):
            b = QPushButton(tr(key))
            b.setFixedHeight(22)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.setStyleSheet(_BTN_GLASS)
            b.clicked.connect(lambda checked=False, z=zone: self.snap_requested.emit(z))
            snap_row.addWidget(b, stretch=1)
            self._snap_btns.append((b, key))
        root.addLayout(snap_row)

        util_row = QHBoxLayout()
        util_row.setSpacing(5)
        self._util_btns: list[tuple[QPushButton, str]] = []
        for key, sig in (
            ("tool_camera", self.camera_requested),
            ("tool_clean", self.clean_lock_requested),
            ("tool_terminal", self.terminal_requested),
            ("tool_palette", self.palette_requested),
        ):
            b = QPushButton(tr(key))
            b.setFixedHeight(24)
            b.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            b.setStyleSheet(_BTN_GLASS)
            b.clicked.connect(sig.emit)
            util_row.addWidget(b, stretch=1)
            self._util_btns.append((b, key))
        root.addLayout(util_row)

    def apply_language(self):
        self.snap_lbl.setText(tr("snap_lbl"))
        if self.ai_pill.text() in ("AI: Lokal", "AI: Local", "AI: ローカル"):
            self.ai_pill.setText(tr("ai_local"))
        for b, key in self._snap_btns:
            b.setText(tr(key))
        for b, key in self._util_btns:
            b.setText(tr(key))

    def refresh_ai_badge(self):
        """Instant 0ms cache read — os.walk hanya berjalan di background daemon thread!"""
        items = get_cached_ai_usage()
        if not items:
            self.ai_pill.setText("AI: Ready")
            return
        total_sess = sum(it["sessions_24h"] for it in items)
        tip = "\n".join(f"{it['name']}: {it['sessions_24h']} log ({it['kb_24h']} KB)" for it in items)
        self.ai_pill.setText(f"AI: {items[0]['name'].split()[0]} ({total_sess})")
        self.ai_pill.setToolTip(tip)


# =============================================================================
# 5. Standalone Floating Overlays & Notchy Popups
# =============================================================================

class CameraMirrorPopup(QWidget):
    """Cermin Kamera (Webcam Mirror) langsung di bawah Notch menggunakan PyQt6.QtMultimedia."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(310, 224)
        self._camera = None
        self._session = None

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        card = QFrame()
        card.setStyleSheet("QFrame { background: #0B0D14; border: 1px solid rgba(255,255,255,0.18); border-radius: 16px; }")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        self.lbl_status = QLabel(tr("cam_title"))
        self.lbl_status.setStyleSheet(f"color: #FFFFFF; font-size: 11px; font-weight: 700; font-family: {FONT_FAMILY}; border: none;")
        self.b_close = QPushButton(tr("btn_close"))
        self.b_close.setFixedHeight(20)
        self.b_close.setStyleSheet(_BTN_GLASS)
        self.b_close.clicked.connect(self.stop_and_hide)
        hdr.addWidget(self.lbl_status)
        hdr.addStretch()
        hdr.addWidget(self.b_close)
        lay.addLayout(hdr)

        self.video_container = QWidget()
        self.video_lay = QVBoxLayout(self.video_container)
        self.video_lay.setContentsMargins(0, 0, 0, 0)
        self.fallback_lbl = QLabel(tr("cam_checking"))
        self.fallback_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.fallback_lbl.setWordWrap(True)
        self.fallback_lbl.setStyleSheet("color: rgba(255,255,255,0.65); font-size: 11px; border: none;")
        self.video_lay.addWidget(self.fallback_lbl)
        lay.addWidget(self.video_container, stretch=1)
        root.addWidget(card)

    def toggle_at_screen(self, screen):
        if self.isVisible():
            self.stop_and_hide()
            return
        if screen:
            g = screen.geometry()
            self.move(g.x() + (g.width() - self.width()) // 2, g.y() + 42)
        self.show()
        self.raise_()
        self._start_camera()

    def _start_camera(self):
        try:
            from PyQt6.QtMultimedia import QMediaDevices, QCamera, QMediaCaptureSession
            from PyQt6.QtMultimediaWidgets import QVideoWidget

            cams = QMediaDevices.videoInputs()
            if not cams:
                self.fallback_lbl.show()
                self.fallback_lbl.setText(tr("cam_none"))
                return
            self.fallback_lbl.hide()
            vw = QVideoWidget(self.video_container)
            while self.video_lay.count():
                it = self.video_lay.takeAt(0)
                if it.widget() and it.widget() is not self.fallback_lbl:
                    it.widget().deleteLater()
            self.video_lay.addWidget(vw)

            self._camera = QCamera(cams[0], self)
            self._session = QMediaCaptureSession(self)
            self._session.setCamera(self._camera)
            self._session.setVideoOutput(vw)
            self._camera.start()
            self.lbl_status.setText(cams[0].description()[:24])
        except Exception as e:
            self.fallback_lbl.show()
            self.fallback_lbl.setText(tr("cam_busy", err=e))

    def apply_language(self):
        self.b_close.setText(tr("btn_close"))
        if not self._camera:
            self.lbl_status.setText(tr("cam_title"))
            if "webcam" in self.fallback_lbl.text().lower() or "カメラ" in self.fallback_lbl.text():
                self.fallback_lbl.setText(tr("cam_checking"))

    def stop_and_hide(self):
        try:
            if self._camera:
                self._camera.stop()
                self._camera.deleteLater()
                self._camera = None
            if self._session:
                self._session.deleteLater()
                self._session = None
        except Exception:
            pass
        self.hide()


class TeleprompterPopup(QWidget):
    """Zoom Teleprompter (Cuely style) melayang tepat di bawah kamera agar kontak mata selalu pas!"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(460, 146)
        self._scrolling = False
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setInterval(45)
        self._scroll_timer.timeout.connect(self._step_scroll)

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        card = QFrame()
        card.setStyleSheet("QFrame { background: rgba(12, 14, 20, 240); border: 1px solid rgba(255,255,255,0.18); border-radius: 16px; }")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(6)

        hdr = QHBoxLayout()
        hdr.setSpacing(6)
        self.b_play = QPushButton(tr("tele_play"))
        self.b_play.setFixedHeight(20)
        self.b_play.setStyleSheet(_BTN_ACTIVE)
        self.b_play.clicked.connect(self._toggle_play)

        self.spd = QSlider(Qt.Orientation.Horizontal)
        self.spd.setRange(1, 5)
        self.spd.setValue(2)
        self.spd.setFixedWidth(72)

        self.b_close = QPushButton(tr("btn_close"))
        self.b_close.setFixedHeight(20)
        self.b_close.setStyleSheet(_BTN_GLASS)
        self.b_close.clicked.connect(lambda: (self._scroll_timer.stop(), self.hide()))

        self.lbl_speed = QLabel(tr("tele_speed"))
        hdr.addWidget(self.b_play)
        hdr.addWidget(self.lbl_speed)
        hdr.addWidget(self.spd)
        hdr.addStretch()
        hdr.addWidget(self.b_close)
        lay.addLayout(hdr)

        self.script_box = QTextEdit()
        self.script_box.setStyleSheet(f"background: transparent; border: none; color: #FFFFFF; font-family: {FONT_FAMILY}; font-size: 15px; font-weight: 600;")
        lay.addWidget(self.script_box, stretch=1)
        root.addWidget(card)

    def apply_language(self):
        self.b_play.setText(tr("tele_pause") if self._scrolling else tr("tele_play"))
        self.lbl_speed.setText(tr("tele_speed"))
        self.b_close.setText(tr("btn_close"))

    def show_script(self, text: str, screen):
        default_msg = tr("tele_default")
        self.script_box.setPlainText(text.strip() or default_msg)
        if screen:
            g = screen.geometry()
            self.move(g.x() + (g.width() - self.width()) // 2, g.y() + 40)
        self.show()
        self.raise_()

    def _toggle_play(self):
        self._scrolling = not self._scrolling
        if self._scrolling:
            self._scroll_timer.start()
            self.b_play.setText(tr("tele_pause"))
        else:
            self._scroll_timer.stop()
            self.b_play.setText(tr("tele_play"))

    def _step_scroll(self):
        sb = self.script_box.verticalScrollBar()
        sb.setValue(sb.value() + self.spd.value())
        if sb.value() >= sb.maximum():
            self._scrolling = False
            self._scroll_timer.stop()
            self.b_play.setText(tr("tele_play"))


class ColorEyedropperOverlay(QWidget):
    """Pemilih Warna (Color Eyedropper) layar penuh dengan kaca pembesar piksel -> salin kode Hex."""

    color_picked = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setMouseTracking(True)
        self.setCursor(QCursor(Qt.CursorShape.CrossCursor))
        self._shot = QPixmap()
        self._img = None
        self._cur_pos = QPoint(0, 0)
        self._cur_hex = "#FFFFFF"

    def start_capture(self, screen):
        scr = screen or QGuiApplication.primaryScreen()
        if not scr:
            return
        self._shot = scr.grabWindow(0)
        self._img = self._shot.toImage()
        self.setGeometry(scr.geometry())
        self.show()
        self.raise_()
        self.activateWindow()

    def mouseMoveEvent(self, event):
        self._cur_pos = event.pos()
        if self._img is not None:
            dpr = self._shot.devicePixelRatio() or 1.0
            px = max(0, min(self._img.width() - 1, int(self._cur_pos.x() * dpr)))
            py = max(0, min(self._img.height() - 1, int(self._cur_pos.y() * dpr)))
            c = self._img.pixelColor(px, py)
            self._cur_hex = c.name().upper()
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.hide()
            cb = QApplication.clipboard()
            if cb:
                cb.setText(self._cur_hex)
            self.color_picked.emit(self._cur_hex)
            return
        self.hide()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()

    def paintEvent(self, event):
        p = QPainter(self)
        if not self._shot.isNull():
            p.drawPixmap(0, 0, self.width(), self.height(), self._shot)
        # Gambar loupe ring + label hex dekat kursor
        x, y = self._cur_pos.x(), self._cur_pos.y()
        lx = min(self.width() - 120, x + 18)
        ly = min(self.height() - 46, y + 18)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(16, 18, 26, 235))
        p.setPen(QPen(QColor(255, 255, 255, 160), 1.5))
        p.drawRoundedRect(QRectF(lx, ly, 108, 32), 9, 9)
        p.setBrush(QColor(self._cur_hex))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(lx + 7, ly + 7, 18, 18), 5, 5)
        p.setPen(QColor(255, 255, 255))
        p.setFont(QFont("Consolas", 10, QFont.Weight.Bold))
        p.drawText(QRectF(lx + 30, ly, 74, 32), Qt.AlignmentFlag.AlignVCenter, self._cur_hex)


class ScreenCaptureOverlay(QWidget):
    """Tangkapan Layar area cepat -> auto-simpan PNG ke Desktop/Pictures, salin clipboard, & taruh ke Shelf."""

    captured_file = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setCursor(QCursor(Qt.CursorShape.CrossCursor))
        self._shot = QPixmap()
        self._start_pt: QPoint | None = None
        self._end_pt: QPoint | None = None

    def start_capture(self, screen):
        scr = screen or QGuiApplication.primaryScreen()
        if not scr:
            return
        self._shot = scr.grabWindow(0)
        self._start_pt = None
        self._end_pt = None
        self.setGeometry(scr.geometry())
        self.show()
        self.raise_()
        self.activateWindow()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._start_pt = event.pos()
            self._end_pt = event.pos()
            self.update()
        elif event.button() == Qt.MouseButton.RightButton:
            self.hide()

    def mouseMoveEvent(self, event):
        if self._start_pt is not None:
            self._end_pt = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._start_pt is not None:
            r = QRect(self._start_pt, self._end_pt or self._start_pt).normalized()
            self.hide()
            if r.width() < 10 or r.height() < 10:
                return
            dpr = self._shot.devicePixelRatio() or 1.0
            phys_r = QRect(int(r.x() * dpr), int(r.y() * dpr), int(r.width() * dpr), int(r.height() * dpr))
            cropped = self._shot.copy(phys_r)
            out_dir = os.path.expanduser(r"~\Pictures\GedsNDCaptures")
            os.makedirs(out_dir, exist_ok=True)
            out_path = os.path.join(out_dir, f"Capture_{time.strftime('%Y%m%d_%H%M%S')}.png")
            cropped.save(out_path, "PNG")
            cb = QApplication.clipboard()
            if cb:
                cb.setPixmap(cropped)
            self.captured_file.emit(out_path)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()

    def paintEvent(self, event):
        p = QPainter(self)
        if not self._shot.isNull():
            p.drawPixmap(0, 0, self.width(), self.height(), self._shot)
        p.fillRect(self.rect(), QColor(0, 0, 0, 105))
        if self._start_pt and self._end_pt:
            r = QRect(self._start_pt, self._end_pt).normalized()
            if r.width() > 2 and r.height() > 2:
                dpr = self._shot.devicePixelRatio() or 1.0
                src = QRect(int(r.x() * dpr), int(r.y() * dpr), int(r.width() * dpr), int(r.height() * dpr))
                p.drawPixmap(r, self._shot, src)
                p.setPen(QPen(QColor(56, 189, 248), 2.0))
                p.drawRect(r)


class PinnedCaptureCard(QWidget):
    """Kartu tangkapan layar mengambang Always-On-Top yang bisa diseret ke mana saja."""

    def __init__(self, image_path: str, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self._drag_off: QPoint | None = None

        pix = QPixmap(image_path)
        scaled = pix.scaled(320, 220, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.setFixedSize(scaled.width() + 14, scaled.height() + 34)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(7, 5, 7, 7)
        lay.setSpacing(4)
        self.setStyleSheet("QWidget { background: #141720; border: 1px solid rgba(255,255,255,0.22); border-radius: 10px; }")

        hdr = QHBoxLayout()
        t = QLabel(tr("pin_capture"))
        t.setStyleSheet(f"color: #FFF; font-size: 10px; font-weight: 700; border: none; font-family: {FONT_FAMILY};")
        b = QPushButton("✕")
        b.setFixedSize(18, 18)
        b.setStyleSheet(_BTN_GLASS)
        b.clicked.connect(self.close)
        hdr.addWidget(t)
        hdr.addStretch()
        hdr.addWidget(b)
        lay.addLayout(hdr)

        img_lbl = QLabel()
        img_lbl.setPixmap(scaled)
        img_lbl.setStyleSheet("border: none;")
        lay.addWidget(img_lbl)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_off = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self._drag_off is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_off)

    def mouseReleaseEvent(self, event):
        self._drag_off = None


class CleanLockOverlay(QWidget):
    """Mode Lap Layar & Keyboard Aman (tanpa keyboard hook!): tahan tombol Buka 1 detik untuk keluar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self._hold_progress = 0
        self._hold_timer = QTimer(self)
        self._hold_timer.setInterval(50)
        self._hold_timer.timeout.connect(self._step_hold)

        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setSpacing(14)

        self.lbl_clean_title = QLabel(tr("clean_title"))
        self.lbl_clean_title.setStyleSheet(f"color: #FFFFFF; font-size: 18px; font-weight: 700; font-family: {FONT_FAMILY};")
        self.lbl_clean_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_clean_sub = QLabel(tr("clean_sub"))
        self.lbl_clean_sub.setStyleSheet(f"color: rgba(255,255,255,0.58); font-size: 12px; font-family: {FONT_FAMILY};")
        self.lbl_clean_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.btn_unlock = QPushButton(tr("clean_btn"))
        self.btn_unlock.setFixedSize(230, 38)
        self.btn_unlock.setStyleSheet(_BTN_ACTIVE)
        self.btn_unlock.pressed.connect(self._start_hold)
        self.btn_unlock.released.connect(self._stop_hold)

        lay.addWidget(self.lbl_clean_title)
        lay.addWidget(self.lbl_clean_sub)
        lay.addWidget(self.btn_unlock, alignment=Qt.AlignmentFlag.AlignCenter)

    def apply_language(self):
        self.lbl_clean_title.setText(tr("clean_title"))
        self.lbl_clean_sub.setText(tr("clean_sub"))
        self.btn_unlock.setText(tr("clean_btn"))

    def activate_clean_mode(self, screen):
        self.apply_language()
        scr = screen or QGuiApplication.primaryScreen()
        if scr:
            self.setGeometry(scr.geometry())
        self._hold_progress = 0
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.grabKeyboard()

    def _start_hold(self):
        self._hold_progress = 0
        self._hold_timer.start()

    def _stop_hold(self):
        self._hold_timer.stop()
        self._hold_progress = 0
        self.btn_unlock.setText(tr("clean_btn"))

    def _step_hold(self):
        self._hold_progress += 50
        pct = min(100, int((self._hold_progress / 1000.0) * 100))
        self.btn_unlock.setText(tr("clean_unlocking", pct=pct))
        if self._hold_progress >= 1000:
            self._finish_unlock()

    def _finish_unlock(self):
        self._hold_timer.stop()
        try:
            self.releaseKeyboard()
        except Exception:
            pass
        self.hide()

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape and not event.isAutoRepeat():
            self._start_hold()

    def keyReleaseEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape and not event.isAutoRepeat():
            self._stop_hold()

    def paintEvent(self, event):
        QPainter(self).fillRect(self.rect(), QColor(0, 0, 0, 245))


class EdgeFloatingHudPopup(QWidget):
    """Alternatif HUD Mengambang ('edge_pill' atau 'circular_gauge') di luar Notch."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.style_mode = "edge_pill"
        self.label = "Volume"
        self.ratio = 0.5
        self.val_txt = "50%"
        self.color = QColor(255, 255, 255)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.setInterval(1450)
        self._hide_timer.timeout.connect(self.hide)

    def show_hud(self, style_mode: str, label: str, ratio: float, val_txt: str, color: QColor, screen):
        self.style_mode = style_mode
        self.label = label
        self.ratio = max(0.0, min(1.0, ratio))
        self.val_txt = val_txt
        self.color = QColor(color)

        if style_mode == "circular_gauge":
            self.setFixedSize(116, 116)
        else:
            self.setFixedSize(224, 46)

        if screen:
            g = screen.geometry()
            self.move(g.x() + g.width() - self.width() - 26, g.y() + 26)
        self.show()
        self.update()
        self._hide_timer.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.style_mode == "circular_gauge":
            r = QRectF(8, 8, self.width() - 16, self.height() - 16)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(14, 16, 22, 232))
            p.drawEllipse(r)
            arc_r = r.adjusted(10, 10, -10, -10)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 36), 6.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(arc_r, 0, 360 * 16)
            p.setPen(QPen(self.color, 6.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(arc_r, 90 * 16, int(-360 * 16 * self.ratio))
            p.setPen(QColor(255, 255, 255))
            p.setFont(QFont(UI_FONT, 11, QFont.Weight.Bold))
            p.drawText(r.adjusted(0, -6, 0, 0), Qt.AlignmentFlag.AlignCenter, self.val_txt)
            p.setPen(QColor(255, 255, 255, 160))
            p.setFont(QFont(UI_FONT, 7, QFont.Weight.Medium))
            p.drawText(r.adjusted(0, 26, 0, 0), Qt.AlignmentFlag.AlignCenter, self.label)
        else:
            r = QRectF(2, 2, self.width() - 4, self.height() - 4)
            p.setPen(QPen(QColor(255, 255, 255, 38), 1.0))
            p.setBrush(QColor(14, 16, 22, 235))
            p.drawRoundedRect(r, 20, 20)
            p.setPen(QColor(255, 255, 255))
            p.setFont(QFont(UI_FONT, 8, QFont.Weight.Bold))
            p.drawText(QRectF(14, 4, 70, 18), Qt.AlignmentFlag.AlignVCenter, self.label)
            p.drawText(QRectF(self.width() - 56, 4, 42, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.val_txt)
            bar_bg = QRectF(14, 27, self.width() - 28, 7)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 36))
            p.drawRoundedRect(bar_bg, 3.5, 3.5)
            p.setBrush(self.color)
            p.drawRoundedRect(QRectF(14, 27, max(7.0, (self.width() - 28) * self.ratio), 7), 3.5, 3.5)


class NotchCommandPalette(QWidget):
    """
    Universal Command Palette Geds N&D (Ctrl+Shift+K):
    Mencakup seluruh aplikasi terinstal, jendela berjalan, aksi Notch, riwayat clipboard,
    snippets, file Shelf & Downloads terbaru, pengingat, kalkulator instan, serta Search/Translate web.
    """

    action_triggered = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(560, 390)
        self._opened_ts = 0.0
        self._data_provider = None
        self._icon_provider = QFileIconProvider()
        self._icon_cache: dict[str, QIcon] = {}
        self._dynamic_snapshot: dict = {}

        self.commands = self._build_commands()

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        self.card = QFrame()
        self.card.setObjectName("paletteCard")
        self.card.setStyleSheet("QFrame#paletteCard { background: rgba(16, 18, 26, 245); border: 1px solid rgba(255,255,255,0.16); border-radius: 16px; }")

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(12, 10, 12, 8)
        lay.setSpacing(8)

        self.in_edit = QLineEdit()
        self.in_edit.setPlaceholderText(tr("palette_placeholder"))
        self.in_edit.setFixedHeight(34)
        self.in_edit.setStyleSheet(_INPUT_GLASS)
        self.in_edit.textChanged.connect(self._populate)
        self.in_edit.returnPressed.connect(self._run_selected)
        lay.addWidget(self.in_edit)

        self.list_w = QListWidget()
        self.list_w.setIconSize(QSize(20, 20))
        self.list_w.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_w.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list_w.setStyleSheet("""
            QListWidget { background: transparent; border: none; color: #FFFFFF; font-size: 12px; outline: none; }
            QListWidget::item { padding: 6px 10px; border-radius: 8px; margin: 0px 5px 2px 0px; }
            QListWidget::item:selected { background: #0A84FF; color: #FFFFFF; }
            QListWidget::item:hover:!selected { background: rgba(255,255,255,0.08); }
            QScrollBar:vertical { background: transparent; width: 4px; margin: 4px 1px; }
            QScrollBar::handle:vertical { background: rgba(255,255,255,0.28); border-radius: 2px; min-height: 20px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
        """)
        self.list_w.itemActivated.connect(lambda _: self._run_selected())
        lay.addWidget(self.list_w, stretch=1)

        self.footer_lbl = QLabel(tr("pal_footer"))
        self.footer_lbl.setStyleSheet(f"border: none; background: transparent; color: rgba(255,255,255,0.45); font-size: 10px; font-family: {FONT_FAMILY}; padding: 0 4px;")
        lay.addWidget(self.footer_lbl)

        root.addWidget(self.card)
        APP_CATALOG.ensure_indexed_async()
        self._populate("")

    def paintEvent(self, event):
        p = QPainter(self)
        paint_layered_shadow(p, QRectF(self.card.geometry()), radius=16.0, spread=10, max_alpha=48)
        super().paintEvent(event)

    @staticmethod
    def _build_commands() -> list[tuple[str, str, str]]:
        return [
            (tr("pal_cmd_music"), tr("pal_tab_badge"), "tab:music"),
            (tr("pal_cmd_mixer"), tr("pal_tab_badge"), "tab:mixer"),
            (tr("pal_cmd_tray"), tr("pal_tab_badge"), "tab:tray"),
            (tr("pal_cmd_clip"), tr("pal_tab_badge"), "tab:clipboard"),
            (tr("pal_cmd_focus"), tr("pal_tab_badge"), "tab:focus"),
            (tr("pal_cmd_util"), tr("pal_tab_badge"), "tab:utility"),
            (tr("pal_cmd_cap"), tr("pal_act_badge"), "act:capture"),
            (tr("pal_cmd_eye"), tr("pal_act_badge"), "act:eyedropper"),
            (tr("pal_cmd_cam"), tr("pal_act_badge"), "act:camera"),
            (tr("pal_cmd_caff"), tr("pal_act_badge"), "act:caffeine"),
            (tr("pal_cmd_mic"), tr("pal_act_badge"), "act:mic_mute"),
            (tr("pal_cmd_dnd"), tr("pal_act_badge"), "act:dnd"),
            (tr("pal_cmd_tele"), tr("pal_act_badge"), "act:teleprompter"),
            (tr("pal_cmd_term"), tr("pal_act_badge"), "act:terminal"),
            (tr("dock_menu_mac_term"), "Geds N&D", "act:mac_terminal"),
            (tr("pal_cmd_clean"), tr("pal_act_badge"), "act:clean_lock"),
            (tr("pal_cmd_sleft"), tr("hud_snap"), "snap:left"),
            (tr("pal_cmd_sright"), tr("hud_snap"), "snap:right"),
            (tr("pal_cmd_smax"), tr("hud_snap"), "snap:maximize"),
            (tr("pal_cmd_spot"), "Geds N&D", "act:spotlight"),
            (tr("pal_cmd_cfg"), "Geds N&D", "act:settings"),
        ]

    def apply_language(self):
        self.commands = self._build_commands()
        self.in_edit.setPlaceholderText(tr("palette_placeholder"))
        self.footer_lbl.setText(tr("pal_footer"))
        self._populate(self.in_edit.text())

    def set_context_provider(self, fn):
        """Menghubungkan palette ke data live Notch (running windows, clipboard, snippets, shelf, downloads)."""
        self._data_provider = fn

    def _get_file_icon(self, path: str) -> QIcon | None:
        if not path or not os.path.exists(path):
            return None
        if path in self._icon_cache:
            return self._icon_cache[path]
        try:
            ic = self._icon_provider.icon(QFileInfo(path))
            if len(self._icon_cache) < 180:
                self._icon_cache[path] = ic
            return ic
        except Exception:
            return None

    def show_palette(self, screen):
        APP_CATALOG.refresh_if_stale_async()
        if callable(self._data_provider):
            try:
                self._dynamic_snapshot = self._data_provider() or {}
            except Exception:
                self._dynamic_snapshot = {}
        else:
            self._dynamic_snapshot = {}

        if screen:
            g = screen.geometry()
            self.move(g.x() + (g.width() - self.width()) // 2, g.y() + 48)
        self._opened_ts = time.time()
        self.in_edit.clear()
        self._populate("")
        self.show()
        self.raise_()
        self.activateWindow()
        self.in_edit.setFocus()

    def _add_item(self, label: str, badge: str, payload: str, icon: QIcon | None = None):
        it = QListWidgetItem(f"{label}    [{badge}]")
        if icon and not icon.isNull():
            it.setIcon(icon)
        it.setData(Qt.ItemDataRole.UserRole, payload)
        self.list_w.addItem(it)

    @staticmethod
    def _matches(raw_query: str, *fields: str) -> bool:
        if not raw_query:
            return True
        name = fields[0] if fields else ""
        cat = fields[1] if len(fields) > 1 else ""
        extra = " ".join(fields[2:]) if len(fields) > 2 else ""
        return score_search_match(raw_query, name, cat, extra) is not None

    def _populate(self, text: str):
        self.list_w.clear()
        raw = text.strip()
        ctx = self._dynamic_snapshot

        # 0. Perintah Terminal Langsung (> ...) & Path Lokal Langsung
        if raw.startswith(">") and len(raw) > 1:
            cmd = raw[1:].strip()
            self._add_item(tr("spot_run_cmd", cmd=cmd), "PowerShell", f"open_path:run_cmd:{cmd}")
        if raw:
            exp = os.path.expanduser(raw)
            if (":" in exp or exp.startswith(("\\\\", "/"))) and os.path.exists(exp):
                badge = tr("spot_folder") if os.path.isdir(exp) else tr("spot_file")
                self._add_item(tr("spot_open_path", path=os.path.basename(exp) or exp), badge, f"open_path:{os.path.abspath(exp)}", self._get_file_icon(exp))

        # 1. Kalkulator Instan & URL Langsung
        if raw:
            calc_val = try_evaluate_math(raw)
            if calc_val is not None:
                self._add_item(f"= {calc_val}", tr("pal_calc_badge"), f"clip:{calc_val.replace(',', '')}")
            if URL_PATTERN.match(raw):
                url = raw if raw.startswith(("http://", "https://")) else f"https://{raw}"
                self._add_item(tr("pal_open_url", url=raw), tr("pal_web_badge"), f"url:{url}")

        # Kumpulkan kandidat yang dinilai berdasarkan relevansi ketika ada query
        ranked_items: list[tuple[int, int, str, str, str, QIcon | None]] = []

        def push_candidate(score: int | None, rank: int, label: str, badge: str, payload: str, icon: QIcon | None = None):
            if score is not None:
                ranked_items.append((score, rank, label, badge, payload, icon))

        # 2. Aksi & Tab Notch
        for title, badge, code in self.commands:
            sc = score_search_match(raw, title, badge, code) if raw else 0
            push_candidate(sc, 0, title, badge, code)

        # 3. Jendela Aplikasi yang Sedang Berjalan (Fokus instan!)
        for w in ctx.get("running_windows", []):
            w_title = w.get("title", "")
            exe = w.get("exe", "")
            sc = score_search_match(raw, w_title, exe, "running window jendela focus fokus") if raw else 1
            if sc is not None:
                short = w_title if len(w_title) <= 44 else w_title[:41] + "..."
                push_candidate(sc, 1, short, tr("pal_running", exe=exe), f"hwnd:{w.get('hwnd', 0)}")

        # 4. File Shelf & Unduhan Terbaru
        for fp in ctx.get("shelf_files", []):
            bn = os.path.basename(fp)
            sc = score_search_match(raw, bn, "shelf file", fp) if raw else 2
            push_candidate(sc, 2, bn, tr("pal_shelf"), f"open_path:{fp}", self._get_file_icon(fp))

        for fp in ctx.get("recent_downloads", []):
            bn = os.path.basename(fp)
            sc = score_search_match(raw, bn, "downloads unduhan", fp) if raw else 2
            push_candidate(sc, 2, bn, tr("pal_downloads"), f"open_path:{fp}", self._get_file_icon(fp))

        # 5. Snippets & Riwayat Clipboard
        for sn in ctx.get("snippets", []):
            stitle = sn.get("title", "Snippet")
            stext = sn.get("text", "")
            sc = score_search_match(raw, f"{stitle} {stext}", "snippet") if raw else 3
            push_candidate(sc, 3, f"{stitle}: {stext[:30]}", tr("pal_snippet"), f"clip:{stext}")

        for cb_txt in ctx.get("clipboard", []):
            clean = cb_txt.replace("\r", " ").replace("\n", " ")
            sc = score_search_match(raw, clean, "clipboard klip") if raw else 3
            push_candidate(sc, 3, clean[:44], tr("pal_clip"), f"clip:{cb_txt}")

        # 6. Pengingat (Reminders)
        for rem in ctx.get("reminders", []):
            rtxt = rem.get("text", "")
            if rtxt:
                sc = score_search_match(raw, rtxt, "reminder pengingat") if raw else 3
                push_candidate(sc, 3, rtxt, tr("pal_reminder"), "tab:focus")

        # 7. Seluruh Aplikasi (Win32 + Microsoft Store/UWP + App Paths + Settings) & File/Folder Terindeks!
        catalog_hits = APP_CATALOG.search(raw, include_files=bool(raw), limit=(30 if raw else 10))
        for item in catalog_hits:
            name = item.get("name", "")
            cat = item.get("category", tr("spot_app"))
            path = item.get("path", "")
            itype = item.get("type", "")
            ic = self._get_file_icon(path) if itype in ("lnk", "app", "file", "folder") else None
            payload = f"win_action:{path}" if itype == "action" else f"open_path:{path}"
            sc = score_search_match(raw, name, cat, path) if raw else 4
            push_candidate(sc if sc is not None else 4, 4, name, cat, payload, ic)

        if raw:
            ranked_items.sort(key=lambda x: (x[0], x[1], len(x[2])))
        for _, _, label, badge, payload, ic in ranked_items[:42]:
            self._add_item(label, badge, payload, ic)

        # 8. Pencarian Web & Terjemahan Cepat
        if raw:
            clean_q = raw[1:].strip() if raw.startswith("?") else raw
            if clean_q:
                self._add_item(tr("pal_google", q=clean_q), "Web Search", f"web:{clean_q}")
                self._add_item(tr("pal_tr_id", q=clean_q), "Translate ID", f"tr_id:{clean_q}")
                self._add_item(tr("pal_tr_en", q=clean_q), "Translate EN", f"tr_en:{clean_q}")

        if self.list_w.count() == 0:
            empty = QListWidgetItem(tr("palette_empty"))
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list_w.addItem(empty)
        else:
            self.list_w.setCurrentRow(0)

    def _run_selected(self, reveal: bool | None = None):
        it = self.list_w.currentItem()
        if not it:
            return
        if reveal is None:
            reveal = bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier)
        code = it.data(Qt.ItemDataRole.UserRole)
        self.hide()
        if not code:
            return
        code = str(code)
        if code.startswith("web:"):
            webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote_plus(code[4:]))
        elif code.startswith("tr_id:"):
            webbrowser.open("https://translate.google.com/?sl=auto&tl=id&text=" + urllib.parse.quote_plus(code[6:]))
        elif code.startswith("tr_en:"):
            webbrowser.open("https://translate.google.com/?sl=auto&tl=en&text=" + urllib.parse.quote_plus(code[6:]))
        elif code.startswith("url:"):
            webbrowser.open(code[4:])
        elif code.startswith("clip:"):
            cb = QApplication.clipboard()
            if cb:
                cb.setText(code[5:])
            self.action_triggered.emit(f"notice:{tr('hud_copied')}:{code[5:24]}")
        elif code.startswith("open_path:"):
            raw_path = code[10:]
            if not reveal:
                sh_mode = detect_terminal_shell_from_path(raw_path, it.text())
                if sh_mode:
                    self.action_triggered.emit(f"act:mac_terminal:{sh_mode}")
                    return
            launch_catalog_item(raw_path, reveal=reveal)
        else:
            self.action_triggered.emit(code)

    def keyPressEvent(self, event: QKeyEvent):
        k = event.key()
        if k == Qt.Key.Key_Escape:
            self.hide()
        elif k == Qt.Key.Key_Down:
            r = self.list_w.currentRow()
            if r < self.list_w.count() - 1:
                self.list_w.setCurrentRow(r + 1)
        elif k == Qt.Key.Key_Up:
            r = self.list_w.currentRow()
            if r > 0:
                self.list_w.setCurrentRow(r - 1)
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._run_selected(reveal=bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier))
        else:
            super().keyPressEvent(event)

    def changeEvent(self, event):
        if event.type() == event.Type.ActivationChange and not self.isActiveWindow():
            if (time.time() - self._opened_ts) > 0.3:
                self.hide()
        super().changeEvent(event)
