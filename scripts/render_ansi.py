#!/usr/bin/env python3
"""Rasterise a deterministic NEXUS ANSI frame for visual regression review."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import re

from PIL import Image, ImageDraw, ImageFont


CSI = re.compile(r"\x1b\[([0-9;]*)([A-Za-z])")


def xterm(index: int) -> tuple[int, int, int]:
    base = (
        (0, 0, 0), (205, 49, 49), (13, 188, 121), (229, 229, 16),
        (36, 114, 200), (188, 63, 188), (17, 168, 205), (229, 229, 229),
        (102, 102, 102), (241, 76, 76), (35, 209, 139), (245, 245, 67),
        (59, 142, 234), (214, 112, 214), (41, 184, 219), (255, 255, 255),
    )
    if index < 16:
        return base[index]
    if index < 232:
        value = index - 16
        red, value = divmod(value, 36)
        green, blue = divmod(value, 6)
        steps = (0, 95, 135, 175, 215, 255)
        return steps[red], steps[green], steps[blue]
    gray = 8 + (index - 232) * 10
    return gray, gray, gray


@dataclass
class Style:
    foreground: tuple[int, int, int] = (232, 232, 238)
    background: tuple[int, int, int] = (3, 4, 7)
    dim: bool = False


def apply_sgr(style: Style, raw: str) -> Style:
    values = [int(value) for value in raw.split(";") if value] or [0]
    result = Style(style.foreground, style.background, style.dim)
    index = 0
    while index < len(values):
        value = values[index]
        if value == 0:
            result = Style()
        elif value == 2:
            result.dim = True
        elif value == 22:
            result.dim = False
        elif value == 30:
            result.foreground = (0, 0, 0)
        elif value == 39:
            result.foreground = Style().foreground
        elif value == 49:
            result.background = Style().background
        elif value in {38, 48} and index + 2 < len(values) and values[index + 1] == 5:
            colour = xterm(values[index + 2])
            if value == 38:
                result.foreground = colour
            else:
                result.background = colour
            index += 2
        index += 1
    return result


def parse_line(line: str, columns: int) -> list[tuple[str, Style]]:
    cells: list[tuple[str, Style]] = []
    style = Style()
    cursor = 0
    while cursor < len(line) and len(cells) < columns:
        match = CSI.match(line, cursor)
        if match:
            if match.group(2) == "m":
                style = apply_sgr(style, match.group(1))
            cursor = match.end()
            continue
        char = line[cursor]
        if char not in {"\r", "\n"}:
            cells.append((char, Style(style.foreground, style.background, style.dim)))
        cursor += 1
    while len(cells) < columns:
        cells.append((" ", Style()))
    return cells


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--columns", type=int, default=72)
    parser.add_argument("--rows", type=int, default=78)
    parser.add_argument("--width", type=int, default=853)
    parser.add_argument("--height", type=int, default=1844)
    parser.add_argument(
        "--font",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "nexus/assets/fonts/JetBrainsMono-Medium.ttf",
    )
    parser.add_argument("--font-size", type=int, default=20)
    args = parser.parse_args()

    raw = args.input.read_text(encoding="utf-8", errors="replace").replace("\x1b[H", "")
    lines = raw.splitlines()[: args.rows]
    lines.extend([""] * (args.rows - len(lines)))

    image = Image.new("RGB", (args.width, args.height), Style().background)
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(args.font), args.font_size)
    for row, line in enumerate(lines):
        y0 = round(row * args.height / args.rows)
        y1 = round((row + 1) * args.height / args.rows)
        for column, (char, style) in enumerate(parse_line(line, args.columns)):
            x0 = round(column * args.width / args.columns)
            x1 = round((column + 1) * args.width / args.columns)
            if style.background != Style().background:
                draw.rectangle((x0, y0, x1, y1), fill=style.background)
            foreground = style.foreground
            if style.dim:
                foreground = tuple(round(channel * 0.65) for channel in foreground)
            draw.text((x0, y0 + 1), char, font=font, fill=foreground)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    image.save(args.output)


if __name__ == "__main__":
    main()
