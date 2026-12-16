"""
Geds N&D — Native Win32 ConPTY Backend & Full VT100/ANSI Screen Buffer Engine
===============================================================================
Menyediakan Pseudo-Terminal asli Windows (ConPTY / CreatePseudoConsole) serta
screen buffer VT100/XTerm 2D lengkap agar shell (PowerShell, CMD) dan tool TTY
sejati (`ssh`, `vim`, `nano`, `python`, `git`, `PSReadLine`, Ctrl+C, password prompt)
berjalan 100% autentik tanpa pipe hack maupun dependensi eksternal.
"""

from __future__ import annotations

import codecs
import ctypes
import ctypes.wintypes as wt
import os
import re
import threading
import unicodedata
from collections import deque
from typing import Callable, Optional


# ---------------------------------------------------------------------------
# Precomputed xterm-256 RGB table for indices 16..255
# ---------------------------------------------------------------------------
def _build_xterm_256_cube() -> dict[int, tuple[int, int, int]]:
    tbl: dict[int, tuple[int, int, int]] = {}
    steps = (0, 95, 135, 175, 215, 255)
    idx = 16
    for r in steps:
        for g in steps:
            for b in steps:
                tbl[idx] = (r, g, b)
                idx += 1
    for i in range(24):
        v = 8 + i * 10
        tbl[232 + i] = (v, v, v)
    return tbl


XTERM_CUBE = _build_xterm_256_cube()

FLAG_BOLD = 1
FLAG_DIM = 2
FLAG_ITALIC = 4
FLAG_UNDERLINE = 8
FLAG_REVERSE = 16

_DEC_GRAPHICS_MAP = {
    "`": "◆", "a": "▒", "b": "␉", "c": "␌", "d": "␍", "e": "␊",
    "f": "°", "g": "±", "h": "␤", "i": "␋", "j": "┘", "k": "┐",
    "l": "┌", "m": "└", "n": "┼", "o": "⎺", "p": "⎻", "q": "─",
    "r": "─", "s": "⎽", "t": "├", "u": "┤", "v": "┴", "w": "┬",
    "x": "│", "y": "≤", "z": "≥", "{": "π", "|": "≠", "}": "£",
    "~": "·",
}


def _blank_cell(fg=None, bg=None, flags: int = 0) -> list:
    # [char, fg (None | int(0..15) | (r,g,b)), bg (None | int(0..15) | (r,g,b)), flags]
    return [" ", fg, bg, flags]


class VT100Screen:
    """Mesin emulator terminal VT100/CSI/OSC/Alternate-Buffer berkecepatan tinggi."""

    def __init__(
        self,
        cols: int = 100,
        rows: int = 28,
        max_scrollback: int = 3000,
        on_title: Optional[Callable[[str], None]] = None,
        on_reply: Optional[Callable[[bytes], None]] = None,
    ):
        self.cols = max(20, int(cols))
        self.rows = max(5, int(rows))
        self.on_title = on_title
        self.on_reply = on_reply

        self.scrollback: deque[list[list]] = deque(maxlen=max_scrollback)
        self.grid: list[list[list]] = self._alloc_grid(self.cols, self.rows)

        # Alternate screen buffer (\x1b[?1049h / \x1b[?1049l)
        self.alt_active = False
        self._saved_primary_grid: Optional[list[list[list]]] = None
        self._saved_primary_cursor = (0, 0)

        self.row = 0
        self.col = 0
        self.wrap_pending = False

        # Scroll region (0-based inclusive)
        self.scroll_top = 0
        self.scroll_bottom = self.rows - 1

        # Current SGR pen attributes
        self.fg = None
        self.bg = None
        self.flags = 0

        # Terminal modes
        self.auto_wrap = True
        self.cursor_visible = True
        self.app_cursor_keys = False
        self.bracketed_paste = False
        self.g0_charset = "B"  # 'B' ASCII, '0' DEC line drawing

        # Saved cursor state (ESC 7 / CSI s)
        self._saved_state = (0, 0, None, None, 0, "B")

        # Parser state machine
        self._utf8 = codecs.getincrementaldecoder("utf-8")("replace")
        self._state = "NORMAL"
        self._csi_buf = ""
        self._osc_buf = ""
        self._esc_inter = ""

    @staticmethod
    def _alloc_grid(cols: int, rows: int) -> list[list[list]]:
        return [[_blank_cell() for _ in range(cols)] for _ in range(rows)]

    def clear_all(self, clear_scrollback: bool = False):
        self.grid = self._alloc_grid(self.cols, self.rows)
        if clear_scrollback:
            self.scrollback.clear()
        self.row = 0
        self.col = 0
        self.wrap_pending = False

    def resize(self, new_cols: int, new_rows: int):
        new_cols = max(20, int(new_cols))
        new_rows = max(5, int(new_rows))
        if new_cols == self.cols and new_rows == self.rows:
            return

        new_grid = self._alloc_grid(new_cols, new_rows)
        copy_rows = min(self.rows, new_rows)
        copy_cols = min(self.cols, new_cols)

        # Anchor from top or keep bottom visible if shrinking height
        row_shift = max(0, self.rows - new_rows) if self.row >= new_rows else 0
        if row_shift > 0 and not self.alt_active:
            for r in range(row_shift):
                self.scrollback.append(self.grid[r])

        for r in range(copy_rows):
            src_r = r + row_shift
            if src_r < self.rows:
                for c in range(copy_cols):
                    new_grid[r][c] = list(self.grid[src_r][c])

        self.grid = new_grid
        self.cols = new_cols
        self.rows = new_rows
        self.row = max(0, min(self.rows - 1, self.row - row_shift))
        self.col = max(0, min(self.cols - 1, self.col))
        self.wrap_pending = False
        self.scroll_top = 0
        self.scroll_bottom = self.rows - 1

        if self._saved_primary_grid is not None:
            pg = self._alloc_grid(new_cols, new_rows)
            for r in range(min(len(self._saved_primary_grid), new_rows)):
                for c in range(min(len(self._saved_primary_grid[r]), new_cols)):
                    pg[r][c] = list(self._saved_primary_grid[r][c])
            self._saved_primary_grid = pg

    def get_total_lines(self) -> int:
        if self.alt_active:
            return self.rows
        return len(self.scrollback) + self.rows

    def get_line(self, global_row: int) -> list[list]:
        if self.alt_active:
            if 0 <= global_row < self.rows:
                return self.grid[global_row]
            return []
        sb_len = len(self.scrollback)
        if 0 <= global_row < sb_len:
            return self.scrollback[global_row]
        r = global_row - sb_len
        if 0 <= r < self.rows:
            return self.grid[r]
        return []

    # ------------------------------------------------------------------
    # Feeding raw UTF-8/ANSI bytes from ConPTY
    # ------------------------------------------------------------------
    def feed_bytes(self, data: bytes):
        if not data:
            return
        text = self._utf8.decode(data, final=False)
        if text:
            self.feed_text(text)

    def feed_text(self, text: str):
        for ch in text:
            st = self._state
            if st == "NORMAL":
                o = ord(ch)
                if o == 0x1B:  # ESC
                    self._state = "ESC"
                    self._esc_inter = ""
                elif o < 0x20 or o == 0x7F:
                    self._handle_c0(o)
                else:
                    self._put_char(ch)
            elif st == "ESC":
                o = ord(ch)
                if ch == "[":
                    self._state = "CSI"
                    self._csi_buf = ""
                elif ch == "]":
                    self._state = "OSC"
                    self._osc_buf = ""
                elif ch in ("P", "^", "_"):  # DCS / PM / APC
                    self._state = "STRING_IGNORE"
                elif ch in ("(", ")", "*", "+", "#", " "):
                    self._state = "ESC_INTERMEDIATE"
                    self._esc_inter = ch
                elif o < 0x20:
                    self._handle_c0(o)
                else:
                    self._handle_esc_final(ch)
                    self._state = "NORMAL"
            elif st == "ESC_INTERMEDIATE":
                if self._esc_inter == "(":
                    self.g0_charset = ch
                self._state = "NORMAL"
            elif st == "CSI":
                o = ord(ch)
                if 0x40 <= o <= 0x7E:
                    self._handle_csi(self._csi_buf, ch)
                    self._state = "NORMAL"
                elif o == 0x1B:
                    self._state = "ESC"
                    self._esc_inter = ""
                elif o < 0x20:
                    self._handle_c0(o)
                else:
                    self._csi_buf += ch
            elif st == "OSC":
                o = ord(ch)
                if o == 0x07:
                    self._handle_osc(self._osc_buf)
                    self._state = "NORMAL"
                elif o == 0x1B:
                    self._state = "OSC_ESC"
                else:
                    if len(self._osc_buf) < 4096:
                        self._osc_buf += ch
            elif st == "OSC_ESC":
                if ch == "\\":
                    self._handle_osc(self._osc_buf)
                    self._state = "NORMAL"
                elif ch == "[":
                    self._handle_osc(self._osc_buf)
                    self._state = "CSI"
                    self._csi_buf = ""
                else:
                    self._state = "NORMAL"
            elif st == "STRING_IGNORE":
                o = ord(ch)
                if o == 0x07:
                    self._state = "NORMAL"
                elif o == 0x1B:
                    self._state = "STRING_ESC"
            elif st == "STRING_ESC":
                if ch == "\\":
                    self._state = "NORMAL"
                else:
                    self._state = "STRING_IGNORE"

    # ------------------------------------------------------------------
    # Character & Scroll Primitive Ops
    # ------------------------------------------------------------------
    def _handle_c0(self, code: int):
        if code == 0x08:  # BS
            if self.wrap_pending:
                self.wrap_pending = False
            elif self.col > 0:
                self.col -= 1
        elif code == 0x09:  # TAB
            self.wrap_pending = False
            self.col = min(self.cols - 1, (self.col // 8 + 1) * 8)
        elif code in (0x0A, 0x0B, 0x0C):  # LF, VT, FF
            self.wrap_pending = False
            self._linefeed()
        elif code == 0x0D:  # CR
            self.wrap_pending = False
            self.col = 0
        # 0x07 BEL, 0x00 NUL, etc. are silently consumed

    def _put_char(self, ch: str):
        if unicodedata.combining(ch):
            # Attach combining mark to previous char if available
            target_col = max(0, self.col if self.wrap_pending else self.col - 1)
            prev = self.grid[self.row][target_col][0]
            if prev and prev != " ":
                self.grid[self.row][target_col][0] = prev + ch
            return

        if self.g0_charset == "0" and ch in _DEC_GRAPHICS_MAP:
            ch = _DEC_GRAPHICS_MAP[ch]

        if self.wrap_pending:
            self.wrap_pending = False
            if self.auto_wrap:
                self.col = 0
                self._linefeed()
            else:
                self.col = self.cols - 1

        self.grid[self.row][self.col] = [ch, self.fg, self.bg, self.flags]
        if self.col >= self.cols - 1:
            if self.auto_wrap:
                self.wrap_pending = True
        else:
            self.col += 1

    def _linefeed(self):
        if self.row == self.scroll_bottom:
            self._scroll_up(self.scroll_top, self.scroll_bottom, 1)
        elif self.row < self.rows - 1:
            self.row += 1

    def _reverse_index(self):
        self.wrap_pending = False
        if self.row == self.scroll_top:
            self._scroll_down(self.scroll_top, self.scroll_bottom, 1)
        elif self.row > 0:
            self.row -= 1

    def _scroll_up(self, top: int, bottom: int, n: int):
        n = max(1, min(n, bottom - top + 1))
        save_to_sb = (not self.alt_active) and top == 0 and bottom == self.rows - 1
        for _ in range(n):
            popped = self.grid[top]
            if save_to_sb:
                self.scrollback.append(popped)
            for r in range(top, bottom):
                self.grid[r] = self.grid[r + 1]
            self.grid[bottom] = [_blank_cell(None, self.bg, 0) for _ in range(self.cols)]

    def _scroll_down(self, top: int, bottom: int, n: int):
        n = max(1, min(n, bottom - top + 1))
        for _ in range(n):
            for r in range(bottom, top, -1):
                self.grid[r] = self.grid[r - 1]
            self.grid[top] = [_blank_cell(None, self.bg, 0) for _ in range(self.cols)]

    # ------------------------------------------------------------------
    # ESC / CSI / OSC Dispatchers
    # ------------------------------------------------------------------
    def _handle_esc_final(self, ch: str):
        if ch == "7":
            self._saved_state = (self.row, self.col, self.fg, self.bg, self.flags, self.g0_charset)
        elif ch == "8":
            r, c, fg, bg, fl, cs = self._saved_state
            self.row = max(0, min(self.rows - 1, r))
            self.col = max(0, min(self.cols - 1, c))
            self.fg, self.bg, self.flags, self.g0_charset = fg, bg, fl, cs
            self.wrap_pending = False
        elif ch == "D":
            self.wrap_pending = False
            self._linefeed()
        elif ch == "E":
            self.col = 0
            self.wrap_pending = False
            self._linefeed()
        elif ch == "M":
            self._reverse_index()
        elif ch == "c":
            self.fg = None
            self.bg = None
            self.flags = 0
            self.auto_wrap = True
            self.cursor_visible = True
            self.app_cursor_keys = False
            self.bracketed_paste = False
            self.g0_charset = "B"
            self.scroll_top = 0
            self.scroll_bottom = self.rows - 1
            self.clear_all(clear_scrollback=False)

    def _handle_osc(self, buf: str):
        if ";" not in buf:
            return
        cmd, val = buf.split(";", 1)
        if cmd in ("0", "2") and self.on_title:
            cleaned = val.strip()
            if cleaned:
                self.on_title(cleaned)

    def _use_alt_screen(self, enable: bool, clear_alt: bool = True):
        if enable and not self.alt_active:
            self._saved_primary_grid = self.grid
            self._saved_primary_cursor = (self.row, self.col)
            self.alt_active = True
            if clear_alt:
                self.grid = self._alloc_grid(self.cols, self.rows)
                self.row = 0
                self.col = 0
                self.wrap_pending = False
        elif not enable and self.alt_active:
            self.alt_active = False
            if self._saved_primary_grid is not None:
                self.grid = self._saved_primary_grid
                self._saved_primary_grid = None
            r, c = self._saved_primary_cursor
            self.row = max(0, min(self.rows - 1, r))
            self.col = max(0, min(self.cols - 1, c))
            self.wrap_pending = False
        self.scroll_top = 0
        self.scroll_bottom = self.rows - 1

    def _handle_csi(self, raw_params: str, final: str):
        private = ""
        pstr = raw_params
        if pstr and pstr[0] in ("?", ">", "<", "="):
            private = pstr[0]
            pstr = pstr[1:]

        # Remove trailing intermediate chars if any (like space in `\x1b[2 q` cursor style)
        clean_p = ""
        inter = ""
        for ch in pstr:
            if ch.isdigit() or ch in (";", ":"):
                clean_p += ch
            else:
                inter += ch

        def get_ints(default: int = 1) -> list[int]:
            if not clean_p:
                return [default]
            out = []
            for part in clean_p.split(";"):
                if ":" in part:
                    part = part.split(":", 1)[0]
                out.append(int(part) if part.isdigit() else default)
            return out

        def p0(default: int = 1) -> int:
            vals = get_ints(default)
            val = vals[0] if vals else default
            return default if (val == 0 and default > 0) else val

        if private == "?":
            nums = [int(x) for x in clean_p.split(";") if x.isdigit()]
            if final in ("h", "l"):
                enable = (final == "h")
                for n in nums:
                    if n == 1:
                        self.app_cursor_keys = enable
                    elif n == 7:
                        self.auto_wrap = enable
                    elif n == 25:
                        self.cursor_visible = enable
                    elif n in (47, 1047):
                        self._use_alt_screen(enable, clear_alt=True)
                    elif n == 1049:
                        if enable:
                            self._saved_state = (self.row, self.col, self.fg, self.bg, self.flags, self.g0_charset)
                        self._use_alt_screen(enable, clear_alt=True)
                        if not enable:
                            r, c, fg, bg, fl, cs = self._saved_state
                            self.row = max(0, min(self.rows - 1, r))
                            self.col = max(0, min(self.cols - 1, c))
                    elif n == 2004:
                        self.bracketed_paste = enable
            return

        if private or inter:
            # Handle `>c` DA2 or cursor style ` q` gracefully
            if final == "c" and self.on_reply:
                self.on_reply(b"\x1b[>0;10;1c")
            return

        # Windows 10 ConPTY terkadang mengirim `\x1b[25l` / `\x1b[25h` tanpa tanda `?` saat redraw resize
        if final in ("h", "l") and clean_p == "25":
            self.cursor_visible = (final == "h")
            return

        if final == "A":  # CUU
            self.wrap_pending = False
            self.row = max(self.scroll_top if self.row >= self.scroll_top else 0, self.row - p0(1))
        elif final == "B":  # CUD
            self.wrap_pending = False
            limit = self.scroll_bottom if self.row <= self.scroll_bottom else self.rows - 1
            self.row = min(limit, self.row + p0(1))
        elif final == "C":  # CUF
            self.wrap_pending = False
            self.col = min(self.cols - 1, self.col + p0(1))
        elif final == "D":  # CUB
            self.wrap_pending = False
            self.col = max(0, self.col - p0(1))
        elif final == "E":  # CNL
            self.wrap_pending = False
            self.row = min(self.rows - 1, self.row + p0(1))
            self.col = 0
        elif final == "F":  # CPL
            self.wrap_pending = False
            self.row = max(0, self.row - p0(1))
            self.col = 0
        elif final in ("G", "`"):  # CHA / HPA
            self.wrap_pending = False
            self.col = max(0, min(self.cols - 1, p0(1) - 1))
        elif final in ("H", "f"):  # CUP
            vals = get_ints(1)
            r = (vals[0] if len(vals) >= 1 and vals[0] > 0 else 1) - 1
            c = (vals[1] if len(vals) >= 2 and vals[1] > 0 else 1) - 1
            self.row = max(0, min(self.rows - 1, r))
            self.col = max(0, min(self.cols - 1, c))
            self.wrap_pending = False
        elif final == "d":  # VPA
            self.wrap_pending = False
            self.row = max(0, min(self.rows - 1, p0(1) - 1))
        elif final == "J":  # ED
            mode = int(clean_p) if clean_p.isdigit() else 0
            if mode == 0:
                for c in range(self.col, self.cols):
                    self.grid[self.row][c] = _blank_cell(None, self.bg, 0)
                for r in range(self.row + 1, self.rows):
                    self.grid[r] = [_blank_cell(None, self.bg, 0) for _ in range(self.cols)]
            elif mode == 1:
                for r in range(0, self.row):
                    self.grid[r] = [_blank_cell(None, self.bg, 0) for _ in range(self.cols)]
                for c in range(0, min(self.cols, self.col + 1)):
                    self.grid[self.row][c] = _blank_cell(None, self.bg, 0)
            elif mode == 2:
                self.grid = self._alloc_grid(self.cols, self.rows)
                self.wrap_pending = False
            elif mode == 3:
                self.grid = self._alloc_grid(self.cols, self.rows)
                if not self.alt_active:
                    self.scrollback.clear()
                self.wrap_pending = False
        elif final == "K":  # EL
            mode = int(clean_p) if clean_p.isdigit() else 0
            if mode == 0:
                for c in range(self.col, self.cols):
                    self.grid[self.row][c] = _blank_cell(None, self.bg, 0)
            elif mode == 1:
                for c in range(0, min(self.cols, self.col + 1)):
                    self.grid[self.row][c] = _blank_cell(None, self.bg, 0)
            elif mode == 2:
                self.grid[self.row] = [_blank_cell(None, self.bg, 0) for _ in range(self.cols)]
        elif final == "L":  # IL
            if self.scroll_top <= self.row <= self.scroll_bottom:
                self._scroll_down(self.row, self.scroll_bottom, p0(1))
        elif final == "M":  # DL
            if self.scroll_top <= self.row <= self.scroll_bottom:
                self._scroll_up(self.row, self.scroll_bottom, p0(1))
        elif final == "P":  # DCH
            n = min(self.cols - self.col, p0(1))
            row_cells = self.grid[self.row]
            del row_cells[self.col : self.col + n]
            row_cells.extend([_blank_cell(None, self.bg, 0) for _ in range(n)])
        elif final == "@":  # ICH
            n = min(self.cols - self.col, p0(1))
            row_cells = self.grid[self.row]
            for _ in range(n):
                row_cells.insert(self.col, _blank_cell(None, self.bg, 0))
            del row_cells[self.cols :]
        elif final == "X":  # ECH
            n = min(self.cols - self.col, p0(1))
            for c in range(self.col, self.col + n):
                self.grid[self.row][c] = _blank_cell(None, self.bg, 0)
        elif final == "S":  # SU
            self._scroll_up(self.scroll_top, self.scroll_bottom, p0(1))
        elif final == "T":  # SD
            self._scroll_down(self.scroll_top, self.scroll_bottom, p0(1))
        elif final == "r":  # DECSTBM
            vals = get_ints(0)
            top = (vals[0] - 1) if (len(vals) >= 1 and vals[0] > 0) else 0
            bot = (vals[1] - 1) if (len(vals) >= 2 and vals[1] > 0) else (self.rows - 1)
            top = max(0, min(self.rows - 2, top))
            bot = max(top + 1, min(self.rows - 1, bot))
            self.scroll_top = top
            self.scroll_bottom = bot
            self.row = 0
            self.col = 0
            self.wrap_pending = False
        elif final == "s":
            self._saved_state = (self.row, self.col, self.fg, self.bg, self.flags, self.g0_charset)
        elif final == "u":
            r, c, fg, bg, fl, cs = self._saved_state
            self.row = max(0, min(self.rows - 1, r))
            self.col = max(0, min(self.cols - 1, c))
            self.wrap_pending = False
        elif final == "n" and self.on_reply:
            code = int(clean_p) if clean_p.isdigit() else 0
            if code == 6:
                self.on_reply(f"\x1b[{self.row + 1};{self.col + 1}R".encode("ascii"))
            elif code == 5:
                self.on_reply(b"\x1b[0n")
        elif final == "c" and self.on_reply:
            self.on_reply(b"\x1b[?1;2c")
        elif final == "m":
            self._apply_sgr(clean_p)

    def _apply_sgr(self, clean_p: str):
        if not clean_p:
            self.fg = None
            self.bg = None
            self.flags = 0
            return

        # Flatten colon/semicolon subparameters cleanly
        tokens: list[int] = []
        for seg in clean_p.split(";"):
            if ":" in seg:
                sub = [int(x) if x.isdigit() else 0 for x in seg.split(":")]
                # 38:2::R:G:B or 38:2:R:G:B
                if len(sub) >= 6 and sub[0] in (38, 48) and sub[1] == 2:
                    tokens.extend([sub[0], 2, sub[3], sub[4], sub[5]])
                elif len(sub) >= 5 and sub[0] in (38, 48) and sub[1] == 2:
                    tokens.extend(sub[:5])
                elif len(sub) >= 3 and sub[0] in (38, 48) and sub[1] == 5:
                    tokens.extend(sub[:3])
                else:
                    tokens.append(sub[0])
            else:
                tokens.append(int(seg) if seg.isdigit() else 0)

        i = 0
        while i < len(tokens):
            c = tokens[i]
            if c == 0:
                self.fg = None
                self.bg = None
                self.flags = 0
            elif c == 1:
                self.flags |= FLAG_BOLD
            elif c == 2:
                self.flags |= FLAG_DIM
            elif c == 3:
                self.flags |= FLAG_ITALIC
            elif c == 4:
                self.flags |= FLAG_UNDERLINE
            elif c == 7:
                self.flags |= FLAG_REVERSE
            elif c == 22:
                self.flags &= ~(FLAG_BOLD | FLAG_DIM)
            elif c == 23:
                self.flags &= ~FLAG_ITALIC
            elif c == 24:
                self.flags &= ~FLAG_UNDERLINE
            elif c == 27:
                self.flags &= ~FLAG_REVERSE
            elif 30 <= c <= 37:
                self.fg = c - 30
            elif 90 <= c <= 97:
                self.fg = 8 + (c - 90)
            elif c == 39:
                self.fg = None
            elif 40 <= c <= 47:
                self.bg = c - 40
            elif 100 <= c <= 107:
                self.bg = 8 + (c - 100)
            elif c == 49:
                self.bg = None
            elif c in (38, 48) and i + 1 < len(tokens):
                mode = tokens[i + 1]
                target_is_fg = (c == 38)
                if mode == 5 and i + 2 < len(tokens):
                    idx = tokens[i + 2]
                    val = idx if 0 <= idx < 16 else XTERM_CUBE.get(idx)
                    if target_is_fg:
                        self.fg = val
                    else:
                        self.bg = val
                    i += 2
                elif mode == 2 and i + 4 < len(tokens):
                    rgb = (
                        max(0, min(255, tokens[i + 2])),
                        max(0, min(255, tokens[i + 3])),
                        max(0, min(255, tokens[i + 4])),
                    )
                    if target_is_fg:
                        self.fg = rgb
                    else:
                        self.bg = rgb
                    i += 4
            i += 1


# ---------------------------------------------------------------------------
# Native Win32 ConPTY Process Wrapper
# ---------------------------------------------------------------------------
if os.name == "nt":
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _HPCON = wt.HANDLE
    _PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE = 0x00020016
    _EXTENDED_STARTUPINFO_PRESENT = 0x00080000
    _CREATE_UNICODE_ENVIRONMENT = 0x00000400
    _STARTF_USESTDHANDLES = 0x00000100

    class _COORD(ctypes.Structure):
        _fields_ = [("X", wt.SHORT), ("Y", wt.SHORT)]

    class _STARTUPINFOW(ctypes.Structure):
        _fields_ = [
            ("cb", wt.DWORD),
            ("lpReserved", wt.LPWSTR),
            ("lpDesktop", wt.LPWSTR),
            ("lpTitle", wt.LPWSTR),
            ("dwX", wt.DWORD),
            ("dwY", wt.DWORD),
            ("dwXSize", wt.DWORD),
            ("dwYSize", wt.DWORD),
            ("dwXCountChars", wt.DWORD),
            ("dwYCountChars", wt.DWORD),
            ("dwFillAttribute", wt.DWORD),
            ("dwFlags", wt.DWORD),
            ("wShowWindow", wt.WORD),
            ("cbReserved2", wt.WORD),
            ("lpReserved2", ctypes.POINTER(wt.BYTE)),
            ("hStdInput", wt.HANDLE),
            ("hStdOutput", wt.HANDLE),
            ("hStdError", wt.HANDLE),
        ]

    class _STARTUPINFOEXW(ctypes.Structure):
        _fields_ = [
            ("StartupInfo", _STARTUPINFOW),
            ("lpAttributeList", ctypes.c_void_p),
        ]

    class _PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("hProcess", wt.HANDLE),
            ("hThread", wt.HANDLE),
            ("dwProcessId", wt.DWORD),
            ("dwThreadId", wt.DWORD),
        ]

    _k32.CreatePipe.argtypes = [ctypes.POINTER(wt.HANDLE), ctypes.POINTER(wt.HANDLE), ctypes.c_void_p, wt.DWORD]
    _k32.CreatePipe.restype = wt.BOOL
    _k32.CreatePseudoConsole.argtypes = [_COORD, wt.HANDLE, wt.HANDLE, wt.DWORD, ctypes.POINTER(_HPCON)]
    _k32.CreatePseudoConsole.restype = ctypes.c_long
    _k32.ResizePseudoConsole.argtypes = [_HPCON, _COORD]
    _k32.ResizePseudoConsole.restype = ctypes.c_long
    _k32.ClosePseudoConsole.argtypes = [_HPCON]
    _k32.ClosePseudoConsole.restype = None
    _k32.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, wt.DWORD, wt.DWORD, ctypes.POINTER(ctypes.c_size_t)]
    _k32.InitializeProcThreadAttributeList.restype = wt.BOOL
    _k32.UpdateProcThreadAttribute.argtypes = [
        ctypes.c_void_p, wt.DWORD, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p
    ]
    _k32.UpdateProcThreadAttribute.restype = wt.BOOL
    _k32.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
    _k32.DeleteProcThreadAttributeList.restype = None
    _k32.CreateProcessW.argtypes = [
        wt.LPCWSTR, wt.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wt.BOOL, wt.DWORD,
        ctypes.c_void_p, wt.LPCWSTR, ctypes.POINTER(_STARTUPINFOEXW), ctypes.POINTER(_PROCESS_INFORMATION)
    ]
    _k32.CreateProcessW.restype = wt.BOOL
    _k32.ReadFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
    _k32.ReadFile.restype = wt.BOOL
    _k32.WriteFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
    _k32.WriteFile.restype = wt.BOOL
    _k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    _k32.WaitForSingleObject.restype = wt.DWORD
    _k32.GetExitCodeProcess.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]
    _k32.GetExitCodeProcess.restype = wt.BOOL
    _k32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
    _k32.TerminateProcess.restype = wt.BOOL
    _k32.CloseHandle.argtypes = [wt.HANDLE]
    _k32.CloseHandle.restype = wt.BOOL
else:
    _k32 = None


class ConPtyProcess:
    """Mengelola sesi Windows Pseudo Console (ConPTY) dengan thread pembaca asinkron aman."""

    def __init__(self):
        self._hpc = None
        self._in_w = None
        self._out_r = None
        self._pi = None
        self._attr_buf = None
        self._attr_ptr = None
        self._write_lock = threading.Lock()
        self._close_lock = threading.Lock()
        self._closed = False
        self._reader_thread: Optional[threading.Thread] = None
        self._on_data: Optional[Callable[[bytes], None]] = None
        self._on_exit: Optional[Callable[[int], None]] = None

    @property
    def is_running(self) -> bool:
        return not self._closed and self._hpc is not None

    @property
    def pid(self) -> int:
        return int(self._pi.dwProcessId) if self._pi else 0

    def start(
        self,
        command_line: str,
        cwd: str,
        cols: int,
        rows: int,
        on_data: Callable[[bytes], None],
        on_exit: Optional[Callable[[int], None]] = None,
    ):
        if _k32 is None:
            raise RuntimeError("ConPTY is only supported on Windows.")

        self.close()
        self._closed = False
        self._on_data = on_data
        self._on_exit = on_exit

        in_r, in_w = wt.HANDLE(), wt.HANDLE()
        out_r, out_w = wt.HANDLE(), wt.HANDLE()
        if not _k32.CreatePipe(ctypes.byref(in_r), ctypes.byref(in_w), None, 0):
            raise ctypes.WinError(ctypes.get_last_error())
        if not _k32.CreatePipe(ctypes.byref(out_r), ctypes.byref(out_w), None, 0):
            _k32.CloseHandle(in_r)
            _k32.CloseHandle(in_w)
            raise ctypes.WinError(ctypes.get_last_error())

        hpc = _HPCON()
        coord = _COORD(max(20, int(cols)), max(5, int(rows)))
        hr = _k32.CreatePseudoConsole(coord, in_r, out_w, 0, ctypes.byref(hpc))
        if hr != 0:
            for h in (in_r, in_w, out_r, out_w):
                _k32.CloseHandle(h)
            raise OSError(f"CreatePseudoConsole failed: HRESULT 0x{hr & 0xFFFFFFFF:08X}")

        sz = ctypes.c_size_t(0)
        _k32.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(sz))
        attr_buf = (ctypes.c_ubyte * sz.value)()
        attr_ptr = ctypes.cast(attr_buf, ctypes.c_void_p)
        if not _k32.InitializeProcThreadAttributeList(attr_ptr, 1, 0, ctypes.byref(sz)):
            _k32.ClosePseudoConsole(hpc)
            for h in (in_r, in_w, out_r, out_w):
                _k32.CloseHandle(h)
            raise ctypes.WinError(ctypes.get_last_error())

        if not _k32.UpdateProcThreadAttribute(
            attr_ptr,
            0,
            _PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE,
            ctypes.cast(hpc.value, ctypes.c_void_p),
            ctypes.sizeof(_HPCON),
            None,
            None,
        ):
            _k32.DeleteProcThreadAttributeList(attr_ptr)
            _k32.ClosePseudoConsole(hpc)
            for h in (in_r, in_w, out_r, out_w):
                _k32.CloseHandle(h)
            raise ctypes.WinError(ctypes.get_last_error())

        si = _STARTUPINFOEXW()
        si.StartupInfo.cb = ctypes.sizeof(_STARTUPINFOEXW)
        si.StartupInfo.dwFlags = _STARTF_USESTDHANDLES  # Wajib agar child tidak mewarisi console induk
        si.lpAttributeList = attr_ptr

        pi = _PROCESS_INFORMATION()
        cmd_buf = ctypes.create_unicode_buffer(command_line)
        work_dir = cwd if (cwd and os.path.isdir(cwd)) else None

        # Set TERM / COLORTERM environment cleanly while preserving parent's full environment
        env = os.environ.copy()
        env.setdefault("TERM", "xterm-256color")
        env.setdefault("COLORTERM", "truecolor")
        env_block = "\0".join(f"{k}={v}" for k, v in env.items()) + "\0\0"
        env_buf = ctypes.create_unicode_buffer(env_block)

        ok = _k32.CreateProcessW(
            None,
            cmd_buf,
            None,
            None,
            False,
            _EXTENDED_STARTUPINFO_PRESENT | _CREATE_UNICODE_ENVIRONMENT,
            ctypes.cast(env_buf, ctypes.c_void_p),
            work_dir,
            ctypes.byref(si),
            ctypes.byref(pi),
        )
        # Selalu tutup ujung pipa milik ConPTY di parent setelah CreateProcessW
        _k32.CloseHandle(in_r)
        _k32.CloseHandle(out_w)

        if not ok:
            err = ctypes.get_last_error()
            _k32.DeleteProcThreadAttributeList(attr_ptr)
            _k32.ClosePseudoConsole(hpc)
            _k32.CloseHandle(in_w)
            _k32.CloseHandle(out_r)
            raise ctypes.WinError(err)

        self._hpc = hpc
        self._in_w = in_w
        self._out_r = out_r
        self._pi = pi
        self._attr_buf = attr_buf
        self._attr_ptr = attr_ptr

        self._reader_thread = threading.Thread(target=self._read_loop, daemon=True)
        self._reader_thread.start()

    def _read_loop(self):
        buf = (ctypes.c_ubyte * 65536)()
        bytes_read = wt.DWORD()
        out_r = self._out_r
        try:
            while not self._closed and out_r is not None:
                ok = _k32.ReadFile(out_r, buf, 65536, ctypes.byref(bytes_read), None)
                if not ok or bytes_read.value == 0:
                    break
                chunk = bytes(buf[: bytes_read.value])
                if self._on_data and chunk:
                    self._on_data(chunk)
        except Exception:
            pass

        exit_code = 0
        try:
            if self._pi and self._pi.hProcess:
                _k32.WaitForSingleObject(self._pi.hProcess, 150)
                ec = wt.DWORD()
                if _k32.GetExitCodeProcess(self._pi.hProcess, ctypes.byref(ec)):
                    exit_code = int(ec.value)
        except Exception:
            pass

        if not self._closed and self._on_exit:
            self._on_exit(exit_code)

    def write(self, data: bytes):
        if not data or self._closed or not self._in_w:
            return
        with self._write_lock:
            if self._closed or not self._in_w:
                return
            written = wt.DWORD()
            c_buf = ctypes.create_string_buffer(data, len(data))
            _k32.WriteFile(self._in_w, c_buf, len(data), ctypes.byref(written), None)

    def resize(self, cols: int, rows: int):
        if self._closed or not self._hpc:
            return
        _k32.ResizePseudoConsole(self._hpc, _COORD(max(20, int(cols)), max(5, int(rows))))

    def close(self):
        with self._close_lock:
            if self._closed and self._hpc is None:
                return
            self._closed = True
            hpc = self._hpc
            in_w = self._in_w
            out_r = self._out_r
            pi = self._pi
            attr_ptr = self._attr_ptr

            self._hpc = None
            self._in_w = None
            self._out_r = None
            self._pi = None
            self._attr_ptr = None
            self._attr_buf = None

        if _k32 is None:
            return

        if hpc:
            try:
                _k32.ClosePseudoConsole(hpc)
            except Exception:
                pass
        if in_w:
            try:
                _k32.CloseHandle(in_w)
            except Exception:
                pass
        if out_r:
            try:
                _k32.CloseHandle(out_r)
            except Exception:
                pass
        if pi:
            try:
                if pi.hProcess:
                    res = _k32.WaitForSingleObject(pi.hProcess, 250)
                    if res != 0:
                        _k32.TerminateProcess(pi.hProcess, 0)
                    _k32.CloseHandle(pi.hProcess)
                if pi.hThread:
                    _k32.CloseHandle(pi.hThread)
            except Exception:
                pass
        if attr_ptr:
            try:
                _k32.DeleteProcThreadAttributeList(attr_ptr)
            except Exception:
                pass
