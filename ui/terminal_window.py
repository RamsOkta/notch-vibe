"""
Geds N&D (Notch & Dock) — Authentic macOS Sequoia Terminal App (PowerShell & CMD)
=================================================================================
Menghadirkan tampilan & pengalaman Terminal.app / iTerm2 khas macOS Sequoia asli di Windows
dengan 100% fungsionalitas asli PowerShell & Command Prompt (CMD):
- Window Titlebar autentik macOS:
  * Traffic Lights (🔴 Tutup, 🟡 Minimize, 🟢 Zoom) di kiri atas.
  * Judul tengah dinamis (`📁 folder — -zsh / cmd — WxH`) persis Terminal.app Apple.
  * Bilah tab penuh di bawah header (hanya tampil saat >= 2 tab, lapang & tidak terpotong).
- Latar belakang tajam & bersih (high-contrast macOS dark charcoal/OLED, tidak tembus buram).
- Shell Inline Sejati (PowerShell & CMD):
  * CMD memakai `@echo off` + sentinel `__GEDS_TERM_READY__` / `__GEDS_TERM_DONE__` sehingga
    prompt bawaan Windows (`D:\\...>`) tidak pernah bocor ke dalam baris input!
  * Prompt bergaya macOS (`Last login: ...` + `user@MacBook folder (branch) % `).
  * ANSI SGR Color Parser lengkap (16 warna & RGB), Tab Autocomplete, ↑/↓ History,
    Ctrl+L Clear, Ctrl+C Copy/Interrupt, Ctrl+V Paste, & Zoom Font (Ctrl+/-).
"""

import os
import re
import getpass
import platform
import subprocess
from datetime import datetime

from PyQt6.QtCore import Qt, QProcess, QPoint, QPointF, QRectF, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QColor, QPainter, QFont, QCursor, QPen,
    QKeyEvent, QTextCharFormat, QTextCursor, QFontMetrics
)
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextEdit, QFrame, QTabBar, QComboBox, QGraphicsDropShadowEffect, QMenu,
    QSizeGrip, QStackedWidget
)

from core.config import IS_WINDOWS, BASE_DIR, FONT_FAMILY, UI_FONT
from core.system_api import TERMINAL_THEMES
from core.i18n import tr


_ANSI_ESCAPE_RE = re.compile(r"\x1b(\[[0-9;?]*[A-Za-z]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])")
_SGR_RE = re.compile(r"^\x1b\[([0-9;]*)m$")
_READY_MARKER = "__GEDS_TERM_READY__"
_DONE_MARKER = "__GEDS_TERM_DONE__"


def _read_git_branch(cwd: str) -> str:
    """Membaca cabang Git aktif secara super cepat (0 subprocess — membaca .git/HEAD langsung)."""
    try:
        cur = os.path.abspath(cwd)
        for _ in range(5):
            head_f = os.path.join(cur, ".git", "HEAD")
            if os.path.isfile(head_f):
                with open(head_f, "r", encoding="utf-8", errors="ignore") as f:
                    txt = f.read().strip()
                if txt.startswith("ref: "):
                    return txt.split("/")[-1]
                return txt[:7]
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
    except Exception:
        pass
    return ""


def _shorten_path_macos(cwd: str) -> str:
    try:
        home = os.path.expanduser("~")
        norm = os.path.normpath(cwd)
        if norm.lower() == home.lower():
            return "~"
        if norm.lower().startswith(home.lower() + os.sep):
            rel = norm[len(home) + 1:].replace("\\", "/")
            parts = rel.split("/")
            return f"~/{'/'.join(parts[-2:])}" if len(parts) > 2 else f"~/{rel}"
        parts = [p for p in norm.replace("\\", "/").split("/") if p]
        if len(parts) > 2:
            return f"{parts[0]}/…/{parts[-1]}"
        return norm.replace("\\", "/")
    except Exception:
        return cwd


class _TrafficLightButton(QPushButton):
    """Tombol Traffic Light autentik macOS (Merah / Kuning / Hijau) dengan simbol halus saat hover."""

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind  # 'close', 'min', 'max'
        self._hovered = False
        self.setFixedSize(12, 12)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setStyleSheet("background: transparent; border: none;")

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        colors = {
            "close": (QColor(255, 95, 86), QColor(224, 68, 62)),
            "min": (QColor(255, 189, 46), QColor(222, 161, 35)),
            "max": (QColor(39, 201, 63), QColor(26, 171, 41)),
        }
        fill, rim = colors.get(self.kind, (QColor(150, 150, 150), QColor(120, 120, 120)))
        r = QRectF(0.5, 0.5, 11.0, 11.0)
        p.setPen(QPen(rim, 0.75))
        p.setBrush(fill)
        p.drawEllipse(r)

        if self._hovered:
            p.setPen(QPen(QColor(25, 12, 8, 210), 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            cx, cy = 6.0, 6.0
            if self.kind == "close":
                p.drawLine(QPointF(cx - 2.3, cy - 2.3), QPointF(cx + 2.3, cy + 2.3))
                p.drawLine(QPointF(cx + 2.3, cy - 2.3), QPointF(cx - 2.3, cy + 2.3))
            elif self.kind == "min":
                p.drawLine(QPointF(cx - 2.7, cy), QPointF(cx + 2.7, cy))
            elif self.kind == "max":
                p.drawLine(QPointF(cx - 2.4, cy), QPointF(cx + 2.4, cy))
                p.drawLine(QPointF(cx, cy - 2.4), QPointF(cx, cy + 2.4))


class _TerminalTabWidget(QTextEdit):
    """
    Konsol Terminal interaktif inline bergaya macOS Terminal.app:
    - Menjalankan PowerShell atau CMD asli via QProcess UTF-8 streaming.
    - Bebas kebocoran prompt Windows (`C:\\...>`) karena CMD memakai `@echo off` + sentinel startup.
    - Mendukung ANSI warna penuh, riwayat perintah (↑/↓), Tab autocomplete, Ctrl+C interrupt/copy, Ctrl+L clear, & zoom.
    """

    title_changed = pyqtSignal(str)
    cwd_changed = pyqtSignal(str)

    def __init__(self, shell_mode: str = "powershell", theme_key: str = "macos_dark", start_dir: str = "", parent=None):
        super().__init__(parent)
        self.shell_mode = shell_mode  # 'powershell' or 'cmd'
        self.theme_key = theme_key
        self.cwd = start_dir if (start_dir and os.path.isdir(start_dir)) else os.path.expanduser("~")
        self.font_size = 11
        self._running_cmd = False
        self._waiting_ready = True
        self._prompt_end_pos = 0
        self._cmd_history: list[str] = []
        self._hist_idx = -1
        self._pending_out_buf = ""
        self._user_name = getpass.getuser()
        self._host_name = "Geds-Terminal"

        self.setAcceptRichText(False)
        self.setUndoRedoEnabled(False)
        self.setCursorWidth(2)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._on_stdout)
        self.proc.finished.connect(self._on_proc_finished)

        self._ready_fallback = QTimer(self)
        self._ready_fallback.setSingleShot(True)
        self._ready_fallback.setInterval(4500)
        self._ready_fallback.timeout.connect(self._ensure_initial_prompt)

        self.apply_theme(theme_key)
        self._start_shell(initial=True)

    def apply_theme(self, theme_key: str):
        self.theme_key = theme_key
        preset = TERMINAL_THEMES.get(theme_key, TERMINAL_THEMES["macos_dark"])
        fg = preset["fg"]
        acc = preset["accent"]
        self.setStyleSheet(f"""
            QTextEdit {{
                background: transparent;
                color: {fg};
                border: none;
                selection-background-color: {acc};
                selection-color: #FFFFFF;
                padding: 10px 14px;
            }}
            QScrollBar:vertical {{ background: transparent; width: 6px; margin: 4px 2px; }}
            QScrollBar::handle:vertical {{ background: rgba(255,255,255,0.20); border-radius: 3px; min-height: 24px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        """)
        f = QFont("Consolas", self.font_size)
        for cand in ("Cascadia Mono", "JetBrains Mono", "SF Mono", "Consolas"):
            f_test = QFont(cand, self.font_size)
            if f_test.exactMatch():
                f = f_test
                break
        f.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(f)

    def get_cols_rows(self) -> tuple[int, int]:
        fm = QFontMetrics(self.font())
        cw = max(6, fm.horizontalAdvance("M"))
        ch = max(12, fm.lineSpacing())
        cols = max(40, int((self.width() - 32) / cw))
        rows = max(12, int((self.height() - 20) / ch))
        return cols, rows

    def _start_shell(self, initial: bool = False):
        if self.proc.state() != QProcess.ProcessState.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(400)

        self._running_cmd = False
        self._waiting_ready = True
        self._pending_out_buf = ""
        self.proc.setWorkingDirectory(self.cwd)

        if initial and self.document().isEmpty():
            login_str = datetime.now().strftime("%a %b %d %H:%M:%S")
            self._append_styled(f"Last login: {login_str} on ttys000\n", QColor(148, 163, 184))

        if not IS_WINDOWS:
            self.proc.start("/bin/bash", ["-i"])
            self.proc.write(f"echo {_READY_MARKER}\n".encode("utf-8"))
        elif self.shell_mode == "cmd":
            # @echo off menjamin CMD tidak pernah mencetak ulang "D:\...>perintah"
            self.proc.start("cmd.exe", ["/Q", "/D", "/K", f"@echo off & chcp 65001>nul & echo {_READY_MARKER}"])
        else:
            init_ps = (
                "$OutputEncoding = [System.Text.Encoding]::UTF8; "
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
                "[Console]::InputEncoding = [System.Text.Encoding]::UTF8; "
                f'Write-Output "{_READY_MARKER}"'
            )
            self.proc.start("powershell.exe", ["-NoLogo", "-NoExit", "-Command", "-"])
            self.proc.write((init_ps + "\n").encode("utf-8"))

        self._ready_fallback.start()

    def _ensure_initial_prompt(self):
        if self._waiting_ready:
            self._waiting_ready = False
            self._pending_out_buf = ""
            self._append_prompt()

    def _append_styled(self, text: str, color: QColor | None = None, bold: bool = False):
        cur = self.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        fmt = QTextCharFormat()
        if color is not None:
            fmt.setForeground(color)
        else:
            preset = TERMINAL_THEMES.get(self.theme_key, TERMINAL_THEMES["macos_dark"])
            fmt.setForeground(QColor(preset["fg"]))
        if bold:
            fmt.setFontWeight(QFont.Weight.Bold)
        cur.setCharFormat(fmt)
        cur.insertText(text)
        self.setTextCursor(cur)
        self.ensureCursorVisible()

    def _append_prompt(self):
        preset = TERMINAL_THEMES.get(self.theme_key, TERMINAL_THEMES["macos_dark"])
        acc = QColor(preset["accent"])
        folder_name = os.path.basename(os.path.normpath(self.cwd)) or self.cwd
        branch = _read_git_branch(self.cwd)

        if self.document().characterCount() > 1:
            last_ch = self.document().characterAt(self.document().characterCount() - 2)
            if last_ch != "\n":
                self._append_styled("\n")

        # Gaya ringkas autentik macOS Terminal (user@MacBook folder (main) %)
        self._append_styled(f"{self._user_name}@{self._host_name} ", QColor(148, 163, 184))
        self._append_styled(f"{folder_name} ", acc, bold=True)
        if branch:
            self._append_styled(f"({branch}) ", QColor(192, 132, 252))
        prompt_sym = "% " if self.shell_mode != "cmd" else "cmd % "
        self._append_styled(prompt_sym, QColor(52, 211, 153), bold=True)

        cur = self.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        self._prompt_end_pos = cur.position()
        self.setTextCursor(cur)
        self.ensureCursorVisible()

        shell_tag = "cmd" if self.shell_mode == "cmd" else "-zsh"
        self.title_changed.emit(f"{folder_name} — {shell_tag}")
        self.cwd_changed.emit(self.cwd)

    def _current_command_text(self) -> str:
        cur = self.textCursor()
        cur.setPosition(self._prompt_end_pos)
        cur.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        return cur.selectedText().replace("\u2029", "\n")

    def _replace_current_command(self, new_cmd: str):
        cur = self.textCursor()
        cur.setPosition(self._prompt_end_pos)
        cur.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
        fmt = QTextCharFormat()
        preset = TERMINAL_THEMES.get(self.theme_key, TERMINAL_THEMES["macos_dark"])
        fmt.setForeground(QColor(preset["fg"]))
        cur.setCharFormat(fmt)
        cur.insertText(new_cmd)
        self.setTextCursor(cur)

    def _on_stdout(self):
        raw = bytes(self.proc.readAllStandardOutput()).decode("utf-8", errors="replace")
        if not raw:
            return
        self._pending_out_buf += raw

        # Abaikan noise startup (seperti "Microsoft Windows..." atau prompt awal CMD) hingga sentinel READY
        if self._waiting_ready:
            if _READY_MARKER in self._pending_out_buf:
                _, after = self._pending_out_buf.split(_READY_MARKER, 1)
                self._waiting_ready = False
                self._ready_fallback.stop()
                # Bersihkan sisa newline dari marker
                self._pending_out_buf = after.lstrip("\r\n")
                self._append_prompt()
            return

        if _READY_MARKER in self._pending_out_buf:
            self._pending_out_buf = re.sub(rf"^{re.escape(_READY_MARKER)}\r?\n?", "", self._pending_out_buf, flags=re.MULTILINE)
            self._pending_out_buf = self._pending_out_buf.replace(_READY_MARKER, "")
            if not self._pending_out_buf:
                return

        if _DONE_MARKER in self._pending_out_buf:
            before, rest = self._pending_out_buf.split(_DONE_MARKER, 1)
            if "\n" in rest:
                cwd_line, tail = rest.split("\n", 1)
                new_cwd = cwd_line.strip().strip("\r")
                if new_cwd and os.path.isdir(new_cwd):
                    self.cwd = new_cwd
                # Simpan sisa tail (biasanya kosong) di buffer; jangan pernah cetak di belakang prompt baru!
                self._pending_out_buf = ""
                if before:
                    self._render_ansi_output(before)
                self._running_cmd = False
                self._append_prompt()
                if tail.strip():
                    self._pending_out_buf = tail
                return
            return

        # Flush sebagian output streaming agar perintah panjang (ping/server/python) muncul real-time
        if "\n" in self._pending_out_buf or len(self._pending_out_buf) > 256:
            idx = self._pending_out_buf.rfind("\n")
            if idx >= 0:
                chunk = self._pending_out_buf[: idx + 1]
                self._pending_out_buf = self._pending_out_buf[idx + 1 :]
                self._render_ansi_output(chunk)

    def _render_ansi_output(self, text: str):
        clean_text = text.replace("\r\n", "\n").replace("\r", "")
        preset = TERMINAL_THEMES.get(self.theme_key, TERMINAL_THEMES["macos_dark"])
        base_fg = QColor(preset["fg"])
        pal = [QColor(c) for c in preset["palette"]] if len(preset.get("palette", [])) == 16 else []

        def ansi_color(idx: int) -> QColor:
            if pal and 0 <= idx < len(pal):
                return pal[idx]
            return base_fg

        cur_fg = base_fg
        cur_bold = False
        pos = 0
        cur = self.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)

        for m in _ANSI_ESCAPE_RE.finditer(clean_text):
            if m.start() > pos:
                seg = clean_text[pos:m.start()]
                fmt = QTextCharFormat()
                fmt.setForeground(cur_fg)
                if cur_bold:
                    fmt.setFontWeight(QFont.Weight.Bold)
                cur.setCharFormat(fmt)
                cur.insertText(seg)
            seq = m.group(0)
            sgr = _SGR_RE.match(seq)
            if sgr:
                codes = [int(x) for x in sgr.group(1).split(";") if x.isdigit()] or [0]
                i = 0
                while i < len(codes):
                    c = codes[i]
                    if c == 0:
                        cur_fg = base_fg
                        cur_bold = False
                    elif c == 1:
                        cur_bold = True
                    elif c == 22:
                        cur_bold = False
                    elif 30 <= c <= 37:
                        cur_fg = ansi_color(c - 30)
                    elif 90 <= c <= 97:
                        cur_fg = ansi_color(8 + (c - 90))
                    elif c == 39:
                        cur_fg = base_fg
                    elif c == 38 and i + 4 < len(codes) and codes[i + 1] == 2:
                        cur_fg = QColor(codes[i + 2], codes[i + 3], codes[i + 4])
                        i += 4
                    i += 1
            pos = m.end()

        if pos < len(clean_text):
            fmt = QTextCharFormat()
            fmt.setForeground(cur_fg)
            if cur_bold:
                fmt.setFontWeight(QFont.Weight.Bold)
            cur.setCharFormat(fmt)
            cur.insertText(clean_text[pos:])

        self.setTextCursor(cur)
        self.ensureCursorVisible()

    def _execute_line(self, cmd: str):
        stripped = cmd.strip()
        if stripped in ("cls", "clear"):
            self.clear_terminal()
            return
        if stripped in ("exit", "quit"):
            self._append_styled("\n[Process completed]\n", QColor(148, 163, 184))
            return

        if stripped:
            if not self._cmd_history or self._cmd_history[-1] != stripped:
                self._cmd_history.append(stripped)
            self._hist_idx = len(self._cmd_history)

        self._append_styled("\n")
        if not stripped:
            self._append_prompt()
            return

        if self._waiting_ready:
            self._waiting_ready = False
            self._ready_fallback.stop()

        if self.proc.state() == QProcess.ProcessState.NotRunning:
            self._start_shell(initial=False)

        self._running_cmd = True
        self._pending_out_buf = ""

        if not IS_WINDOWS:
            wrapped = f'{cmd}; echo "{_DONE_MARKER}$PWD"\n'
        elif self.shell_mode == "cmd":
            # Pastikan echo off tetap aktif meski user memanggil batch script (.bat) yang mengubah echo!
            wrapped = f"{cmd} & @echo off & echo {_DONE_MARKER}%CD%\n"
        else:
            wrapped = f'{cmd}; Write-Output ("{_DONE_MARKER}" + (Get-Location).Path)\n'

        self.proc.write(wrapped.encode("utf-8"))

    def interrupt_or_reset(self):
        """Menghentikan proses anak aktif (^C) dan memulihkan prompt tanpa kehilangan direktori kerja."""
        pid = self.proc.processId()
        if pid and IS_WINDOWS and self._running_cmd:
            try:
                subprocess.run(
                    ["taskkill", "/T", "/F", "/PID", str(pid)],
                    capture_output=True, timeout=2,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
                )
            except Exception:
                self.proc.kill()
        else:
            self.proc.kill()
        self._pending_out_buf = ""
        self._running_cmd = False
        self._append_styled("^C\n", QColor(248, 113, 113), bold=True)
        self._start_shell(initial=False)

    def clear_terminal(self):
        self.clear()
        self._pending_out_buf = ""
        self._append_prompt()

    def _autocomplete_tab(self):
        cur_txt = self._current_command_text()
        if not cur_txt:
            return
        parts = cur_txt.split(" ")
        last = parts[-1]
        if not last:
            return
        search_dir = self.cwd
        prefix = last
        if os.sep in last or "/" in last:
            d, base = os.path.split(last)
            cand_dir = d if os.path.isabs(d) else os.path.join(self.cwd, d)
            if os.path.isdir(cand_dir):
                search_dir = cand_dir
                prefix = base
        try:
            matches = [n for n in os.listdir(search_dir) if n.lower().startswith(prefix.lower())]
            if matches:
                chosen = matches[0]
                if len(matches) == 1 and os.path.isdir(os.path.join(search_dir, chosen)):
                    chosen += os.sep
                parent_part = os.path.split(last)[0]
                new_last = os.path.join(parent_part, chosen) if parent_part else chosen
                if " " in new_last and not new_last.startswith('"'):
                    new_last = f'"{new_last}"'
                parts[-1] = new_last
                self._replace_current_command(" ".join(parts))
        except Exception:
            pass

    def _on_proc_finished(self):
        self._running_cmd = False

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        mods = event.modifiers()

        if (mods & Qt.KeyboardModifier.ControlModifier) and key in (Qt.Key.Key_Equal, Qt.Key.Key_Plus):
            self.font_size = min(20, self.font_size + 1)
            self.apply_theme(self.theme_key)
            return
        if (mods & Qt.KeyboardModifier.ControlModifier) and key == Qt.Key.Key_Minus:
            self.font_size = max(8, self.font_size - 1)
            self.apply_theme(self.theme_key)
            return

        if (mods & Qt.KeyboardModifier.ControlModifier) and key == Qt.Key.Key_L:
            self.clear_terminal()
            return

        if (mods & Qt.KeyboardModifier.ControlModifier) and key == Qt.Key.Key_C:
            if self.textCursor().hasSelection():
                self.copy()
            else:
                if self._running_cmd:
                    self.interrupt_or_reset()
                else:
                    self._append_styled("^C\n", QColor(248, 113, 113))
                    self._append_prompt()
            return

        if (mods & Qt.KeyboardModifier.ControlModifier) and key == Qt.Key.Key_V:
            cb = QApplication.clipboard()
            if cb and cb.text():
                cur = self.textCursor()
                if cur.position() < self._prompt_end_pos:
                    cur.movePosition(QTextCursor.MoveOperation.End)
                    self.setTextCursor(cur)
                self.insertPlainText(cb.text().replace("\r\n", " ").replace("\n", " "))
            return

        cur = self.textCursor()
        if cur.position() < self._prompt_end_pos and key not in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            cur.movePosition(QTextCursor.MoveOperation.End)
            self.setTextCursor(cur)

        if self._running_cmd:
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                txt = self._current_command_text()
                self._append_styled("\n")
                self._prompt_end_pos = self.textCursor().position()
                self.proc.write((txt + "\n").encode("utf-8"))
                return
            super().keyPressEvent(event)
            return

        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            cmd = self._current_command_text()
            self._execute_line(cmd)
            return
        if key == Qt.Key.Key_Backspace:
            if cur.hasSelection():
                if cur.selectionStart() < self._prompt_end_pos:
                    return
            elif cur.position() <= self._prompt_end_pos:
                return
        if key == Qt.Key.Key_Left and cur.position() <= self._prompt_end_pos:
            return
        if key == Qt.Key.Key_Home:
            cur.setPosition(self._prompt_end_pos)
            self.setTextCursor(cur)
            return
        if key == Qt.Key.Key_Up:
            if self._cmd_history and self._hist_idx > 0:
                self._hist_idx -= 1
                self._replace_current_command(self._cmd_history[self._hist_idx])
            elif self._cmd_history and self._hist_idx == -1:
                self._hist_idx = len(self._cmd_history) - 1
                self._replace_current_command(self._cmd_history[self._hist_idx])
            return
        if key == Qt.Key.Key_Down:
            if self._cmd_history and 0 <= self._hist_idx < len(self._cmd_history) - 1:
                self._hist_idx += 1
                self._replace_current_command(self._cmd_history[self._hist_idx])
            else:
                self._hist_idx = len(self._cmd_history)
                self._replace_current_command("")
            return
        if key == Qt.Key.Key_Tab:
            self._autocomplete_tab()
            return

        super().keyPressEvent(event)

    def _show_context_menu(self, pos: QPoint):
        menu = QMenu(self)
        menu.setStyleSheet(f"QMenu {{ background: #1C1E26; color: #FFF; border: 1px solid rgba(255,255,255,0.16); border-radius: 8px; padding: 4px; font-family: {FONT_FAMILY}; font-size: 11px; }} QMenu::item {{ padding: 5px 14px; border-radius: 5px; }} QMenu::item:selected {{ background: #0A84FF; }}")
        act_copy = menu.addAction(tr("btn_copy"))
        act_copy.setEnabled(self.textCursor().hasSelection())
        act_copy.triggered.connect(self.copy)
        act_paste = menu.addAction("Paste")
        act_paste.triggered.connect(lambda: self.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)))
        menu.addSeparator()
        act_clr = menu.addAction(tr("btn_clear"))
        act_clr.triggered.connect(self.clear_terminal)
        menu.exec(self.mapToGlobal(pos))

    def cleanup(self):
        try:
            if self.proc.state() != QProcess.ProcessState.NotRunning:
                self.proc.kill()
                self.proc.waitForFinished(300)
        except Exception:
            pass


class GedsTerminalWindow(QWidget):
    """Jendela macOS Sequoia Terminal.app autentik (Traffic Lights, judul terpusat, & tab strip lapang)."""

    def __init__(self, theme_key: str = "macos_dark", initial_shell: str = "powershell", start_dir: str = "", parent=None):
        super().__init__(parent)
        self.theme_key = theme_key if theme_key in TERMINAL_THEMES and theme_key != "windows_default" else "macos_dark"
        self._drag_pos: QPoint | None = None
        self._is_maximized = False
        self._normal_geom = None
        self._active_title_base = "Iseng Aja — -zsh"

        self.setWindowTitle("Geds macOS Terminal")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(860, 540)
        self.setMinimumSize(540, 340)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)

        self.card = QFrame(self)
        self.card.setObjectName("macTermCard")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(36)
        shadow.setColor(QColor(0, 0, 0, 185))
        shadow.setOffset(0, 12)
        self.card.setGraphicsEffect(shadow)

        card_lay = QVBoxLayout(self.card)
        card_lay.setContentsMargins(0, 0, 0, 0)
        card_lay.setSpacing(0)

        # --- BARIS 1: TITLEBAR AUTENTIK MACOS TERMINAL (Traffic Lights Kiri | Judul Tengah | Aksi Kanan) ---
        self.titlebar = QWidget()
        self.titlebar.setFixedHeight(36)
        tb_lay = QHBoxLayout(self.titlebar)
        tb_lay.setContentsMargins(14, 0, 12, 0)
        tb_lay.setSpacing(8)

        left_box = QWidget()
        left_box.setFixedWidth(168)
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
        lb_lay.addStretch()
        tb_lay.addWidget(left_box)

        # Judul Tengah khas Apple Terminal.app: "folder — -zsh — 110×25"
        self.title_lbl = QLabel("Terminal — -zsh — 100×30")
        self.title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_lbl.setFont(QFont(UI_FONT, 10, QFont.Weight.DemiBold))
        tb_lay.addWidget(self.title_lbl, stretch=1)

        right_box = QWidget()
        right_box.setFixedWidth(168)
        rb_lay = QHBoxLayout(right_box)
        rb_lay.setContentsMargins(0, 0, 0, 0)
        rb_lay.setSpacing(6)
        rb_lay.addStretch()

        self.btn_new_tab = QPushButton("+")
        self.btn_new_tab.setFixedSize(22, 22)
        self.btn_new_tab.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_new_tab.setToolTip("New Tab (PowerShell / CMD)")
        new_menu = QMenu(self.btn_new_tab)
        new_menu.setStyleSheet(f"QMenu {{ background: #1C1E26; color: #FFF; border: 1px solid rgba(255,255,255,0.16); border-radius: 8px; padding: 4px; font-family: {UI_FONT}; font-size: 11px; }} QMenu::item {{ padding: 5px 14px; border-radius: 5px; }} QMenu::item:selected {{ background: #0A84FF; }}")
        act_ps = new_menu.addAction("New PowerShell Tab (-zsh style)")
        act_ps.triggered.connect(lambda: self.add_tab("powershell"))
        act_cmd = new_menu.addAction("New Command Prompt Tab (CMD)")
        act_cmd.triggered.connect(lambda: self.add_tab("cmd"))
        self.btn_new_tab.setMenu(new_menu)

        self.cmb_theme = QComboBox()
        self.cmb_theme.setFixedHeight(22)
        self.cmb_theme.setMaximumWidth(136)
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

        # --- BARIS 2: MACOS TAB STRIP PENUH (Tampil lapang saat >= 2 tab terbuka) ---
        self.tab_strip = QWidget()
        self.tab_strip.setFixedHeight(28)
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

        grip_row = QHBoxLayout()
        grip_row.setContentsMargins(0, 0, 4, 4)
        grip_row.addStretch()
        self.size_grip = QSizeGrip(self.card)
        self.size_grip.setFixedSize(12, 12)
        self.size_grip.setStyleSheet("background: transparent;")
        grip_row.addWidget(self.size_grip)
        card_lay.addLayout(grip_row)

        root.addWidget(self.card)

        self.apply_theme(self.theme_key)
        self.add_tab(initial_shell, start_dir)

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
        self.title_lbl.setStyleSheet(f"color: rgba(255, 255, 255, 0.88); font-family: {UI_FONT}; font-weight: 600; background: transparent;")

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
                border: 1px solid rgba(255,255,255,0.10);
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

    def _sync_titlebar_dimensions(self):
        cur = self.stack.currentWidget()
        if isinstance(cur, _TerminalTabWidget):
            cols, rows = cur.get_cols_rows()
            self.title_lbl.setText(f"{self._active_title_base} — {cols}×{rows}")

    def add_tab(self, shell_mode: str = "powershell", start_dir: str = ""):
        cur_w = self.stack.currentWidget()
        inherited_dir = start_dir or (cur_w.cwd if isinstance(cur_w, _TerminalTabWidget) else BASE_DIR)
        term = _TerminalTabWidget(shell_mode=shell_mode, theme_key=self.theme_key, start_dir=inherited_dir, parent=self)
        idx = self.stack.addWidget(term)
        folder = os.path.basename(os.path.normpath(inherited_dir)) or inherited_dir
        lbl = f"{folder} — {'cmd' if shell_mode == 'cmd' else '-zsh'}"
        t_idx = self.tabs.addTab(lbl)

        btn_x = QPushButton("✕")
        btn_x.setFixedSize(14, 14)
        btn_x.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_x.setStyleSheet("QPushButton { background: transparent; color: rgba(255,255,255,0.52); border: none; border-radius: 7px; font-size: 9px; padding: 0; } QPushButton:hover { background: rgba(255,255,255,0.22); color: #FFF; }")
        btn_x.clicked.connect(lambda checked=False, w=term: self._close_tab_widget(w))
        self.tabs.setTabButton(t_idx, QTabBar.ButtonPosition.LeftSide, btn_x)

        term.title_changed.connect(lambda t, w=term: self._update_tab_title(w, t))
        self.tabs.setCurrentIndex(t_idx)
        self.stack.setCurrentIndex(idx)
        self.tab_strip.setVisible(self.tabs.count() >= 2)
        self._active_title_base = lbl
        self._sync_titlebar_dimensions()
        term.setFocus()

    def _close_tab_widget(self, widget: QWidget):
        idx = self.stack.indexOf(widget)
        if idx >= 0:
            self._close_tab(idx)

    def _update_tab_title(self, widget: QWidget, title: str):
        idx = self.stack.indexOf(widget)
        if 0 <= idx < self.tabs.count():
            self.tabs.setTabText(idx, title)
            if idx == self.stack.currentIndex():
                self._active_title_base = title
                self._sync_titlebar_dimensions()

    def _on_tab_changed(self, idx: int):
        if 0 <= idx < self.stack.count():
            self.stack.setCurrentIndex(idx)
            w = self.stack.widget(idx)
            if w:
                self._active_title_base = self.tabs.tabText(idx)
                self._sync_titlebar_dimensions()
                w.setFocus()

    def _close_tab(self, idx: int):
        if self.tabs.count() <= 1:
            self.close()
            return
        w = self.stack.widget(idx)
        self.tabs.removeTab(idx)
        if w:
            self.stack.removeWidget(w)
            if isinstance(w, _TerminalTabWidget):
                w.cleanup()
            w.deleteLater()
        self.tab_strip.setVisible(self.tabs.count() >= 2)

    def _toggle_maximize(self):
        if self._is_maximized:
            if self._normal_geom:
                self.setGeometry(self._normal_geom)
            self._is_maximized = False
        else:
            self._normal_geom = self.geometry()
            scr = self.screen() or QApplication.primaryScreen()
            if scr:
                self.setGeometry(scr.availableGeometry())
            self._is_maximized = True
        QTimer.singleShot(20, self._sync_titlebar_dimensions)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync_titlebar_dimensions()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 46:
            self._drag_pos = event.globalPosition().toPoint() - self.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.position().y() <= 46:
            self._toggle_maximize()
            return
        super().mouseDoubleClickEvent(event)

    def closeEvent(self, event):
        for i in range(self.stack.count()):
            w = self.stack.widget(i)
            if isinstance(w, _TerminalTabWidget):
                w.cleanup()
        super().closeEvent(event)
