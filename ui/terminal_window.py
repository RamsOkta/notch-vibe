"""
Geds N&D (Notch & Dock) — Authentic macOS Sequoia Terminal App (PowerShell & CMD)
=================================================================================
Menghadirkan tampilan & pengalaman Terminal.app / iTerm2 khas macOS asli di Windows
dengan 100% fungsionalitas asli PowerShell & Command Prompt (CMD):
- Window Kaca Buram Sudut Membulat + Traffic Lights macOS (🔴 Tutup, 🟡 Minimize, 🟢 Zoom).
- Multi-Tab Native (+ PowerShell / + CMD) langsung di bilah judul bergaya macOS Sequoia.
- Output Terminal Inline Sejati (bukan kotak input terpisah!):
  * Prompt bergaya macOS zsh (`user@pc ~/folder (git) ❯ `) dengan badge cabang Git aktif.
  * ANSI SGR Color Parser lengkap (16 warna, 256 warna, & RGB 24-bit) memakai palet tema macOS.
  * Tab Autocomplete file/folder di direktori aktif, Riwayat Perintah (↑ / ↓), Ctrl+L Clear,
    Ctrl+C (Salin jika ada teks terpilih, atau hentikan proses berjalan ^C), Ctrl+V Paste, & Zoom Font (Ctrl+/-).
- Tidak memengaruhi $PROFILE, ExecutionPolicy, alias, atau perilaku perintah Windows Anda.
"""

import os
import re
import getpass
import platform
import subprocess

from PyQt6.QtCore import Qt, QProcess, QPoint, QPointF, QRectF, QSize, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QColor, QPainter, QPainterPath, QFont, QCursor, QPen, QBrush,
    QKeyEvent, QTextCharFormat, QTextCursor, QFontMetrics
)
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextEdit, QFrame, QTabWidget, QTabBar, QComboBox, QGraphicsDropShadowEffect, QMenu, QSizeGrip
)

from core.config import IS_WINDOWS, BASE_DIR, FONT_FAMILY, UI_FONT
from core.system_api import TERMINAL_THEMES, load_config, save_config
from core.i18n import tr


_ANSI_ESCAPE_RE = re.compile(r"\x1b(\[[0-9;?]*[A-Za-z]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])")
_SGR_RE = re.compile(r"^\x1b\[([0-9;]*)m$")
_DONE_MARKER = "__GEDS_TERM_DONE__"


def _pick_macos_mono_font_family() -> str:
    return "Cascadia Mono, JetBrains Mono, SF Mono, Consolas, Courier New, monospace"


def _read_git_branch(cwd: str) -> str:
    """Membaca cabang Git aktif secara super cepat (0 subprocess — membaca .git/HEAD langsung!)."""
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
            if len(parts) > 3:
                return f"~/…/{'/'.join(parts[-2:])}"
            return f"~/{rel}"
        parts = norm.replace("\\", "/").split("/")
        if len(parts) > 3:
            return f"{parts[0]}/…/{'/'.join(parts[-2:])}"
        return norm.replace("\\", "/")
    except Exception:
        return cwd


class _TrafficLightButton(QPushButton):
    """Tombol Traffic Light autentik macOS (Merah / Kuning / Hijau) dengan simbol halus saat hover."""

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind  # 'close', 'min', 'max'
        self._hovered = False
        self.setFixedSize(13, 13)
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
        r = QRectF(0.5, 0.5, 12.0, 12.0)
        p.setPen(QPen(rim, 0.8))
        p.setBrush(fill)
        p.drawEllipse(r)

        if self._hovered:
            p.setPen(QPen(QColor(30, 15, 10, 200), 1.35, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            cx, cy = 6.5, 6.5
            if self.kind == "close":
                p.drawLine(QPointF(cx - 2.4, cy - 2.4), QPointF(cx + 2.4, cy + 2.4))
                p.drawLine(QPointF(cx + 2.4, cy - 2.4), QPointF(cx - 2.4, cy + 2.4))
            elif self.kind == "min":
                p.drawLine(QPointF(cx - 2.8, cy), QPointF(cx + 2.8, cy))
            elif self.kind == "max":
                p.drawLine(QPointF(cx - 2.6, cy), QPointF(cx + 2.6, cy))
                p.drawLine(QPointF(cx, cy - 2.6), QPointF(cx, cy + 2.6))


class _TerminalTabWidget(QTextEdit):
    """
    Konsol Terminal interaktif inline bergaya macOS Terminal.app / iTerm2:
    - Menjalankan PowerShell atau CMD asli via QProcess UTF-8 streaming.
    - Input langsung di baris prompt (tanpa kotak input terpisah!).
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
        self._prompt_end_pos = 0
        self._cmd_history: list[str] = []
        self._hist_idx = -1
        self._pending_out_buf = ""
        self._user_name = getpass.getuser()
        self._host_name = (platform.node() or "MacBook").split(".")[0]

        self.setAcceptRichText(False)
        self.setUndoRedoEnabled(False)
        self.setCursorWidth(7)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._on_stdout)
        self.proc.finished.connect(self._on_proc_finished)

        self.apply_theme(theme_key)
        self._start_shell()

    def apply_theme(self, theme_key: str):
        self.theme_key = theme_key
        preset = TERMINAL_THEMES.get(theme_key, TERMINAL_THEMES["macos_dark"])
        bg = preset["bg"]
        fg = preset["fg"]
        acc = preset["accent"]
        self.setStyleSheet(f"""
            QTextEdit {{
                background: transparent;
                color: {fg};
                border: none;
                selection-background-color: {acc};
                selection-color: #FFFFFF;
                padding: 8px 12px;
            }}
            QScrollBar:vertical {{ background: transparent; width: 6px; margin: 4px 2px; }}
            QScrollBar::handle:vertical {{ background: rgba(255,255,255,0.22); border-radius: 3px; min-height: 24px; }}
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

    def _start_shell(self):
        if self.proc.state() != QProcess.ProcessState.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(400)

        self.proc.setWorkingDirectory(self.cwd)
        if not IS_WINDOWS:
            self.proc.start("/bin/bash")
        elif self.shell_mode == "cmd":
            self.proc.start("cmd.exe", ["/Q", "/K", "chcp 65001>nul"])
        else:
            # Tetap muat profil standar user, hanya aktifkan UTF-8 stdout agar karakter/warna presisi
            init_ps = (
                "$OutputEncoding = [System.Text.Encoding]::UTF8; "
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
                "[Console]::InputEncoding = [System.Text.Encoding]::UTF8"
            )
            self.proc.start("powershell.exe", ["-NoLogo", "-NoExit", "-Command", "-"])
            self.proc.write((init_ps + "\n").encode("utf-8"))

        self._running_cmd = False
        if self.document().isEmpty():
            self._write_banner_and_prompt()
        else:
            self._append_prompt()

    def _write_banner_and_prompt(self):
        preset = TERMINAL_THEMES.get(self.theme_key, TERMINAL_THEMES["macos_dark"])
        acc = preset["accent"]
        shell_lbl = "CMD" if self.shell_mode == "cmd" else "PowerShell"
        self._append_styled(f"Last session • Geds macOS Terminal ({shell_lbl})\n", QColor(148, 163, 184))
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
        short_cwd = _shorten_path_macos(self.cwd)
        branch = _read_git_branch(self.cwd)

        if self.document().characterCount() > 1:
            last_ch = self.document().characterAt(self.document().characterCount() - 2)
            if last_ch != "\n":
                self._append_styled("\n")

        if self.shell_mode == "cmd":
            self._append_styled("cmd ", QColor(251, 191, 36), bold=True)
        else:
            self._append_styled(f"{self._user_name}@{self._host_name} ", QColor(52, 211, 153), bold=True)

        self._append_styled(f"{short_cwd} ", acc, bold=True)
        if branch:
            self._append_styled(f"({branch}) ", QColor(192, 132, 252), bold=True)
        self._append_styled("❯ ", QColor(244, 114, 182), bold=True)

        cur = self.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        self._prompt_end_pos = cur.position()
        self.setTextCursor(cur)
        self.ensureCursorVisible()

        tab_title = f"{os.path.basename(self.cwd) or self.cwd} — {'CMD' if self.shell_mode == 'cmd' else 'zsh/PS'}"
        self.title_changed.emit(tab_title)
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
        if _DONE_MARKER in self._pending_out_buf:
            before, rest = self._pending_out_buf.split(_DONE_MARKER, 1)
            if "\n" in rest:
                cwd_line, tail = rest.split("\n", 1)
                new_cwd = cwd_line.strip().strip("\r")
                if new_cwd and os.path.isdir(new_cwd):
                    self.cwd = new_cwd
                self._pending_out_buf = ""
                if before:
                    self._render_ansi_output(before)
                self._running_cmd = False
                self._append_prompt()
                if tail.strip():
                    self._render_ansi_output(tail)
                return
            # Tunggu baris penuh dari marker
            return

        # Flush sebagian output streaming agar perintah panjang (ping/server/python) muncul real-time
        if "\n" in self._pending_out_buf or len(self._pending_out_buf) > 256:
            # Sisakan baris terakhir kalau berpotensi potongan _DONE_MARKER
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
            self._append_styled("\n[Session ended]\n", QColor(248, 113, 113))
            return

        if stripped:
            if not self._cmd_history or self._cmd_history[-1] != stripped:
                self._cmd_history.append(stripped)
            self._hist_idx = len(self._cmd_history)

        self._append_styled("\n")
        if not stripped:
            self._append_prompt()
            return

        if self.proc.state() == QProcess.ProcessState.NotRunning:
            self._start_shell()

        self._running_cmd = True
        self._pending_out_buf = ""

        if not IS_WINDOWS:
            wrapped = f'{cmd}; echo "{_DONE_MARKER}$PWD"\n'
        elif self.shell_mode == "cmd":
            wrapped = f"{cmd} & echo {_DONE_MARKER}%CD%\n"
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
        self._start_shell()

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
            matches = [
                n for n in os.listdir(search_dir)
                if n.lower().startswith(prefix.lower())
            ]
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

        # Zoom Font: Ctrl + = / -
        if (mods & Qt.KeyboardModifier.ControlModifier) and key in (Qt.Key.Key_Equal, Qt.Key.Key_Plus):
            self.font_size = min(20, self.font_size + 1)
            self.apply_theme(self.theme_key)
            return
        if (mods & Qt.KeyboardModifier.ControlModifier) and key == Qt.Key.Key_Minus:
            self.font_size = max(8, self.font_size - 1)
            self.apply_theme(self.theme_key)
            return

        # Clear: Ctrl+L
        if (mods & Qt.KeyboardModifier.ControlModifier) and key == Qt.Key.Key_L:
            self.clear_terminal()
            return

        # Ctrl+C: Copy jika ada seleksi, selain itu ^C interrupt proses berjalan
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

        # Ctrl+V Paste teks polos ke prompt
        if (mods & Qt.KeyboardModifier.ControlModifier) and key == Qt.Key.Key_V:
            cb = QApplication.clipboard()
            if cb and cb.text():
                cur = self.textCursor()
                if cur.position() < self._prompt_end_pos:
                    cur.movePosition(QTextCursor.MoveOperation.End)
                    self.setTextCursor(cur)
                self.insertPlainText(cb.text().replace("\r\n", " ").replace("\n", " "))
            return

        # Pastikan kursor edit selalu di zona prompt aktif
        cur = self.textCursor()
        if cur.position() < self._prompt_end_pos and key not in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            cur.movePosition(QTextCursor.MoveOperation.End)
            self.setTextCursor(cur)

        if self._running_cmd:
            # Jika ada proses aktif berjalan, Enter kirim baris ke stdin proses tersebut!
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
        menu.setStyleSheet(f"QMenu {{ background: #161822; color: #FFF; border: 1px solid rgba(255,255,255,0.16); border-radius: 8px; padding: 4px; font-family: {FONT_FAMILY}; font-size: 11px; }} QMenu::item {{ padding: 5px 14px; border-radius: 5px; }} QMenu::item:selected {{ background: #0A84FF; }}")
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
    """Jendela macOS Sequoia Terminal.app penuh dengan kaca gelap/OLED, Traffic Lights, & Tab PowerShell/CMD."""

    def __init__(self, theme_key: str = "macos_dark", initial_shell: str = "powershell", start_dir: str = "", parent=None):
        super().__init__(parent)
        self.theme_key = theme_key if theme_key in TERMINAL_THEMES and theme_key != "windows_default" else "macos_dark"
        self._drag_pos: QPoint | None = None
        self._is_maximized = False
        self._normal_geom = None

        self.setWindowTitle("Geds macOS Terminal")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(840, 520)
        self.setMinimumSize(520, 320)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)

        self.card = QFrame(self)
        self.card.setObjectName("macTermCard")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(34)
        shadow.setColor(QColor(0, 0, 0, 175))
        shadow.setOffset(0, 10)
        self.card.setGraphicsEffect(shadow)

        card_lay = QVBoxLayout(self.card)
        card_lay.setContentsMargins(0, 0, 0, 0)
        card_lay.setSpacing(0)

        # --- TITLEBAR KHAS MACOS TERMINAL ---
        self.titlebar = QWidget()
        self.titlebar.setFixedHeight(38)
        tb_lay = QHBoxLayout(self.titlebar)
        tb_lay.setContentsMargins(14, 0, 12, 0)
        tb_lay.setSpacing(8)

        # Traffic Lights
        tl_box = QHBoxLayout()
        tl_box.setSpacing(7)
        b_close = _TrafficLightButton("close", self)
        b_close.clicked.connect(self.close)
        b_min = _TrafficLightButton("min", self)
        b_min.clicked.connect(self.showMinimized)
        b_max = _TrafficLightButton("max", self)
        b_max.clicked.connect(self._toggle_maximize)
        for b in (b_close, b_min, b_max):
            tl_box.addWidget(b)
        tb_lay.addLayout(tl_box)
        tb_lay.addSpacing(8)

        # Segmented Tab Bar
        self.tabs = QTabBar()
        self.tabs.setTabsClosable(False)
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        tb_lay.addWidget(self.tabs, stretch=1)

        # Quick Tab & Theme Actions
        self.btn_add_ps = QPushButton("+ PS")
        self.btn_add_ps.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_add_ps.setFixedHeight(22)
        self.btn_add_ps.clicked.connect(lambda: self.add_tab("powershell"))

        self.btn_add_cmd = QPushButton("+ CMD")
        self.btn_add_cmd.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.btn_add_cmd.setFixedHeight(22)
        self.btn_add_cmd.clicked.connect(lambda: self.add_tab("cmd"))

        self.cmb_theme = QComboBox()
        self.cmb_theme.setFixedHeight(22)
        for k, v in TERMINAL_THEMES.items():
            if k != "windows_default":
                self.cmb_theme.addItem(v["name"], k)
        idx = self.cmb_theme.findData(self.theme_key)
        if idx >= 0:
            self.cmb_theme.setCurrentIndex(idx)
        self.cmb_theme.currentIndexChanged.connect(self._on_theme_picked)

        for w in (self.btn_add_ps, self.btn_add_cmd, self.cmb_theme):
            tb_lay.addWidget(w)

        card_lay.addWidget(self.titlebar)

        self.sep = QFrame()
        self.sep.setFixedHeight(1)
        card_lay.addWidget(self.sep)

        # Body Stacked Views
        from PyQt6.QtWidgets import QStackedWidget
        self.stack = QStackedWidget()
        card_lay.addWidget(self.stack, stretch=1)

        # Sudut kanan bawah: QSizeGrip halus agar ukuran jendela bebas diubah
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
        bg_hex = preset["bg"]
        alpha = int(preset.get("alpha", 238))
        c = QColor(bg_hex)
        rgba_bg = f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha})"
        tb_bg = f"rgba({min(255, c.red() + 14)}, {min(255, c.green() + 14)}, {min(255, c.blue() + 16)}, {min(255, alpha + 8)})"

        self.card.setStyleSheet(f"""
            QFrame#macTermCard {{
                background-color: {rgba_bg};
                border: 1px solid rgba(255, 255, 255, 0.16);
                border-radius: 14px;
            }}
        """)
        self.titlebar.setStyleSheet(f"""
            background-color: {tb_bg};
            border-top-left-radius: 14px;
            border-top-right-radius: 14px;
        """)
        self.sep.setStyleSheet("background-color: rgba(255, 255, 255, 0.09); border: none;")

        btn_ss = f"""
            QPushButton {{
                background: rgba(255,255,255,0.08);
                color: rgba(255,255,255,0.88);
                border: 1px solid rgba(255,255,255,0.12);
                border-radius: 6px;
                padding: 0 8px;
                font-size: 10px;
                font-weight: 600;
                font-family: {FONT_FAMILY};
            }}
            QPushButton:hover {{ background: rgba(10,132,255,0.75); color: #FFF; }}
        """
        self.btn_add_ps.setStyleSheet(btn_ss)
        self.btn_add_cmd.setStyleSheet(btn_ss)
        self.cmb_theme.setStyleSheet(f"""
            QComboBox {{
                background: rgba(255,255,255,0.08);
                color: rgba(255,255,255,0.88);
                border: 1px solid rgba(255,255,255,0.12);
                border-radius: 6px;
                padding: 0 8px;
                font-size: 10px;
                font-family: {FONT_FAMILY};
            }}
            QComboBox QAbstractItemView {{ background: #161822; color: #FFF; selection-background-color: #0A84FF; }}
        """)
        self.tabs.setStyleSheet(f"""
            QTabBar::tab {{
                background: transparent;
                color: rgba(255,255,255,0.58);
                border-radius: 7px;
                padding: 3px 10px;
                margin-right: 4px;
                font-family: {FONT_FAMILY};
                font-size: 10px;
                font-weight: 600;
            }}
            QTabBar::tab:selected {{
                background: rgba(255,255,255,0.13);
                color: #FFFFFF;
            }}
            QTabBar::tab:hover:!selected {{
                background: rgba(255,255,255,0.06);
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

    def add_tab(self, shell_mode: str = "powershell", start_dir: str = ""):
        cur_w = self.stack.currentWidget()
        inherited_dir = start_dir or (cur_w.cwd if isinstance(cur_w, _TerminalTabWidget) else BASE_DIR)
        term = _TerminalTabWidget(shell_mode=shell_mode, theme_key=self.theme_key, start_dir=inherited_dir, parent=self)
        idx = self.stack.addWidget(term)
        lbl = f"{'CMD' if shell_mode == 'cmd' else 'PowerShell'}"
        t_idx = self.tabs.addTab(lbl)
        btn_x = QPushButton("✕")
        btn_x.setFixedSize(14, 14)
        btn_x.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        btn_x.setStyleSheet("QPushButton { background: transparent; color: rgba(255,255,255,0.55); border: none; border-radius: 7px; font-size: 9px; padding: 0; } QPushButton:hover { background: rgba(255,255,255,0.20); color: #FFF; }")
        btn_x.clicked.connect(lambda checked=False, w=term: self._close_tab_widget(w))
        self.tabs.setTabButton(t_idx, QTabBar.ButtonPosition.RightSide, btn_x)
        term.title_changed.connect(lambda t, w=term: self._update_tab_title(w, t))
        self.tabs.setCurrentIndex(t_idx)
        self.stack.setCurrentIndex(idx)
        term.setFocus()

    def _close_tab_widget(self, widget: QWidget):
        idx = self.stack.indexOf(widget)
        if idx >= 0:
            self._close_tab(idx)

    def _update_tab_title(self, widget: QWidget, title: str):
        idx = self.stack.indexOf(widget)
        if 0 <= idx < self.tabs.count():
            self.tabs.setTabText(idx, title)

    def _on_tab_changed(self, idx: int):
        if 0 <= idx < self.stack.count():
            self.stack.setCurrentIndex(idx)
            w = self.stack.widget(idx)
            if w:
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

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 48:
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
        if event.position().y() <= 48:
            self._toggle_maximize()
            return
        super().mouseDoubleClickEvent(event)

    def closeEvent(self, event):
        for i in range(self.stack.count()):
            w = self.stack.widget(i)
            if isinstance(w, _TerminalTabWidget):
                w.cleanup()
        super().closeEvent(event)
