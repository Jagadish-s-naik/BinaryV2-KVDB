"""Non-invasive backend adapter interfacing with KVDB storage and server engine."""

from __future__ import annotations

import os
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path
from typing import Any, NamedTuple

# Ensure project root / 'src' is on sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

MAGIC = b"KVDBLOG\x00"
HEADER_FMT = "<8sIQI"
OP_HDR_FMT = "<BHI"


class DBKeyItem(NamedTuple):
    key: str
    value: bytes
    val_str: str
    val_len: int
    is_binary: bool


class FrameOpInfo(NamedTuple):
    op_type: str  # "PUT" or "DEL"
    key: str
    val_len: int
    val_preview: str


class FrameInfo(NamedTuple):
    index: int
    offset: int
    frame_len: int
    stored_crc: int
    computed_crc: int
    is_valid_crc: bool
    kind: int
    op_count: int
    ops: list[FrameOpInfo]
    raw_payload_preview: str


class DBOverview(NamedTuple):
    path: Path
    file_size: int
    file_size_fmt: str
    header_valid: bool
    header_magic: str
    header_version: int
    header_generation: int
    header_crc_hex: str
    total_frames: int
    valid_frames: int
    corrupt_frames: int
    total_puts: int
    total_dels: int
    live_keys_count: int
    tombstone_count: int
    dead_bytes: int
    fragmentation_pct: float
    torn_tail_bytes: int


def format_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    elif n < 1024 * 1024:
        return f"{n / 1024:.2f} KiB"
    else:
        return f"{n / (1024 * 1024):.2f} MiB"


def discover_databases() -> list[Path]:
    """Find all .db files in workspace root and subdirectories."""
    found: list[Path] = []
    # Search root
    for p in ROOT_DIR.glob("*.db"):
        if p.is_file():
            found.append(p)
    # Search subdirs (shallow)
    for p in ROOT_DIR.glob("*/*.db"):
        if p.is_file() and ".git" not in str(p):
            found.append(p)
    return sorted(found)


class KVDBBackend:
    """Manages reading, writing, inspecting, and serving KVDB files."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        if db_path is None:
            discovered = discover_databases()
            self.db_path = discovered[0] if discovered else (ROOT_DIR / "test.db")
        else:
            self.db_path = Path(db_path).resolve()

    def set_db_path(self, path: Path | str) -> None:
        self.db_path = Path(path).resolve()

    def inspect_wal(self) -> tuple[DBOverview, list[FrameInfo]]:
        """Deep inspect binary WAL frames and calculate storage telemetry."""
        path = self.db_path
        if not path.exists():
            overview = DBOverview(
                path=path,
                file_size=0,
                file_size_fmt="0 B",
                header_valid=False,
                header_magic="",
                header_version=0,
                header_generation=0,
                header_crc_hex="0x0",
                total_frames=0,
                valid_frames=0,
                corrupt_frames=0,
                total_puts=0,
                total_dels=0,
                live_keys_count=0,
                tombstone_count=0,
                dead_bytes=0,
                fragmentation_pct=0.0,
                torn_tail_bytes=0,
            )
            return overview, []

        raw = path.read_bytes()
        file_size = len(raw)

        if file_size < 24:
            overview = DBOverview(
                path=path,
                file_size=file_size,
                file_size_fmt=format_bytes(file_size),
                header_valid=False,
                header_magic=raw[:8].decode("latin1", errors="replace"),
                header_version=0,
                header_generation=0,
                header_crc_hex="0x0",
                total_frames=0,
                valid_frames=0,
                corrupt_frames=0,
                total_puts=0,
                total_dels=0,
                live_keys_count=0,
                tombstone_count=0,
                dead_bytes=0,
                fragmentation_pct=0.0,
                torn_tail_bytes=0,
            )
            return overview, []

        magic = raw[:8]
        version, generation, header_crc = struct.unpack(HEADER_FMT, raw[:24])[1:]
        calc_header_crc = zlib.crc32(raw[:20]) & 0xFFFFFFFF
        header_valid = (magic == MAGIC) and (calc_header_crc == header_crc) and (version == 1)

        frames: list[FrameInfo] = []
        offset = 24
        frame_idx = 0
        total_puts = 0
        total_dels = 0
        live_keys: dict[str, int] = {}  # key -> payload bytes
        dead_bytes = 0
        total_payload_bytes = 0
        torn_tail_bytes = 0

        while offset < file_size:
            rem = file_size - offset
            if rem < 8:
                torn_tail_bytes = rem
                break

            frame_len, frame_crc = struct.unpack("<II", raw[offset : offset + 8])
            if offset + 8 + frame_len > file_size:
                torn_tail_bytes = rem
                break

            payload = raw[offset + 8 : offset + 8 + frame_len]
            calc_crc = zlib.crc32(raw[offset : offset + 4] + payload) & 0xFFFFFFFF
            is_valid_crc = (frame_crc == calc_crc)

            ops: list[FrameOpInfo] = []
            kind = 0
            op_count = 0

            if is_valid_crc and len(payload) >= 5:
                kind = payload[0]
                if kind == 1:
                    op_count = struct.unpack("<I", payload[1:5])[0]
                    p_offset = 5

                    for _ in range(op_count):
                        if p_offset + 7 > len(payload):
                            break
                        op_type_b, k_len, v_len = struct.unpack(OP_HDR_FMT, payload[p_offset : p_offset + 7])
                        p_offset += 7
                        if p_offset + k_len + v_len > len(payload):
                            break
                        k_bytes = payload[p_offset : p_offset + k_len]
                        p_offset += k_len
                        v_bytes = payload[p_offset : p_offset + v_len]
                        p_offset += v_len

                        k_str = k_bytes.decode("utf-8", errors="replace")
                        op_str = "PUT" if op_type_b == 1 else "DEL"

                        if op_type_b == 1:
                            total_puts += 1
                            total_payload_bytes += (k_len + v_len)
                            if k_str in live_keys:
                                dead_bytes += live_keys[k_str]
                            live_keys[k_str] = (k_len + v_len)
                        else:
                            total_dels += 1
                            if k_str in live_keys:
                                dead_bytes += live_keys[k_str]
                                del live_keys[k_str]

                        # Value preview
                        try:
                            v_preview = v_bytes[:30].decode("utf-8")
                            if len(v_bytes) > 30:
                                v_preview += "…"
                        except UnicodeDecodeError:
                            v_preview = "<bin> " + v_bytes[:16].hex()

                        ops.append(FrameOpInfo(op_type=op_str, key=k_str, val_len=v_len, val_preview=v_preview))
                elif kind == 2 and len(payload) >= 9:
                    _, entry_count, keys_bytes_total = struct.unpack("<BII", payload[:9])
                    op_count = entry_count
                    expected_table_len = 10 * entry_count
                    if 9 + expected_table_len + keys_bytes_total <= len(payload):
                        table_bytes = payload[9 : 9 + expected_table_len]
                        keys_pool = payload[9 + expected_table_len : 9 + expected_table_len + keys_bytes_total]
                        k_pos = 0
                        for packed, k_len in struct.iter_unpack("<QH", table_bytes):
                            val_offset = packed >> 24
                            val_len = packed & 0xFFFFFF
                            next_k_pos = k_pos + k_len
                            if next_k_pos <= len(keys_pool):
                                k_bytes = keys_pool[k_pos:next_k_pos]
                                k_pos = next_k_pos
                                k_str = k_bytes.decode("utf-8", errors="replace")
                                ops.append(FrameOpInfo(op_type="SNAP", key=k_str, val_len=val_len, val_preview=f"offset {val_offset}"))

            preview_hex = payload[:16].hex()
            if len(payload) > 16:
                preview_hex += "…"

            frames.append(
                FrameInfo(
                    index=frame_idx,
                    offset=offset,
                    frame_len=frame_len,
                    stored_crc=frame_crc,
                    computed_crc=calc_crc,
                    is_valid_crc=is_valid_crc,
                    kind=kind,
                    op_count=op_count,
                    ops=ops,
                    raw_payload_preview=preview_hex,
                )
            )

            if not is_valid_crc:
                torn_tail_bytes = file_size - offset
                break

            offset += 8 + frame_len
            frame_idx += 1

        total_frames = len(frames)
        valid_frames = sum(1 for f in frames if f.is_valid_crc)
        corrupt_frames = total_frames - valid_frames

        # Dead space includes tombstoned operations
        frag_pct = (dead_bytes / total_payload_bytes * 100.0) if total_payload_bytes > 0 else 0.0

        overview = DBOverview(
            path=path,
            file_size=file_size,
            file_size_fmt=format_bytes(file_size),
            header_valid=header_valid,
            header_magic=magic.decode("latin1", errors="replace"),
            header_version=version,
            header_generation=generation,
            header_crc_hex=f"{header_crc:#010x}",
            total_frames=total_frames,
            valid_frames=valid_frames,
            corrupt_frames=corrupt_frames,
            total_puts=total_puts,
            total_dels=total_dels,
            live_keys_count=len(live_keys),
            tombstone_count=total_dels,
            dead_bytes=dead_bytes,
            fragmentation_pct=frag_pct,
            torn_tail_bytes=torn_tail_bytes,
        )

        return overview, frames

    def get_all_keys(self) -> list[DBKeyItem]:
        """Fetch all live keys and values by opening the database cleanly."""
        if not self.db_path.exists():
            return []

        try:
            from kvdb.db import DB
            with DB.open(self.db_path) as db:
                items: list[DBKeyItem] = []
                for k, v in db.items():
                    if v is None:
                        continue
                    is_bin = False
                    try:
                        val_str = v.decode("utf-8")
                    except UnicodeDecodeError:
                        val_str = v.hex()
                        is_bin = True

                    items.append(
                        DBKeyItem(
                            key=k.decode("utf-8", errors="replace") if isinstance(k, bytes) else str(k),
                            value=v,
                            val_str=val_str,
                            val_len=len(v),
                            is_binary=is_bin,
                        )
                    )
            return sorted(items, key=lambda x: x.key)
        except Exception:
            return []

    def put_key(self, key: str, value: str | bytes) -> tuple[bool, str]:
        """Store key-value into database."""
        try:
            from kvdb.db import DB
            with DB.open(self.db_path) as db:
                val_bytes = value.encode("utf-8") if isinstance(value, str) else value
                db.put(key.encode("utf-8"), val_bytes)
            return True, "OK"
        except Exception as e:
            return False, str(e)

    def del_key(self, key: str) -> tuple[bool, str]:
        """Delete key from database."""
        try:
            from kvdb.db import DB
            with DB.open(self.db_path) as db:
                db.delete(key.encode("utf-8"))
            return True, "OK"
        except Exception as e:
            return False, str(e)

    def compact(self) -> tuple[bool, str, int, int]:
        """Perform database compaction and return (ok, msg, size_before, size_after)."""
        if not self.db_path.exists():
            return False, "File does not exist", 0, 0
        before_size = self.db_path.stat().st_size
        try:
            from kvdb.compaction import compact
            compact(self.db_path)
            after_size = self.db_path.stat().st_size
            return True, "Compaction complete", before_size, after_size
        except Exception as e:
            return False, str(e), before_size, before_size

    def checkpoint(self) -> tuple[bool, str]:
        """Append an in-line checkpoint snapshot frame."""
        if not self.db_path.exists():
            return False, "File does not exist"
        try:
            from kvdb.db import DB
            with DB.open(self.db_path) as db:
                db.checkpoint()
            return True, "Checkpoint written successfully"
        except Exception as e:
            return False, str(e)

    def check_integrity(self) -> tuple[bool, str]:
        """Run full check algorithm on DB file."""
        if not self.db_path.exists():
            return False, "Database file does not exist."
        try:
            from kvdb.check import check
            check(self.db_path)
            return True, "Database passed all CRC, header, frame, and operation integrity validations!"
        except Exception as e:
            return False, f"Check failed: {e}"

    def spawn_server(self) -> subprocess.Popen:
        """Spawn `python kvdb serve <path>` process."""
        cmd = [sys.executable, str(ROOT_DIR / "kvdb"), "serve", str(self.db_path)]
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        return proc
