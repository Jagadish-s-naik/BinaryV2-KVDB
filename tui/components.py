"""Visual UI components: Header, Footer, Panels, Tables, Hex Viewers, Gauges, and Modals."""

from __future__ import annotations

from typing import Any, Sequence
from tui.theme import (
    BOX_ROUNDED,
    BOX_DOUBLE,
    RESET,
    BOLD,
    DIM,
    INVERSE,
    Theme,
    visual_len,
    truncate_pad,
    badge,
    render_progress_bar,
)


class Header:
    """Universal branded header bar with navigation tabs and DB telemetry."""

    @staticmethod
    def render(
        width: int,
        theme: Theme,
        db_name: str,
        active_tab: int,
        tabs: list[tuple[str, str]],
        key_count: int,
        file_size_fmt: str,
        is_healthy: bool,
    ) -> list[str]:
        lines: list[str] = []

        # Line 1: Brand & Database status
        title = f"{theme.header_gradient[0]}{BOLD} ⚡ KVDB STUDIO {RESET}"
        status_badge = (
            badge("HEALTHY", theme.bg_active, theme.success)
            if is_healthy
            else badge("WARN", theme.bg_highlight, theme.warning)
        )
        db_info = f"{theme.muted}DB:{RESET} {theme.bright}{BOLD}{db_name}{RESET} {status_badge}"
        stats_info = f"{theme.muted}Keys:{RESET} {theme.primary}{BOLD}{key_count}{RESET}  {theme.muted}Size:{RESET} {theme.secondary}{BOLD}{file_size_fmt}{RESET} "

        left_part = f"{title} {theme.border}│{RESET} {db_info}"
        left_vlen = visual_len(left_part)
        right_vlen = visual_len(stats_info)

        gap = max(1, width - left_vlen - right_vlen)
        line1 = f"{left_part}{' ' * gap}{stats_info}"
        lines.append(truncate_pad(line1, width))

        # Line 2: Navigation Tabs
        tab_chunks = []
        for idx, (icon, label) in enumerate(tabs, 1):
            if idx == active_tab:
                # Active Tab styling
                tab_chunks.append(
                    f"{theme.bg_active}{theme.bright}{BOLD} [{idx}: {icon} {label}] {RESET}"
                )
            else:
                # Inactive Tab styling
                tab_chunks.append(
                    f"{theme.muted} {idx}:{icon} {label} {RESET}"
                )

        tab_bar = " ".join(tab_chunks)
        help_hint = f"{theme.accent}{BOLD}[?: Help]{RESET} {theme.muted}[T: Theme]{RESET} "
        gap2 = max(1, width - visual_len(tab_bar) - visual_len(help_hint))
        line2 = f" {tab_bar}{' ' * gap2}{help_hint}"
        lines.append(truncate_pad(line2, width))

        # Line 3: Border separator
        sep = f"{theme.border}{'─' * width}{RESET}"
        lines.append(sep)

        return lines


class Footer:
    """Context-sensitive hotkey bar and notification status."""

    @staticmethod
    def render(width: int, theme: Theme, hotkeys: list[tuple[str, str]], status_msg: str = "") -> list[str]:
        sep = f"{theme.border}{'─' * width}{RESET}"
        
        hk_strs = []
        for key_str, desc in hotkeys:
            hk_strs.append(f"{theme.primary}{BOLD}{key_str}{RESET}:{theme.muted}{desc}{RESET}")
        hk_bar = "  ".join(hk_strs)

        if status_msg:
            stat = f" {theme.success}{BOLD}●{RESET} {theme.bright}{status_msg}{RESET} "
            gap = max(1, width - visual_len(stat) - visual_len(hk_bar))
            content = f"{stat}{' ' * gap}{hk_bar} "
        else:
            content = f"  {hk_bar}"

        return [sep, truncate_pad(content, width)]


class Panel:
    """Render a container with stylish rounded borders and title accents."""

    @staticmethod
    def render(
        x: int,
        y: int,
        width: int,
        height: int,
        title: str,
        arg1: Any = None,
        arg2: Any = None,
        arg3: Any = None,
        content_lines: list[str] | None = None,
        theme: Theme | None = None,
        focused: bool = False,
        subtitle: str = "",
        box=BOX_ROUNDED,
    ) -> list[str]:
        # Handle flexible argument variations (both positional and keyword)
        actual_subtitle = subtitle
        if content_lines is not None:
            actual_lines = content_lines
            actual_theme = theme
        elif isinstance(arg1, str) and isinstance(arg2, list):
            actual_subtitle = arg1
            actual_lines = arg2
            actual_theme = arg3
        else:
            actual_lines = arg1 if isinstance(arg1, list) else []
            actual_theme = arg2 if arg2 is not None else theme

        lines: list[str] = []
        border_color = actual_theme.border_focused if (actual_theme and focused) else (actual_theme.border if actual_theme else "")

        # Top border with title
        t_str = f" {actual_theme.bright}{BOLD}{title}{RESET} " if (title and actual_theme) else ""
        sub_str = f" {actual_theme.muted}{actual_subtitle}{RESET} " if (actual_subtitle and actual_theme) else ""
        t_vlen = visual_len(t_str) + visual_len(sub_str)
        inner_w = max(0, width - 2)

        rem_w = max(0, inner_w - t_vlen)
        top_line = (
            f"{border_color}{box.top_left}{box.horizontal}{RESET}"
            f"{t_str}{sub_str}"
            f"{border_color}{box.horizontal * rem_w}{box.top_right}{RESET}"
        )
        lines.append(truncate_pad(top_line, width))

        # Content rows
        inner_h = max(0, height - 2)
        for row_i in range(inner_h):
            if row_i < len(actual_lines):
                c_line = actual_lines[row_i]
            else:
                c_line = ""
            padded_c = truncate_pad(c_line, inner_w)
            lines.append(
                f"{border_color}{box.vertical}{RESET}"
                f"{padded_c}"
                f"{border_color}{box.vertical}{RESET}"
            )

        # Bottom border
        bot_line = (
            f"{border_color}{box.bottom_left}"
            f"{box.horizontal * inner_w}"
            f"{box.bottom_right}{RESET}"
        )
        lines.append(truncate_pad(bot_line, width))

        return lines

        # Content rows
        inner_h = max(0, height - 2)
        for row_i in range(inner_h):
            if row_i < len(content_lines):
                c_line = content_lines[row_i]
            else:
                c_line = ""
            padded_c = truncate_pad(c_line, inner_w)
            lines.append(
                f"{border_color}{box.vertical}{RESET}"
                f"{padded_c}"
                f"{border_color}{box.vertical}{RESET}"
            )

        # Bottom border
        bot_line = (
            f"{border_color}{box.bottom_left}"
            f"{box.horizontal * inner_w}"
            f"{box.bottom_right}{RESET}"
        )
        lines.append(truncate_pad(bot_line, width))

        return lines


class Table:
    """Multi-column scrollable table with headers and row selection."""

    @staticmethod
    def render(
        width: int,
        height: int,
        headers: list[tuple[str, int, str]],  # (title, width, align)
        rows: Sequence[Sequence[str]],
        selected_index: int,
        scroll_offset: int,
        theme: Theme,
        focused: bool = True,
    ) -> list[str]:
        lines: list[str] = []
        total_rows = len(rows)

        # Build Header row
        h_chunks = []
        sep_chunks = []
        for title, col_w, align in headers:
            h_chunks.append(f"{theme.bright}{BOLD}{truncate_pad(title, col_w, align)}{RESET}")
            sep_chunks.append("─" * col_w)
        header_line = " " + f" {theme.border}│{RESET} ".join(h_chunks)
        sep_line = "─" + f"─{theme.border}┼{RESET}─".join(sep_chunks)

        lines.append(truncate_pad(header_line, width))
        lines.append(truncate_pad(f"{theme.border}{sep_line}{RESET}", width))

        # Available rows for content
        visible_rows = max(1, height - 3)

        if not rows:
            empty_msg = f"{theme.muted}   (No entries found){RESET}"
            lines.append(truncate_pad(empty_msg, width))
            for _ in range(visible_rows - 1):
                lines.append(" " * width)
        else:
            for r_idx in range(scroll_offset, min(total_rows, scroll_offset + visible_rows)):
                row_data = rows[r_idx]
                is_selected = (r_idx == selected_index)

                row_chunks = []
                for c_idx, (_, col_w, align) in enumerate(headers):
                    cell_val = row_data[c_idx] if c_idx < len(row_data) else ""
                    row_chunks.append(truncate_pad(cell_val, col_w, align))

                row_str = " │ ".join(row_chunks)
                if is_selected:
                    marker = f"{theme.primary}{BOLD}▶{RESET}"
                    rendered = f"{marker} {theme.bg_active}{theme.bright}{row_str}{RESET}"
                else:
                    rendered = f"  {row_str}"

                lines.append(truncate_pad(rendered, width))

            # Fill remaining rows if any
            rendered_count = min(total_rows - scroll_offset, visible_rows)
            for _ in range(visible_rows - rendered_count):
                lines.append(" " * width)

        # Scrollbar / status row at bottom
        if total_rows > 0:
            first = scroll_offset + 1
            last = min(total_rows, scroll_offset + visible_rows)
            ratio = (selected_index + 1) / total_rows if total_rows else 1.0
            pbar = render_progress_bar(ratio, 12, theme)
            info = f"{theme.muted}Showing {first}-{last} of {total_rows}{RESET}  {pbar} "
        else:
            info = f"{theme.muted}0 items{RESET} "
        lines.append(truncate_pad(f"{' ' * max(0, width - visual_len(info))}{info}", width, align=">"))

        return lines


class HexViewer:
    """Canonical 16-bytes-per-line binary hex viewer with ASCII sidebar."""

    @staticmethod
    def render(data: bytes, width: int, max_lines: int, theme: Theme) -> list[str]:
        lines: list[str] = []
        if not data:
            lines.append(f"{theme.muted}(Empty payload - 0 bytes){RESET}")
            return lines

        bytes_per_line = 16
        for offset in range(0, min(len(data), max_lines * bytes_per_line), bytes_per_line):
            chunk = data[offset : offset + bytes_per_line]
            
            # Offset
            off_str = f"{theme.muted}{offset:08x}:{RESET}"

            # Hex bytes
            hex_parts = []
            for i in range(bytes_per_line):
                if i < len(chunk):
                    b = chunk[i]
                    if b == 0:
                        hex_parts.append(f"{theme.muted}00{RESET}")
                    elif 32 <= b <= 126:
                        hex_parts.append(f"{theme.success}{b:02x}{RESET}")
                    else:
                        hex_parts.append(f"{theme.primary}{b:02x}{RESET}")
                else:
                    hex_parts.append("  ")
                if i == 7:
                    hex_parts.append(" ")

            hex_str = " ".join(hex_parts[:8]) + "  " + " ".join(hex_parts[9:])

            # ASCII representation
            asc_parts = []
            for b in chunk:
                if 32 <= b <= 126:
                    asc_parts.append(f"{theme.bright}{chr(b)}{RESET}")
                else:
                    asc_parts.append(f"{theme.muted}.{RESET}")
            asc_str = "".join(asc_parts)

            line = f"{off_str}  {hex_str}  {theme.border}│{RESET} {asc_str}"
            lines.append(truncate_pad(line, width))

        if len(data) > max_lines * bytes_per_line:
            rem = len(data) - (max_lines * bytes_per_line)
            lines.append(f"{theme.muted}… and {rem} more bytes{RESET}")

        return lines


class Modal:
    """Centered modal overlay with backdrop."""

    @staticmethod
    def render_box(
        width: int,
        height: int,
        title: str,
        body_lines: list[str],
        theme: Theme,
        screen_width: int,
        screen_height: int,
        accent_color: str | None = None,
    ) -> list[tuple[int, int, str]]:
        """Return list of (row, col, text) to paint modal onto screen."""
        box = BOX_ROUNDED
        color = accent_color or theme.primary
        box_w = min(width, screen_width - 4)
        box_h = min(height, screen_height - 2)

        start_col = max(0, (screen_width - box_w) // 2)
        start_row = max(0, (screen_height - box_h) // 2)

        output: list[tuple[int, int, str]] = []

        # Top border
        t_str = f" {theme.bright}{BOLD}{title}{RESET} "
        t_len = visual_len(t_str)
        inner_w = max(0, box_w - 2)
        rem_w = max(0, inner_w - t_len)
        top = f"{color}{box.top_left}{box.horizontal}{RESET}{t_str}{color}{box.horizontal * rem_w}{box.top_right}{RESET}"
        output.append((start_row, start_col, top))

        # Body rows
        inner_h = max(0, box_h - 2)
        for r_i in range(inner_h):
            row = start_row + 1 + r_i
            c_text = body_lines[r_i] if r_i < len(body_lines) else ""
            padded = truncate_pad(c_text, inner_w)
            line = f"{color}{box.vertical}{RESET}{theme.bg_surface}{padded}{RESET}{color}{box.vertical}{RESET}"
            output.append((row, start_col, line))

        # Bottom border
        bot = f"{color}{box.bottom_left}{box.horizontal * inner_w}{box.bottom_right}{RESET}"
        output.append((start_row + box_h - 1, start_col, bot))

        return output
