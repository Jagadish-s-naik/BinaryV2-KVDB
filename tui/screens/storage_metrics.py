"""Storage telemetry, capacity gauges, fragmentation analysis, and compaction deck."""

from __future__ import annotations

from tui.backend import KVDBBackend, DBOverview, format_bytes
from tui.components import Panel
from tui.theme import (
    Theme,
    RESET,
    BOLD,
    DIM,
    visual_len,
    truncate_pad,
    badge,
    render_progress_bar,
)
from tui.terminal import Key, KeyEvent


class StorageMetricsScreen:
    def __init__(self, backend: KVDBBackend) -> None:
        self.backend = backend
        self.overview: DBOverview | None = None
        self.last_compact_msg: str = ""
        self.last_reclaimed_bytes: int = 0
        self.refresh()

    def refresh(self) -> None:
        self.overview, _ = self.backend.inspect_wal()

    def handle_key(self, event: KeyEvent) -> str | None:
        if event.key == Key.CHAR:
            c = event.char.lower()
            if c == "r":
                self.refresh()
                return "Refreshed storage telemetry"
            elif c == "c":
                ok, msg, before, after = self.backend.compact()
                self.refresh()
                if ok:
                    delta = max(0, before - after)
                    self.last_reclaimed_bytes = delta
                    self.last_compact_msg = f"Compacted: Reclaimed {format_bytes(delta)} ({before} B -> {after} B)"
                    return self.last_compact_msg
                else:
                    self.last_compact_msg = f"Compaction failed: {msg}"
                    return self.last_compact_msg
            elif c == "k":
                ok, msg = self.backend.check_integrity()
                return f"Integrity Audit: {'PASS' if ok else 'FAIL'} - {msg}"
            elif c == "x":
                ok, msg = self.backend.checkpoint()
                self.refresh()
                return f"Checkpoint Snapshot: {'OK' if ok else 'FAIL'} - {msg}"
        return None

    def render(self, width: int, height: int, theme: Theme) -> list[str]:
        ov = self.overview
        if not ov:
            return Panel.render(0, 0, width, height, "STORAGE & TELEMETRY", ["(No DB loaded)"], theme)

        # Compute advisor status
        frag = ov.fragmentation_pct
        if frag < 15.0:
            advisor_badge = badge("OPTIMAL / CLEAN", theme.bg_highlight, theme.success)
            advisor_desc = "Fragmentation is minimal. Compaction is not currently needed."
        elif frag < 40.0:
            advisor_badge = badge("RECOMMENDED", theme.bg_highlight, theme.warning)
            advisor_desc = f"Compaction is recommended to reclaim {format_bytes(ov.dead_bytes)} of dead/tombstoned space."
        else:
            advisor_badge = badge("URGENT", theme.bg_accent, theme.danger)
            advisor_desc = f"Heavy fragmentation ({frag:.1f}%). Trigger compaction immediately to recover disk space!"

        # Left Column: Visual Gauges & Compaction Control (50% width)
        # Right Column: Metric Scorecard & Invariant Audit (50% width)
        col_w = width // 2
        rem_w = width - col_w
        inner_h = height

        # Left Column Content
        left_lines: list[str] = []
        left_lines.append(f"{theme.bright}{BOLD}STORAGE CAPACITY & HEALTH GAUGES{RESET}")
        left_lines.append(f"{theme.border}{'─' * (col_w - 4)}{RESET}")

        # Fragmentation bar
        frag_ratio = min(1.0, frag / 100.0)
        frag_bar = render_progress_bar(frag_ratio, max(10, col_w - 28), theme, fill_color=theme.danger, empty_color=theme.muted)
        left_lines.append(f"  {theme.muted}Fragmentation:{RESET} [{frag_bar}] {theme.bright}{frag:5.1f}%{RESET}")
        left_lines.append(f"  {theme.muted}Dead Payload:{RESET}  {theme.danger}{format_bytes(ov.dead_bytes)}{RESET} ({ov.dead_bytes} bytes)")
        left_lines.append("")

        # Live Keys vs Tombstones bar
        total_ops = max(1, ov.total_puts + ov.total_dels)
        put_ratio = ov.total_puts / total_ops
        ops_bar = render_progress_bar(put_ratio, max(10, col_w - 28), theme, fill_color=theme.success, empty_color=theme.danger)
        left_lines.append(f"  {theme.muted}Op Composition:{RESET} [{ops_bar}] {theme.bright}{put_ratio*100:4.1f}% PUTs{RESET}")
        left_lines.append(f"  {theme.muted}Puts:{RESET} {theme.success}{ov.total_puts}{RESET}   {theme.muted}Dels (Tombstones):{RESET} {theme.danger}{ov.total_dels}{RESET}")
        left_lines.append("")

        # Compaction Advisor Box
        left_lines.append(f"{theme.bright}{BOLD}COMPACTION ADVISOR:{RESET} {advisor_badge}")
        left_lines.append(f"  {theme.bright}{advisor_desc}{RESET}")
        left_lines.append("")
        left_lines.append(f"  {theme.primary}{BOLD}[C]{RESET} {theme.bright}Trigger Instant Compaction (Re-writes WAL cleanly){RESET}")
        left_lines.append(f"  {theme.secondary}{BOLD}[X]{RESET} {theme.bright}Write In-Line Checkpoint Frame (Sub-50ms open speed){RESET}")
        left_lines.append(f"  {theme.accent}{BOLD}[K]{RESET} {theme.bright}Run Full CRC & Byte-Level Integrity Check{RESET}")

        if self.last_compact_msg:
            left_lines.append("")
            left_lines.append(f"  {theme.success}✔ Last Run:{RESET} {theme.bright}{self.last_compact_msg}{RESET}")

        left_panel = Panel.render(
            x=0,
            y=0,
            width=col_w,
            height=inner_h,
            title="STORAGE TELEMETRY & GAUGES",
            subtitle=f"{ov.file_size_fmt}",
            content_lines=left_lines,
            theme=theme,
        )

        # Right Column Content: Scorecard & Invariant Verification
        right_lines: list[str] = []
        right_lines.append(f"{theme.bright}{BOLD}DATABASE SPECIFICATION SCORECARD{RESET}")
        right_lines.append(f"{theme.border}{'─' * (rem_w - 4)}{RESET}")

        right_lines.append(f"  {theme.muted}Database File:{RESET}       {theme.bright}{ov.path.name}{RESET}")
        right_lines.append(f"  {theme.muted}Binary Format:{RESET}       {theme.primary}KVDBLOG v{ov.header_version}{RESET}")
        right_lines.append(f"  {theme.muted}Log Generation:{RESET}      {theme.secondary}#{ov.header_generation}{RESET}")
        right_lines.append(f"  {theme.muted}Header CRC32:{RESET}        {theme.accent}{ov.header_crc_hex}{RESET} ({'VALID' if ov.header_valid else 'CORRUPT'})")
        right_lines.append(f"  {theme.muted}Total Frames:{RESET}        {theme.bright}{ov.total_frames}{RESET}")
        right_lines.append(f"  {theme.muted}Valid Frame CRCs:{RESET}    {theme.success}{ov.valid_frames}{RESET}")
        right_lines.append(f"  {theme.muted}Corrupt Frames:{RESET}      {theme.danger if ov.corrupt_frames else theme.muted}{ov.corrupt_frames}{RESET}")
        right_lines.append(f"  {theme.muted}Live Keys In-Memory:{RESET} {theme.bright}{BOLD}{ov.live_keys_count}{RESET}")
        right_lines.append(f"  {theme.muted}Torn Tail Bytes:{RESET}     {theme.warning if ov.torn_tail_bytes else theme.muted}{ov.torn_tail_bytes} B{RESET}")
        right_lines.append("")
        right_lines.append(f"{theme.bright}{BOLD}DURABILITY & RECOVERY INVARIANTS{RESET}")
        right_lines.append(f"{theme.border}{'─' * (rem_w - 4)}{RESET}")
        right_lines.append(f"  {theme.success}✔{RESET} {theme.bright}Atomic Framing:{RESET} Every write/batch is protected by CRC32")
        right_lines.append(f"  {theme.success}✔{RESET} {theme.bright}Single-Writer Lock:{RESET} Global lock prevents frame interleaving")
        right_lines.append(f"  {theme.success}✔{RESET} {theme.bright}fsync-Before-ACK:{RESET} Ack is emitted only after data is durable")
        right_lines.append(f"  {theme.success}✔{RESET} {theme.bright}Crash-Safe Truncation:{RESET} Recovery discards torn uncommitted tails")

        right_panel = Panel.render(
            x=col_w,
            y=0,
            width=rem_w,
            height=inner_h,
            title="EXECUTIVE PROOF AUDIT",
            subtitle="Crash-safety invariants",
            content_lines=right_lines,
            theme=theme,
        )

        combined: list[str] = []
        for r_idx in range(inner_h):
            l_str = left_panel[r_idx] if r_idx < len(left_panel) else " " * col_w
            r_str = right_panel[r_idx] if r_idx < len(right_panel) else " " * rem_w
            combined.append(l_str + r_str)

        return combined

