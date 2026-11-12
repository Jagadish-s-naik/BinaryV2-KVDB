# KVDB Studio — Terminal User Interface (TUI)

A high-performance, zero-dependency, interactive Terminal Dashboard and Control Deck for **BinaryV2-KVDB**.

---

## 🌟 Highlights

- **Zero External Dependencies**: 100% pure Python 3.14 standard library. No `pip install` required.
- **Cross-Platform**: Tested on Windows (native Virtual Terminal sequences via kernel32 + non-blocking msvcrt) and Linux/macOS (termios/POSIX cbreak mode).
- **Flicker-Free 60 FPS Rendering**: Differential double-buffering updates only modified screen cells, eliminating terminal screen strobing and cursor jitter.
- **Eye-Catchy Aesthetics**:
  - Crisp Unicode box-drawing geometries (`╭─╮`, `│`, `╰─╯`, `█`, `▓`, `░`).
  - Truecolor (24-bit ANSI) gradients and themes (**Cyberpunk Neon**, **Nord Frost**, **Monokai Amber**).
  - Telemetry badges, sparklines (` ▂▃▅▇ `), and real-time storage gauges.
- **Completely Isolated**: Resides entirely in the dedicated `tui/` folder to prevent any merge conflicts with other developers working on core engine or torture tools.

---

## 🚀 Quick Start

Run the TUI directly from the repository root:

```bash
# Standard kvdb CLI launcher:
python kvdb tui [path]

# Or run as a Python module (auto-detects existing databases):
python -m tui [path]

# Or invoke the standalone launcher script:
python tui/run.py [path]
```

---

## 🕹️ Screen Overview

### 1. 🗃️ Key Registry & Inspector (`[1]`)
- **Left Pane (Key Registry)**:
  - Instant live filter bar (press `/` to search by key name or value substring).
  - Arrow / Vim (`j`/`k`) navigation with selection marker (`▶`).
  - Pagination and progress bar indicator.
- **Right Pane (Dual-Mode Inspector)**:
  - Key metadata card (key name, byte length, storage overhead, type tag).
  - Dual view toggle (`H`): switch between formatted **Plaintext** and **16-byte Canonical Hex Dump** with memory offsets.
- **Live CRUD & Engine Controls**:
  - `[O]`: Open / switch database modal across detected `.db` files.
  - `[P]`: Put/Edit key-value pair with live input modal.
  - `[D]`: Delete key with safety confirmation dialog.
  - `[C]`: Trigger instant database compaction rewrite.
  - `[X]`: Append in-line checkpoint snapshot frame for fast sub-50ms recovery.
  - `[K]`: Execute CRC and frame boundary integrity audit.

### 2. 📜 WAL & Frame Timeline (`[2]`)
- **24-Byte Header Banner**:
  - Live inspection of `magic` (`KVDBLOG\0`), `version` (`1`), `generation`, stored CRC32 vs calculated CRC32, and validity status.
- **Frame Sequence Table**:
  - Table of all committed frames: `FRAME #`, `OFFSET`, `FRAME LEN`, `CRC32`, `KIND`, `OP COUNT`, `SUMMARY`.
- **Payload & Operations Breakdown**:
  - Decodes individual operations within each batch or frame.
  - Inspects torn tail bytes if any uncommitted writes occurred at EOF.

### 3. 📊 Storage & Health Dashboard (`[3]`)
- **Visual Capacity & Fragmentation Meters**:
  - Visual fragmentation gauge (`[██░░░░░░░░░░░░░░░░] 8.5% Dead Space`).
  - Op composition bar (`[████████████░░░░░░] 78.4% PUTs`).
  - Compaction Advisor (`OPTIMAL`, `RECOMMENDED`, or `URGENT`).
- **Executive Proof Scorecard**:
  - Invariant audit verifying atomic framing, single-writer lock, fsync-before-ACK, and torn tail truncation.

### 4. ⚡ Server Console & Traffic REPL (`[4]`)
- **Live Background Engine**:
  - Directly spawns and controls `kvdb serve <path>` over binary pipes.
  - Command input line with smart encoding: type human-readable `put name Alice` or raw hex protocol commands.
  - Microsecond latency tracker with real-time ASCII sparkline (` ▂▃▅▇ `).
  - Benchmark trigger (`B`): dispatches 10 rapid concurrent operations to measure round-trip throughput.

### 5. 🎯 Torture & Resilience Deck (`[5]`)
- **Fault Injection Control Panel**:
  - View all 9 supported crash scenarios: `default`, `contention`, `large-values`, `large-batches`, `compaction`, `recovery-crash`, `disk-full`, `crash-points`, `scale`.
  - Press `[S]` to run the 16-scenario torture self-test validation suite.
  - Press `[Q]` or `[1]` to launch a 5-iteration rapid SIGKILL stress test.
  - Real-time audit stream with colored status tags.

---

## ⌨️ Universal Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `1` - `5` | Switch active screen tabs |
| `T` | Cycle visual theme (*Cyberpunk*, *Nord Frost*, *Monokai Amber*) |
| `?` | Toggle interactive Help & Cheatsheet overlay |
| `↑` / `↓` or `j` / `k` | Navigate items in tables and lists |
| `PgUp` / `PgDn` | Scroll page up/down |
| `Tab` | Switch focus between left and right panels |
| `/` | Activate instant search / filter bar |
| `H` | Toggle Text / Hex view |
| `O` | Open / Switch database modal |
| `P` | Put / Edit key-value pair |
| `D` | Delete key (with confirmation) |
| `C` | Run database compaction rewrite |
| `X` | Append in-line checkpoint snapshot |
| `K` | Run integrity check |
| `R` | Refresh data from disk |
| `q` / `Ctrl+C` | Exit KVDB Studio safely |

---

## 📁 Project Structure

```
tui/
├── __init__.py           # Package marker
├── __main__.py           # python -m tui entry point
├── run.py                # Standalone launcher
├── app.py                # Master application loop & screen manager
├── terminal.py           # Cross-platform raw input & double-buffer renderer
├── theme.py              # Truecolor palettes, box chars, glyphs & meters
├── components.py         # Header, Footer, Panels, Tables, HexViewer, Modals
├── backend.py            # Non-invasive adapter interfacing with KVDB
├── screens/
│   ├── __init__.py
│   ├── explorer.py       # Key Registry & CRUD Inspector
│   ├── wal_viewer.py     # Binary WAL & Frame Timeline
│   ├── storage_metrics.py# Capacity meters & Compaction Advisor
│   ├── server_console.py # Interactive 'kvdb serve' REPL & Benchmark
│   ├── torture_deck.py   # Crash Resilience & Torture control
│   └── help_modal.py     # Shortcuts Cheatsheet
└── README.md             # Complete user documentation
```

