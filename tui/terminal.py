"""Cross-platform terminal driver, double-buffered screen renderer, and key event dispatcher.

Supports Windows (via msvcrt and kernel32 VT processing) and POSIX (via termios/tty).
Provides flicker-free differential screen rendering and clean alternate-screen teardown.
"""

from __future__ import annotations

import atexit
import enum
import os
import shutil
import sys
import time
from typing import Callable

# Key code definitions
class Key(enum.Enum):
    NONE = 0
    UP = 1
    DOWN = 2
    LEFT = 3
    RIGHT = 4
    ENTER = 5
    ESC = 6
    BACKSPACE = 7
    TAB = 8
    SHIFT_TAB = 9
    PAGE_UP = 10
    PAGE_DOWN = 11
    HOME = 12
    END = 13
    INSERT = 14
    DELETE = 15
    F1 = 21
    F2 = 22
    F3 = 23
    F4 = 24
    F5 = 25
    F6 = 26
    F7 = 27
    F8 = 28
    F9 = 29
    F10 = 30
    F11 = 31
    F12 = 32
    CHAR = 100


class KeyEvent:
    def __init__(self, key: Key, char: str = "", ctrl: bool = False, alt: bool = False):
        self.key = key
        self.char = char
        self.ctrl = ctrl
        self.alt = alt

    def __repr__(self) -> str:
        return f"KeyEvent(key={self.key.name}, char={self.char!r}, ctrl={self.ctrl}, alt={self.alt})"


# Windows Virtual Terminal Mode setup
def enable_windows_vt_mode() -> bool:
    if os.name != "nt":
        return True
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        h_stdout = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_ulong()
        if not kernel32.GetConsoleMode(h_stdout, ctypes.byref(mode)):
            return False
        # ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        # DISABLE_NEWLINE_AUTO_RETURN = 0x0008
        new_mode = mode.value | 0x0004
        kernel32.SetConsoleMode(h_stdout, new_mode)
        return True
    except Exception:
        return False


class Terminal:
    def __init__(self) -> None:
        self.is_windows = (os.name == "nt")
        self.orig_termios = None
        self._active = False
        self.width, self.height = shutil.get_terminal_size((100, 30))
        self.prev_lines: list[str] = []

        enable_windows_vt_mode()
        atexit.register(self.restore)

    def enter(self) -> None:
        """Switch to alternate screen buffer, hide cursor, and set raw mode."""
        if self._active:
            return
        self._active = True

        # Enter alternate screen buffer & hide cursor
        sys.stdout.write("\033[?1049h\033[?25l\033[2J\033[H")
        sys.stdout.flush()

        if not self.is_windows:
            try:
                import termios
                import tty
                self.orig_termios = termios.tcgetattr(sys.stdin)
                tty.setcbreak(sys.stdin.fileno())
            except Exception:
                pass

    def restore(self) -> None:
        """Exit alternate screen buffer and restore terminal."""
        if not self._active:
            return
        self._active = False

        # Show cursor and leave alternate screen buffer
        sys.stdout.write("\033[?25h\033[?1049l\033[0m")
        sys.stdout.flush()

        if not self.is_windows and self.orig_termios is not None:
            try:
                import termios
                termios.tcsetattr(sys.stdin, termios.TCSADRAIN, self.orig_termios)
            except Exception:
                pass

    def check_resize(self) -> bool:
        """Check if terminal dimensions have changed."""
        w, h = shutil.get_terminal_size((100, 30))
        if w != self.width or h != self.height:
            self.width, self.height = w, h
            self.prev_lines = []
            return True
        return False

    def render(self, lines: list[str]) -> None:
        """Differential screen redraw: write only modified lines to prevent flicker."""
        output = []
        target_height = min(len(lines), self.height)

        # Invalidate if size mismatch
        if len(self.prev_lines) != target_height:
            self.prev_lines = [""] * target_height
            output.append("\033[H")  # Move to 1, 1

        for row in range(target_height):
            new_line = lines[row]
            old_line = self.prev_lines[row] if row < len(self.prev_lines) else ""
            if new_line != old_line:
                # Move cursor to row+1, 1 (ANSI 1-indexed)
                output.append(f"\033[{row + 1};1H\033[2K{new_line}")
                self.prev_lines[row] = new_line

        if output:
            sys.stdout.write("".join(output))
            sys.stdout.flush()

    def poll_key(self, timeout_sec: float = 0.05) -> KeyEvent | None:
        """Poll for a single key event with timeout."""
        if self.is_windows:
            return self._poll_key_windows(timeout_sec)
        else:
            return self._poll_key_posix(timeout_sec)

    def _poll_key_windows(self, timeout_sec: float) -> KeyEvent | None:
        import msvcrt

        start_time = time.monotonic()
        while time.monotonic() - start_time < timeout_sec:
            if msvcrt.kbhit():
                ch = msvcrt.getwch()
                # Special keys prefix: 0x00 or 0xe0
                if ch in ("\x00", "\xe0"):
                    code = msvcrt.getwch()
                    if code == "H":
                        return KeyEvent(Key.UP)
                    elif code == "P":
                        return KeyEvent(Key.DOWN)
                    elif code == "K":
                        return KeyEvent(Key.LEFT)
                    elif code == "M":
                        return KeyEvent(Key.RIGHT)
                    elif code == "G":
                        return KeyEvent(Key.HOME)
                    elif code == "O":
                        return KeyEvent(Key.END)
                    elif code == "I":
                        return KeyEvent(Key.PAGE_UP)
                    elif code == "Q":
                        return KeyEvent(Key.PAGE_DOWN)
                    elif code == "S":
                        return KeyEvent(Key.DELETE)
                    elif code == ";":
                        return KeyEvent(Key.F1)
                    elif code == "<":
                        return KeyEvent(Key.F2)
                    elif code == "=":
                        return KeyEvent(Key.F3)
                    elif code == ">":
                        return KeyEvent(Key.F4)
                    elif code == "?":
                        return KeyEvent(Key.F5)
                    elif code == "@":
                        return KeyEvent(Key.F6)
                    elif code == "A":
                        return KeyEvent(Key.F7)
                    elif code == "B":
                        return KeyEvent(Key.F8)
                    elif code == "C":
                        return KeyEvent(Key.F9)
                    elif code == "D":
                        return KeyEvent(Key.F10)
                    return KeyEvent(Key.NONE)

                if ch == "\r" or ch == "\n":
                    return KeyEvent(Key.ENTER)
                elif ch == "\x1b":
                    return KeyEvent(Key.ESC)
                elif ch == "\x08" or ch == "\x7f":
                    return KeyEvent(Key.BACKSPACE)
                elif ch == "\t":
                    return KeyEvent(Key.TAB)
                elif ord(ch) < 32:
                    # Control key (Ctrl+A = 1, etc.)
                    return KeyEvent(Key.CHAR, char=chr(ord(ch) + 96), ctrl=True)
                else:
                    return KeyEvent(Key.CHAR, char=ch)
            time.sleep(0.005)
        return None

    def _poll_key_posix(self, timeout_sec: float) -> KeyEvent | None:
        import select

        r, _, _ = select.select([sys.stdin], [], [], timeout_sec)
        if not r:
            return None

        ch = sys.stdin.read(1)
        if ch == "\x1b":
            # Check if escape sequence follows
            r, _, _ = select.select([sys.stdin], [], [], 0.02)
            if not r:
                return KeyEvent(Key.ESC)
            seq = sys.stdin.read(1)
            if seq == "[":
                code = sys.stdin.read(1)
                if code == "A":
                    return KeyEvent(Key.UP)
                elif code == "B":
                    return KeyEvent(Key.DOWN)
                elif code == "C":
                    return KeyEvent(Key.RIGHT)
                elif code == "D":
                    return KeyEvent(Key.LEFT)
                elif code == "H":
                    return KeyEvent(Key.HOME)
                elif code == "F":
                    return KeyEvent(Key.END)
                elif code == "Z":
                    return KeyEvent(Key.SHIFT_TAB)
                elif code in ("1", "2", "3", "4", "5", "6"):
                    tail = sys.stdin.read(1)
                    if tail == "~":
                        mapping = {
                            "1": Key.HOME,
                            "2": Key.INSERT,
                            "3": Key.DELETE,
                            "4": Key.END,
                            "5": Key.PAGE_UP,
                            "6": Key.PAGE_DOWN,
                        }
                        return KeyEvent(mapping.get(code, Key.NONE))
            return KeyEvent(Key.ESC)

        if ch in ("\r", "\n"):
            return KeyEvent(Key.ENTER)
        elif ch in ("\x08", "\x7f"):
            return KeyEvent(Key.BACKSPACE)
        elif ch == "\t":
            return KeyEvent(Key.TAB)
        elif ord(ch) < 32:
            return KeyEvent(Key.CHAR, char=chr(ord(ch) + 96), ctrl=True)
        return KeyEvent(Key.CHAR, char=ch)

