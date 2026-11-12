"""Visual styling, color palettes, glyphs, and formatting widgets for the KVDB TUI."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import NamedTuple

ANSI_ESCAPE_RE = re.compile(r"\033\[[0-9;]*[a-zA-Z]")


def strip_ansi(text: str) -> str:
    """Remove ANSI escape sequences to compute visual width."""
    return ANSI_ESCAPE_RE.sub("", text)


def visual_len(text: str) -> int:
    """Return visible width of string in terminal columns."""
    return len(strip_ansi(text))


def truncate_pad(text: str, width: int, align: str = "<") -> str:
    """Truncate or pad text to an exact visual width, preserving ANSI sequences."""
    vlen = visual_len(text)
    if vlen == width:
        return text
    if vlen < width:
        padding = " " * (width - vlen)
        if align == ">":
            return padding + text
        elif align == "^":
            left = (width - vlen) // 2
            right = width - vlen - left
            return (" " * left) + text + (" " * right)
        return text + padding

    # Need truncation: scan characters while accounting for ANSI codes
    out = []
    current_len = 0
    in_escape = False
    escape_buf = ""

    for char in text:
        if char == "\033":
            in_escape = True
            escape_buf += char
            continue
        if in_escape:
            escape_buf += char
            if char.isalpha():
                in_escape = False
                out.append(escape_buf)
                escape_buf = ""
            continue

        if current_len < width - 1:
            out.append(char)
            current_len += 1
        else:
            out.append("…")
            current_len += 1
            break

    # Append any reset sequence if truncated
    out.append("\033[0m")
    diff = width - current_len
    if diff > 0:
        out.append(" " * diff)
    return "".join(out)


class BoxChars(NamedTuple):
    top_left: str
    top_right: str
    bottom_left: str
    bottom_right: str
    horizontal: str
    vertical: str
    tee_down: str
    tee_up: str
    tee_right: str
    tee_left: str
    cross: str


BOX_ROUNDED = BoxChars(
    top_left="╭",
    top_right="╮",
    bottom_left="╰",
    bottom_right="╯",
    horizontal="─",
    vertical="│",
    tee_down="┬",
    tee_up="┴",
    tee_right="├",
    tee_left="┤",
    cross="┼",
)

BOX_DOUBLE = BoxChars(
    top_left="╔",
    top_right="╗",
    bottom_left="╚",
    bottom_right="╝",
    horizontal="═",
    vertical="║",
    tee_down="╦",
    tee_up="╩",
    tee_right="╠",
    tee_left="╣",
    cross="╬",
)

BOX_HEAVY = BoxChars(
    top_left="┏",
    top_right="┓",
    bottom_left="┗",
    bottom_right="┛",
    horizontal="━",
    vertical="┃",
    tee_down="┳",
    tee_up="┻",
    tee_right="┣",
    tee_left="┫",
    cross="╋",
)


@dataclass(frozen=True)
class Theme:
    name: str
    # Foreground accents
    primary: str
    secondary: str
    accent: str
    success: str
    warning: str
    danger: str
    muted: str
    bright: str
    # Backgrounds
    bg_surface: str
    bg_highlight: str
    bg_accent: str
    bg_active: str
    # Special
    border: str
    border_focused: str
    header_gradient: list[str]


# Rich ANSI 24-bit Truecolor & high-contrast terminal palettes
CYBERPUNK = Theme(
    name="Cyberpunk",
    primary="\033[38;2;0;240;255m",       # Electric Cyan
    secondary="\033[38;2;255;0;128m",     # Neon Pink
    accent="\033[38;2;160;100;255m",      # Radiant Purple
    success="\033[38;2;0;255;150m",       # Neon Emerald
    warning="\033[38;2;255;200;0m",       # Electric Yellow
    danger="\033[38;2;255;60;80m",        # Hot Crimson
    muted="\033[38;2;120;130;155m",       # Slate Gray
    bright="\033[38;2;250;250;255m",      # Bright White
    bg_surface="\033[48;2;16;18;28m",     # Deep Navy
    bg_highlight="\033[48;2;30;35;55m",   # Highlight Indigo
    bg_accent="\033[48;2;45;20;65m",      # Violet Glow
    bg_active="\033[48;2;0;60;80m",       # Cyan Accent Glow
    border="\033[38;2;60;70;95m",
    border_focused="\033[38;2;0;240;255m",
    header_gradient=[
        "\033[38;2;0;240;255m",
        "\033[38;2;60;200;255m",
        "\033[38;2;130;140;255m",
        "\033[38;2;200;80;230m",
        "\033[38;2;255;0;128m",
    ],
)

NORD_FROST = Theme(
    name="Nord Frost",
    primary="\033[38;2;136;192;208m",     # Frost Light Blue
    secondary="\033[38;2;129;161;193m",   # Frost Blue
    accent="\033[38;2;94;129;172m",       # Deep Frost Blue
    success="\033[38;2;163;190;140m",     # Aurora Green
    warning="\033[38;2;235;203;139m",     # Aurora Yellow
    danger="\033[38;2;191;97;106m",       # Aurora Red
    muted="\033[38;2;100;115;135m",       # Polar Night Gray
    bright="\033[38;2;236;239;244m",      # Snow White
    bg_surface="\033[48;2;46;52;64m",     # Polar Night Base
    bg_highlight="\033[48;2;59;66;82m",   # Polar Night Light
    bg_accent="\033[48;2;67;76;94m",      # Polar Night Muted
    bg_active="\033[48;2;76;86;106m",     # Active Gray-Blue
    border="\033[38;2;76;86;106m",
    border_focused="\033[38;2;136;192;208m",
    header_gradient=[
        "\033[38;2;143;188;187m",
        "\033[38;2;136;192;208m",
        "\033[38;2;129;161;193m",
        "\033[38;2;94;129;172m",
    ],
)

MONOKAI_AMBER = Theme(
    name="Monokai Amber",
    primary="\033[38;2;253;151;31m",      # Amber Orange
    secondary="\033[38;2;249;38;114m",    # Hot Pink
    accent="\033[38;2;174;129;255m",      # Purple
    success="\033[38;2;166;226;46m",      # Green
    warning="\033[38;2;230;219;116m",     # Yellow
    danger="\033[38;2;249;38;114m",       # Pink Red
    muted="\033[38;2;117;113;94m",        # Slate
    bright="\033[38;2;248;248;242m",      # Eggshell
    bg_surface="\033[48;2;39;40;34m",     # Monokai Dark
    bg_highlight="\033[48;2;60;61;54m",   # Monokai Row
    bg_accent="\033[48;2;73;72;62m",      # Monokai Accent
    bg_active="\033[48;2;100;90;40m",     # Active Gold
    border="\033[38;2;85;85;75m",
    border_focused="\033[38;2;253;151;31m",
    header_gradient=[
        "\033[38;2;253;151;31m",
        "\033[38;2;249;38;114m",
        "\033[38;2;174;129;255m",
        "\033[38;2;102;217;239m",
    ],
)

THEMES = [CYBERPUNK, NORD_FROST, MONOKAI_AMBER]

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
ITALIC = "\033[3m"
UNDERLINE = "\033[4m"
INVERSE = "\033[7m"


def render_progress_bar(
    ratio: float,
    width: int,
    theme: Theme,
    fill_color: str | None = None,
    empty_color: str | None = None,
    char_fill: str = "█",
    char_empty: str = "░",
) -> str:
    """Render a smooth horizontal progress bar."""
    ratio = max(0.0, min(1.0, ratio))
    fill_len = int(round(ratio * width))
    empty_len = width - fill_len

    color_f = fill_color or theme.primary
    color_e = empty_color or theme.muted

    return f"{color_f}{char_fill * fill_len}{color_e}{char_empty * empty_len}{RESET}"


def render_sparkline(values: list[float], theme: Theme, color: str | None = None) -> str:
    """Render a compact unicode sparkline from a list of numeric values."""
    if not values:
        return ""
    ticks = [" ", "▂", "▃", "▄", "▅", "▆", "▇", "█"]
    min_v = min(values)
    max_v = max(values)
    diff = max_v - min_v
    clr = color or theme.primary

    res = []
    for v in values:
        if diff == 0:
            idx = 3
        else:
            idx = int(round((v - min_v) / diff * (len(ticks) - 1)))
            idx = max(0, min(len(ticks) - 1, idx))
        res.append(ticks[idx])
    return f"{clr}{''.join(res)}{RESET}"


def badge(text: str, bg_color: str, fg_color: str = "\033[38;2;255;255;255m", bold: bool = True) -> str:
    """Render a stylish rounded-pill badge."""
    b_tag = BOLD if bold else ""
    return f"{bg_color}{fg_color}{b_tag} {text} {RESET}"


GEMINI_GRADIENT_STOPS = [
    (59, 130, 246),   # Sky blue
    (99, 102, 241),   # Indigo
    (168, 85, 247),   # Purple
    (236, 72, 153),   # Pink
    (251, 113, 133),  # Rose
]

GEMINI_SHADOW_STOPS = [
    (30, 58, 138),
    (49, 46, 129),
    (88, 28, 135),
    (131, 24, 67),
    (159, 18, 57),
]


def apply_gradient(text: str, stops: list[tuple[int, int, int]]) -> str:
    """Interpolate truecolor RGB across multiple color stops along a string."""
    n = len(text)
    if not text:
        return ""
    if len(stops) == 1:
        r, g, b = stops[0]
        return f"\033[38;2;{r};{g};{b}m{text}{RESET}"

    out = []
    num_segments = len(stops) - 1
    for i, ch in enumerate(text):
        if ch == " ":
            out.append(" ")
            continue
        progress = i / max(1, n - 1)
        scaled = progress * num_segments
        idx0 = min(int(scaled), num_segments - 1)
        idx1 = idx0 + 1
        t = scaled - idx0
        r = int(stops[idx0][0] * (1 - t) + stops[idx1][0] * t)
        g = int(stops[idx0][1] * (1 - t) + stops[idx1][1] * t)
        b = int(stops[idx0][2] * (1 - t) + stops[idx1][2] * t)
        out.append(f"\033[38;2;{r};{g};{b}m{ch}")
    return "".join(out) + RESET


BANNER_LINES = [
    " █▄             ▄▄  ▄▄ ▄▄       ▄▄ ▄▄▄▄▄▄   ▄▄▄▄▄▄  ",
    " ███▄           ██ ▄█▀ ██       ██ ██▀▀▀██▄ ██▀▀▀██▄",
    "  ▀███▄         ██▄█▀  ██       ██ ██    ██ ██   ▄██",
    "    ▀███▄       ███▄   ██   ▄   ██ ██    ██ ███████▀",
    "  ▄███▀         ██▀██▄ ▀█▄ █▀█ ▄█▀ ██    ██ ██   ▀██",
    " ███▀           ██  ██▄ ▀███ ▀███  ██▄▄▄██▀ ██▄▄▄██▀",
    " ▀▀             ▀▀   ▀▀   ▀     ▀  ▀▀▀▀▀▀   ▀▀▀▀▀▀  ",
]
BANNER_SHADOW = [
    " ░░             ░░   ░░   ░     ░  ░░░░░░   ░░░░░░  ",
]


def render_big_banner(
    stops: list[tuple[int, int, int]] | None = None,
    shadow_stops: list[tuple[int, int, int]] | None = None,
) -> list[str]:
    """Render the full 3D gradient KVDB block banner matching the modern CLI style."""
    active_stops = stops or GEMINI_GRADIENT_STOPS
    active_shadow = shadow_stops or GEMINI_SHADOW_STOPS
    lines: list[str] = []
    for l in BANNER_LINES:
        lines.append(apply_gradient(l, active_stops))
    for l in BANNER_SHADOW:
        lines.append(apply_gradient(l, active_shadow))
    return lines


