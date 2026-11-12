"""Main interactive TUI Application and Event Loop."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any

from tui.backend import KVDBBackend, discover_databases, format_bytes
from tui.components import Header, Footer
from tui.screens.anchored_studio import AnchoredStudioScreen
from tui.screens.explorer import ExplorerScreen
from tui.screens.wal_viewer import WALViewerScreen
from tui.screens.storage_metrics import StorageMetricsScreen
from tui.screens.server_console import ServerConsoleScreen
from tui.screens.torture_deck import TortureDeckScreen
from tui.screens.help_modal import HelpScreen
from tui.terminal import Terminal, Key, KeyEvent
from tui.theme import THEMES, Theme, truncate_pad, RESET


class App:
    def __init__(self, db_path: str | Path | None = None) -> None:
        self.terminal = Terminal()
        self.backend = KVDBBackend(db_path)
        self.theme_idx = 0
        self.theme: Theme = THEMES[self.theme_idx]

        # Screens
        self.mode = "STUDIO"  # "STUDIO" (anchored terminal prompt) or "DASHBOARD" (5-tab studio)
        self.active_tab = 1
        self.show_help = False
        self.status_msg = "Welcome to KVDB Studio! Type /help or enter a command."

        self.studio = AnchoredStudioScreen(self.backend, self)
        self.explorer = ExplorerScreen(self.backend)
        self.wal_viewer = WALViewerScreen(self.backend)
        self.storage_metrics = StorageMetricsScreen(self.backend)
        self.server_console = ServerConsoleScreen(self.backend)
        self.torture_deck = TortureDeckScreen(self.backend)

        self.tabs = [
            ("🗃️", "Key Registry"),
            ("📜", "WAL Frames"),
            ("📊", "Storage Health"),
            ("⚡", "Server REPL"),
            ("🎯", "Torture Deck"),
        ]

    def cycle_theme(self) -> str:
        self.theme_idx = (self.theme_idx + 1) % len(THEMES)
        self.theme = THEMES[self.theme_idx]
        return f"Active Theme: {self.theme.name}"

    def run(self) -> None:
        """Run the interactive application event loop."""
        self.terminal.enter()
        try:
            while True:
                # 1. Check resize
                self.terminal.check_resize()

                # 2. Render frame
                screen_lines = self._render_full_screen()
                self.terminal.render(screen_lines)

                # 3. Poll keyboard event
                event = self.terminal.poll_key(timeout_sec=0.04)
                if event is not None:
                    if not self._dispatch_key(event):
                        break

        except KeyboardInterrupt:
            pass
        finally:
            self.server_console.stop_server()
            self.terminal.restore()

    def _dispatch_key(self, event: KeyEvent) -> bool:
        """Process key. Returns False to terminate application loop."""
        # Global interrupt
        if event.key == Key.CHAR and event.ctrl and event.char.lower() == "c":
            return False

        # In STUDIO mode (Gemini CLI styled terminal prompt)
        if self.mode == "STUDIO":
            if event.key == Key.F2:
                self.mode = "DASHBOARD"
                self.explorer.refresh()
                return True
            msg = self.studio.handle_key(event)
            if msg == "QUIT":
                return False
            if msg:
                self.status_msg = msg
            return True

        # In DASHBOARD mode (5-tab visual studio)
        if self.show_help:
            if event.key == Key.ESC or event.key == Key.ENTER or (event.key == Key.CHAR and event.char.lower() in ("q", "?")):
                self.show_help = False
            return True

        if event.key == Key.ESC or event.key == Key.F2:
            self.mode = "STUDIO"
            return True

        # Global quit in dashboard
        if event.key == Key.CHAR and event.char.lower() == "q" and not self._is_input_active():
            return False

        # Help modal toggle
        if event.key == Key.CHAR and event.char == "?":
            self.show_help = not self.show_help
            return True

        # Global theme switcher
        if event.key == Key.CHAR and event.char.lower() == "t" and not self._is_input_active():
            self.status_msg = self.cycle_theme()
            return True

        # Tab switches 1 - 5
        if event.key == Key.CHAR and event.char in ("1", "2", "3", "4", "5") and not self._is_input_active():
            new_tab = int(event.char)
            if new_tab != self.active_tab:
                self.active_tab = new_tab
                # Refresh data for newly selected screen
                if self.active_tab == 1:
                    self.explorer.refresh()
                elif self.active_tab == 2:
                    self.wal_viewer.refresh()
                elif self.active_tab == 3:
                    self.storage_metrics.refresh()
                self.status_msg = f"Switched to {self.tabs[self.active_tab - 1][1]}"
            return True

        # Delegate to active screen
        msg = None
        if self.active_tab == 1:
            msg = self.explorer.handle_key(event)
        elif self.active_tab == 2:
            msg = self.wal_viewer.handle_key(event)
        elif self.active_tab == 3:
            msg = self.storage_metrics.handle_key(event)
        elif self.active_tab == 4:
            msg = self.server_console.handle_key(event)
        elif self.active_tab == 5:
            msg = self.torture_deck.handle_key(event)

        if msg:
            self.status_msg = msg

        return True

    def _is_input_active(self) -> bool:
        if self.active_tab == 1 and (self.explorer.is_filtering or self.explorer.active_modal == "PUT"):
            return True
        if self.active_tab == 4 and bool(self.server_console.input_buf):
            return True
        return False

    def _render_full_screen(self) -> list[str]:
        w = max(80, self.terminal.width)
        h = max(24, self.terminal.height)

        if self.mode == "STUDIO":
            return self.studio.render(w, h, self.theme)

        # Header (3 lines)
        header_h = 3
        # Footer (2 lines)
        footer_h = 2
        content_h = max(10, h - header_h - footer_h)

        # Database telemetry summary
        db_name = self.backend.db_path.name
        f_size = self.backend.db_path.stat().st_size if self.backend.db_path.exists() else 0
        key_count = len(self.explorer.items)
        is_healthy = (self.wal_viewer.overview.header_valid if self.wal_viewer.overview else True)

        header_lines = Header.render(
            width=w,
            theme=self.theme,
            db_name=db_name,
            active_tab=self.active_tab,
            tabs=self.tabs,
            key_count=key_count,
            file_size_fmt=format_bytes(f_size),
            is_healthy=is_healthy,
        )

        # Content Screen
        if self.show_help:
            content_lines = HelpScreen.render(w, content_h, self.theme)
        elif self.active_tab == 1:
            content_lines = self.explorer.render(w, content_h, self.theme)
        elif self.active_tab == 2:
            content_lines = self.wal_viewer.render(w, content_h, self.theme)
        elif self.active_tab == 3:
            content_lines = self.storage_metrics.render(w, content_h, self.theme)
        elif self.active_tab == 4:
            content_lines = self.server_console.render(w, content_h, self.theme)
        elif self.active_tab == 5:
            content_lines = self.torture_deck.render(w, content_h, self.theme)
        else:
            content_lines = [""] * content_h

        # Context-dependent Hotkeys
        if self.active_tab == 1:
            hotkeys = [
                ("1-5", "Tabs"),
                ("O", "Open DB"),
                ("/", "Filter"),
                ("P", "Put"),
                ("D", "Delete"),
                ("H", "Hex/Text"),
                ("C", "Compact"),
                ("X", "Checkpoint"),
                ("K", "Check"),
                ("q", "Quit"),
            ]
        elif self.active_tab == 2:
            hotkeys = [
                ("1-5", "Tabs"),
                ("↑/↓", "Select Frame"),
                ("Tab", "Focus Pane"),
                ("R", "Re-read WAL"),
                ("q", "Quit"),
            ]
        elif self.active_tab == 3:
            hotkeys = [
                ("1-5", "Tabs"),
                ("C", "Compact DB"),
                ("X", "Checkpoint"),
                ("K", "Integrity Check"),
                ("R", "Recalculate"),
                ("q", "Quit"),
            ]
        elif self.active_tab == 4:
            hotkeys = [
                ("1-5", "Tabs"),
                ("Enter", "Send Cmd"),
                ("B", "10x Benchmark"),
                ("S", "Restart"),
                ("Q", "Stop"),
                ("q", "Quit"),
            ]
        elif self.active_tab == 5:
            hotkeys = [
                ("1-5", "Tabs"),
                ("S", "Self-Test Suite"),
                ("Q", "Quick Stress"),
                ("X", "Abort"),
                ("q", "Quit"),
            ]
        else:
            hotkeys = [("1-5", "Tabs"), ("q", "Quit")]

        footer_lines = Footer.render(w, self.theme, hotkeys, self.status_msg)

        full = header_lines + content_lines + footer_lines
        return [truncate_pad(l, w) for l in full[:h]]

