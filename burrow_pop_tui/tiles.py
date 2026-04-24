"""Glyph and style tables for the Dig Dug playfield.

Palette rule (tui-game-build): single-cell Unicode symbols, 2-glyph
pattern on dirt via (x+y)&1, coloured per-depth-band so the
vertical stripes read at a glance.
"""

from __future__ import annotations

from rich.style import Style

from . import engine as E

# --- dirt per-band tints (4 bands) ---------------------------------
_DIRT_BANDS = [
    ("rgb(180,130,70)",  "rgb(140,100,50)",  "rgb(40,28,16)"),   # band 0
    ("rgb(200,100,50)",  "rgb(160,80,40)",   "rgb(40,22,14)"),   # band 1
    ("rgb(180,70,50)",   "rgb(140,55,40)",   "rgb(36,16,14)"),   # band 2
    ("rgb(140,50,60)",   "rgb(110,40,50)",   "rgb(28,12,16)"),   # band 3
]

DIRT_GLYPH_A = "▓"
DIRT_GLYPH_B = "▒"

BG_TUNNEL = "rgb(8,6,8)"
BG_SKY = "rgb(20,26,40)"
BG_ROCK = "rgb(12,12,14)"

S_TUNNEL = Style.parse(f"rgb(40,40,45) on {BG_TUNNEL}")
S_SKY = Style.parse(f"rgb(140,160,200) on {BG_SKY}")
S_ROCK = Style.parse(f"bold rgb(210,200,195) on {BG_ROCK}")
S_ROCK_WOBBLE = Style.parse(f"bold rgb(255,220,120) on {BG_ROCK}")
S_ROCK_FALLING = Style.parse(f"bold rgb(255,180,90) on {BG_ROCK}")

# --- entity styles -------------------------------------------------
S_DIG_DUG = Style.parse(f"bold rgb(255,255,255) on {BG_TUNNEL}")
S_POOKA_A = Style.parse(f"bold rgb(255,80,60) on {BG_TUNNEL}")
S_POOKA_B = Style.parse(f"bold rgb(200,60,40) on {BG_TUNNEL}")
S_FYGAR_A = Style.parse(f"bold rgb(120,230,90) on {BG_TUNNEL}")
S_FYGAR_B = Style.parse(f"bold rgb(90,200,60) on {BG_TUNNEL}")
S_GHOST = Style.parse(f"rgb(160,160,200) on {BG_TUNNEL}")
S_FIRE_NEAR = Style.parse(f"bold rgb(255,180,60) on rgb(40,20,8)")
S_FIRE_FAR = Style.parse(f"bold rgb(255,100,40) on rgb(40,20,8)")


DIG_DUG_GLYPHS = {
    E.FACE_LEFT: "◄",
    E.FACE_RIGHT: "►",
    E.FACE_UP: "▲",
    E.FACE_DOWN: "▼",
}

# Pump-phase glyphs. Index is inflation (0..4). Phase 4 is "popped"
# and means the enemy is already removed, so it never renders.
POOKA_PHASES = ["◉", "◎", "⊙", "●", " "]
FYGAR_PHASES = ["◈", "◇", "⊗", "◆", " "]

FIRE_NEAR_GLYPH = "✦"
FIRE_FAR_GLYPH = "✧"


def _band_of(y: int, height: int) -> int:
    if height <= 1:
        return 0
    play_h = max(1, height - 1)
    return min(3, max(0, ((y - 1) * 4) // play_h))


def dirt_style(x: int, y: int, height: int) -> Style:
    band = _band_of(y, height)
    a_fg, b_fg, bg = _DIRT_BANDS[band]
    return Style.parse(
        f"{a_fg if (x + y) & 1 else b_fg} on {bg}"
    )


def dirt_glyph(x: int, y: int) -> str:
    return DIRT_GLYPH_A if (x + y) & 1 else DIRT_GLYPH_B


def dig_dug_glyph(facing: tuple[int, int]) -> str:
    return DIG_DUG_GLYPHS.get(facing, "►")


def enemy_glyph(e: "E.Enemy") -> str:
    table = POOKA_PHASES if e.kind == "pooka" else FYGAR_PHASES
    idx = min(len(table) - 1, e.inflation)
    return table[idx]


def enemy_style(e: "E.Enemy", x: int) -> Style:
    if e.is_ghost:
        return S_GHOST
    if e.kind == "pooka":
        return S_POOKA_A if (x & 1) else S_POOKA_B
    return S_FYGAR_A if (x & 1) else S_FYGAR_B


def rock_style(state: str) -> Style:
    if state == "wobble":
        return S_ROCK_WOBBLE
    if state == "falling":
        return S_ROCK_FALLING
    return S_ROCK


def fire_glyph_and_style(dist: int) -> tuple[str, Style]:
    if dist <= 1:
        return FIRE_NEAR_GLYPH, S_FIRE_NEAR
    return FIRE_FAR_GLYPH, S_FIRE_FAR
