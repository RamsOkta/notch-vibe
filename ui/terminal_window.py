"""
Geds N&D (Notch & Dock) — Authentic macOS Terminal App (Native Win32 ConPTY Engine)
===================================================================================
Menggabungkan tampilan Terminal.app khas macOS Sequoia dengan engine Windows Pseudo
Console (ConPTY / CreatePseudoConsole) + layar VT100 2D penuh sehingga:
- Semua tool interaktif sejati (`ssh`, `vim`, `nano`, `python`, `node`, `git`, `PSReadLine`,
  password prompt, Tab autocomplete, ↑/↓ history, Ctrl+C interrupt) berjalan 100% asli
  tanpa error "stdin is not a terminal" maupun bocornya output ke input!
- Judul, badge, tab, dan prompt dibedakan secara jelas dan kontras antara:
  * **PowerShell** (`PS` biru + `PowerShell — <folder> — W×H`)
  * **Command Prompt (CMD)** (`CMD` oranye + `Command Prompt (CMD) — <folder> — W×H`)
"""

from __future__ import annotations

import base64
import getpass
import math
import os
import re
from datetime import datetime
from typing import Optional

from PyQt6.QtCore import Qt, QEvent, QPoint, QPointF, QRect, QRectF, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QColor, QPainter, QFont, QFontMetricsF, QCursor, QPen,
    QKeyEvent, QMouseEvent, QWheelEvent, QPainterPath
)
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QTabBar, QComboBox, QMenu, QSizeGrip, QStackedWidget
)

from core.config import IS_WINDOWS, FONT_FAMILY, UI_FONT
from core.conpty_vt import (
    ConPtyProcess, VT100Screen,
    FLAG_BOLD, FLAG_DIM, FLAG_ITALIC, FLAG_UNDERLINE, FLAG_REVERSE
)
from core.system_api import TERMINAL_THEMES
from core.i18n import tr
from widgets.macos_components import paint_layered_shadow

# TERMINAL_THEMES["palette"] memakai urutan Win32 ColorTable (Blue=1, Red=4),
# sedangkan escape sequence ANSI SGR memakai urutan standar (Red=1, Blue=4).
_ANSI_TO_WIN32_PAL = (0, 4, 2, 6, 1, 5, 3, 7, 8, 12, 10, 14, 9, 13, 11, 15)


def _pick_mono_font(size: int) -> QFont:
    f = QFont("Consolas", size)
    for cand in ("Cascadia Mono", "JetBrains Mono", "SF Mono", "Consolas", FONT_FAMILY):
        ft = QFont(cand, size)
        if ft.exactMatch():
            f = ft
            break
    f.setStyleHint(QFont.StyleHint.Monospace)
    f.setFixedPitch(True)
    f.setKerning(False)
    return f


def _clean_osc_title(raw_title: str, shell_mode: str, fallback_folder: str) -> str:
    t = (raw_title or "").strip()
    if not t:
        return fallback_folder
    low = t.lower()
    if shell_mode == "cmd":
        # Hilangkan prefix panjang bawaan Windows seperti "C:\WINDOWS\SYSTEM32\cmd.exe"
        m = re.match(r"^(?:[a-z]:\\[^\s]*\\)?cmd\.exe(?:\s*-\s*(.*))?$", t, flags=re.IGNORECASE)
        if m:
            sub = (m.group(1) or "").strip()
            return sub if sub else fallback_folder
        if low in ("command prompt", "cmd"):
            return fallback_folder
    else:
        m = re.match(r"^(?:[a-z]:\\[^\s]*\\)?powershell\.exe(?:\s*-\s*(.*))?$", t, flags=re.IGNORECASE)
        if m:
            sub = (m.group(1) or "").strip()
            return sub if sub else fallback_folder
        if low in ("windows powershell", "powershell", "pwsh"):
            return fallback_folder
    return t


class _TrafficLightButton(QPushButton):
    """Tombol Traffic Light autentik macOS (merah tutup, kuning minimize, hijau zoom)."""

    def __init__(self, kind: str, parent=None):
        super().__init__("", parent)
        self.kind = kind  # 'close' | 'min' | 'max'
        self._hover = False
        self.setFixedSize(12, 12)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setToolTip({"close": "Close", "min": "Minimize", "max": "Zoom"}.get(kind, ""))

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill = {
            "close": QColor("#FF5F56"),
            "min": QColor("#FFBD2E"),
            "max": QColor("#27C93F"),
        }.get(self.kind, QColor("#888888"))
        p.setBrush(fill)
        p.setPen(QPen(QColor(0, 0, 0, 55), 0.7))
        p.drawEllipse(QRectF(0.5, 0.5, 11.0, 11.0))

        if self._hover:
            p.setPen(QPen(QColor(40, 12, 10, 210), 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            if self.kind == "close":
                p.drawLine(QPointF(3.8, 3.8), QPointF(8.2, 8.2))
                p.drawLine(QPointF(8.2, 3.8), QPointF(3.8, 8.2))
            elif self.kind == "min":
                p.drawLine(QPointF(3.3, 6.0), QPointF(8.7, 6.0))
            elif self.kind == "max":
                p.drawLine(QPointF(6.0, 3.3), QPointF(6.0, 8.7))
                p.drawLine(QPointF(3.3, 6.0), QPointF(8.7, 6.0))


class _TerminalTabWidget(QWidget):
    """Viewport terminal VT100 2D berbasis QPainter yang terhubung langsung ke ConPTY."""

    title_changed = pyqtSignal(str)
    dimensions_changed = pyqtSignal()
    session_exited = pyqtSignal(int)

    _pty_data_sig = pyqtSignal(bytes)
    _pty_exit_sig = pyqtSignal(int)

    def __init__(
        self,
        shell_mode: str = "powershell",
        theme_key: str = "macos_dark",
        start_dir: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.shell_mode = "cmd" if shell_mode == "cmd" else "powershell"
        self.theme_key = theme_key
        self.cwd = start_dir if (start_dir and os.path.isdir(start_dir)) else os.path.expanduser("~")
        self.folder_name = os.path.basename(os.path.normpath(self.cwd)) or self.cwd
        self.sub_title = self.folder_name

        self.font_size = 11
        self._font = _pick_mono_font(self.font_size)
        self._update_metrics()

        self._pad_x = 14
        self._pad_y = 12
        self._right_gutter = 20  # Ruang pasti agar teks tidak pernah menyentuh scrollbar/tepi kanan
        self._scroll_offset = 0  # Lines scrolled up from live bottom
        self._cursor_blink_on = True

        # Selection state in (global_row, col)
        self._selecting = False
        self._sel_anchor: Optional[tuple[int, int]] = None
        self._sel_end: Optional[tuple[int, int]] = None

        self.screen = VT100Screen(
            cols=100,
            rows=26,
            max_scrollback=3000,
            on_title=self._on_vt_title,
            on_reply=self._on_vt_reply,
        )
        self.pty = ConPtyProcess()

        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled, True)
        self.setMouseTracking(True)
        self.setCursor(QCursor(Qt.CursorShape.IBeamCursor))
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

        self._pty_data_sig.connect(self._on_pty_data_main, Qt.ConnectionType.QueuedConnection)
        self._pty_exit_sig.connect(self._on_pty_exit_main, Qt.ConnectionType.QueuedConnection)

        self._paint_timer = QTimer(self)
        self._paint_timer.setSingleShot(True)
        self._paint_timer.setInterval(8)  # Coalesce high-speed bursts up to ~120fps
        self._paint_timer.timeout.connect(self.update)

        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(65)  # Debounce aman agar drag antar-display tidak memicu badai resize ConPTY
        self._resize_timer.timeout.connect(self._commit_resize)

        self._blink_timer = QTimer(self)
        self._blink_timer.setInterval(540)
        self._blink_timer.timeout.connect(self._on_cursor_blink)

        self._pending_osc_title: Optional[str] = None
        self._last_dpr = self.devicePixelRatioF()
        self.apply_theme(theme_key)
        self._start_shell()

    def _on_cursor_blink(self):
        if self.hasFocus():
            self._cursor_blink_on = not self._cursor_blink_on
            self.update()
        else:
            self._blink_timer.stop()

    def focusInEvent(self, event):
        self._cursor_blink_on = True
        self._blink_timer.start()
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self._blink_timer.stop()
        self._cursor_blink_on = True
        self.update()
        super().focusOutEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_dpi_metrics(immediate_resize=True)

    def refresh_dpi_metrics(self, immediate_resize: bool = False):
        """Hitung ulang metrik font berdasarkan monitor/DPI aktif saat jendela pindah display."""
        self._last_dpr = self.devicePixelRatioF()
        self._update_metrics()
        if immediate_resize:
            self._commit_resize()
        else:
            self._schedule_resize()
        self.update()

    def _update_metrics(self):
        # Sertakan `self` sebagai paint device agar pengukuran font mengikuti DPI monitor aktif (Display 1/2)
        fmf = QFontMetricsF(self._font, self)
        self._cell_w = max(5.0, float(fmf.horizontalAdvance("M")))
        self._cell_h = max(12.0, float(math.ceil(fmf.lineSpacing())))
        self._ascent = float(fmf.ascent()) + max(0.0, (self._cell_h - float(fmf.height())) * 0.5)

    def get_cols_rows(self) -> tuple[int, int]:
        avail_w = max(120.0, float(self.width()) - self._pad_x - self._right_gutter)
        avail_h = max(80.0, float(self.height()) - self._pad_y * 2)
        cols = max(20, int(math.floor(avail_w / self._cell_w)))
        rows = max(6, int(math.floor(avail_h / self._cell_h)))
        return cols, rows

    def apply_theme(self, theme_key: str):
        if theme_key not in TERMINAL_THEMES or theme_key == "windows_default":
            theme_key = "macos_dark"
        self.theme_key = theme_key
        self._font = _pick_mono_font(self.font_size)
        self._update_metrics()
        self._schedule_resize()
        self.update()

    def _build_shell_command(self) -> str:
        login_str = datetime.now().strftime("%a %b %d %H:%M:%S")
        if self.shell_mode == "cmd":
            # CMD asli via ConPTY: UTF-8, alias clear->cls, prompt kontras CMD oranye (tepat 1 spasi sesudah '>')
            prompt_fmt = "$E[1;38;5;214mCMD$E[0m $E[90m%USERNAME%@Geds$E[0m $E[38;5;117m$P$E[0m $E[32m$G$E[0m "
            banner = f"Last login: {login_str} on ttys000 — Command Prompt (CMD)"
            return f'cmd.exe /Q /K "chcp 65001 >nul & doskey clear=cls >nul & prompt {prompt_fmt}& cls & echo {banner}"'

        # PowerShell asli via ConPTY: cetak warna via Write-Host -NoNewline dan return " " saja!
        # Ini WAJIB di Windows PowerShell 5.1 agar PSReadLine 2.0 menghitung kolom kursor 100% akurat
        # dan tidak menimpa teks prompt saat user mengetik.
        ps_script = (
            "[Console]::InputEncoding = [System.Text.Encoding]::UTF8\n"
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n"
            "$OutputEncoding = [System.Text.Encoding]::UTF8\n"
            "function prompt {\n"
            "    $p = $ExecutionContext.SessionState.Path.CurrentLocation.Path\n"
            "    $leaf = Split-Path -Leaf $p; if (-not $leaf) { $leaf = $p }\n"
            "    $br = ''\n"
            "    $d = $p\n"
            "    while ($d) {\n"
            "        $hd = Join-Path $d '.git\\HEAD'\n"
            "        if (Test-Path -LiteralPath $hd) {\n"
            "            $c = Get-Content -LiteralPath $hd -First 1 -ErrorAction SilentlyContinue\n"
            "            if ($c -match '^ref:\\s*refs/heads/(.+)$') { $br = $matches[1] }\n"
            "            elseif ($c) { $br = $c.Substring(0, [Math]::Min(7, $c.Length)) }\n"
            "            break\n"
            "        }\n"
            "        $par = Split-Path -Parent $d\n"
            "        if ($par -eq $d) { break }\n"
            "        $d = $par\n"
            "    }\n"
            "    $Host.UI.RawUI.WindowTitle = $leaf\n"
            "    Write-Host -NoNewline -ForegroundColor Cyan 'PS '\n"
            "    Write-Host -NoNewline -ForegroundColor DarkGray \"$env:USERNAME@Geds \"\n"
            "    Write-Host -NoNewline -ForegroundColor Blue $leaf\n"
            "    if ($br) { Write-Host -NoNewline -ForegroundColor Magenta \" ($br)\" }\n"
            "    Write-Host -NoNewline -ForegroundColor Green ' >'\n"
            "    return ' '\n"
            "}\n"
            "Clear-Host\n"
            f"Write-Host -ForegroundColor DarkGray \"Last login: {login_str} on ttys000 — Windows PowerShell\"\n"
        )
        encoded = base64.b64encode(ps_script.encode("utf-16-le")).decode("ascii")
        return f"powershell.exe -NoLogo -NoExit -EncodedCommand {encoded}"

    def _start_shell(self):
        cols, rows = self.get_cols_rows()
        self.screen.resize(cols, rows)
        if not IS_WINDOWS:
            self.screen.feed_text("ConPTY native terminal membutuhkan Windows 10/11.\r\n")
            return
        cmd_line = self._build_shell_command()
        try:
            self.pty.start(
                command_line=cmd_line,
                cwd=self.cwd,
                cols=cols,
                rows=rows,
                on_data=lambda b: self._pty_data_sig.emit(b),
                on_exit=lambda ec: self._pty_exit_sig.emit(ec),
            )
        except Exception as e:
            self.screen.feed_text(f"\x1b[31mGagal memulai ConPTY ({self.shell_mode}): {e}\x1b[0m\r\n")
            self.update()

    def _on_vt_title(self, raw_title: str):
        cleaned = _clean_osc_title(raw_title, self.shell_mode, self.folder_name)
        if cleaned != self.sub_title:
            self.sub_title = cleaned
            self.title_changed.emit(cleaned)

    def _on_vt_reply(self, data: bytes):
        self.pty.write(data)

    def _on_pty_data_main(self, chunk: bytes):
        self.screen.feed_bytes(chunk)
        self._scroll_offset = 0
        if not self._paint_timer.isActive():
            self._paint_timer.start()

    def _on_pty_exit_main(self, exit_code: int):
        self.screen.feed_text(f"\r\n\x1b[90m[Process completed — exit code {exit_code}]\x1b[0m\r\n")
        self.update()
        self.session_exited.emit(exit_code)

    def _schedule_resize(self):
        self._resize_timer.start()

    def _commit_resize(self):
        cols, rows = self.get_cols_rows()
        if cols != self.screen.cols or rows != self.screen.rows:
            self.screen.resize(cols, rows)
            self.pty.resize(cols, rows)
            self._scroll_offset = min(self._scroll_offset, len(self.screen.scrollback))
            self.dimensions_changed.emit()
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        paint_layered_shadow(p, QRectF(self.card.geometry()), radius=12.0, spread=9, max_alpha=46)
        super().paintEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._schedule_resize()

    def cleanup(self):
        self._paint_timer.stop()
        self._resize_timer.stop()
        self._blink_timer.stop()
        self.pty.close()

    # ------------------------------------------------------------------
    # Public Helpers (Send, Clear, Copy, Paste, Inspect)
    # ------------------------------------------------------------------
    def write_bytes(self, data: bytes):
        self._scroll_offset = 0
        self._cursor_blink_on = True
        if self.hasFocus():
            self._blink_timer.start()
        self.pty.write(data)

    def send_command(self, cmd: str):
        self.write_bytes((cmd + "\r").encode("utf-8"))

    def send_interrupt(self):
        self.write_bytes(b"\x03")

    def clear_scrollback(self):
        self._sel_anchor = None
        self._sel_end = None
        if self.shell_mode == "cmd":
            self.pty.write(b"\x1bcls\r")
        else:
            self.pty.write(b"\x0c")
        self.screen.scrollback.clear()
        self._scroll_offset = 0
        self.update()

    def get_screen_text(self, include_scrollback: bool = True) -> str:
        total = self.screen.get_total_lines() if include_scrollback else self.screen.rows
        start = 0 if include_scrollback else max(0, self.screen.get_total_lines() - self.screen.rows)
        lines = []
        for gr in range(start, self.screen.get_total_lines()):
            cells = self.screen.get_line(gr)
            txt = "".join(c[0] for c in cells).rstrip()
            lines.append(txt)
        while lines and not lines[-1]:
            lines.pop()
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Color & Coordinate Helpers
    # ------------------------------------------------------------------
    def _resolve_colors(self, fg_spec, bg_spec, flags: int, preset: dict) -> tuple[QColor, Optional[QColor]]:
        base_fg = QColor(preset["fg"])
        base_bg = QColor(preset["bg"])
        pal = preset.get("palette", [])

        def _conv(spec, default_col: QColor) -> QColor:
            if spec is None:
                return default_col
            if isinstance(spec, int):
                if 0 <= spec < 16 and len(pal) >= 16:
                    return QColor(pal[_ANSI_TO_WIN32_PAL[spec]])
                return default_col
            if isinstance(spec, tuple) and len(spec) == 3:
                return QColor(spec[0], spec[1], spec[2])
            return default_col

        fg = _conv(fg_spec, base_fg)
        bg = _conv(bg_spec, base_bg) if bg_spec is not None else None

        if (flags & FLAG_BOLD) and isinstance(fg_spec, int) and 0 <= fg_spec < 8 and len(pal) >= 16:
            # Classic VT bold brightens base 0..7 colors cleanly (mapped ANSI -> Win32 palette)
            fg = QColor(pal[_ANSI_TO_WIN32_PAL[fg_spec + 8]])

        if flags & FLAG_DIM:
            fg = QColor(fg.red(), fg.green(), fg.blue(), 165)

        if flags & FLAG_REVERSE:
            rev_fg = bg if bg is not None else base_bg
            rev_bg = fg
            fg, bg = rev_fg, rev_bg

        return fg, bg

    def _point_to_cell(self, pos: QPoint) -> tuple[int, int]:
        total = self.screen.get_total_lines()
        top_global = max(0, total - self.screen.rows - self._scroll_offset)
        vr = max(0, min(self.screen.rows - 1, int((pos.y() - self._pad_y) // self._cell_h)))
        c = max(0, min(self.screen.cols - 1, int((pos.x() - self._pad_x) // self._cell_w)))
        gr = max(0, min(total - 1, top_global + vr))
        return (gr, c)

    def _ordered_selection(self) -> Optional[tuple[tuple[int, int], tuple[int, int]]]:
        if not self._sel_anchor or not self._sel_end or self._sel_anchor == self._sel_end:
            return None
        return (min(self._sel_anchor, self._sel_end), max(self._sel_anchor, self._sel_end))

    def has_selection(self) -> bool:
        return self._ordered_selection() is not None

    def get_selected_text(self) -> str:
        sel = self._ordered_selection()
        if not sel:
            return ""
        (r0, c0), (r1, c1) = sel
        out_lines = []
        for gr in range(r0, r1 + 1):
            row_cells = self.screen.get_line(gr)
            if not row_cells:
                out_lines.append("")
                continue
            sc = c0 if gr == r0 else 0
            ec = c1 if gr == r1 else (len(row_cells) - 1)
            seg = "".join(row_cells[c][0] for c in range(max(0, sc), min(len(row_cells), ec + 1))).rstrip()
            out_lines.append(seg)
        return "\n".join(out_lines)

    def copy_selection(self):
        txt = self.get_selected_text()
        if txt:
            cb = QApplication.clipboard()
            if cb:
                cb.setText(txt)

    def paste_clipboard(self):
        cb = QApplication.clipboard()
        if not cb:
            return
        txt = cb.text()
        if not txt:
            return
        payload = txt.replace("\r\n", "\r").replace("\n", "\r").encode("utf-8")
        if self.screen.bracketed_paste:
            payload = b"\x1b[200~" + payload + b"\x1b[201~"
        self.write_bytes(payload)

    # ------------------------------------------------------------------
    # Qt Focus, Keyboard & Mouse Events
    # ------------------------------------------------------------------
    def focusNextPrevChild(self, next_child: bool) -> bool:
        # Wajib False agar tombol Tab masuk ke shell (autocomplete) alih-alih pindah fokus widget
        return False

    def event(self, ev: QEvent) -> bool:
        et = ev.type()
        if et == QEvent.Type.KeyPress:
            ke = ev  # type: ignore
            if isinstance(ke, QKeyEvent) and ke.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                self.keyPressEvent(ke)
                return True
        elif et == QEvent.Type.DevicePixelRatioChange:
            self.refresh_dpi_metrics(immediate_resize=False)
        return super().event(ev)

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        mods = event.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        alt = bool(mods & Qt.KeyboardModifier.AltModifier)

        # Zoom terminal dengan Ctrl+= / Ctrl+- / Ctrl+0
        if ctrl and not alt and key in (Qt.Key.Key_Equal, Qt.Key.Key_Plus):
            self.font_size = min(22, self.font_size + 1)
            self.apply_theme(self.theme_key)
            return
        if ctrl and not alt and key == Qt.Key.Key_Minus:
            self.font_size = max(8, self.font_size - 1)
            self.apply_theme(self.theme_key)
            return
        if ctrl and not alt and key == Qt.Key.Key_0:
            self.font_size = 11
            self.apply_theme(self.theme_key)
            return

        # Clipboard Copy / Paste cerdas
        if ctrl and shift and key == Qt.Key.Key_C:
            self.copy_selection()
            return
        if ctrl and shift and key == Qt.Key.Key_L:
            self.clear_scrollback()
            return
        if ctrl and key == Qt.Key.Key_C and not alt:
            if self.has_selection():
                self.copy_selection()
                self._sel_anchor = None
                self._sel_end = None
                self.update()
            else:
                self.write_bytes(b"\x03")
            return
        if (ctrl and key == Qt.Key.Key_V and not alt) or (shift and key == Qt.Key.Key_Insert):
            self.paste_clipboard()
            return

        # Scrollback keyboard jump (Shift+PageUp / Shift+PageDown)
        if shift and not ctrl and not alt and key == Qt.Key.Key_PageUp:
            self._scroll_offset = min(len(self.screen.scrollback), self._scroll_offset + max(1, self.screen.rows - 2))
            self.update()
            return
        if shift and not ctrl and not alt and key == Qt.Key.Key_PageDown:
            self._scroll_offset = max(0, self._scroll_offset - max(1, self.screen.rows - 2))
            self.update()
            return

        # Kode modifier xterm (1 + shift:1 + alt:2 + ctrl:4)
        mod_num = 1 + (1 if shift else 0) + (2 if alt else 0) + (4 if ctrl else 0)

        # Panah (mematuhi mode DECCKM \x1b[?1h untuk vim/ssh/less)
        arrow_map = {
            Qt.Key.Key_Up: "A",
            Qt.Key.Key_Down: "B",
            Qt.Key.Key_Right: "C",
            Qt.Key.Key_Left: "D",
        }
        if key in arrow_map:
            code = arrow_map[key]
            if mod_num > 1:
                self.write_bytes(f"\x1b[1;{mod_num}{code}".encode("ascii"))
            elif self.screen.app_cursor_keys:
                self.write_bytes(f"\x1bO{code}".encode("ascii"))
            else:
                self.write_bytes(f"\x1b[{code}".encode("ascii"))
            return

        nav_ss3_or_csi = {
            Qt.Key.Key_Home: "H",
            Qt.Key.Key_End: "F",
        }
        if key in nav_ss3_or_csi:
            c = nav_ss3_or_csi[key]
            if mod_num > 1:
                self.write_bytes(f"\x1b[1;{mod_num}{c}".encode("ascii"))
            elif self.screen.app_cursor_keys:
                self.write_bytes(f"\x1bO{c}".encode("ascii"))
            else:
                self.write_bytes(f"\x1b[{c}".encode("ascii"))
            return

        tilde_map = {
            Qt.Key.Key_Insert: 2,
            Qt.Key.Key_Delete: 3,
            Qt.Key.Key_PageUp: 5,
            Qt.Key.Key_PageDown: 6,
            Qt.Key.Key_F5: 15,
            Qt.Key.Key_F6: 17,
            Qt.Key.Key_F7: 18,
            Qt.Key.Key_F8: 19,
            Qt.Key.Key_F9: 20,
            Qt.Key.Key_F10: 21,
            Qt.Key.Key_F11: 23,
            Qt.Key.Key_F12: 24,
        }
        if key in tilde_map:
            n = tilde_map[key]
            seq = f"\x1b[{n};{mod_num}~" if mod_num > 1 else f"\x1b[{n}~"
            self.write_bytes(seq.encode("ascii"))
            return

        fn1_4 = {Qt.Key.Key_F1: "P", Qt.Key.Key_F2: "Q", Qt.Key.Key_F3: "R", Qt.Key.Key_F4: "S"}
        if key in fn1_4:
            c = fn1_4[key]
            seq = f"\x1b[1;{mod_num}{c}" if mod_num > 1 else f"\x1bO{c}"
            self.write_bytes(seq.encode("ascii"))
            return

        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.write_bytes(b"\x1b\r" if alt and not ctrl else b"\r")
            return
        if key == Qt.Key.Key_Backspace:
            if ctrl and not alt:
                self.write_bytes(b"\x17")  # Unix/readline word erase
            elif alt and not ctrl:
                self.write_bytes(b"\x1b\x7f")
            else:
                self.write_bytes(b"\x7f")
            return
        if key == Qt.Key.Key_Tab:
            self.write_bytes(b"\t")
            return
        if key == Qt.Key.Key_Backtab:
            self.write_bytes(b"\x1b[Z")
            return
        if key == Qt.Key.Key_Escape:
            self.write_bytes(b"\x1b")
            return

        # Ctrl+A..Z langsung menjadi control byte 0x01..0x1A
        if ctrl and not alt and Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
            self.write_bytes(bytes([key - Qt.Key.Key_A + 1]))
            return
        if ctrl and not alt and key == Qt.Key.Key_BracketLeft:
            self.write_bytes(b"\x1b")
            return
        if ctrl and not alt and key == Qt.Key.Key_Backslash:
            self.write_bytes(b"\x1c")
            return
        if ctrl and not alt and key == Qt.Key.Key_BracketRight:
            self.write_bytes(b"\x1d")
            return

        txt = event.text()
        if txt:
            data = txt.encode("utf-8")
            if alt and not ctrl:
                data = b"\x1b" + data
            self.write_bytes(data)
            return

        super().keyPressEvent(event)

    def inputMethodEvent(self, event):
        commit = event.commitString()
        if commit:
            self.write_bytes(commit.encode("utf-8"))
        event.accept()

    def mousePressEvent(self, event: QMouseEvent):
        self.setFocus()
        if event.button() == Qt.MouseButton.LeftButton:
            self._selecting = True
            pt = self._point_to_cell(event.pos())
            self._sel_anchor = pt
            self._sel_end = pt
            self.update()
        elif event.button() == Qt.MouseButton.RightButton and self.has_selection():
            # Klik kanan saat teks terpilih -> langsung copy atau menu
            pass
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            gr, c = self._point_to_cell(event.pos())
            row_cells = self.screen.get_line(gr)
            if row_cells and c < len(row_cells):
                ch = row_cells[c][0]
                is_word = lambda s: bool(s and (s.isalnum() or s in "_-./\\:"))
                if is_word(ch):
                    l, r = c, c
                    while l > 0 and is_word(row_cells[l - 1][0]):
                        l -= 1
                    while r < len(row_cells) - 1 and is_word(row_cells[r + 1][0]):
                        r += 1
                    self._sel_anchor = (gr, l)
                    self._sel_end = (gr, r)
                else:
                    self._sel_anchor = (gr, 0)
                    self._sel_end = (gr, len(row_cells) - 1)
                self._selecting = False
                self.update()
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._selecting:
            self._sel_end = self._point_to_cell(event.pos())
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self._selecting = False
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event: QWheelEvent):
        if self.screen.alt_active:
            # Di dalam aplikasi full-screen (vim/less), gulir dengan panah virtual
            delta = event.angleDelta().y()
            steps = max(1, abs(delta) // 120)
            seq = (b"\x1bOA" if self.screen.app_cursor_keys else b"\x1b[A") if delta > 0 else (b"\x1bOB" if self.screen.app_cursor_keys else b"\x1b[B")
            self.write_bytes(seq * steps)
            return
        delta = event.angleDelta().y()
        if delta != 0:
            step = 3
            if delta > 0:
                self._scroll_offset = min(len(self.screen.scrollback), self._scroll_offset + step)
            else:
                self._scroll_offset = max(0, self._scroll_offset - step)
            self.update()

    def _show_context_menu(self, pos: QPoint):
        menu = QMenu(self)
        menu.setStyleSheet(
            f"QMenu {{ background: #1C1E26; color: #FFF; border: 1px solid rgba(255,255,255,0.16); "
            f"border-radius: 8px; padding: 4px; font-family: {UI_FONT}; font-size: 11px; }} "
            f"QMenu::item {{ padding: 5px 14px; border-radius: 5px; }} "
            f"QMenu::item:selected {{ background: #0A84FF; }}"
        )
        act_copy = menu.addAction(tr("btn_copy"))
        act_copy.setEnabled(self.has_selection())
        act_copy.triggered.connect(self.copy_selection)

        act_paste = menu.addAction(tr("term_ctx_paste"))
        act_paste.triggered.connect(self.paste_clipboard)

        menu.addSeparator()
        act_clear = menu.addAction(tr("term_ctx_clear"))
        act_clear.triggered.connect(self.clear_scrollback)

        act_int = menu.addAction(tr("term_ctx_interrupt"))
        act_int.triggered.connect(self.send_interrupt)

        menu.exec(self.mapToGlobal(pos))

    # ------------------------------------------------------------------
    # Paint VT100 2D Screen Grid
    # ------------------------------------------------------------------
    def paintEvent(self, event):
        p = QPainter(self)
        preset = TERMINAL_THEMES.get(self.theme_key, TERMINAL_THEMES["macos_dark"])
        bg_col = QColor(preset["bg"])
        bg_col.setAlpha(int(preset.get("alpha", 248)))
        acc_col = QColor(preset["accent"])
        sel_col = QColor(acc_col.red(), acc_col.green(), acc_col.blue(), 115)

        # Clip bagian bawah mengikuti radius 12px frame luar
        path = QPainterPath()
        r_rect = QRectF(0, -14, self.width(), self.height() + 14)
        path.addRoundedRect(r_rect, 12.0, 12.0)
        p.setClipPath(path)
        p.fillRect(self.rect(), bg_col)

        p.setFont(self._font)
        cw = self._cell_w
        ch = self._cell_h
        ascent = self._ascent
        px = float(self._pad_x)
        py = float(self._pad_y)

        total = self.screen.get_total_lines()
        rows = self.screen.rows
        cols = self.screen.cols
        top_global = max(0, total - rows - self._scroll_offset)
        sel = self._ordered_selection()

        # Clip area teks secara ketat di dalam grid (cols × rows) agar tidak pernah menyentuh scrollbar/tepi
        # (+3.0px kanan hanya untuk bilah kursor 2px saat wrap_pending di kolom terakhir)
        p.save()
        p.setClipRect(QRectF(px - 1.0, py - 1.0, cols * cw + 4.0, rows * ch + 2.0), Qt.ClipOperation.IntersectClip)

        # Precompute font variants once per frame
        font_normal = self._font
        font_bold = QFont(self._font)
        font_bold.setBold(True)
        font_italic = QFont(self._font)
        font_italic.setItalic(True)
        font_bi = QFont(self._font)
        font_bi.setBold(True)
        font_bi.setItalic(True)

        for vr in range(rows):
            gr = top_global + vr
            row_cells = self.screen.get_line(gr)
            if not row_cells:
                continue
            y_top = py + vr * ch
            y_base = y_top + ascent
            limit_c = min(cols, len(row_cells))

            c_idx = 0
            while c_idx < limit_c:
                cell = row_cells[c_idx]
                cell_ch, c_fg, c_bg, c_flags = cell[0], cell[1], cell[2], cell[3]
                is_wide_or_fallback = (len(cell_ch) > 1 or ord(cell_ch) > 0x25FF)
                is_sel = False
                if sel:
                    (sr0, sc0), (sr1, sc1) = sel
                    if sr0 < gr < sr1:
                        is_sel = True
                    elif sr0 == sr1 == gr:
                        is_sel = sc0 <= c_idx <= sc1
                    elif gr == sr0:
                        is_sel = c_idx >= sc0
                    elif gr == sr1:
                        is_sel = c_idx <= sc1

                run_chars = [cell_ch]
                run_len = 1
                if not is_wide_or_fallback:
                    while c_idx + run_len < limit_c:
                        nc = row_cells[c_idx + run_len]
                        n_ch = nc[0]
                        if len(n_ch) > 1 or ord(n_ch) > 0x25FF:
                            break
                        n_sel = False
                        if sel:
                            (sr0, sc0), (sr1, sc1) = sel
                            cc = c_idx + run_len
                            if sr0 < gr < sr1:
                                n_sel = True
                            elif sr0 == sr1 == gr:
                                n_sel = sc0 <= cc <= sc1
                            elif gr == sr0:
                                n_sel = cc >= sc0
                            elif gr == sr1:
                                n_sel = cc <= sc1
                        if nc[1] == c_fg and nc[2] == c_bg and nc[3] == c_flags and n_sel == is_sel:
                            run_chars.append(n_ch)
                            run_len += 1
                        else:
                            break

                fg_q, bg_q = self._resolve_colors(c_fg, c_bg, c_flags, preset)
                x0 = px + c_idx * cw
                rw = run_len * cw

                if bg_q is not None:
                    p.fillRect(QRectF(x0, y_top, rw + 0.5, ch + 0.5), bg_q)
                if is_sel:
                    p.fillRect(QRectF(x0, y_top, rw + 0.5, ch + 0.5), sel_col)

                run_str = "".join(run_chars)
                if run_str.strip():
                    is_b = bool(c_flags & FLAG_BOLD)
                    is_i = bool(c_flags & FLAG_ITALIC)
                    p.setFont(font_bi if (is_b and is_i) else (font_bold if is_b else (font_italic if is_i else font_normal)))
                    p.setPen(fg_q)
                    p.drawText(QPointF(x0, y_base), run_str)

                if c_flags & FLAG_UNDERLINE:
                    p.setPen(QPen(fg_q, 1.0))
                    p.drawLine(QPointF(x0, y_base + 2.0), QPointF(x0 + rw, y_base + 2.0))

                c_idx += run_len

        # Gambar kursor tajam ala macOS Terminal (2px bar berkedip lembut saat fokus, outline saat unfocused)
        if self._scroll_offset == 0 and self.screen.cursor_visible:
            cur_col = max(0, min(cols - 1, self.screen.col))
            cur_row = max(0, min(rows - 1, self.screen.row))
            # Saat wrap_pending di kolom terakhir, kursor berada TEPAT sesudah huruf terakhir (tidak memotong huruf)
            cx = px + (cols * cw if (self.screen.wrap_pending and cur_col == cols - 1) else cur_col * cw)
            cy = py + cur_row * ch
            if self.hasFocus():
                if self._cursor_blink_on:
                    p.fillRect(QRectF(cx, cy + 1.0, 2.0, ch - 2.0), acc_col)
            else:
                box_x = px + cur_col * cw
                p.setPen(QPen(QColor(acc_col.red(), acc_col.green(), acc_col.blue(), 170), 1.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(QRectF(box_x, cy + 1.0, max(5.0, cw - 1.0), ch - 2.0))

        p.restore()

        # Scrollbar ultra-tipis di gutter kanan khusus (terpisah bersih dari area teks)
        sb_len = len(self.screen.scrollback)
        if sb_len > 0 and not self.screen.alt_active:
            track_h = max(20.0, float(self.height()) - 20.0)
            thumb_h = max(24.0, track_h * (rows / float(total)))
            frac = 1.0 - (self._scroll_offset / float(sb_len))
            thumb_y = 10.0 + frac * (track_h - thumb_h)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 70))
            p.drawRoundedRect(QRectF(self.width() - 9.0, thumb_y, 4.0, thumb_h), 2.0, 2.0)


class GedsTerminalWindow(QWidget):
    """Jendela terminal bergaya macOS Sequoia dengan pembeda visual PowerShell vs CMD dan ConPTY asli."""

    def __init__(
        self,
        theme_key: str = "macos_dark",
        initial_shell: str = "powershell",
        start_dir: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Window
            | Qt.WindowType.WindowMinMaxButtonsHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Geds Terminal")
        self.resize(880, 540)
        self.setMinimumSize(560, 340)

        self.theme_key = theme_key if (theme_key in TERMINAL_THEMES and theme_key != "windows_default") else "macos_dark"
        self.initial_shell = "cmd" if initial_shell == "cmd" else "powershell"
        self._drag_pos: Optional[QPoint] = None
        self._is_maximized = False
        self._normal_geom: Optional[QRect] = None
        self._screen_hooked = False
        self._last_screen_name = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(0)

        self.card = QFrame()
        self.card.setObjectName("macTermCard")

        card_lay = QVBoxLayout(self.card)
        card_lay.setContentsMargins(0, 0, 0, 0)
        card_lay.setSpacing(0)

        # --- BARIS 1: TITLEBAR AUTENTIK MACOS TERMINAL ---
        self.titlebar = QWidget()
        self.titlebar.setFixedHeight(38)
        tb_lay = QHBoxLayout(self.titlebar)
        tb_lay.setContentsMargins(14, 0, 12, 0)
        tb_lay.setSpacing(8)

        left_box = QWidget()
        left_box.setFixedWidth(182)
        lb_lay = QHBoxLayout(left_box)
        lb_lay.setContentsMargins(0, 0, 0, 0)
        lb_lay.setSpacing(8)
        b_close = _TrafficLightButton("close", self)
        b_close.clicked.connect(self.close)
        b_min = _TrafficLightButton("min", self)
        b_min.clicked.connect(self.showMinimized)
        b_max = _TrafficLightButton("max", self)
        b_max.clicked.connect(self._toggle_maximize)
        for b in (b_close, b_min, b_max):
            lb_lay.addWidget(b)

        # Badge pembeda langsung jenis shell aktif di sebelah Traffic Lights (PS vs CMD)
        self.shell_badge = QLabel("PS")
        self.shell_badge.setFixedHeight(18)
        self.shell_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lb_lay.addSpacing(4)
        lb_lay.addWidget(self.shell_badge)
        lb_lay.addStretch()
        tb_lay.addWidget(left_box)

        # Judul tengah eksplisit: "PowerShell — folder — W×H" atau "Command Prompt (CMD) — folder — W×H"
        self.title_lbl = QLabel("PowerShell — 100×26")
        self.title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_lbl.setFont(QFont(UI_FONT, 10, QFont.Weight.DemiBold))
        tb_lay.addWidget(self.title_lbl, stretch=1)

        right_box = QWidget()
        right_box.setFixedWidth(182)
        rb_lay = QHBoxLayout(right_box)
        rb_lay.setContentsMargins(0, 0, 0, 0)
        rb_lay.setSpacing(6)
        rb_lay.addStretch()

        self.btn_new_tab = QPushButton("+")
        self.btn_new_tab.setFixedSize(22, 22)
        self.btn_new_tab.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_new_tab.setToolTip(tr("term_new_tab_tip"))
        new_menu = QMenu(self.btn_new_tab)
        new_menu.setStyleSheet(
            f"QMenu {{ background: #1C1E26; color: #FFF; border: 1px solid rgba(255,255,255,0.16); "
            f"border-radius: 8px; padding: 4px; font-family: {UI_FONT}; font-size: 11px; }} "
            f"QMenu::item {{ padding: 5px 14px; border-radius: 5px; }} "
            f"QMenu::item:selected {{ background: #0A84FF; }}"
        )
        act_ps = new_menu.addAction(tr("term_new_ps"))
        act_ps.triggered.connect(lambda: self.add_tab("powershell"))
        act_cmd = new_menu.addAction(tr("term_new_cmd"))
        act_cmd.triggered.connect(lambda: self.add_tab("cmd"))
        self.btn_new_tab.setMenu(new_menu)

        self.cmb_theme = QComboBox()
        self.cmb_theme.setFixedHeight(22)
        self.cmb_theme.setMaximumWidth(142)
        for k, v in TERMINAL_THEMES.items():
            if k != "windows_default":
                self.cmb_theme.addItem(v["name"], k)
        idx = self.cmb_theme.findData(self.theme_key)
        if idx >= 0:
            self.cmb_theme.setCurrentIndex(idx)
        self.cmb_theme.currentIndexChanged.connect(self._on_theme_picked)

        rb_lay.addWidget(self.btn_new_tab)
        rb_lay.addWidget(self.cmb_theme)
        tb_lay.addWidget(right_box)
        card_lay.addWidget(self.titlebar)

        # --- BARIS 2: TAB STRIP PENUH (Tampil lapang saat >= 2 tab terbuka) ---
        self.tab_strip = QWidget()
        self.tab_strip.setFixedHeight(30)
        ts_lay = QHBoxLayout(self.tab_strip)
        ts_lay.setContentsMargins(10, 0, 10, 0)
        ts_lay.setSpacing(4)

        self.tabs = QTabBar()
        self.tabs.setExpanding(True)
        self.tabs.setDrawBase(False)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        ts_lay.addWidget(self.tabs, stretch=1)
        self.tab_strip.hide()
        card_lay.addWidget(self.tab_strip)

        self.sep = QFrame()
        self.sep.setFixedHeight(1)
        card_lay.addWidget(self.sep)

        self.stack = QStackedWidget()
        card_lay.addWidget(self.stack, stretch=1)

        # SizeGrip melayang bersih di pojok kanan bawah (tanpa membuang ruang strip bawah 16px)
        self.size_grip = QSizeGrip(self.card)
        self.size_grip.setFixedSize(14, 14)
        self.size_grip.setStyleSheet("background: transparent;")
        self.size_grip.raise_()

        root.addWidget(self.card)

        self.apply_theme(self.theme_key)
        self.add_tab(self.initial_shell, start_dir)

    def active_shell_mode(self) -> str:
        cur = self.stack.currentWidget()
        if isinstance(cur, _TerminalTabWidget):
            return cur.shell_mode
        return self.initial_shell

    def apply_theme(self, theme_key: str):
        if theme_key not in TERMINAL_THEMES or theme_key == "windows_default":
            theme_key = "macos_dark"
        self.theme_key = theme_key
        preset = TERMINAL_THEMES[theme_key]
        c = QColor(preset["bg"])
        alpha = int(preset.get("alpha", 248))
        rgba_bg = f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha})"
        tb_bg = f"rgba({min(255, c.red() + 24)}, {min(255, c.green() + 24)}, {min(255, c.blue() + 28)}, {min(255, alpha)})"
        strip_bg = f"rgba({min(255, c.red() + 14)}, {min(255, c.green() + 14)}, {min(255, c.blue() + 16)}, {min(255, alpha)})"

        self.card.setStyleSheet(f"""
            QFrame#macTermCard {{
                background-color: {rgba_bg};
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 12px;
            }}
        """)
        self.titlebar.setStyleSheet(f"""
            background-color: {tb_bg};
            border-top-left-radius: 12px;
            border-top-right-radius: 12px;
        """)
        self.tab_strip.setStyleSheet(f"background-color: {strip_bg}; border-top: 1px solid rgba(255,255,255,0.06);")
        self.sep.setStyleSheet("background-color: rgba(255, 255, 255, 0.08); border: none;")
        self.title_lbl.setStyleSheet(f"color: rgba(255, 255, 255, 0.90); font-family: {UI_FONT}; font-weight: 600; background: transparent;")

        self.btn_new_tab.setStyleSheet(f"""
            QPushButton {{
                background: rgba(255,255,255,0.07);
                color: rgba(255,255,255,0.85);
                border: 1px solid rgba(255,255,255,0.10);
                border-radius: 6px;
                font-size: 13px;
                font-weight: 600;
                padding: 0;
            }}
            QPushButton:hover {{ background: rgba(255,255,255,0.16); color: #FFF; }}
            QPushButton::menu-indicator {{ width: 0px; image: none; }}
        """)
        self.cmb_theme.setStyleSheet(f"""
            QComboBox {{
                background: rgba(255,255,255,0.07);
                color: rgba(255,255,255,0.84);
                border: 1px solid rgba(255,255,255,0.10);
                border-radius: 6px;
                padding: 0 8px;
                font-size: 10px;
                font-family: {UI_FONT};
            }}
            QComboBox QAbstractItemView {{ background: #1C1E26; color: #FFF; selection-background-color: #0A84FF; }}
        """)
        self.tabs.setStyleSheet(f"""
            QTabBar::tab {{
                background: rgba(255,255,255,0.03);
                color: rgba(255,255,255,0.58);
                border: 1px solid transparent;
                border-radius: 6px;
                padding: 3px 12px;
                margin: 3px 3px 3px 0;
                font-family: {UI_FONT};
                font-size: 10px;
                font-weight: 600;
            }}
            QTabBar::tab:selected {{
                background: rgba(255,255,255,0.12);
                border: 1px solid rgba(255,255,255,0.12);
                color: #FFFFFF;
            }}
            QTabBar::tab:hover:!selected {{
                background: rgba(255,255,255,0.07);
            }}
        """)
        for i in range(self.stack.count()):
            w = self.stack.widget(i)
            if isinstance(w, _TerminalTabWidget):
                w.apply_theme(theme_key)

    def _on_theme_picked(self):
        tk = self.cmb_theme.currentData()
        if tk:
            self.apply_theme(tk)

    def _update_header_chrome(self):
        cur = self.stack.currentWidget()
        if not isinstance(cur, _TerminalTabWidget):
            return
        cols, rows = cur.get_cols_rows()
        if cur.shell_mode == "cmd":
            self.shell_badge.setText("CMD")
            self.shell_badge.setStyleSheet(
                f"background: rgba(245, 158, 11, 0.20); color: #FBBF24; "
                f"border: 1px solid rgba(245, 158, 11, 0.45); border-radius: 5px; "
                f"padding: 0 7px; font-family: {UI_FONT}; font-size: 9px; font-weight: 700;"
            )
            title_text = f"Command Prompt (CMD) — {cur.sub_title} — {cols}×{rows}"
            self.setWindowTitle(f"Command Prompt (CMD) — {cur.sub_title}")
        else:
            self.shell_badge.setText("PS")
            self.shell_badge.setStyleSheet(
                f"background: rgba(14, 165, 233, 0.22); color: #38BDF8; "
                f"border: 1px solid rgba(56, 189, 248, 0.45); border-radius: 5px; "
                f"padding: 0 8px; font-family: {UI_FONT}; font-size: 9px; font-weight: 700;"
            )
            title_text = f"PowerShell — {cur.sub_title} — {cols}×{rows}"
            self.setWindowTitle(f"PowerShell — {cur.sub_title}")
        self.title_lbl.setText(title_text)

    @staticmethod
    def _format_tab_label(shell_mode: str, sub_title: str) -> str:
        prefix = "CMD" if shell_mode == "cmd" else "PowerShell"
        return f"{prefix} · {sub_title}"

    def add_tab(self, shell_mode: str = "powershell", start_dir: str = "") -> int:
        cur_w = self.stack.currentWidget()
        default_home = os.path.expanduser("~")
        inherited_dir = start_dir or (cur_w.cwd if isinstance(cur_w, _TerminalTabWidget) else default_home)
        term = _TerminalTabWidget(shell_mode=shell_mode, theme_key=self.theme_key, start_dir=inherited_dir, parent=self)
        idx = self.stack.addWidget(term)

        lbl = self._format_tab_label(term.shell_mode, term.sub_title)
        t_idx = self.tabs.addTab(lbl)

        btn_x = QPushButton("✕")
        btn_x.setFixedSize(14, 14)
        btn_x.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_x.setStyleSheet(
            "QPushButton { background: transparent; color: rgba(255,255,255,0.52); border: none; "
            "border-radius: 7px; font-size: 9px; padding: 0; } "
            "QPushButton:hover { background: rgba(255,255,255,0.22); color: #FFF; }"
        )
        btn_x.clicked.connect(lambda checked=False, w=term: self._close_tab_widget(w))
        self.tabs.setTabButton(t_idx, QTabBar.ButtonPosition.LeftSide, btn_x)

        term.title_changed.connect(lambda t, w=term: self._update_tab_title(w, t))
        term.dimensions_changed.connect(self._update_header_chrome)

        self.tabs.setCurrentIndex(t_idx)
        self.stack.setCurrentIndex(idx)
        self.tab_strip.setVisible(self.tabs.count() >= 2)
        self._update_header_chrome()
        term.setFocus()
        return idx

    def _close_tab_widget(self, widget: QWidget):
        idx = self.stack.indexOf(widget)
        if idx >= 0:
            self._close_tab(idx)

    def _update_tab_title(self, widget: _TerminalTabWidget, sub_title: str):
        idx = self.stack.indexOf(widget)
        if 0 <= idx < self.tabs.count():
            self.tabs.setTabText(idx, self._format_tab_label(widget.shell_mode, sub_title))
            if idx == self.stack.currentIndex():
                self._update_header_chrome()

    def _on_tab_changed(self, idx: int):
        if 0 <= idx < self.stack.count():
            self.stack.setCurrentIndex(idx)
            w = self.stack.widget(idx)
            if isinstance(w, _TerminalTabWidget):
                w._commit_resize()
                self._update_header_chrome()
                w.setFocus()

    def _close_tab(self, idx: int):
        if self.tabs.count() <= 1:
            self.close()
            return
        w = self.stack.widget(idx)
        self.stack.removeWidget(w)
        self.tabs.removeTab(idx)
        if isinstance(w, _TerminalTabWidget):
            w.cleanup()
        if w:
            w.deleteLater()
        self.tab_strip.setVisible(self.tabs.count() >= 2)
        self._update_header_chrome()

    def _position_size_grip(self):
        if hasattr(self, "size_grip") and hasattr(self, "card"):
            self.size_grip.move(max(0, self.card.width() - 16), max(0, self.card.height() - 16))
            self.size_grip.raise_()

    def _clamp_to_current_screen(self):
        scr = self.screen()
        if not scr:
            return
        avail = scr.availableGeometry()
        max_w = max(self.minimumWidth(), avail.width() - 16)
        max_h = max(self.minimumHeight(), avail.height() - 16)
        if self.width() > max_w or self.height() > max_h:
            new_w = min(self.width(), max_w)
            new_h = min(self.height(), max_h)
            nx = max(avail.x(), min(self.x(), avail.right() - new_w))
            ny = max(avail.y(), min(self.y(), avail.bottom() - new_h))
            self.setGeometry(nx, ny, new_w, new_h)
        self._position_size_grip()
        for i in range(self.stack.count()):
            w = self.stack.widget(i)
            if isinstance(w, _TerminalTabWidget):
                w.refresh_dpi_metrics(immediate_resize=(i == self.stack.currentIndex()))
        self._update_header_chrome()

    def _on_screen_changed(self, new_screen):
        """Tangani perpindahan monitor beda DPI (misal 150% -> 100%) tanpa jendela melar/terpotong."""
        if not new_screen:
            return
        sname = new_screen.name()
        if sname == self._last_screen_name:
            return
        self._last_screen_name = sname
        # Jalankan segera DAN sesudah WM_DPICHANGED selesai menerapkan resize 1.5x di Qt Windows!
        self._clamp_to_current_screen()
        QTimer.singleShot(0, self._clamp_to_current_screen)
        QTimer.singleShot(80, self._clamp_to_current_screen)

    def event(self, ev: QEvent) -> bool:
        if ev.type() == QEvent.Type.DevicePixelRatioChange:
            QTimer.singleShot(0, self._clamp_to_current_screen)
            QTimer.singleShot(80, self._clamp_to_current_screen)
        return super().event(ev)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._screen_hooked and self.windowHandle():
            self._screen_hooked = True
            scr = self.windowHandle().screen()
            self._last_screen_name = scr.name() if scr else ""
            self.windowHandle().screenChanged.connect(self._on_screen_changed)
        self._position_size_grip()
        cur = self.stack.currentWidget()
        if isinstance(cur, _TerminalTabWidget):
            cur.refresh_dpi_metrics(immediate_resize=True)
        self._update_header_chrome()

    def _toggle_maximize(self):
        if self._is_maximized:
            if self._normal_geom:
                scr = self.screen()
                geom = QRect(self._normal_geom)
                if scr and not scr.availableGeometry().intersects(geom):
                    ag = scr.availableGeometry()
                    w = min(geom.width(), ag.width() - 24)
                    h = min(geom.height(), ag.height() - 24)
                    geom = QRect(ag.x() + (ag.width() - w) // 2, ag.y() + (ag.height() - h) // 2, w, h)
                self.setGeometry(geom)
            self._is_maximized = False
        else:
            self._normal_geom = self.geometry()
            scr = self.screen()
            if scr:
                g = scr.availableGeometry()
                # Hanya sisakan ruang Notch & Dock pada layar utama; di Display 2 manfaatkan layar penuh rapi
                if scr == QApplication.primaryScreen():
                    self.setGeometry(g.adjusted(10, 32, -10, -76))
                else:
                    self.setGeometry(g.adjusted(8, 8, -8, -8))
            self._is_maximized = True
        self._position_size_grip()
        cur = self.stack.currentWidget()
        if isinstance(cur, _TerminalTabWidget):
            cur._commit_resize()
        self._update_header_chrome()

    def keyPressEvent(self, event: QKeyEvent):
        mods = event.modifiers()
        if (mods & Qt.KeyboardModifier.ControlModifier) and (mods & Qt.KeyboardModifier.ShiftModifier):
            if event.key() == Qt.Key.Key_T:
                self.add_tab("powershell")
                return
            if event.key() == Qt.Key.Key_C:
                # Ctrl+Shift+C ditangani viewport jika ada seleksi, atau buka tab baru dengan Ctrl+Shift+M
                pass
            if event.key() == Qt.Key.Key_M:
                self.add_tab("cmd")
                return
            if event.key() == Qt.Key.Key_W:
                self._close_tab(self.stack.currentIndex())
                return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        paint_layered_shadow(p, QRectF(self.card.geometry()), radius=12.0, spread=9, max_alpha=46)
        super().paintEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_size_grip()
        self._update_header_chrome()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton and event.pos().y() <= 48:
            if self._is_maximized:
                self._is_maximized = False
            # Gunakan native OS system move agar drag antar-display beda DPI (150% <-> 100%) 100% mulus!
            wh = self.windowHandle()
            if wh and wh.startSystemMove():
                event.accept()
                return
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton and event.pos().y() <= 48:
            self._toggle_maximize()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._drag_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def closeEvent(self, event):
        for i in range(self.stack.count()):
            w = self.stack.widget(i)
            if isinstance(w, _TerminalTabWidget):
                w.cleanup()
        super().closeEvent(event)
