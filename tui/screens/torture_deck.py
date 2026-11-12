"""Crash Resilience & Torture Tool Visual Control Deck."""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import time
from typing import Any
from tui.backend import KVDBBackend, ROOT_DIR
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


class TortureDeckScreen:
    def __init__(self, backend: KVDBBackend) -> None:
        self.backend = backend
        self.is_running = False
        self.test_type = ""
        self.log_lines: list[str] = []
        self.proc: subprocess.Popen | None = None
        self._out_queue: queue.Queue[str] = queue.Queue()
        self.pass_count = 0
        self.fail_count = 0

    def run_self_test(self) -> str:
        if self.is_running:
            return "Test already running"
        self._start_task("SELF_TEST", [sys.executable, str(ROOT_DIR / "torture"), "--self-test"])
        return "Dispatched Torture Self-Test Suite"

    def run_quick_stress(self) -> str:
        if self.is_running:
            return "Test already running"
        self._start_task(
            "QUICK_STRESS",
            [sys.executable, str(ROOT_DIR / "torture"), "--iterations", "5", "--seed", "12345"],
        )
        return "Dispatched 5-Iteration Stress Test"

    def _start_task(self, name: str, cmd: list[str]) -> None:
        self.is_running = True
        self.test_type = name
        self.log_lines = [f"Launching: {' '.join(cmd)}..."]
        try:
            self.proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            threading.Thread(target=self._worker, daemon=True).start()
        except Exception as e:
            self.is_running = False
            self.log_lines.append(f"Failed to launch: {e}")

    def _worker(self) -> None:
        if not self.proc or not self.proc.stdout:
            self.is_running = False
            return
        while self.proc.poll() is None:
            line = self.proc.stdout.readline()
            if line:
                self._out_queue.put(line.rstrip())
            else:
                time.sleep(0.01)
        # Flush rest
        for line in self.proc.stdout.readlines():
            self._out_queue.put(line.rstrip())
        self.is_running = False
        self._out_queue.put(f"[COMPLETED with return code {self.proc.returncode}]")

    def poll_updates(self) -> None:
        while not self._out_queue.empty():
            line = self._out_queue.get_nowait()
            self.log_lines.append(line)
            if "PASS" in line or "✔" in line:
                self.pass_count += 1
            elif "FAIL" in line or "✖" in line:
                self.fail_count += 1
            if len(self.log_lines) > 200:
                self.log_lines.pop(0)

    def handle_key(self, event: KeyEvent) -> str | None:
        if event.key == Key.CHAR:
            c = event.char.lower()
            if c == "s":
                return self.run_self_test()
            elif c == "q" or c == "1":
                return self.run_quick_stress()
            elif c == "x" and self.is_running and self.proc:
                self.proc.terminate()
                self.is_running = False
                return "Terminated stress test process"
        return None

    def render(self, width: int, height: int, theme: Theme) -> list[str]:
        self.poll_updates()

        # Left Column: Torture Suite Control Deck (46% width)
        # Right Column: Live Output & Audit Stream (54% width)
        left_w = int(width * 0.46)
        right_w = width - left_w
        inner_h = height

        left_lines: list[str] = []
        left_lines.append(f"{theme.bright}{BOLD}KILL-STRIKE & ORACLE VERIFICATION ENGINE{RESET}")
        left_lines.append(f"{theme.border}{'─' * (left_w - 4)}{RESET}")

        status_tag = badge("RUNNING STRESS", theme.bg_highlight, theme.warning) if self.is_running else badge("IDLE / READY", theme.bg_active, theme.success)
        left_lines.append(f"  {theme.muted}Engine Status:{RESET} {status_tag}")
        left_lines.append(f"  {theme.muted}Active Task:{RESET}   {theme.bright}{self.test_type or 'None'}{RESET}")
        left_lines.append("")

        left_lines.append(f"{theme.bright}{BOLD}SUPPORTED TORTURE MODES:{RESET}")
        modes = [
            ("default", "Mixed concurrent puts/dels with random kill strikes"),
            ("contention", "High key collision across parallel worker threads"),
            ("large-values", "Values up to 1 MiB testing payload framing"),
            ("compaction", "Kills database during atomic compaction rewrite"),
            ("recovery-crash", "Repeatedly kills engine during open recovery"),
            ("disk-full", "Strict boundary validation against max-bytes cap"),
        ]
        for m_name, m_desc in modes:
            left_lines.append(f"  {theme.primary}{m_name:14}{RESET} {theme.muted}{m_desc[:left_w - 22]}{RESET}")

        left_lines.append("")
        left_lines.append(f"{theme.bright}{BOLD}INTERACTIVE LAUNCH CONTROLS:{RESET}")
        left_lines.append(f"  {theme.success}{BOLD}[S]{RESET} {theme.bright}Run 16-Scenario Torture Self-Test Suite{RESET}")
        left_lines.append(f"  {theme.accent}{BOLD}[Q]{RESET} {theme.bright}Run 5-Iteration Quick Stress Kill Test{RESET}")
        if self.is_running:
            left_lines.append(f"  {theme.danger}{BOLD}[X]{RESET} {theme.danger}Abort & Terminate Current Run{RESET}")

        left_panel = Panel.render(0, 0, left_w, inner_h, "TORTURE CONTROL DECK", "Fault injection engine", left_lines, theme)

        # Right Column: Output Stream
        right_lines: list[str] = []
        right_lines.append(f"{theme.bright}{BOLD}LIVE TELEMETRY STREAM & AUDIT LOG:{RESET}")
        right_lines.append(f"{theme.border}{'─' * (right_w - 4)}{RESET}")

        max_rows = max(3, inner_h - 4)
        visible = self.log_lines[-max_rows:]
        for l in visible:
            # Colorize output
            if "PASS" in l or "OK" in l or "✔" in l:
                c_line = f"{theme.success}{l}{RESET}"
            elif "FAIL" in l or "ERROR" in l or "✖" in l:
                c_line = f"{theme.danger}{l}{RESET}"
            elif "STRIKE" in l or "ACK" in l:
                c_line = f"{theme.primary}{l}{RESET}"
            else:
                c_line = f"{theme.bright}{l}{RESET}"
            right_lines.append(truncate_pad(f"  {c_line}", right_w - 4))

        for _ in range(max_rows - len(visible)):
            right_lines.append("")

        right_panel = Panel.render(left_w, 0, right_w, inner_h, "EXECUTION TELEMETRY", f"{len(self.log_lines)} events", right_lines, theme, focused=self.is_running)

        combined: list[str] = []
        for r_idx in range(inner_h):
            l_str = left_panel[r_idx] if r_idx < len(left_panel) else " " * left_w
            r_str = right_panel[r_idx] if r_idx < len(right_panel) else " " * right_w
            combined.append(l_str + r_str)

        return combined

