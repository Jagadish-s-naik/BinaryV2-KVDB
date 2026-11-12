"""Interactive help and keyboard cheatsheet overlay."""

from __future__ import annotations

from tui.components import Panel
from tui.theme import (
    Theme,
    RESET,
    BOLD,
    DIM,
    visual_len,
    truncate_pad,
    badge,
)
from tui.terminal import Key, KeyEvent


class HelpScreen:
    @staticmethod
    def render(width: int, height: int, theme: Theme) -> list[str]:
        lines: list[str] = []

        lines.append(f"{theme.bright}{BOLD}KVDB STUDIO - KEYBOARD SHORTCUTS & USER MANUAL{RESET}")
        lines.append(f"{theme.border}{'─' * (width - 4)}{RESET}")

        cols = [
            ("GLOBAL SHORTCUTS", [
                ("1 - 5", "Switch active views (Explorer, WAL, Metrics, REPL, Torture)"),
                ("T", "Cycle visual theme (Cyberpunk, Nord Frost, Monokai Amber)"),
                ("?", "Toggle this interactive help manual"),
                ("q / Ctrl+C", "Safely exit KVDB Studio"),
            ]),
            ("KEY EXPLORER [Tab 1]", [
                ("↑ / ↓ or j / k", "Navigate rows in the live key registry"),
                ("O", "Open / switch database modal"),
                ("/", "Open instantaneous search/filter query bar"),
                ("P", "Put / Edit key-value pair modal"),
                ("D", "Delete selected key (with confirmation)"),
                ("H", "Toggle between Plaintext and Binary Hex Dump view"),
                ("Tab", "Switch focus between Registry list and Inspector"),
                ("C", "Run database compaction"),
                ("X", "Write in-line checkpoint frame (fast startup)"),
                ("K", "Run byte-level CRC integrity audit"),
                ("R", "Refresh live keys from disk"),
            ]),
            ("WAL & TIMELINE [Tab 2]", [
                ("↑ / ↓ or j / k", "Select WAL binary frame in chronological sequence"),
                ("Tab", "Switch focus between frame table and payload detail"),
                ("R", "Re-read and inspect raw disk frames"),
            ]),
            ("STORAGE METRICS [Tab 3]", [
                ("C", "Execute instant compaction rewrite"),
                ("X", "Write in-line checkpoint snapshot"),
                ("K", "Verify all checksums and frame boundaries"),
                ("R", "Recalculate live capacity and fragmentation meters"),
            ]),
            ("SERVER REPL [Tab 4]", [
                ("put <k> <v>", "Send durable PUT command to background server"),
                ("get <k>", "Fetch live value from server"),
                ("del <k>", "Delete key via server"),
                ("B", "Dispatch 10 rapid operations to measure microsecond latency"),
                ("S", "Restart server subprocess"),
                ("Q", "Stop server subprocess"),
            ]),
            ("TORTURE DECK [Tab 5]", [
                ("S", "Execute 16-scenario torture self-test validation"),
                ("Q / 1", "Launch 5-iteration live SIGKILL stress test"),
                ("X", "Abort running stress test"),
            ]),
        ]

        for sec_title, sec_items in cols:
            lines.append(f"{theme.primary}{BOLD}{sec_title}:{RESET}")
            for k_str, desc in sec_items:
                lines.append(f"  {theme.bright}{k_str:16}{RESET} {theme.muted}{desc}{RESET}")
            lines.append("")

        lines.append(f"{theme.success}Press [?] or [Esc] to close this help cheatsheet{RESET}")

        return Panel.render(0, 0, width, height, "HELP & CHEATSHEET", "Quick reference", lines, theme, focused=True)

