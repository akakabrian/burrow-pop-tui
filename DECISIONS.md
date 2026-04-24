# Dig Dug TUI — Design Decisions

## Licensing / provenance

Dig Dug (Namco, 1982) is Namco / Bandai Namco IP. **We do not use any
Namco code, assets, ROM data, or sprite rips.** This is a **clean-room
reimplementation in Python** of the public gameplay rules as described
in:

- Fan wikis (StrategyWiki, TCRF, Dig Dug fan pages) for the tile set,
  pump count, and enemy behavior table.
- General-interest retrospectives (e.g. hardcoregaming101) for the
  classic Round 1 layout shape (vertical dirt stripes, two Pooka + one
  Fygar).
- No byte-for-byte level / sprite data. Tile glyphs are our own
  Unicode-1-cell choices. Round layouts are original in the spirit of
  the arcade original.

Per `tui-game-build` skill section 2, **pattern 4 (clean-room Python
reimpl)** applies — the upstream is asset-locked and IP-restricted.
The skill's spine still applies: 7 stages, QA-before-polish, perf
benchmark, per-phase polish.

Bundled assets (all original, CC0 under this repo's LICENSE):
- Round layouts 1-4 (see `rounds.py`).
- Pump-phase glyph tables (`tiles.py`).
- No sound files ship; synthesised later if Phase D is reached.

## Grid + depths

The playfield is **32 wide × 20 tall**. Row 0 is the sky strip (1
row) where Dig Dug starts and where enemies flee when "desperate".
Rows 1-19 are divided into four depth bands, each tinted differently
to mirror the arcade's vertical colour stripes:

| Band | Rows   | Tint          |
|------|--------|---------------|
| 0    | 1-4    | warm ochre    |
| 1    | 5-9    | orange-brown  |
| 2    | 10-14  | dusty red     |
| 3    | 15-19  | deep maroon   |

Each row starts as DIRT; pre-dug tunnels are carved at spawn time per
round. The tint only affects the DIRT glyph / bg; tunnel cells use a
common near-black bg.

## Tile set (clean-room)

Terrain layer (single-ASCII codes stored in `grid[y][x]`):

| code | tile        | glyph | notes                                        |
|------|-------------|-------|----------------------------------------------|
| `.`  | DIRT        | `▓`/`▒` | diggable; consumed when traversed          |
| ` `  | TUNNEL      | `·`   | already-dug; fast traversal                  |
| `#`  | ROCK        | `●`   | falls through tunnel; kills below            |
| `@`  | SKY         | ` `   | row 0; no dirt ever                          |

Entities (tracked outside the terrain grid):
- **Dig Dug** (player): `(x, y)`, direction, pump state, alive flag.
- **Pooka**: round, red, one-eyed; chases via BFS through tunnels.
- **Fygar**: green dragon; chases + breathes horizontal fire every
  ~6 ticks when the player is in line-of-sight on the same row.
- **Ghost mode**: any enemy can spend ~40 ticks as a ghost — moves
  through dirt, cannot be pumped or damaged. Triggered when no tunnel
  neighbor and enemy has been stuck ≥6 ticks.

Transient state:
- **Rocks**: each ROCK tile also appears in a `rocks: dict[(x,y) → RockState]`
  map. States: `IDLE` / `WOBBLE` (1 rock-wobble tick) / `FALLING` (1 cell
  per tick; kills anything below).
- **Fire breath**: Fygar spawns a short fire puff 2-3 cells in front;
  lives 3 ticks.

## Pump mechanic

Dig Dug carries an air pump. Pressing the **pump key** (`space` /
`z`) while adjacent to an enemy latches the pump onto that enemy. Each
subsequent pump key press bumps the enemy's **inflation** by 1.
Thresholds (fan-wiki standard):

| phase  | inflation | glyph (Pooka) | glyph (Fygar) | behavior                 |
|--------|-----------|---------------|---------------|--------------------------|
| 0      | 0         | `◉`           | `◈`           | normal, moves + chases   |
| 1      | 1         | `◎`           | `◇`           | stunned, no move 1 tick  |
| 2      | 2         | `⊙`           | `⊗`           | stunned, no move 2 ticks |
| 3      | 3         | `●`           | `◆`           | stunned, no move 3 ticks |
| POP    | ≥4        | — (removed)   | — (removed)   | scored                   |

If Dig Dug breaks line-of-sight (moves out of the same tunnel axis as
the enemy, or stops pumping for 3 ticks), inflation drops by 1 per
tick (**deflation**). If the enemy fully deflates it resumes chasing.

Score:
- Pop on phase-4: 100 (band 0) / 200 (band 1) / 300 (band 2) /
  400 (band 3) — deeper = more.
- Crush with rock: 1000.
- Fygar popped horizontally (flame-side): 2×.

## Rock physics

1. A rock tile is IDLE while it has DIRT or another rock directly
   below. When the cell below becomes TUNNEL it enters WOBBLE for 3
   ticks (telegraph).
2. After WOBBLE it enters FALLING. Each tick it moves down one cell.
   Any entity (Dig Dug or enemy) in the target cell is killed /
   crushed.
3. A rock that falls through ≥2 cells and comes to rest (cell below is
   DIRT / another rock / bottom of cave) **crumbles** into empty
   TUNNEL and scores per crushed enemy. The classic Dig Dug rock
   breaks apart when it lands; we keep that.

## Enemy AI

- **Default** (Pooka + Fygar): each tick they target the player's
  current `(x, y)` via BFS on the tunnel graph. Tick rate: enemies
  move every 3 frames, Dig Dug every 2 (so Dig Dug outpaces them in
  open tunnels).
- **Stuck detection**: if BFS returns no path AND the enemy hasn't
  moved for 6 ticks → flip to **ghost mode**. In ghost mode enemy
  glyph dims, moves 1 cell per tick straight toward player in a
  Chebyshev path, ignoring terrain. Cannot be pumped while ghost.
  Reverts to normal when it reaches a tunnel cell (or after 40 ticks
  max).
- **Fygar fire**: every 6 ticks, if the player shares the same row
  and there is an uninterrupted tunnel run between them (no dirt, no
  other enemy), Fygar breathes 2 cells forward. Fire cells kill the
  player if they overlap; fire lives 3 ticks then dissipates.
- **Desperate escape**: when exactly one enemy remains, after 5
  seconds they start sprinting straight up toward row 0 ignoring the
  tunnel graph (they can tunnel through dirt themselves, classic
  behavior). If they reach sky they escape — round still clears but
  player gets the lower of the two point brackets (half score for
  that enemy).

## Round clear

- Kill all enemies → round complete, +1000 round bonus, progress to
  next round.
- Last enemy escapes upward → round complete, +500 bonus (penalty
  for letting it escape), progress to next round.
- Dig Dug killed (crushed by rock, touched by enemy, touched by
  Fygar flame) → lose a life. Reset round with same layout.
- Lives exhausted → game over modal.

## Controls

| Key                  | Action                   |
|----------------------|--------------------------|
| arrows / `hjkl`/WASD | Move (digs if dirt)      |
| `space` / `z`        | Pump (attack enemy)      |
| `p`                  | Pause                    |
| `r`                  | Retry current round      |
| `n`                  | Skip to next round (debug)|
| `?`                  | Help                     |
| `q`                  | Quit                     |

## Rounds bundled

- **Round 1** — 2 Pooka + 1 Fygar. Four horizontal tunnels, 2 rocks.
- **Round 2** — 2 Pooka + 2 Fygar. More rocks.
- **Round 3** — 3 Pooka + 2 Fygar. Narrower pre-dug space.
- **Round 4** — 2 Pooka + 3 Fygar. Heavy rock top band.

Progression wraps with increased enemy speed after round 4.

## Target layout

```
burrow-pop-tui/
├── dig_dug.py                 # entry: argparse → run(...)
├── pyproject.toml
├── Makefile
├── DECISIONS.md               # this file
├── burrow_pop_tui/
│   ├── __init__.py
│   ├── engine.py              # Game class, tick loop, enemy AI, rocks
│   ├── rounds.py              # round layouts
│   ├── tiles.py               # glyph/style tables + pump-phase glyphs
│   ├── app.py                 # DigDugApp, PlayfieldView, panels
│   ├── screens.py             # Help, Pause, GameOver modals
│   └── tui.tcss
└── tests/
    ├── __init__.py
    └── qa.py
```

## Why pure Python (no native engine)

- Dig Dug rules fit comfortably in ~400 LoC.
- A native port (Namco ROM) is IP-restricted and we have no reason
  to vendor one.
- Keeps `make venv && make run` the full install path.
- Undo isn't part of the game (it's real-time), so no perf pressure
  from state snapshots.
