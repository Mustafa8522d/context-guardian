"""Render assets/demo.svg from the real output of two context-guardian commands.

    python assets/render_demo.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "demo.svg"

COMMANDS = [
    ["scripts/cg_doctor.py", "--path", "."],
    ["scripts/read_symbol.py", "scripts/trim_log.py", "is_critical_line"],
]

FONT_SIZE = 14
LINE_HEIGHT = 20
CHAR_WIDTH = 8.4  # approximate advance of a 14px monospace glyph
PAD = 24

BG = "#0d1117"
BORDER = "#30363d"
FG = "#c9d1d9"
PROMPT = "#7ee787"
DIM = "#8b949e"


def run(args: list[str]) -> list[str]:
    result = subprocess.run(
        [sys.executable, *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return result.stdout.rstrip().splitlines()


def collect() -> list[tuple[str, str]]:
    lines: list[tuple[str, str]] = []
    for i, args in enumerate(COMMANDS):
        if i:
            lines.append(("", FG))
        lines.append(("$ python " + " ".join(args), PROMPT))
        for text in run(args):
            if text.startswith("# "):
                # read_symbol prints OS-native separators in its header line.
                lines.append((text.replace("\\", "/"), DIM))
            elif text.startswith("["):
                lines.append((text, DIM))
            else:
                lines.append((text, FG))
    return lines


def render(lines: list[tuple[str, str]]) -> str:
    width = int(PAD * 2 + max(len(text) for text, _ in lines) * CHAR_WIDTH)
    height = PAD * 2 + LINE_HEIGHT * len(lines)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" '
        'aria-label="Terminal output of cg_doctor.py and read_symbol.py">',
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="8" fill="{BG}" stroke="{BORDER}"/>',
        '<text font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" '
        f'font-size="{FONT_SIZE}" xml:space="preserve">',
    ]
    for n, (text, color) in enumerate(lines):
        y = PAD + FONT_SIZE + LINE_HEIGHT * n
        out.append(f'<tspan x="{PAD}" y="{y}" fill="{color}">{escape(text)}</tspan>')
    out.append("</text>")
    out.append("</svg>")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    OUT.write_text(render(collect()), encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)}")
