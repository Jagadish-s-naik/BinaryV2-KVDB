"""Key-Value explorer screen: search, browse, inspect hex/text, and perform live CRUD."""

from __future__ import annotations

from typing import Any
from tui.backend import KVDBBackend, DBKeyItem, format_bytes, discover_databases
from tui.components import Panel, Table, HexViewer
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


class ExplorerScreen:
    def __init__(self, backend: KVDBBackend) -> None:
        self.backend = backend
        self.items: list[DBKeyItem] = []
        self.filtered_items: list[DBKeyItem] = []
        self.filter_query = ""
        self.is_filtering = False

        self.selected_index = 0
        self.scroll_offset = 0
        self.view_hex_mode = False
        self.focus_right = False

        # Modals state
        self.active_modal: str | None = None  # "PUT", "DEL", "CHECK", "BATCH", "OPEN"
        self.modal_input_key = ""
        self.modal_input_val = ""
        self.modal_active_field = 0  # 0: key, 1: val
        self.modal_msg = ""
        self.modal_is_err = False
        self.discovered_dbs: list[Any] = []
        self.open_selected_idx = 0

        self.refresh()

    def refresh(self) -> None:
        self.items = self.backend.get_all_keys()
        self._apply_filter()

    def _apply_filter(self) -> None:
        if not self.filter_query:
            self.filtered_items = list(self.items)
        else:
            q = self.filter_query.lower()
            self.filtered_items = [
                it for it in self.items if q in it.key.lower() or q in it.val_str.lower()
            ]
        if self.selected_index >= len(self.filtered_items):
            self.selected_index = max(0, len(self.filtered_items) - 1)
        self.scroll_offset = max(0, min(self.scroll_offset, self.selected_index))

    def handle_key(self, event: KeyEvent) -> str | None:
        """Handle keyboard event. Returns status message if any."""
        # 1. If a modal is open, delegate to modal handler
        if self.active_modal:
            return self._handle_modal_key(event)

        # 2. If search filter input is active
        if self.is_filtering:
            if event.key == Key.ENTER or event.key == Key.ESC:
                self.is_filtering = False
                return "Filter applied"
            elif event.key == Key.BACKSPACE:
                self.filter_query = self.filter_query[:-1]
                self._apply_filter()
                return None
            elif event.key == Key.CHAR and not event.ctrl:
                self.filter_query += event.char
                self._apply_filter()
                return None

        # 3. Main Explorer shortcuts
        if event.key == Key.UP or (event.key == Key.CHAR and event.char == "k"):
            if self.selected_index > 0:
                self.selected_index -= 1
                if self.selected_index < self.scroll_offset:
                    self.scroll_offset = self.selected_index
            return None

        elif event.key == Key.DOWN or (event.key == Key.CHAR and event.char == "j"):
            if self.selected_index < len(self.filtered_items) - 1:
                self.selected_index += 1
            return None

        elif event.key == Key.PAGE_UP:
            self.selected_index = max(0, self.selected_index - 10)
            self.scroll_offset = max(0, self.scroll_offset - 10)
            return None

        elif event.key == Key.PAGE_DOWN:
            self.selected_index = min(len(self.filtered_items) - 1, self.selected_index + 10)
            return None

        elif event.key == Key.HOME:
            self.selected_index = 0
            self.scroll_offset = 0
            return None

        elif event.key == Key.END:
            self.selected_index = max(0, len(self.filtered_items) - 1)
            return None

        elif event.key == Key.TAB:
            self.focus_right = not self.focus_right
            return None

        elif event.key == Key.CHAR:
            c = event.char.lower()
            if event.char == "/":
                self.is_filtering = True
                return "Search: Type query and press [Enter] to filter"
            elif c == "h":
                self.view_hex_mode = not self.view_hex_mode
                return f"View mode: {'HEX' if self.view_hex_mode else 'TEXT'}"
            elif c == "p":
                # Open Put modal
                self.active_modal = "PUT"
                cur_item = self.current_item()
                self.modal_input_key = cur_item.key if cur_item else ""
                self.modal_input_val = cur_item.val_str if cur_item else ""
                self.modal_active_field = 0
                return "Put/Edit Key Dialog"
            elif c == "d":
                if self.current_item():
                    self.active_modal = "DEL"
                    return f"Confirm deletion of {self.current_item().key}"
            elif c == "r":
                self.refresh()
                return "Refreshed live keys"
            elif c == "c":
                ok, msg, before, after = self.backend.compact()
                self.refresh()
                if ok:
                    delta = before - after
                    return f"Compacted successfully: shrunk by {format_bytes(delta)} ({before} B -> {after} B)"
                else:
                    return f"Compaction failed: {msg}"
            elif c == "k":
                ok, msg = self.backend.check_integrity()
                self.active_modal = "CHECK"
                self.modal_msg = msg
                self.modal_is_err = not ok
                return "Integrity check completed"
            elif c == "x":
                ok, msg = self.backend.checkpoint()
                self.refresh()
                return f"Checkpoint snapshot: {msg}" if ok else f"Checkpoint failed: {msg}"
            elif c == "o":
                self.discovered_dbs = discover_databases()
                self.open_selected_idx = 0
                self.active_modal = "OPEN"
                return "Select a database to open"

        return None

    def _handle_modal_key(self, event: KeyEvent) -> str | None:
        if event.key == Key.ESC:
            self.active_modal = None
            return "Cancelled"

        if self.active_modal == "DEL":
            if event.key == Key.ENTER or (event.key == Key.CHAR and event.char.lower() == "y"):
                item = self.current_item()
                if item:
                    ok, msg = self.backend.del_key(item.key)
                    self.active_modal = None
                    self.refresh()
                    return f"Deleted key '{item.key}'" if ok else f"Delete failed: {msg}"
            elif event.key == Key.CHAR and event.char.lower() == "n":
                self.active_modal = None
                return "Cancelled deletion"

        elif self.active_modal == "PUT":
            if event.key == Key.TAB or event.key == Key.DOWN or event.key == Key.UP:
                self.modal_active_field = 1 - self.modal_active_field
                return None
            elif event.key == Key.ENTER:
                if self.modal_active_field == 0 and self.modal_input_key:
                    self.modal_active_field = 1
                    return None
                # Submit
                k = self.modal_input_key.strip()
                v = self.modal_input_val
                if not k:
                    return "Error: Key cannot be empty"
                ok, msg = self.backend.put_key(k, v)
                self.active_modal = None
                self.refresh()
                return f"Stored key '{k}' successfully" if ok else f"Put error: {msg}"
            elif event.key == Key.BACKSPACE:
                if self.modal_active_field == 0:
                    self.modal_input_key = self.modal_input_key[:-1]
                else:
                    self.modal_input_val = self.modal_input_val[:-1]
            elif event.key == Key.CHAR and not event.ctrl:
                if self.modal_active_field == 0:
                    self.modal_input_key += event.char
                else:
                    self.modal_input_val += event.char

        elif self.active_modal == "CHECK":
            if event.key == Key.ENTER or event.key == Key.ESC:
                self.active_modal = None

        elif self.active_modal == "OPEN":
            if event.key == Key.UP or (event.key == Key.CHAR and event.char == "k"):
                if self.open_selected_idx > 0:
                    self.open_selected_idx -= 1
                return None
            elif event.key == Key.DOWN or (event.key == Key.CHAR and event.char == "j"):
                if self.open_selected_idx < len(self.discovered_dbs) - 1:
                    self.open_selected_idx += 1
                return None
            elif event.key == Key.ENTER:
                if self.discovered_dbs:
                    target = self.discovered_dbs[self.open_selected_idx]
                    self.backend.set_db_path(target)
                    self.active_modal = None
                    self.refresh()
                    return f"Opened database: {target.name}"
                self.active_modal = None
                return None

        return None

    def current_item(self) -> DBKeyItem | None:
        if 0 <= self.selected_index < len(self.filtered_items):
            return self.filtered_items[self.selected_index]
        return None

    def render(self, width: int, height: int, theme: Theme) -> list[str]:
        # Split width: 45% left (Keys list), 55% right (Inspector)
        left_w = int(width * 0.44)
        right_w = width - left_w
        inner_h = height

        # Adjust scroll offset to keep selected row in view
        visible_rows = max(1, inner_h - 7)
        if self.selected_index < self.scroll_offset:
            self.scroll_offset = self.selected_index
        elif self.selected_index >= self.scroll_offset + visible_rows:
            self.scroll_offset = self.selected_index - visible_rows + 1

        # Left Pane content: Search Bar + Table
        left_lines: list[str] = []
        if self.is_filtering:
            s_bar = f"{theme.warning}{BOLD}🔍 Filter:{RESET} {theme.bright}{self.filter_query}█{RESET}"
        elif self.filter_query:
            s_bar = f"{theme.primary}🔍 Filter:{RESET} {theme.bright}{self.filter_query}{RESET} {theme.muted}(Press '/' to edit, 'Esc' to clear){RESET}"
        else:
            s_bar = f"{theme.muted}🔍 Press '/' to filter keys…{RESET}"
        left_lines.append(truncate_pad(s_bar, left_w - 4))
        left_lines.append(f"{theme.border}{'─' * (left_w - 4)}{RESET}")

        # Table rows
        headers = [
            ("KEY", int(left_w * 0.42), "<"),
            ("LEN", 7, ">"),
            ("PREVIEW", int(left_w * 0.38), "<"),
        ]
        t_rows = []
        for it in self.filtered_items:
            t_rows.append([it.key, f"{it.val_len}B", it.val_str.replace("\n", "\\n")[:25]])

        table_lines = Table.render(
            width=left_w - 4,
            height=inner_h - 4,
            headers=headers,
            rows=t_rows,
            selected_index=self.selected_index,
            scroll_offset=self.scroll_offset,
            theme=theme,
            focused=not self.focus_right,
        )
        left_lines.extend(table_lines)

        left_panel = Panel.render(
            x=0,
            y=0,
            width=left_w,
            height=inner_h,
            title="LIVE KEY REGISTRY",
            subtitle=f"{len(self.filtered_items)} keys",
            content_lines=left_lines,
            theme=theme,
            focused=not self.focus_right,
        )

        # Right Pane content: Key Detail Inspector
        right_lines: list[str] = []
        cur = self.current_item()
        if cur:
            # Metadata Card
            type_tag = badge("BINARY", theme.bg_accent, theme.accent) if cur.is_binary else badge("UTF-8", theme.bg_highlight, theme.success)
            right_lines.append(f" {theme.muted}Key Name:{RESET} {theme.bright}{BOLD}{cur.key}{RESET} {type_tag}")
            right_lines.append(f" {theme.muted}Size:{RESET} {theme.primary}{BOLD}{cur.val_len} bytes{RESET} ({format_bytes(cur.val_len)})   {theme.muted}Format:{RESET} {'Hex dump' if self.view_hex_mode else 'Plaintext'}")
            right_lines.append(f"{theme.border}{'─' * (right_w - 4)}{RESET}")

            # Toggle view hint
            toggle_hint = f" {theme.muted}[H: Switch to {'TEXT' if self.view_hex_mode else 'HEX'} view]{RESET}"
            right_lines.append(toggle_hint)
            right_lines.append("")

            # Content preview
            max_view_lines = max(5, inner_h - 12)
            if self.view_hex_mode or cur.is_binary:
                hex_lines = HexViewer.render(cur.value, right_w - 4, max_view_lines, theme)
                right_lines.extend(hex_lines)
            else:
                raw_text = cur.val_str
                text_lines = raw_text.splitlines() or [""]
                for l in text_lines[:max_view_lines]:
                    right_lines.append(f"  {theme.bright}{l}{RESET}")
                if len(text_lines) > max_view_lines:
                    right_lines.append(f"{theme.muted}  … and {len(text_lines) - max_view_lines} more lines{RESET}")

        else:
            right_lines.append("")
            right_lines.append(f"  {theme.muted}(Select a key from the registry to inspect value){RESET}")
            right_lines.append("")
            right_lines.append(f"  {theme.primary}[P]{RESET} {theme.muted}Create a new key-value pair{RESET}")
            right_lines.append(f"  {theme.secondary}[C]{RESET} {theme.muted}Trigger database compaction{RESET}")
            right_lines.append(f"  {theme.accent}[K]{RESET} {theme.muted}Run database integrity check{RESET}")

        right_panel = Panel.render(
            x=left_w,
            y=0,
            width=right_w,
            height=inner_h,
            title="PAYLOAD INSPECTOR",
            subtitle="Text / Hex dual viewer",
            content_lines=right_lines,
            theme=theme,
            focused=self.focus_right,
        )

        # Merge side-by-side
        combined: list[str] = []
        for r_idx in range(inner_h):
            l_str = left_panel[r_idx] if r_idx < len(left_panel) else " " * left_w
            r_str = right_panel[r_idx] if r_idx < len(right_panel) else " " * right_w
            combined.append(l_str + r_str)

        # Render modal overlays if active
        if self.active_modal:
            combined = self._render_modal_overlay(combined, width, height, theme)

        return combined

    def _render_modal_overlay(
        self, screen_lines: list[str], width: int, height: int, theme: Theme
    ) -> list[str]:
        if self.active_modal == "PUT":
            m_w = min(60, width - 6)
            m_h = 10
            cur_k_style = f"{theme.bright}{BOLD}" if self.modal_active_field == 0 else f"{theme.muted}"
            cur_v_style = f"{theme.bright}{BOLD}" if self.modal_active_field == 1 else f"{theme.muted}"
            cursor_k = "█" if self.modal_active_field == 0 else ""
            cursor_v = "█" if self.modal_active_field == 1 else ""

            body = [
                f"{theme.muted}Enter Key name (no spaces) and value:{RESET}",
                "",
                f"  {theme.primary}Key:{RESET}   [{cur_k_style}{self.modal_input_key}{cursor_k}{RESET}]",
                f"  {theme.primary}Value:{RESET} [{cur_v_style}{self.modal_input_val}{cursor_v}{RESET}]",
                "",
                f"{theme.muted}  [Tab] Switch Field  │  [Enter] Save  │  [Esc] Cancel{RESET}",
            ]
            box_lines = Panel.render(0, 0, m_w, m_h, "PUT / EDIT KEY", body, theme, focused=True)
            return self._blit_overlay(screen_lines, box_lines, width, height)

        elif self.active_modal == "DEL":
            m_w = min(54, width - 6)
            m_h = 8
            item = self.current_item()
            k_name = item.key if item else ""
            body = [
                f"{theme.danger}{BOLD}⚠️  Are you sure you want to delete this key?{RESET}",
                f"    Key: {theme.bright}{BOLD}{k_name}{RESET}",
                "",
                f"  {theme.bright}[Y] Yes, Delete{RESET}    {theme.muted}[N / Esc] Cancel{RESET}",
            ]
            box_lines = Panel.render(0, 0, m_w, m_h, "CONFIRM DELETION", body, theme, focused=True)
            return self._blit_overlay(screen_lines, box_lines, width, height)

        elif self.active_modal == "CHECK":
            m_w = min(68, width - 6)
            m_h = 9
            status_icon = f"{theme.danger}❌ ERROR{RESET}" if self.modal_is_err else f"{theme.success}✔ PASSED{RESET}"
            body = [
                f"  Status: {status_icon}",
                "",
                f"  {theme.bright}{self.modal_msg}{RESET}",
                "",
                f"  {theme.muted}Press [Enter] or [Esc] to dismiss{RESET}",
            ]
            box_lines = Panel.render(0, 0, m_w, m_h, "INTEGRITY AUDIT REPORT", body, theme, focused=True)
            return self._blit_overlay(screen_lines, box_lines, width, height)

        elif self.active_modal == "OPEN":
            m_w = min(64, width - 6)
            m_h = min(15, max(8, len(self.discovered_dbs) + 6))
            body: list[str] = [
                f"{theme.bright}{BOLD}Select Database File to Open:{RESET}",
                f"{theme.border}{'─' * (m_w - 4)}{RESET}",
            ]
            if not self.discovered_dbs:
                body.append(f"  {theme.muted}No .db files found in workspace.{RESET}")
            else:
                for idx, db_p in enumerate(self.discovered_dbs):
                    is_sel = (idx == self.open_selected_idx)
                    pointer = f"{theme.primary}{BOLD}▶{RESET}" if is_sel else " "
                    size_str = format_bytes(db_p.stat().st_size) if db_p.exists() else "0 B"
                    name_fmt = f"{theme.bright}{BOLD}{db_p.name}{RESET}" if is_sel else f"{theme.muted}{db_p.name}{RESET}"
                    body.append(f" {pointer} {name_fmt:30} {theme.muted}{size_str:>10}{RESET}")
            body.append("")
            body.append(f"  {theme.bright}[Enter] Open Selected{RESET}    {theme.muted}[Esc] Cancel{RESET}")
            box_lines = Panel.render(0, 0, m_w, m_h, "OPEN DATABASE", body, theme, focused=True)
            return self._blit_overlay(screen_lines, box_lines, width, height)

        return screen_lines

    def _blit_overlay(
        self, screen_lines: list[str], box_lines: list[str], width: int, height: int
    ) -> list[str]:
        b_h = len(box_lines)
        b_w = visual_len(box_lines[0]) if box_lines else 0
        top = max(1, (height - b_h) // 2)
        left = max(1, (width - b_w) // 2)

        out = list(screen_lines)
        for i in range(b_h):
            row = top + i
            if 0 <= row < len(out):
                # We overwrite the middle region of row
                prefix = truncate_pad(out[row], left)
                # Ensure width
                out[row] = prefix + box_lines[i] + " " * max(0, width - left - b_w)
        return out

