"""RL exposure hooks for burrow-pop-tui.

State vector (flat float32, 32*20 + 6 = 646 dims truncated — too big.
We use a downsampled grid channel: actual engine is ~32*20 but we just
use a flat grid encoding since it's under 500 limit only if W*H<=494.
For default round 32*20 = 640 which is TOO big. We downsample terrain
to a fixed 30*15 = 450 + 6 extras = 456 dims.

State layout:
    [0:450]  grid (30 cols × 15 rows), nearest-neighbor downsample:
        0=sky, 1=tunnel, 2=dirt, 3=rock, 4=fire, 5=enemy, 6=self
    [450] dig_dug_x / W
    [451] dig_dug_y / H
    [452] facing encoded (-1/0/+1 dx + 2*dy mapping) / 4
    [453] score / 10000
    [454] lives / 3
    [455] alive_enemies / 8

Reward:
    +score_delta / 100    (+100..+400 per pop / +1000*n per crush)
    +2.0 on round clear
    -1.0 on death
    -0.001 per tick
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:  # pragma: no cover
    from .engine import Game


TARGET_W = 30
TARGET_H = 15

G_SKY = 0
G_TUN = 1
G_DIRT = 2
G_ROCK = 3
G_FIRE = 4
G_ENEMY = 5
G_SELF = 6


def state_vector(game: "Game") -> np.ndarray:
    W, H = game.width, game.height
    grid = np.zeros((TARGET_H, TARGET_W), dtype=np.float32)
    # Nearest-neighbor downsample terrain + overlays.
    for ty in range(TARGET_H):
        sy = min(H - 1, int(ty * H / TARGET_H))
        for tx in range(TARGET_W):
            sx = min(W - 1, int(tx * W / TARGET_W))
            t = game.grid[sy][sx]
            if t == "@":
                grid[ty, tx] = G_SKY
            elif t == " ":
                grid[ty, tx] = G_TUN
            elif t == "#":
                grid[ty, tx] = G_ROCK
            else:  # dirt "."
                grid[ty, tx] = G_DIRT
    # Overlay fires, enemies, self (map original coords → target).
    def _to_target(x: int, y: int) -> tuple[int, int]:
        tx = min(TARGET_W - 1, int(x * TARGET_W / W))
        ty = min(TARGET_H - 1, int(y * TARGET_H / H))
        return tx, ty
    for f in game.fires:
        tx, ty = _to_target(f.x, f.y)
        grid[ty, tx] = G_FIRE
    for e in game.enemies:
        if e.inflation < 4:
            tx, ty = _to_target(e.x, e.y)
            grid[ty, tx] = G_ENEMY
    if game.alive:
        px, py = game.dig_dug
        tx, ty = _to_target(px, py)
        grid[ty, tx] = G_SELF

    flat = grid.flatten()
    extras = np.zeros(6, dtype=np.float32)
    px, py = game.dig_dug
    extras[0] = px / max(1, W)
    extras[1] = py / max(1, H)
    fdx, fdy = game.dig_dug_facing
    extras[2] = (fdx + 2 * fdy) / 4.0
    extras[3] = game.score / 10000.0
    extras[4] = game.lives / 3.0
    extras[5] = sum(1 for e in game.enemies if e.inflation < 4) / 8.0
    return np.concatenate([flat, extras])


def state_vector_len() -> int:
    return TARGET_W * TARGET_H + 6


def compute_reward(prev_score: int, prev_alive: bool,
                   game: "Game") -> float:
    score_delta = game.score - prev_score
    reward = score_delta / 100.0
    if game.round_clear:
        reward += 2.0
    died = prev_alive and (not game.alive or game.game_over)
    if died:
        reward -= 1.0
    reward -= 0.001
    return float(reward)


def is_terminal(game: "Game") -> bool:
    if game.game_over or game.round_clear:
        return True
    return not game.alive
