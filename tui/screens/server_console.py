"""Interactive Server Console & Traffic Simulator connecting to 'kvdb serve'."""

from __future__ import annotations

import os
import queue
import subprocess
import threading
import time
from datetime import datetime
from typing import Any
from tui.backend import KVDBBackend, format_bytes
from tui.components import Panel
from tui.theme import (
    Theme,
    RESET,
    BOLD,
    DIM,
    visual_len,
    truncate_pad,
    badge,
    render_sparkline,
)
from tui.terminal import Key, KeyEvent


class ServerConsoleScreen:
    def __init__(self, backend: KVDBBackend) -> None:
        self.backend = backend
        self.proc: subprocess.Popen | None = None
        self.server_ready = False
        self.ready_msg = ""
        self.log_messages: list[tuple[str, str, str]] = []  # (time_str, direction, msg)
        self.input_buf = ""
        self.seq_id = 1
        self.latencies_ms: list[float] = []

        # Background reader thread
        self._out_queue: queue.Queue[str] = queue.Queue()
        self._running = False
        self._thread: threading.Thread | None = None

        self.start_server()

    def start_server(self) -> None:
        self.stop_server()
        try:
            self.proc = self.backend.spawn_server()
            self._running = True
            self._thread = threading.Thread(target=self._reader_worker, daemon=True)
            self._thread.start()
            self._add_log("SYS", f"Started 'kvdb serve' subprocess (PID {self.proc.pid})")
        except Exception as e:
            self._add_log("ERR", f"Failed to start server: {e}")

    def stop_server(self) -> None:
        self._running = False
        if self.proc:
            try:
                if self.proc.stdin and not self.proc.stdin.closed:
                    try:
                        self.proc.stdin.write("QUIT\n")
                        self.proc.stdin.flush()
                    except Exception:
                        pass
                    self.proc.stdin.close()
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=0.3)
                except Exception:
                    self.proc.kill()
                if self.proc.stdout and not self.proc.stdout.closed:
                    self.proc.stdout.close()
                if self.proc.stderr and not self.proc.stderr.closed:
                    self.proc.stderr.close()
            except Exception:
                pass
            self.proc = None
            self.server_ready = False
            self._add_log("SYS", "Server process terminated")

    def _reader_worker(self) -> None:
        if not self.proc or not self.proc.stdout:
            return
        while self._running and self.proc and self.proc.poll() is None:
            try:
                line = self.proc.stdout.readline()
                if line:
                    clean = line.strip()
                    self._out_queue.put(clean)
                else:
                    time.sleep(0.01)
            except Exception:
                break

    def poll_updates(self) -> None:
        """Poll incoming server output from background queue."""
        while not self._out_queue.empty():
            msg = self._out_queue.get_nowait()
            if msg.startswith("READY"):
                self.server_ready = True
                self.ready_msg = msg
                self._add_log("RECV", msg)
            elif msg.startswith("ACK"):
                self._add_log("ACK", msg)
            elif msg.startswith("VAL"):
                parts = msg.split(maxsplit=2)
                if len(parts) >= 3 and parts[2] != "-":
                    try:
                        decoded = bytes.fromhex(parts[2]).decode("utf-8", errors="replace")
                        self._add_log("VAL", f"{msg}  ->  {decoded!r}")
                    except Exception:
                        self._add_log("VAL", msg)
                else:
                    self._add_log("VAL", msg)
            elif msg.startswith("ERR"):
                self._add_log("ERR", msg)
            else:
                self._add_log("RECV", msg)

    def _add_log(self, direction: str, msg: str) -> None:
        t_str = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.log_messages.append((t_str, direction, msg))
        if len(self.log_messages) > 200:
            self.log_messages.pop(0)

    def send_raw_command(self, cmd_line: str) -> None:
        if not self.proc or not self.proc.stdin or self.proc.poll() is not None:
            self._add_log("ERR", "Server process is not running. Press [S] to start.")
            return

        t0 = time.perf_counter()
        self._add_log("SEND", cmd_line)
        try:
            self.proc.stdin.write(cmd_line + "\n")
            self.proc.stdin.flush()
            t1 = time.perf_counter()
            self.latencies_ms.append((t1 - t0) * 1000.0)
            if len(self.latencies_ms) > 30:
                self.latencies_ms.pop(0)
        except Exception as e:
            self._add_log("ERR", f"Send failed: {e}")

    def send_smart_cmd(self, raw_input: str) -> None:
        """Parse user-friendly commands and encode to hex serve protocol."""
        parts = raw_input.strip().split(maxsplit=2)
        if not parts:
            return

        cmd = parts[0].upper()
        sid = f"req_{self.seq_id}"
        self.seq_id += 1

        if cmd == "PUT" and len(parts) >= 3:
            k_hex = parts[1].encode("utf-8").hex()
            v_hex = parts[2].encode("utf-8").hex()
            self.send_raw_command(f"PUT {sid} {k_hex} {v_hex}")
        elif cmd == "GET" and len(parts) >= 2:
            k_hex = parts[1].encode("utf-8").hex()
            self.send_raw_command(f"GET {sid} {k_hex}")
        elif cmd == "DEL" and len(parts) >= 2:
            k_hex = parts[1].encode("utf-8").hex()
            self.send_raw_command(f"DEL {sid} {k_hex}")
        elif cmd == "COMPACT":
            self.send_raw_command(f"COMPACT {sid}")
        elif cmd == "CHECKPOINT":
            self.send_raw_command(f"CHECKPOINT {sid}")
        elif cmd == "QUIT":
            self.send_raw_command("QUIT")
        else:
            # Send verbatim as raw serve command
            self.send_raw_command(raw_input)

    def run_benchmark_sweep(self) -> str:
        """Trigger a burst of 10 rapid operations to measure live throughput."""
        if not self.proc or self.proc.poll() is not None:
            return "Server not running"
        for i in range(10):
            sid = f"bench_{self.seq_id}_{i}"
            k_hex = f"bench_key_{i}".encode("utf-8").hex()
            v_hex = f"val_payload_{i}_{time.time_ns()}".encode("utf-8").hex()
            self.send_raw_command(f"PUT {sid} {k_hex} {v_hex}")
        self.seq_id += 1
        return "Dispatched 10 benchmark operations"

    def handle_key(self, event: KeyEvent) -> str | None:
        if event.key == Key.ENTER:
            if self.input_buf.strip():
                txt = self.input_buf
                self.input_buf = ""
                self.send_smart_cmd(txt)
                return f"Sent: {txt}"
            return None

        elif event.key == Key.BACKSPACE:
            self.input_buf = self.input_buf[:-1]
            return None

        elif event.key == Key.CHAR:
            if event.ctrl:
                return None
            c = event.char
            if c.lower() == "s" and not self.input_buf:
                self.start_server()
                return "Restarted server process"
            elif c.lower() == "b" and not self.input_buf:
                return self.run_benchmark_sweep()
            elif c.lower() == "q" and not self.input_buf:
                self.stop_server()
                return "Stopped server process"
            else:
                self.input_buf += c
                return None

        return None

    def render(self, width: int, height: int, theme: Theme) -> list[str]:
        self.poll_updates()

        # Top connection telemetry (height: 5)
        top_h = 5
        main_h = max(10, height - top_h)

        is_alive = bool(self.proc and self.proc.poll() is None)
        status_tag = badge("ONLINE - READY", theme.bg_highlight, theme.success) if (is_alive and self.server_ready) else (
            badge("STARTING", theme.bg_accent, theme.warning) if is_alive else badge("OFFLINE", theme.bg_accent, theme.danger)
        )
        pid_str = f"{self.proc.pid}" if self.proc else "N/A"
        spark = render_sparkline(self.latencies_ms, theme, color=theme.primary)

        top_lines = [
            f"  {theme.muted}Status:{RESET} {status_tag}   {theme.muted}PID:{RESET} {theme.bright}{pid_str}{RESET}   {theme.muted}Ready Info:{RESET} {theme.primary}{self.ready_msg}{RESET}",
            f"  {theme.muted}Latency Sparkline:{RESET} [{spark or '   idle   '}]  {theme.muted}Avg Latency:{RESET} {theme.bright}{sum(self.latencies_ms)/max(1, len(self.latencies_ms)):.2f} ms{RESET}   {theme.muted}[S: Restart | B: 10x Benchmark | Q: Stop]{RESET}",
        ]
        top_panel = Panel.render(0, 0, width, top_h, "KVDB SERVE ENGINE & REPL", "Binary pipe communication", top_lines, theme)

        # Log Stream + Input Bar
        body_lines: list[str] = []
        body_lines.append(f"{theme.bright}{BOLD}INTERACTIVE PROTOCOL STREAM & LOGS:{RESET}")
        body_lines.append(f"{theme.border}{'─' * (width - 4)}{RESET}")

        max_log_rows = max(3, main_h - 7)
        visible_logs = self.log_messages[-max_log_rows:]
        for t_str, direction, msg in visible_logs:
            if direction == "SEND":
                badge_dir = f"{theme.primary}{BOLD}▶ SEND{RESET}"
            elif direction == "ACK":
                badge_dir = f"{theme.success}{BOLD}✔ ACK {RESET}"
            elif direction == "VAL":
                badge_dir = f"{theme.accent}{BOLD}★ VAL {RESET}"
            elif direction == "ERR":
                badge_dir = f"{theme.danger}{BOLD}✖ ERR {RESET}"
            else:
                badge_dir = f"{theme.muted}● {direction}{RESET}"

            line = f"  {theme.muted}{t_str}{RESET}  {badge_dir}  {theme.bright}{msg}{RESET}"
            body_lines.append(truncate_pad(line, width - 4))

        # Fill blanks
        for _ in range(max_log_rows - len(visible_logs)):
            body_lines.append("")

        # Input Prompt Bar
        body_lines.append(f"{theme.border}{'─' * (width - 4)}{RESET}")
        prompt_line = f"  {theme.success}{BOLD}kvdb-serve >{RESET} {theme.bright}{self.input_buf}█{RESET}"
        body_lines.append(truncate_pad(prompt_line, width - 4))
        help_line = f"  {theme.muted}Examples: 'put mykey hello world', 'get mykey', 'del mykey', 'compact', 'quit'{RESET}"
        body_lines.append(truncate_pad(help_line, width - 4))

        main_panel = Panel.render(0, top_h, width, main_h, "STREAM CONSOLE", "Live I/O", body_lines, theme, focused=True)

        return list(top_panel) + list(main_panel)
