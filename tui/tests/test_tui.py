"""Comprehensive test suite for the KVDB TUI package."""

import tempfile
import unittest
from pathlib import Path

from tui.app import App
from tui.backend import KVDBBackend, DBKeyItem, discover_databases, format_bytes
from tui.components import Header, Footer, Panel, Table, HexViewer, Modal
from tui.terminal import Key, KeyEvent
from tui.theme import (
    CYBERPUNK,
    NORD_FROST,
    MONOKAI_AMBER,
    THEMES,
    visual_len,
    strip_ansi,
    truncate_pad,
    render_progress_bar,
    render_sparkline,
    badge,
)


TEST_DB = Path(tempfile.gettempdir()) / "test_kvdb_tui.db"


def setUpModule():
    if TEST_DB.exists():
        try:
            TEST_DB.unlink()
        except Exception:
            pass
    b = KVDBBackend(TEST_DB)
    b.put_key("username", "Alice")
    b.put_key("app", "KVDB Studio")
    b.checkpoint()


def tearDownModule():
    if TEST_DB.exists():
        try:
            TEST_DB.unlink()
        except Exception:
            pass


class TestTUITheme(unittest.TestCase):
    def test_strip_ansi_and_visual_len(self):
        text = "\033[38;2;255;0;0mHello\033[0m \033[1mWorld\033[0m"
        self.assertEqual(strip_ansi(text), "Hello World")
        self.assertEqual(visual_len(text), 11)

    def test_truncate_pad(self):
        text = "Hello"
        # Pad right
        padded_r = truncate_pad(text, 10, align="<")
        self.assertEqual(visual_len(padded_r), 10)
        self.assertTrue(strip_ansi(padded_r).startswith("Hello"))

        # Pad left
        padded_l = truncate_pad(text, 10, align=">")
        self.assertEqual(visual_len(padded_l), 10)
        self.assertTrue(strip_ansi(padded_l).endswith("Hello"))

        # Truncate
        long_text = "The quick brown fox jumps over the lazy dog"
        truncated = truncate_pad(long_text, 12)
        self.assertEqual(visual_len(truncated), 12)

    def test_progress_bar_and_sparkline(self):
        bar = render_progress_bar(0.5, 20, CYBERPUNK)
        self.assertEqual(visual_len(bar), 20)

        spark = render_sparkline([1.0, 5.0, 2.0, 8.0, 4.0], CYBERPUNK)
        self.assertEqual(visual_len(spark), 5)

    def test_badge(self):
        b = badge("TEST", CYBERPUNK.bg_highlight, CYBERPUNK.success)
        self.assertIn("TEST", strip_ansi(b))


class TestTUIComponents(unittest.TestCase):
    def test_header_and_footer(self):
        tabs = [("1", "Tab1"), ("2", "Tab2")]
        h_lines = Header.render(
            width=80,
            theme=CYBERPUNK,
            db_name="test.db",
            active_tab=1,
            tabs=tabs,
            key_count=4,
            file_size_fmt="159 B",
            is_healthy=True,
        )
        self.assertEqual(len(h_lines), 3)
        for line in h_lines:
            self.assertEqual(visual_len(line), 80)

        f_lines = Footer.render(80, CYBERPUNK, [("1", "Tab"), ("q", "Quit")], "Ready")
        self.assertEqual(len(f_lines), 2)
        for line in f_lines:
            self.assertEqual(visual_len(line), 80)

    def test_panel_and_table(self):
        panel = Panel.render(0, 0, 40, 10, "Title", ["Line 1", "Line 2"], CYBERPUNK)
        self.assertEqual(len(panel), 10)
        for line in panel:
            self.assertEqual(visual_len(line), 40)

        headers = [("COL1", 10, "<"), ("COL2", 15, ">")]
        rows = [["a", "1"], ["b", "2"]]
        tbl = Table.render(40, 10, headers, rows, 0, 0, CYBERPUNK)
        self.assertGreater(len(tbl), 3)

    def test_hex_viewer(self):
        raw = b"Hello, World!\x00\x01\x02\xff"
        lines = HexViewer.render(raw, 60, 5, CYBERPUNK)
        self.assertGreater(len(lines), 0)


class TestTUIBackend(unittest.TestCase):
    def test_inspect_and_discovery(self):
        dbs = discover_databases()
        self.assertIsInstance(dbs, list)

        backend = KVDBBackend(TEST_DB)
        overview, frames = backend.inspect_wal()
        self.assertTrue(overview.header_valid)
        self.assertGreaterEqual(len(frames), 1)

        keys = backend.get_all_keys()
        self.assertGreaterEqual(len(keys), 1)
        self.assertTrue(any(k.key == "username" for k in keys))


class TestTUIScreensAndApp(unittest.TestCase):
    def setUp(self):
        self.app = App(TEST_DB)

    def tearDown(self):
        self.app.server_console.stop_server()

    def test_screens_render(self):
        # 1. Studio mode
        self.app.mode = "STUDIO"
        lines = self.app._render_full_screen()
        self.assertEqual(len(lines), self.app.terminal.height)

        # 2. Dashboard mode
        self.app.mode = "DASHBOARD"
        for tab_idx in range(1, 6):
            self.app.active_tab = tab_idx
            lines = self.app._render_full_screen()
            self.assertEqual(len(lines), self.app.terminal.height)

    def test_key_navigation_explorer(self):
        exp = self.app.explorer
        # Navigate down
        exp.handle_key(KeyEvent(Key.DOWN))
        self.assertEqual(exp.selected_index, min(1, len(exp.filtered_items) - 1))

        # Toggle hex mode
        exp.handle_key(KeyEvent(Key.CHAR, char="h"))
        self.assertTrue(exp.view_hex_mode)
        exp.handle_key(KeyEvent(Key.CHAR, char="h"))
        self.assertFalse(exp.view_hex_mode)

        # Filter mode
        exp.handle_key(KeyEvent(Key.CHAR, char="/"))
        self.assertTrue(exp.is_filtering)
        exp.handle_key(KeyEvent(Key.CHAR, char="u"))
        exp.handle_key(KeyEvent(Key.ENTER))
        self.assertFalse(exp.is_filtering)
        self.assertTrue(len(exp.filtered_items) <= len(exp.items))

    def test_tab_switching_and_theme_cycling(self):
        self.app.mode = "DASHBOARD"
        # Switch tab via char '2'
        self.app._dispatch_key(KeyEvent(Key.CHAR, char="2"))
        self.assertEqual(self.app.active_tab, 2)

        # Switch tab via char '3'
        self.app._dispatch_key(KeyEvent(Key.CHAR, char="3"))
        self.assertEqual(self.app.active_tab, 3)

        # Cycle theme
        old_theme = self.app.theme.name
        self.app.cycle_theme()
        self.assertNotEqual(old_theme, self.app.theme.name)

        # Toggle help
        self.app._dispatch_key(KeyEvent(Key.CHAR, char="?"))
        self.assertTrue(self.app.show_help)
        self.app._dispatch_key(KeyEvent(Key.ESC))
        self.assertFalse(self.app.show_help)

    def test_anchored_studio_commands(self):
        self.app.mode = "STUDIO"
        studio = self.app.studio
        studio._execute_command("put test_studio_k val123")
        self.assertTrue(any("ACK" in l for l in studio.log_lines))
        studio._execute_command("get test_studio_k")
        self.assertTrue(any("VAL" in l for l in studio.log_lines))
        studio._execute_command("/stats")
        self.assertTrue(any("STORAGE METRICS" in l for l in studio.log_lines))

    def test_checkpoint_and_open_modal(self):
        exp = self.app.explorer
        # Trigger checkpoint
        msg = exp.handle_key(KeyEvent(Key.CHAR, char="x"))
        self.assertIsNotNone(msg)
        self.assertIn("Checkpoint", msg)

        # Trigger open modal
        exp.handle_key(KeyEvent(Key.CHAR, char="o"))
        self.assertEqual(exp.active_modal, "OPEN")
        exp.handle_key(KeyEvent(Key.ESC))
        self.assertIsNone(exp.active_modal)


if __name__ == "__main__":
    unittest.main()

