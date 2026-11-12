"""Gemini-CLI styled interactive Terminal Studio with anchored bottom input box."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any
from tui.backend import KVDBBackend, DBKeyItem, discover_databases, format_bytes
from tui.components import Panel, Table, HexViewer
from tui.terminal import Key, KeyEvent
from tui.theme import (
    Theme,
    RESET,
    BOLD,
    DIM,
    visual_len,
    truncate_pad,
    badge,
    render_big_banner,
    render_progress_bar,
    render_sparkline,
    apply_gradient,
    GEMINI_GRADIENT_STOPS,
)

if TYPE_CHECKING:
    from tui.app import App


SLASH_COMMANDS = [
    ("/keys", "Browse all database keys in a live tabular grid"),
    ("/wal", "Inspect binary WAL frames, CRCs, and 24-byte header"),
    ("/stats", "Storage capacity gauges, fragmentation, & compaction advisor"),
    ("/compact", "Perform live atomic compaction rewrite to shrink file"),
    ("/checkpoint", "Append an in-line fast-recovery snapshot frame"),
    ("/check", "Verify file integrity, headers, and frame CRC checksums"),
    ("/bench", "Run a 10x throughput burst to measure round-trip latency"),
    ("/open", "Open or switch active database file"),
    ("/hex", "Inspect a key's payload in 16-byte canonical hex view: /hex <key>"),
    ("/theme", "Cycle visual truecolor color palettes"),
    ("/dashboard", "Switch to the full 5-tab visual studio dashboard"),
    ("/clear", "Clear terminal history back to the pristine banner"),
    ("/help", "Display interactive command cheatsheet and guide"),
    ("/quit", "Exit KVDB Studio safely"),
]


class AnchoredStudioScreen:
    def __init__(self, backend: KVDBBackend, app: App) -> None:
        self.backend = backend
        self.app = app
        self.log_lines: list[str] = []
        self.input_buf = ""
        self.cursor_pos = 0
        self.history: list[str] = []
        self.history_idx = -1
        self.slash_suggestions: list[tuple[str, str]] = []
        self.selected_suggestion_idx = 0
        self.scroll_offset = 0

        self._init_banner()

    def _init_banner(self) -> None:
        """Populate initial welcoming banner and quick start tips."""
        self.log_lines.clear()
        self.log_lines.append("")
        for l in render_big_banner():
            self.log_lines.append(l)
        self.log_lines.append("")
        self.log_lines.append("  \033[1mTips for getting started:\033[0m")
        self.log_lines.append("  1. Store and retrieve keys: \033[38;2;99;102;241mput <key> <val>\033[0m, \033[38;2;99;102;241mget <key>\033[0m, \033[38;2;99;102;241mdel <key>\033[0m")
        self.log_lines.append("  2. Inspect database internals: \033[38;2;168;85;247m/keys\033[0m, \033[38;2;168;85;247m/wal\033[0m, \033[38;2;168;85;247m/stats\033[0m, \033[38;2;168;85;247m/check\033[0m")
        self.log_lines.append("  3. Type \033[38;2;236;72;153m/help\033[0m for cheatsheet, \033[38;2;236;72;153m/open\033[0m to switch DB, or \033[38;2;236;72;153m/dashboard\033[0m for 5-tab view")
        self.log_lines.append("")

    def handle_key(self, event: KeyEvent) -> str | None:
        theme = self.app.theme

        # 1. Enter key: Submit command
        if event.key == Key.ENTER:
            cmd = self.input_buf.strip()
            if self.slash_suggestions and self.selected_suggestion_idx < len(self.slash_suggestions) and self.input_buf.startswith("/"):
                # Autocomplete suggestion on Enter if user highlighted one
                s_cmd = self.slash_suggestions[self.selected_suggestion_idx][0]
                if cmd != s_cmd:
                    self.input_buf = s_cmd + " "
                    self.cursor_pos = len(self.input_buf)
                    self._update_suggestions()
                    return None

            if not cmd:
                return None

            self.history.append(cmd)
            self.history_idx = -1
            self.input_buf = ""
            self.cursor_pos = 0
            self.slash_suggestions.clear()

            return self._execute_command(cmd)

        # 2. Backspace
        elif event.key == Key.BACKSPACE:
            if self.cursor_pos > 0:
                self.input_buf = self.input_buf[: self.cursor_pos - 1] + self.input_buf[self.cursor_pos :]
                self.cursor_pos -= 1
                self._update_suggestions()
            return None

        # 3. Arrow Left / Right
        elif event.key == Key.LEFT:
            self.cursor_pos = max(0, self.cursor_pos - 1)
            return None
        elif event.key == Key.RIGHT:
            self.cursor_pos = min(len(self.input_buf), self.cursor_pos + 1)
            return None

        # 4. Arrow Up / Down
        elif event.key == Key.UP:
            if self.slash_suggestions:
                if self.selected_suggestion_idx > 0:
                    self.selected_suggestion_idx -= 1
                return None
            if self.history:
                if self.history_idx == -1:
                    self.history_idx = len(self.history) - 1
                elif self.history_idx > 0:
                    self.history_idx -= 1
                self.input_buf = self.history[self.history_idx]
                self.cursor_pos = len(self.input_buf)
                self._update_suggestions()
            return None

        elif event.key == Key.DOWN:
            if self.slash_suggestions:
                if self.selected_suggestion_idx < len(self.slash_suggestions) - 1:
                    self.selected_suggestion_idx += 1
                return None
            if self.history and self.history_idx != -1:
                if self.history_idx < len(self.history) - 1:
                    self.history_idx += 1
                    self.input_buf = self.history[self.history_idx]
                else:
                    self.history_idx = -1
                    self.input_buf = ""
                self.cursor_pos = len(self.input_buf)
                self._update_suggestions()
            return None

        # 5. Tab key: Autocomplete
        elif event.key == Key.TAB:
            if self.slash_suggestions and 0 <= self.selected_suggestion_idx < len(self.slash_suggestions):
                self.input_buf = self.slash_suggestions[self.selected_suggestion_idx][0] + " "
                self.cursor_pos = len(self.input_buf)
                self.slash_suggestions.clear()
            return None

        # 6. Escape: Clear input / suggestions
        elif event.key == Key.ESC:
            if self.slash_suggestions:
                self.slash_suggestions.clear()
            else:
                self.input_buf = ""
                self.cursor_pos = 0
            return None

        # 7. Printable Characters
        elif event.key == Key.CHAR and not event.ctrl:
            self.input_buf = self.input_buf[: self.cursor_pos] + event.char + self.input_buf[self.cursor_pos :]
            self.cursor_pos += 1
            self._update_suggestions()
            return None

        return None

    def _update_suggestions(self) -> None:
        txt = self.input_buf.strip()
        if txt.startswith("/"):
            q = txt.lower()
            matches = [item for item in SLASH_COMMANDS if item[0].lower().startswith(q)]
            self.slash_suggestions = matches
            self.selected_suggestion_idx = 0
        else:
            self.slash_suggestions.clear()

    def _execute_command(self, raw_cmd: str) -> str | None:
        parts = raw_cmd.strip().split(maxsplit=2)
        if not parts:
            return None

        verb = parts[0].lower()
        theme = self.app.theme

        # Echo user command into log with stylish prompt tag
        self.log_lines.append(f"  {theme.primary}{BOLD}> {RESET}{theme.bright}{raw_cmd}{RESET}")

        # Command Dispatcher
        if verb in ("put", "/put") and len(parts) >= 2:
            key = parts[1]
            val = parts[2] if len(parts) >= 3 else ""
            t0 = time.perf_counter()
            ok, msg = self.backend.put_key(key, val)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if ok:
                self.log_lines.append(f"  {theme.success}✔ ACK{RESET} {theme.bright}Stored '{key}'{RESET} {theme.muted}({len(val.encode('utf-8'))} bytes, fsynced in {elapsed_ms:.2f} ms){RESET}")
            else:
                self.log_lines.append(f"  {theme.danger}✖ ERROR{RESET} {theme.bright}Failed to store '{key}': {msg}{RESET}")

        elif verb in ("get", "/get") and len(parts) >= 2:
            key = parts[1]
            t0 = time.perf_counter()
            keys = self.backend.get_all_keys()
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            matched = next((k for k in keys if k.key == key), None)
            if matched:
                val_disp = matched.val_str if not matched.is_binary else f"<bin: {matched.val_str}>"
                self.log_lines.append(f"  {theme.success}✔ VAL{RESET} {theme.bright}{matched.key}{RESET} -> {theme.accent}{val_disp}{RESET} {theme.muted}({matched.val_len} bytes, {elapsed_ms:.2f} ms){RESET}")
            else:
                self.log_lines.append(f"  {theme.warning}● NOTFOUND{RESET} {theme.muted}Key '{key}' does not exist in database{RESET}")

        elif verb in ("del", "/del") and len(parts) >= 2:
            key = parts[1]
            t0 = time.perf_counter()
            ok, msg = self.backend.del_key(key)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if ok:
                self.log_lines.append(f"  {theme.success}✔ ACK{RESET} {theme.bright}Deleted '{key}'{RESET} {theme.muted}(tombstone written & fsynced in {elapsed_ms:.2f} ms){RESET}")
            else:
                self.log_lines.append(f"  {theme.danger}✖ ERROR{RESET} {theme.bright}Failed to delete '{key}': {msg}{RESET}")

        elif verb in ("checkpoint", "/checkpoint"):
            t0 = time.perf_counter()
            ok, msg = self.backend.checkpoint()
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if ok:
                self.log_lines.append(f"  {theme.success}✔ CHECKPOINT{RESET} {theme.bright}Appended in-line snapshot frame for fast sub-50ms startup{RESET} {theme.muted}({elapsed_ms:.2f} ms){RESET}")
            else:
                self.log_lines.append(f"  {theme.danger}✖ ERROR{RESET} {theme.bright}Checkpoint failed: {msg}{RESET}")

        elif verb in ("compact", "/compact"):
            t0 = time.perf_counter()
            ok, msg, before, after = self.backend.compact()
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if ok:
                delta = max(0, before - after)
                self.log_lines.append(f"  {theme.success}✔ COMPACT{RESET} {theme.bright}Reclaimed {format_bytes(delta)}{RESET} {theme.muted}(shrunk from {format_bytes(before)} -> {format_bytes(after)} in {elapsed_ms:.2f} ms){RESET}")
            else:
                self.log_lines.append(f"  {theme.danger}✖ ERROR{RESET} {theme.bright}Compaction failed: {msg}{RESET}")

        elif verb in ("check", "/check"):
            ok, msg = self.backend.check_integrity()
            if ok:
                self.log_lines.append(f"  {theme.success}✔ INTEGRITY AUDIT PASSED{RESET}: {theme.bright}{msg}{RESET}")
            else:
                self.log_lines.append(f"  {theme.danger}✖ INTEGRITY AUDIT FAILED{RESET}: {theme.bright}{msg}{RESET}")

        elif verb in ("keys", "/keys", "dump", "/dump"):
            keys = self.backend.get_all_keys()
            self.log_lines.append(f"  {theme.bright}{BOLD}DATABASE LIVE KEYS ({len(keys)} items):{RESET}")
            self.log_lines.append(f"  {theme.border}{'─' * 60}{RESET}")
            if not keys:
                self.log_lines.append(f"  {theme.muted}(Database is currently empty){RESET}")
            else:
                for k in keys[:25]:
                    preview = k.val_str[:40].replace("\n", "\\n")
                    self.log_lines.append(f"   {theme.primary}{k.key:24}{RESET} {theme.muted}{k.val_len:>6}B{RESET}  {theme.bright}{preview}{RESET}")
                if len(keys) > 25:
                    self.log_lines.append(f"  {theme.muted}... and {len(keys) - 25} more keys (use /dashboard or dump for full list){RESET}")

        elif verb in ("wal", "/wal"):
            ov, frames = self.backend.inspect_wal()
            self.log_lines.append(f"  {theme.bright}{BOLD}WAL FRAME SEQUENCE ({len(frames)} frames committed, {ov.file_size_fmt}):{RESET}")
            self.log_lines.append(f"  {theme.border}{'─' * 70}{RESET}")
            for f in frames[:15]:
                crc_tag = f"{theme.success}OK{RESET}" if f.is_valid_crc else f"{theme.danger}FAIL{RESET}"
                kind_str = "OPS" if f.kind == 1 else "CHECKPOINT"
                ops_str = ", ".join(f"{op.op_type} {op.key}" for op in f.ops[:2])
                self.log_lines.append(f"   {theme.primary}#{f.index:<3}{RESET} offset={f.offset:<6} len={f.frame_len:<4}B crc={f.stored_crc:#010x} [{crc_tag}] kind={kind_str:<10} ops={ops_str}")
            if len(frames) > 15:
                self.log_lines.append(f"  {theme.muted}... and {len(frames) - 15} more frames{RESET}")

        elif verb in ("stats", "/stats"):
            ov, _ = self.backend.inspect_wal()
            frag = ov.fragmentation_pct
            bar = render_progress_bar(frag / 100.0, 24, theme, fill_color=theme.danger, empty_color=theme.muted)
            self.log_lines.append(f"  {theme.bright}{BOLD}STORAGE METRICS & CAPACITIES:{RESET}")
            self.log_lines.append(f"  {theme.muted}Database:{RESET}       {theme.bright}{self.backend.db_path.name}{RESET} ({ov.file_size_fmt})")
            self.log_lines.append(f"  {theme.muted}Live Keys:{RESET}      {theme.success}{ov.live_keys_count}{RESET} keys")
            self.log_lines.append(f"  {theme.muted}Puts / Dels:{RESET}    {ov.total_puts} PUTs / {ov.total_dels} DELs")
            self.log_lines.append(f"  {theme.muted}Fragmentation:{RESET}  [{bar}] {theme.bright}{frag:5.1f}%{RESET} ({format_bytes(ov.dead_bytes)} dead payload)")
            self.log_lines.append(f"  {theme.muted}Torn Tail:{RESET}      {ov.torn_tail_bytes} bytes at EOF")

        elif verb in ("bench", "/bench"):
            self.log_lines.append(f"  {theme.bright}Executing 10x rapid benchmark burst...{RESET}")
            latencies = []
            for i in range(10):
                k = f"bench:{i}"
                v = f"payload_{time.time_ns()}"
                t0 = time.perf_counter()
                self.backend.put_key(k, v)
                latencies.append((time.perf_counter() - t0) * 1000.0)
            spark = render_sparkline(latencies, theme, color=theme.primary)
            avg_lat = sum(latencies) / len(latencies)
            self.log_lines.append(f"  {theme.success}✔ 10 Writes Durable & Fsynced:{RESET} [{spark}] {theme.bright}avg: {avg_lat:.2f} ms{RESET} (min: {min(latencies):.2f} ms, max: {max(latencies):.2f} ms)")

        elif verb in ("hex", "/hex") and len(parts) >= 2:
            key = parts[1]
            keys = self.backend.get_all_keys()
            matched = next((k for k in keys if k.key == key), None)
            if matched:
                hex_lines = HexViewer.render(matched.value, 64, 8, theme)
                self.log_lines.append(f"  {theme.bright}{BOLD}HEX DUMP: '{matched.key}' ({matched.val_len} bytes):{RESET}")
                for hl in hex_lines:
                    self.log_lines.append(f"   {hl}")
            else:
                self.log_lines.append(f"  {theme.warning}● NOTFOUND{RESET} {theme.muted}Key '{key}' not found{RESET}")

        elif verb in ("open", "/open"):
            if len(parts) >= 2:
                target_p = parts[1]
                self.backend.set_db_path(target_p)
                self.log_lines.append(f"  {theme.success}✔ Opened database:{RESET} {theme.bright}{self.backend.db_path}{RESET}")
            else:
                dbs = discover_databases()
                self.log_lines.append(f"  {theme.bright}{BOLD}Discovered Databases in Workspace:{RESET}")
                for d in dbs:
                    size_s = format_bytes(d.stat().st_size) if d.exists() else "0 B"
                    self.log_lines.append(f"   • {theme.primary}{d.name:25}{RESET} {theme.muted}({size_s}){RESET}  ->  type '/open {d.name}'")

        elif verb in ("theme", "/theme"):
            name = self.app.cycle_theme()
            self.log_lines.append(f"  {theme.success}✔ Switched theme:{RESET} {theme.bright}{name}{RESET}")

        elif verb in ("dashboard", "/dashboard", "/ui", "dashboard"):
            self.app.mode = "DASHBOARD"
            return "Switched to 5-Tab Visual Studio Dashboard"

        elif verb in ("clear", "/clear", "cls"):
            self._init_banner()
            return "Cleared terminal history"

        elif verb in ("help", "/help", "?"):
            self.log_lines.append(f"  {theme.bright}{BOLD}KVDB STUDIO - QUICK REFERENCE MANUAL{RESET}")
            self.log_lines.append(f"  {theme.border}{'─' * 60}{RESET}")
            for sc, sdesc in SLASH_COMMANDS:
                self.log_lines.append(f"   {theme.secondary}{sc:15}{RESET} {theme.muted}{sdesc}{RESET}")
            self.log_lines.append("")
            self.log_lines.append(f"  {theme.bright}Core Operations:{RESET}")
            self.log_lines.append(f"   {theme.primary}put <key> <val>{RESET}   Store key and flush to disk")
            self.log_lines.append(f"   {theme.primary}get <key>{RESET}         Retrieve live value")
            self.log_lines.append(f"   {theme.primary}del <key>{RESET}         Delete key (writes tombstone frame)")
            self.log_lines.append(f"   {theme.primary}compact{RESET}           Compact WAL and recover dead bytes")
            self.log_lines.append(f"   {theme.primary}checkpoint{RESET}        Append fast-recovery in-line snapshot")

        elif verb in ("quit", "/quit", "exit", "/exit"):
            return "QUIT"

        else:
            self.log_lines.append(f"  {theme.warning}● Unknown command '{verb}'.{RESET} {theme.muted}Type /help to see all available commands.{RESET}")

        self.log_lines.append("")
        return None

    def render(self, width: int, height: int, theme: Theme) -> list[str]:
        # Pinned Anchored Layout:
        # Top area (rows 0 to height - 5): Scrollable log feed
        # Row height - 4: Status line (e.g. Using: demo.db | 4 live keys | ...)
        # Rows height - 3 to height - 1: Anchored 3-row input box
        box_h = 3
        status_h = 1
        content_h = max(5, height - box_h - status_h)

        # 1. Output log view
        log_view_lines = list(self.log_lines)

        # Slice visible log lines from the bottom so newest output is visible
        if len(log_view_lines) > content_h:
            visible_log = log_view_lines[-content_h:]
        else:
            visible_log = log_view_lines + [""] * (content_h - len(log_view_lines))

        screen: list[str] = [truncate_pad(l, width) for l in visible_log]

        # 2. Status line (pinned right above the input box)
        db_p = self.backend.db_path
        f_size = db_p.stat().st_size if db_p.exists() else 0
        keys_count = len(self.backend.get_all_keys()) if db_p.exists() else 0
        ov, _ = self.backend.inspect_wal()
        frag_str = f"{ov.fragmentation_pct:.1f}% frag" if ov.fragmentation_pct > 0 else "0.0% frag"

        status_line = (
            f"  {theme.muted}Using:{RESET} {theme.bright}{db_p.name}{RESET} "
            f"{theme.muted}({keys_count} keys, {format_bytes(f_size)}, {frag_str}){RESET} "
            f"{theme.muted}│{RESET} {theme.muted}Engine:{RESET} {theme.success}ONLINE{RESET} "
            f"{theme.muted}│{RESET} {theme.secondary}Checkpoint: Ready{RESET}"
        )
        screen.append(truncate_pad(status_line, width))

        # 3. Suggestion popup (if slash command suggestions are active)
        if self.slash_suggestions:
            s_count = min(5, len(self.slash_suggestions))
            s_lines = []
            for idx in range(s_count):
                item = self.slash_suggestions[idx]
                is_sel = (idx == self.selected_suggestion_idx)
                p_mark = f"{theme.primary}{BOLD}▶{RESET}" if is_sel else " "
                cmd_txt = f"{theme.bright}{BOLD}{item[0]:14}{RESET}" if is_sel else f"{theme.muted}{item[0]:14}{RESET}"
                s_lines.append(f" {p_mark} {cmd_txt} {theme.muted}{item[1][:width - 25]}{RESET}")
            # Overlay onto bottom of visible_log
            s_top = max(0, len(screen) - 1 - s_count)
            for s_i, sl in enumerate(s_lines):
                if s_top + s_i < len(screen):
                    screen[s_top + s_i] = truncate_pad(f"  {theme.bg_highlight}{sl} {RESET}", width)

        # 4. Anchored Input Box (rounded corners)
        box_w = width - 4
        # Top border
        b_top = f"  {theme.border}╭{'─' * (box_w - 2)}╮{RESET}"
        screen.append(truncate_pad(b_top, width))

        # Prompt input row
        if not self.input_buf:
            placeholder = f"{theme.muted}Type your message, key operation, or /help{RESET}"
            prompt_content = f"{theme.primary}{BOLD}> {RESET}\033[7m \033[0m {placeholder}"
        else:
            # Render with cursor
            before_cursor = self.input_buf[: self.cursor_pos]
            cursor_char = self.input_buf[self.cursor_pos] if self.cursor_pos < len(self.input_buf) else " "
            after_cursor = self.input_buf[self.cursor_pos + 1 :] if self.cursor_pos < len(self.input_buf) else ""
            cursor_rendered = f"\033[7m{cursor_char}\033[0m"
            prompt_content = f"{theme.primary}{BOLD}> {RESET}{theme.bright}{before_cursor}{cursor_rendered}{after_cursor}{RESET}"

        # Pad inside box
        inner_w = box_w - 4
        b_mid = f"  {theme.border}│{RESET} {truncate_pad(prompt_content, inner_w)} {theme.border}│{RESET}"
        screen.append(truncate_pad(b_mid, width))

        # Bottom border
        b_bot = f"  {theme.border}╰{'─' * (box_w - 2)}╯{RESET}"
        screen.append(truncate_pad(b_bot, width))

        return screen[:height]
