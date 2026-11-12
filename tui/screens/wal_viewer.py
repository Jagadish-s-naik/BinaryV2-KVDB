"""WAL & Frame Timeline screen: deep binary inspection and CRC auditing."""

from __future__ import annotations

from tui.backend import KVDBBackend, DBOverview, FrameInfo, format_bytes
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


class WALViewerScreen:
    def __init__(self, backend: KVDBBackend) -> None:
        self.backend = backend
        self.overview: DBOverview | None = None
        self.frames: list[FrameInfo] = []
        self.selected_index = 0
        self.scroll_offset = 0
        self.focus_detail = False

        self.refresh()

    def refresh(self) -> None:
        self.overview, self.frames = self.backend.inspect_wal()
        if self.selected_index >= len(self.frames):
            self.selected_index = max(0, len(self.frames) - 1)

    def handle_key(self, event: KeyEvent) -> str | None:
        if event.key == Key.UP or (event.key == Key.CHAR and event.char == "k"):
            if self.selected_index > 0:
                self.selected_index -= 1
                if self.selected_index < self.scroll_offset:
                    self.scroll_offset = self.selected_index
            return None

        elif event.key == Key.DOWN or (event.key == Key.CHAR and event.char == "j"):
            if self.selected_index < len(self.frames) - 1:
                self.selected_index += 1
            return None

        elif event.key == Key.PAGE_UP:
            self.selected_index = max(0, self.selected_index - 8)
            self.scroll_offset = max(0, self.scroll_offset - 8)
            return None

        elif event.key == Key.PAGE_DOWN:
            self.selected_index = min(len(self.frames) - 1, self.selected_index + 8)
            return None

        elif event.key == Key.TAB:
            self.focus_detail = not self.focus_detail
            return None

        elif event.key == Key.CHAR and event.char.lower() == "r":
            self.refresh()
            return "Refreshed WAL binary frames"

        return None

    def current_frame(self) -> FrameInfo | None:
        if 0 <= self.selected_index < len(self.frames):
            return self.frames[self.selected_index]
        return None

    def render(self, width: int, height: int, theme: Theme) -> list[str]:
        # Top banner: 24-byte Header Inspector (Height: 5)
        top_h = 5
        main_h = max(10, height - top_h)

        ov = self.overview
        top_lines: list[str] = []
        if ov:
            h_badge = badge("VALID HEADER", theme.bg_highlight, theme.success) if ov.header_valid else badge("INVALID HEADER", theme.bg_accent, theme.danger)
            line1 = (
                f"  {theme.muted}Magic:{RESET} {theme.bright}'{ov.header_magic}'{RESET}   "
                f"{theme.muted}Version:{RESET} {theme.primary}{ov.header_version}{RESET}   "
                f"{theme.muted}Generation:{RESET} {theme.secondary}{ov.header_generation}{RESET}   "
                f"{theme.muted}Header CRC:{RESET} {theme.accent}{ov.header_crc_hex}{RESET}   "
                f"{h_badge}"
            )
            line2 = (
                f"  {theme.muted}Total Frames:{RESET} {theme.bright}{ov.total_frames}{RESET}   "
                f"{theme.muted}Valid:{RESET} {theme.success}{ov.valid_frames}{RESET}   "
                f"{theme.muted}Corrupt:{RESET} {theme.danger if ov.corrupt_frames else theme.muted}{ov.corrupt_frames}{RESET}   "
                f"{theme.muted}Torn Tail:{RESET} {theme.warning if ov.torn_tail_bytes else theme.muted}{ov.torn_tail_bytes} bytes{RESET} at EOF"
            )
            top_lines.append(truncate_pad(line1, width - 4))
            top_lines.append(truncate_pad(line2, width - 4))
        else:
            top_lines.append(f"  {theme.muted}(No DB file loaded){RESET}")

        top_panel = Panel.render(
            x=0,
            y=0,
            width=width,
            height=top_h,
            title="24-BYTE BINARY FILE HEADER",
            subtitle=f"{ov.file_size_fmt if ov else ''}",
            content_lines=top_lines,
            theme=theme,
        )

        # Bottom split: 52% left (Frame Table), 48% right (Frame Details & Ops)
        left_w = int(width * 0.52)
        right_w = width - left_w

        # Adjust scroll offset
        visible_rows = max(1, main_h - 4)
        if self.selected_index < self.scroll_offset:
            self.scroll_offset = self.selected_index
        elif self.selected_index >= self.scroll_offset + visible_rows:
            self.scroll_offset = self.selected_index - visible_rows + 1

        # Left Table
        headers = [
            ("FRAME", 7, ">"),
            ("OFFSET", 8, ">"),
            ("LEN", 7, ">"),
            ("CRC32", 10, "<"),
            ("OPS", 5, ">"),
            ("SUMMARY", int(left_w * 0.35), "<"),
        ]
        t_rows = []
        for f in self.frames:
            crc_str = f"{f.stored_crc:#010x}"
            if f.kind == 2:
                ops_summary = f"CHECKPOINT ({f.op_count} keys)"
            else:
                ops_summary = ", ".join(f"{op.op_type} {op.key}" for op in f.ops[:2])
                if len(f.ops) > 2:
                    ops_summary += f" +{len(f.ops) - 2}"
            t_rows.append([
                f"#{f.index}",
                f"{f.offset}",
                f"{f.frame_len}B",
                crc_str,
                str(f.op_count),
                ops_summary,
            ])

        table_lines = Table.render(
            width=left_w - 4,
            height=main_h - 2,
            headers=headers,
            rows=t_rows,
            selected_index=self.selected_index,
            scroll_offset=self.scroll_offset,
            theme=theme,
            focused=not self.focus_detail,
        )

        left_panel = Panel.render(
            x=0,
            y=top_h,
            width=left_w,
            height=main_h,
            title="WAL FRAME SEQUENCE",
            subtitle=f"{len(self.frames)} frames committed",
            content_lines=table_lines,
            theme=theme,
            focused=not self.focus_detail,
        )

        # Right Frame Details
        cur_f = self.current_frame()
        right_lines: list[str] = []
        if cur_f:
            crc_tag = badge("CRC OK", theme.bg_highlight, theme.success) if cur_f.is_valid_crc else badge("CRC MISMATCH", theme.bg_accent, theme.danger)
            right_lines.append(f" {theme.muted}Frame Index:{RESET} {theme.bright}#{cur_f.index}{RESET}   {theme.muted}File Offset:{RESET} {theme.primary}{cur_f.offset}{RESET}   {crc_tag}")
            kind_desc = "1 (OPS BATCH)" if cur_f.kind == 1 else ("2 (CHECKPOINT SNAPSHOT)" if cur_f.kind == 2 else f"{cur_f.kind}")
            right_lines.append(f" {theme.muted}Length:{RESET} {theme.bright}{cur_f.frame_len} bytes{RESET}   {theme.muted}Kind:{RESET} {kind_desc}   {theme.muted}Op Count:{RESET} {cur_f.op_count}")
            right_lines.append(f" {theme.muted}CRC Stored:{RESET} {theme.accent}{cur_f.stored_crc:#010x}{RESET}   {theme.muted}Calc:{RESET} {theme.accent}{cur_f.computed_crc:#010x}{RESET}")
            right_lines.append(f"{theme.border}{'─' * (right_w - 4)}{RESET}")

            right_lines.append(f"{theme.bright}{BOLD} Decoded Operations:{RESET}")
            if not cur_f.ops:
                right_lines.append(f"  {theme.muted}(No operations parsed or frame damaged){RESET}")
            else:
                for op_idx, op in enumerate(cur_f.ops[:6]):
                    if op.op_type == "PUT":
                        op_tag = f"{theme.success}[PUT]{RESET}"
                    elif op.op_type == "DEL":
                        op_tag = f"{theme.danger}[DEL]{RESET}"
                    else:
                        op_tag = f"{theme.accent}[SNAP]{RESET}"
                    right_lines.append(f"  {op_tag} {theme.bright}{op.key}{RESET} {theme.muted}(val_len={op.val_len}B){RESET} -> {op.val_preview}")
                if len(cur_f.ops) > 6:
                    right_lines.append(f"  {theme.muted}… and {len(cur_f.ops) - 6} more operations in batch{RESET}")

            right_lines.append("")
            right_lines.append(f"{theme.bright}{BOLD} Payload Hex Preview:{RESET}")
            right_lines.append(f"  {theme.muted}{cur_f.raw_payload_preview}{RESET}")
        else:
            right_lines.append("")
            right_lines.append(f"  {theme.muted}(Select a frame to inspect details){RESET}")

        right_panel = Panel.render(
            x=left_w,
            y=top_h,
            width=right_w,
            height=main_h,
            title="FRAME PAYLOAD & OPERATIONS",
            subtitle=f"Frame #{cur_f.index if cur_f else '-'}",
            content_lines=right_lines,
            theme=theme,
            focused=self.focus_detail,
        )

        # Merge bottom panels
        combined = list(top_panel)
        for r_idx in range(main_h):
            l_str = left_panel[r_idx] if r_idx < len(left_panel) else " " * left_w
            r_str = right_panel[r_idx] if r_idx < len(right_panel) else " " * right_w
            combined.append(l_str + r_str)

        return combined

