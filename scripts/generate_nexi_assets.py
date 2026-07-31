#!/usr/bin/env python3
"""Generate the Alpha.34 NEXI identity family from one checked-in source image.

The script deliberately produces both public brand assets and the compact xterm
pixel matrix used by the native renderer. This keeps GitHub and the executable
on the same character rather than relying on unrelated illustrations.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/assets/nexi-operator-source.png"
BRAND = ROOT / "docs/assets/brand"
TERMINAL = ROOT / "docs/assets/terminal"
GO_OUTPUT = ROOT / "ui-go/internal/ui/nexi_sprite_gen.go"

BACKGROUND = (5, 5, 10, 255)
VIOLET = (169, 112, 255, 255)
VIOLET_DARK = (86, 47, 176, 255)
CYAN = (34, 211, 238, 255)
WHITE = (239, 238, 247, 255)
MUTED = (154, 151, 170, 255)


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


XTERM = [xterm(index) for index in range(256)]


def nearest_xterm(rgb: tuple[int, int, int]) -> int:
    if max(rgb) < 18:
        return 0
    red, green, blue = rgb
    return min(
        range(256),
        key=lambda index: (
            (red - XTERM[index][0]) ** 2
            + (green - XTERM[index][1]) ** 2
            + (blue - XTERM[index][2]) ** 2
        ),
    )


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        ROOT / "nexus/assets/fonts/JetBrainsMono-Medium.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return ImageFont.truetype(str(candidate), size)
    return ImageFont.load_default()


def tight_crop(source: Image.Image) -> Image.Image:
    # Coordinates are relative to the checked-in 580x650 Alpha.32 source.
    # They intentionally exclude the wordmark and side telemetry.
    width, height = source.size
    box = (
        round(width * 0.283),
        round(height * 0.034),
        round(width * 0.742),
        round(height * 0.585),
    )
    return source.crop(box).convert("RGBA")


def transparent_character(crop: Image.Image) -> Image.Image:
    rgba = crop.copy()
    pixels = rgba.load()
    for y in range(rgba.height):
        for x in range(rgba.width):
            red, green, blue, alpha = pixels[x, y]
            # Remove only the near-black background. Dark hood pixels retain
            # enough violet/gray energy to stay visible.
            if max(red, green, blue) < 13:
                pixels[x, y] = (0, 0, 0, 0)
            elif max(red, green, blue) < 24 and abs(red - green) < 8 and abs(green - blue) < 8:
                pixels[x, y] = (red, green, blue, max(0, alpha - 190))
    return rgba


def save_scaled(image: Image.Image, destination: Path, size: tuple[int, int]) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    image.resize(size, Image.Resampling.NEAREST).save(destination)


def generate_brand_assets(crop: Image.Image) -> dict[str, str]:
    BRAND.mkdir(parents=True, exist_ok=True)
    transparent = transparent_character(crop)

    # Bust: large transparent operator artwork.
    bust = transparent.resize((532, 716), Image.Resampling.NEAREST)
    bust_path = BRAND / "nexi-bust.png"
    bust.save(bust_path)

    # Avatar: dark square with one clean character crop and restrained frame.
    avatar = Image.new("RGBA", (512, 512), BACKGROUND)
    draw = ImageDraw.Draw(avatar)
    draw.rounded_rectangle((14, 14, 498, 498), radius=88, outline=VIOLET_DARK, width=6)
    head = crop.crop((0, 0, crop.width, round(crop.height * 0.80))).resize((420, 566), Image.Resampling.NEAREST)
    avatar.alpha_composite(head, ((512 - head.width) // 2, -42))
    draw.polygon([(256, 30), (270, 44), (256, 58), (242, 44)], fill=CYAN)
    avatar_path = BRAND / "nexi-avatar.png"
    avatar.save(avatar_path)

    # Sticker: transparent character with a two-stage pixel outline.
    large = transparent.resize((532, 716), Image.Resampling.NEAREST)
    alpha = large.getchannel("A")
    outer = alpha.filter(ImageFilter.MaxFilter(19))
    inner = alpha.filter(ImageFilter.MaxFilter(9))
    sticker = Image.new("RGBA", (620, 820), (0, 0, 0, 0))
    outline_outer = Image.new("RGBA", large.size, (9, 8, 18, 0))
    outline_outer.putalpha(outer)
    outline_inner = Image.new("RGBA", large.size, VIOLET)
    outline_inner.putalpha(inner)
    offset = ((sticker.width - large.width) // 2, 24)
    sticker.alpha_composite(outline_outer, offset)
    sticker.alpha_composite(outline_inner, offset)
    sticker.alpha_composite(large, offset)
    draw = ImageDraw.Draw(sticker)
    word_font = load_font(46)
    small_font = load_font(22)
    title = "NEXI"
    subtitle = "NEXUS OPERATOR"
    title_box = draw.textbbox((0, 0), title, font=word_font)
    subtitle_box = draw.textbbox((0, 0), subtitle, font=small_font)
    draw.text(((sticker.width - (title_box[2] - title_box[0])) / 2, 735), title, font=word_font, fill=VIOLET)
    draw.text(((sticker.width - (subtitle_box[2] - subtitle_box[0])) / 2, 785), subtitle, font=small_font, fill=CYAN)
    sticker_path = BRAND / "nexi-sticker.png"
    sticker.save(sticker_path)

    # Hero: brand art only. The README labels it separately from actual captures.
    hero = Image.new("RGBA", (1600, 900), BACKGROUND)
    draw = ImageDraw.Draw(hero)
    for x in range(0, 1600, 64):
        draw.line((x, 0, x, 900), fill=(24, 17, 42, 100), width=1)
    for y in range(0, 900, 64):
        draw.line((0, y, 1600, y), fill=(24, 17, 42, 100), width=1)
    hero_char = transparent.resize((650, 875), Image.Resampling.NEAREST)
    hero.alpha_composite(hero_char, (55, 10))
    title_font = load_font(112)
    forge_font = load_font(62)
    body_font = load_font(30)
    small_font = load_font(24)
    draw.text((710, 120), "NEXUS", font=title_font, fill=VIOLET)
    draw.text((715, 238), "F O R G E", font=forge_font, fill=CYAN)
    draw.text((716, 360), "Intelligence with a spine.", font=body_font, fill=WHITE)
    draw.text((716, 408), "Evidence governs action.", font=body_font, fill=CYAN)
    draw.rounded_rectangle((710, 510, 1490, 705), radius=24, outline=VIOLET_DARK, width=3, fill=(10, 8, 18, 220))
    draw.text((755, 548), "PLAN  ·  ACT  ·  VERIFY  ·  RECOVER  ·  REPORT", font=small_font, fill=VIOLET)
    draw.text((755, 602), "One governed runtime for terminal engineering agents.", font=small_font, fill=WHITE)
    draw.text((755, 656), "Actual interface captures appear separately below.", font=small_font, fill=MUTED)
    hero_path = BRAND / "nexi-hero.png"
    hero.save(hero_path)

    return {
        "nexi-bust.png": sha256(bust_path.read_bytes()).hexdigest(),
        "nexi-avatar.png": sha256(avatar_path.read_bytes()).hexdigest(),
        "nexi-sticker.png": sha256(sticker_path.read_bytes()).hexdigest(),
        "nexi-hero.png": sha256(hero_path.read_bytes()).hexdigest(),
    }


def logo_svg(monochrome: bool = False) -> str:
    violet = "#F2F2F2" if monochrome else "#A970FF"
    cyan = "#F2F2F2" if monochrome else "#22D3EE"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" role="img" aria-label="NEXUS FORGE mark">
  <rect width="256" height="256" rx="58" fill="#09080F"/>
  <path d="M46 84 76 48h34l18 20 18-20h34l30 36v92l-30 32h-34l-18-20-18 20H76l-30-32Z" fill="none" stroke="{violet}" stroke-width="16" stroke-linejoin="round"/>
  <path d="M82 174V82l46 58 46-58v92" fill="none" stroke="{cyan}" stroke-width="16" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="m128 28 13 13-13 13-13-13Z" fill="{cyan}"/>
</svg>'''


def wordmark_svg() -> str:
    return '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 220" role="img" aria-label="NEXUS FORGE wordmark">
  <rect width="1000" height="220" rx="28" fill="#09080F"/>
  <text x="52" y="132" fill="#A970FF" font-family="monospace" font-size="112" font-weight="800" letter-spacing="8">NEXUS</text>
  <text x="590" y="128" fill="#22D3EE" font-family="monospace" font-size="54" font-weight="700" letter-spacing="13">FORGE</text>
  <path d="M52 166h896" stroke="#3D285D" stroke-width="4"/>
</svg>'''


def generate_marks() -> dict[str, str]:
    BRAND.mkdir(parents=True, exist_ok=True)
    files = {
        "logo-mark.svg": logo_svg(False),
        "logo-mark-mono.svg": logo_svg(True),
        "wordmark-horizontal.svg": wordmark_svg(),
    }
    hashes: dict[str, str] = {}
    for name, content in files.items():
        path = BRAND / name
        path.write_text(content, encoding="utf-8")
        hashes[name] = sha256(path.read_bytes()).hexdigest()

    # Raster avatar mark generated without an SVG dependency.
    mark = Image.new("RGBA", (512, 512), BACKGROUND)
    draw = ImageDraw.Draw(mark)
    draw.rounded_rectangle((24, 24, 488, 488), radius=110, outline=VIOLET, width=26)
    draw.line((150, 350, 150, 150, 256, 286, 362, 150, 362, 350), fill=CYAN, width=30, joint="curve")
    draw.polygon([(256, 54), (278, 76), (256, 98), (234, 76)], fill=CYAN)
    path = BRAND / "social-avatar.png"
    mark.save(path)
    hashes[path.name] = sha256(path.read_bytes()).hexdigest()
    return hashes


def terminal_matrix(crop: Image.Image) -> list[list[int]]:
    face = crop.crop((0, 0, crop.width, round(crop.height * 0.77))).convert("RGB")
    face = face.resize((16, 18), Image.Resampling.LANCZOS)
    return [
        [nearest_xterm(face.getpixel((x, y))) for x in range(face.width)]
        for y in range(face.height)
    ]


def go_matrix(matrix: list[list[int]]) -> str:
    rows = ",\n".join(
        "\t{" + ", ".join(str(value) for value in row) + "}" for row in matrix
    )
    return f'''// Code generated by scripts/generate_nexi_assets.py; DO NOT EDIT.
package ui

var nexiPixelMatrix = [18][16]uint8{{
{rows},
}}
'''


def plain_terminal_preview(matrix: list[list[int]], horizontal_scale: int) -> str:
    # Human-readable fallback files intentionally avoid ANSI escapes.
    chars = " .:+*#@"
    lines: list[str] = []
    for y in range(0, len(matrix), 2):
        top = matrix[y]
        bottom = matrix[y + 1] if y + 1 < len(matrix) else [0] * len(top)
        line = ""
        for top_index, bottom_index in zip(top, bottom):
            top_rgb = XTERM[top_index]
            bottom_rgb = XTERM[bottom_index]
            lum = (sum(top_rgb) + sum(bottom_rgb)) / 6
            char = chars[min(len(chars) - 1, int(lum / 256 * len(chars)))]
            line += char * horizontal_scale
        lines.append(line.rstrip())
    return "\n".join(lines) + "\n"


def generate_terminal_assets(crop: Image.Image) -> dict[str, str]:
    TERMINAL.mkdir(parents=True, exist_ok=True)
    matrix = terminal_matrix(crop)
    GO_OUTPUT.write_text(go_matrix(matrix), encoding="utf-8")

    states = {
        "schema": "nexus-nexi-states-v1",
        "source": "docs/assets/nexi-operator-source.png",
        "states": {
            "ready": {"label": "READY", "glyph": "●", "accent": 84},
            "orient": {"label": "ORIENT", "glyph": "◌", "accent": 45},
            "plan": {"label": "PLAN", "glyph": "◇", "accent": 141},
            "act": {"label": "ACT", "glyph": "◆", "accent": 214},
            "verify": {"label": "VERIFY", "glyph": "✓", "accent": 84},
            "approval": {"label": "APPROVAL", "glyph": "?", "accent": 214},
            "recover": {"label": "RECOVER", "glyph": "↻", "accent": 203},
            "complete": {"label": "COMPLETE", "glyph": "✓", "accent": 84},
            "offline": {"label": "OFFLINE", "glyph": "○", "accent": 245},
            "error": {"label": "ERROR", "glyph": "×", "accent": 203},
        },
    }
    (TERMINAL / "states.json").write_text(json.dumps(states, indent=2) + "\n", encoding="utf-8")
    (TERMINAL / "nexi-wide.txt").write_text(plain_terminal_preview(matrix, 2), encoding="utf-8")
    (TERMINAL / "nexi-compact.txt").write_text(plain_terminal_preview(matrix, 1), encoding="utf-8")
    (TERMINAL / "nexi-micro.txt").write_text("  ◇\n╭─ᴗ─╮\n│• •│\n╰─N─╯\n", encoding="utf-8")

    return {
        "nexi_sprite_gen.go": sha256(GO_OUTPUT.read_bytes()).hexdigest(),
        "states.json": sha256((TERMINAL / "states.json").read_bytes()).hexdigest(),
        "nexi-wide.txt": sha256((TERMINAL / "nexi-wide.txt").read_bytes()).hexdigest(),
        "nexi-compact.txt": sha256((TERMINAL / "nexi-compact.txt").read_bytes()).hexdigest(),
        "nexi-micro.txt": sha256((TERMINAL / "nexi-micro.txt").read_bytes()).hexdigest(),
    }


def write_manifest(entries: dict[str, str]) -> None:
    terminal_names = {"states.json", "nexi-wide.txt", "nexi-compact.txt", "nexi-micro.txt"}
    qualified: dict[str, str] = {}
    for name, checksum in entries.items():
        if name == "nexi_sprite_gen.go":
            relative = "ui-go/internal/ui/nexi_sprite_gen.go"
        elif name in terminal_names:
            relative = f"docs/assets/terminal/{name}"
        else:
            relative = f"docs/assets/brand/{name}"
        qualified[relative] = checksum
    payload = {
        "schema": "nexus-identity-manifest-v1",
        "release": "0.5.0-alpha.34",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": str(SOURCE.relative_to(ROOT)),
        "files": dict(sorted(qualified.items())),
    }
    (BRAND / "manifest.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    (BRAND / "LICENSE-ASSETS.md").write_text(
        "# NEXUS FORGE brand assets\n\n"
        "These project-owned NEXUS FORGE and NEXI assets are distributed with the repository "
        "under the project Apache-2.0 licence unless a file states otherwise. Provider names and "
        "third-party trademarks are compatibility references only.\n",
        encoding="utf-8",
    )


def main() -> None:
    if not SOURCE.is_file():
        raise SystemExit(f"Missing canonical NEXI source: {SOURCE}")
    source = Image.open(SOURCE).convert("RGBA")
    crop = tight_crop(source)
    entries: dict[str, str] = {}
    entries.update(generate_brand_assets(crop))
    entries.update(generate_marks())
    entries.update(generate_terminal_assets(crop))
    write_manifest(entries)
    print(f"generated {len(entries)} identity artifacts")


if __name__ == "__main__":
    main()
