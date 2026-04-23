"""Pure-Python Dig Dug engine (clean-room reimpl).

Grid is `grid[y][x]` — y is the ROW going DOWN, x the column. Tiles are
single ASCII chars (see the tile-code table in DECISIONS.md).

Semantics:
  * One `tick(action)` call advances the whole world one simulation
    step. Dig Dug's action is applied first (movement, which also digs
    dirt; or pump which bumps any latched enemy inflation); then rocks
    progress (wobble → fall → crumble); then enemies move (every 3rd
    tick by default); then Fygar fires; then fire breath ticks; then
    kill/collision checks.

All numeric timing constants are module-level so a round definition
can tweak them per-round (not used yet — wired for future rounds).
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

# --- tile codes -----------------------------------------------------
DIRT = "."
TUNNEL = " "
ROCK = "#"
SKY = "@"    # row 0; cosmetic, behaves like TUNNEL for movement

# Dirt (and sky) cells where Dig Dug walks through but doesn't have to
# dig. TUNNEL and SKY are "already open".
PASSABLE_NO_DIG = frozenset({TUNNEL, SKY})
# Cells an enemy can traverse without ghosting (plus SKY for the
# "desperate escape" run).
ENEMY_WALKABLE = frozenset({TUNNEL, SKY})
# What counts as support under a rock.
ROCK_SUPPORT = frozenset({DIRT, ROCK})

# Actions
ACT_NONE = 0
ACT_LEFT = 1
ACT_RIGHT = 2
ACT_UP = 3
ACT_DOWN = 4
ACT_PUMP = 5

ACTIONS = {ACT_NONE, ACT_LEFT, ACT_RIGHT, ACT_UP, ACT_DOWN, ACT_PUMP}

_DIR_OF_ACTION = {
    ACT_LEFT: (-1, 0),
    ACT_RIGHT: (1, 0),
    ACT_UP: (0, -1),
    ACT_DOWN: (0, 1),
}

# Facing is a 2-tuple dx/dy. Default: facing right.
FACE_LEFT = (-1, 0)
FACE_RIGHT = (1, 0)
FACE_UP = (0, -1)
FACE_DOWN = (0, 1)


# --- timing / balance ----------------------------------------------
ROCK_WOBBLE_TICKS = 3        # telegraph before a rock falls
ENEMY_MOVE_EVERY = 3         # enemy moves every Nth tick
PLAYER_MOVE_EVERY = 2        # player actions apply every Nth tick (real-time cap)
GHOST_MIN_STUCK = 6          # ticks stuck before an enemy ghosts
GHOST_MAX_TICKS = 40
FYGAR_FIRE_COOLDOWN = 8      # ticks between fire breaths
FIRE_LIFETIME = 3
FIRE_REACH = 2
PUMP_DEFLATE_IDLE = 3        # no pump for N ticks → inflation drops by 1
DESPERATE_AFTER = 150        # ticks between "last enemy" and escape mode
PUMP_POP_THRESHOLD = 4       # ≥4 = popped


# --- entities -------------------------------------------------------

@dataclass
class Enemy:
    x: int
    y: int
    kind: str                 # "pooka" | "fygar"
    facing: tuple[int, int] = FACE_RIGHT
    inflation: int = 0        # 0..4; ≥PUMP_POP_THRESHOLD = popped
    last_pump_tick: int = -1000
    stuck_ticks: int = 0
    ghost_ticks: int = 0      # >0 → in ghost mode for this many more ticks
    fire_cooldown: int = 0    # fygar only
    escape_mode: bool = False # "desperate" final-enemy state

    @property
    def is_pumped_still(self) -> bool:
        """Inflated enemies stand still (classic Dig Dug stun)."""
        return self.inflation > 0

    @property
    def is_ghost(self) -> bool:
        return self.ghost_ticks > 0


@dataclass
class Rock:
    x: int
    y: int
    state: str = "idle"   # "idle" | "wobble" | "falling" | "crumbling"
    wobble_left: int = 0
    fallen_distance: int = 0  # how many cells we've fallen
    crushed: int = 0          # enemies killed by this rock mid-fall


@dataclass
class Fire:
    """Transient Fygar fire-breath cell."""
    x: int
    y: int
    ticks: int


@dataclass
class TickResult:
    moved: bool = False
    dead: bool = False
    won: bool = False
    score_delta: int = 0
    popped: int = 0
    crushed: int = 0
    escaped: int = 0
    reason: str = ""


# --- round definition ----------------------------------------------

@dataclass
class RoundDef:
    """Round layout specification — no engine state."""
    number: int
    title: str
    width: int
    height: int
    # grid: list of strings (rows). Chars: '.' dirt, ' ' tunnel, '#' rock,
    # '@' sky, 'D' Dig Dug spawn, 'P' pooka spawn, 'F' fygar spawn.
    layout: list[str]


# --- game ----------------------------------------------------------

@dataclass
class Game:
    grid: list[list[str]]
    width: int
    height: int
    dig_dug: tuple[int, int]
    dig_dug_facing: tuple[int, int] = FACE_RIGHT
    enemies: list[Enemy] = field(default_factory=list)
    rocks: list[Rock] = field(default_factory=list)
    fires: list[Fire] = field(default_factory=list)
    # "latched" = index of enemy currently being pumped; -1 if none.
    latched_enemy: int = -1
    tick_count: int = 0
    # Counters
    score: int = 0
    round_number: int = 1
    lives: int = 3
    # Status flags
    alive: bool = True
    round_clear: bool = False
    game_over: bool = False
    last_enemy_since: int = -1  # tick at which only one enemy remained
    # If True, "no enemies" triggers round_clear. Disabled for
    # engine-unit tests that spawn enemyless sandboxes.
    _had_enemies_at_start: bool = True
    # Snapshots for round reset.
    _initial_layout: list[str] = field(default_factory=list)
    _initial_round: RoundDef | None = None

    # ---- construction -------------------------------------------

    @classmethod
    def from_round(cls, rd: RoundDef, *, score: int = 0, lives: int = 3) -> "Game":
        g: list[list[str]] = []
        dig_dug: tuple[int, int] | None = None
        enemies: list[Enemy] = []
        rocks: list[Rock] = []
        # Pad layout to width.
        rows = [r.ljust(rd.width, ".") for r in rd.layout]
        rows = rows[: rd.height]
        while len(rows) < rd.height:
            rows.append("." * rd.width)

        for y, row in enumerate(rows):
            grow: list[str] = []
            for x, ch in enumerate(row):
                if ch == "D":
                    dig_dug = (x, y)
                    grow.append(TUNNEL)
                elif ch == "P":
                    enemies.append(Enemy(x=x, y=y, kind="pooka"))
                    grow.append(TUNNEL)
                elif ch == "F":
                    enemies.append(Enemy(x=x, y=y, kind="fygar",
                                         facing=FACE_LEFT))
                    grow.append(TUNNEL)
                elif ch == "#":
                    rocks.append(Rock(x=x, y=y))
                    grow.append(ROCK)
                elif ch == " ":
                    grow.append(TUNNEL)
                elif ch == "@":
                    grow.append(SKY)
                elif ch == ".":
                    grow.append(DIRT)
                else:
                    # Unknown glyph → treat as dirt (soft fallback).
                    grow.append(DIRT)
            g.append(grow)

        if dig_dug is None:
            raise ValueError(f"round {rd.number} has no Dig Dug spawn (D)")

        game = cls(
            grid=g, width=rd.width, height=rd.height,
            dig_dug=dig_dug, enemies=enemies, rocks=rocks,
            round_number=rd.number, score=score, lives=lives,
            _had_enemies_at_start=bool(enemies),
        )
        game._initial_layout = list(rd.layout)
        game._initial_round = rd
        return game

    def reset_round(self) -> None:
        """Reset entities, dirt, rocks to the round's starting state.
        Keeps score and lives."""
        if self._initial_round is None:
            return
        fresh = Game.from_round(self._initial_round,
                                score=self.score, lives=self.lives)
        self.grid = fresh.grid
        self.dig_dug = fresh.dig_dug
        self.dig_dug_facing = fresh.dig_dug_facing
        self.enemies = fresh.enemies
        self.rocks = fresh.rocks
        self.fires = []
        self.latched_enemy = -1
        self.tick_count = 0
        self.alive = True
        self.round_clear = False
        self.last_enemy_since = -1

    # ---- queries ------------------------------------------------

    def cell(self, x: int, y: int) -> str:
        if 0 <= x < self.width and 0 <= y < self.height:
            return self.grid[y][x]
        # Outside → treated as DIRT (unwalkable boundary).
        return DIRT

    def enemy_at(self, x: int, y: int) -> Enemy | None:
        for e in self.enemies:
            if e.x == x and e.y == y:
                return e
        return None

    def rock_at(self, x: int, y: int) -> Rock | None:
        for r in self.rocks:
            if r.x == x and r.y == y:
                return r
        return None

    def active_enemies(self) -> list[Enemy]:
        return [e for e in self.enemies if e.inflation < PUMP_POP_THRESHOLD]

    # ---- tick ---------------------------------------------------

    def tick(self, action: int = ACT_NONE) -> TickResult:
        """Advance the game one logical tick."""
        if self.game_over or not self.alive or self.round_clear:
            return TickResult(reason="halted")
        if action not in ACTIONS:
            raise ValueError(f"bad action: {action!r}")

        res = TickResult()

        # --- 1. Player action -----------------------------------
        if action == ACT_PUMP:
            res.score_delta += self._do_pump()
        elif action in _DIR_OF_ACTION:
            self._do_move(action, res)
        # ACT_NONE → nothing.

        # --- 2. Pump deflation ----------------------------------
        # Any latched enemy we haven't pumped recently deflates.
        self._tick_deflation()

        # --- 3. Rocks -------------------------------------------
        res.crushed += self._tick_rocks(res)

        if not self.alive:
            res.dead = True
            return res

        # --- 4. Enemies (every Nth tick, offset so tick 0 is player's) -
        if self.tick_count > 0 and self.tick_count % ENEMY_MOVE_EVERY == 0:
            self._tick_enemies(res)

        # --- 5. Fire breath -------------------------------------
        self._tick_fires(res)

        if not self.alive:
            res.dead = True
            return res

        # --- 6. Kill checks -------------------------------------
        self._tick_collisions(res)

        # --- 7. Win / state check -------------------------------
        self._tick_game_state(res)

        self.tick_count += 1
        return res

    # ---- player ------------------------------------------------

    def _do_move(self, action: int, res: TickResult) -> None:
        dx, dy = _DIR_OF_ACTION[action]
        x, y = self.dig_dug
        self.dig_dug_facing = (dx, dy)
        nx, ny = x + dx, y + dy
        if not (0 <= nx < self.width and 0 <= ny < self.height):
            return
        t = self.grid[ny][nx]
        if t == ROCK:
            return  # can't walk into a rock
        # Dirt: dig it (turn to TUNNEL), then move.
        if t == DIRT:
            self.grid[ny][nx] = TUNNEL
            self._check_rock_support(nx, ny)
        # TUNNEL / SKY: just move.
        self.dig_dug = (nx, ny)
        res.moved = True
        # Moving breaks latched pump if we stepped away from the enemy.
        self._maybe_unlatch()

    def _check_rock_support(self, dug_x: int, dug_y: int) -> None:
        """When a tile becomes TUNNEL, any rock directly ABOVE it should
        start wobbling (telegraph before falling)."""
        above_y = dug_y - 1
        if above_y < 0:
            return
        r = self.rock_at(dug_x, above_y)
        if r is None:
            return
        if r.state == "idle":
            r.state = "wobble"
            r.wobble_left = ROCK_WOBBLE_TICKS

    def _do_pump(self) -> int:
        """Pump the enemy in front of Dig Dug (if any). Returns score
        delta (non-zero only on a pop)."""
        dx, dy = self.dig_dug_facing
        px, py = self.dig_dug
        tx, ty = px + dx, py + dy
        target = self.enemy_at(tx, ty)
        if target is None:
            # Try pumping the enemy two cells away if the first cell is
            # tunnel (harpoon reach). Classic Dig Dug pump has a short
            # harpoon; we allow 2-cell reach along the facing axis.
            if 0 <= tx < self.width and 0 <= ty < self.height \
                    and self.grid[ty][tx] in PASSABLE_NO_DIG:
                tx2, ty2 = tx + dx, ty + dy
                target = self.enemy_at(tx2, ty2)
        if target is None:
            # No target to latch; but a harmless pump.
            self.latched_enemy = -1
            return 0
        # Ghost-mode enemies can't be pumped.
        if target.is_ghost:
            return 0
        idx = self.enemies.index(target)
        self.latched_enemy = idx
        target.inflation += 1
        target.last_pump_tick = self.tick_count
        if target.inflation >= PUMP_POP_THRESHOLD:
            return self._pop_enemy(target)
        return 0

    def _pop_enemy(self, e: Enemy) -> int:
        """Score + remove a popped enemy. Returns score delta."""
        band_score = _band_score(e.y, self.height)
        bonus = 2 if e.kind == "fygar" and e.facing in (FACE_LEFT, FACE_RIGHT) \
                else 1
        delta = band_score * bonus
        self.score += delta
        if e in self.enemies:
            self.enemies.remove(e)
        self.latched_enemy = -1
        return delta

    def _maybe_unlatch(self) -> None:
        if self.latched_enemy < 0:
            return
        if self.latched_enemy >= len(self.enemies):
            self.latched_enemy = -1
            return
        e = self.enemies[self.latched_enemy]
        dx, dy = self.dig_dug_facing
        px, py = self.dig_dug
        # Still adjacent along facing axis?
        if (e.x - px, e.y - py) not in ((dx, dy), (dx * 2, dy * 2)):
            self.latched_enemy = -1

    def _tick_deflation(self) -> None:
        for e in self.enemies:
            if e.inflation > 0 and self.tick_count - e.last_pump_tick >= PUMP_DEFLATE_IDLE:
                e.inflation -= 1
                e.last_pump_tick = self.tick_count

    # ---- rocks -------------------------------------------------

    def _tick_rocks(self, res: TickResult) -> int:
        """Advance all rock states. Returns total crushed-enemy count."""
        crushed = 0
        dead_rocks: list[Rock] = []
        # Sort by y descending so lower rocks resolve first (independent
        # falls with no chain interaction is fine either way).
        for r in sorted(self.rocks, key=lambda r: -r.y):
            if r.state == "idle":
                # Detect if support vanished (e.g. another rock fell
                # away during this tick's chain).
                if self._rock_should_wobble(r):
                    r.state = "wobble"
                    r.wobble_left = ROCK_WOBBLE_TICKS
                continue
            if r.state == "wobble":
                r.wobble_left -= 1
                if r.wobble_left <= 0:
                    # Check if the cell below is *still* empty. If the
                    # player backfilled... (they can't; but if an enemy
                    # is in the cell we just fall onto them anyway).
                    if r.y + 1 >= self.height:
                        r.state = "crumbling"
                    else:
                        below = self.grid[r.y + 1][r.x]
                        if below in (DIRT, ROCK):
                            # The dig got filled (shouldn't in our
                            # rules) — go back to idle.
                            r.state = "idle"
                        else:
                            r.state = "falling"
                continue
            if r.state == "falling":
                ny = r.y + 1
                # Check collisions / landing.
                if ny >= self.height:
                    # Hit floor: crumble in place.
                    self.grid[r.y][r.x] = TUNNEL
                    r.state = "crumbling"
                    if r.fallen_distance >= 1:
                        self.score += 100
                    dead_rocks.append(r)
                    continue
                target = self.grid[ny][r.x]
                if target in (DIRT, ROCK):
                    # Landed on solid. Crumble.
                    self.grid[r.y][r.x] = TUNNEL
                    r.state = "crumbling"
                    # Score bonus per crushed.
                    if r.crushed:
                        self.score += 1000 * r.crushed
                        res.crushed += r.crushed
                    dead_rocks.append(r)
                    continue
                # Kill player?
                if self.dig_dug == (r.x, ny):
                    self.alive = False
                # Crush enemy in target cell?
                victim = self.enemy_at(r.x, ny)
                if victim is not None:
                    r.crushed += 1
                    crushed += 1
                    # Remove enemy (ghost or not — rocks kill ghosts too).
                    self.enemies.remove(victim)
                    if self.latched_enemy >= len(self.enemies):
                        self.latched_enemy = -1
                # Move the rock one cell down.
                self.grid[r.y][r.x] = TUNNEL
                r.y = ny
                r.fallen_distance += 1
                self.grid[ny][r.x] = ROCK
                continue
        # Remove crumbled rocks.
        for r in dead_rocks:
            if r in self.rocks:
                self.rocks.remove(r)
        return crushed

    def _rock_should_wobble(self, r: Rock) -> bool:
        if r.y + 1 >= self.height:
            return False
        below = self.grid[r.y + 1][r.x]
        return below not in ROCK_SUPPORT

    # ---- enemies -----------------------------------------------

    def _tick_enemies(self, res: TickResult) -> None:
        # Track "only one enemy left" state.
        alive = [e for e in self.enemies if e.inflation < PUMP_POP_THRESHOLD]
        if len(alive) == 1:
            if self.last_enemy_since < 0:
                self.last_enemy_since = self.tick_count
        else:
            self.last_enemy_since = -1

        for e in list(self.enemies):
            # Skip if just popped this tick (removed from self.enemies
            # already in _pop_enemy).
            if e not in self.enemies:
                continue
            if e.is_pumped_still:
                continue  # inflated → stunned
            # Fygar fire cooldown decays whether moving or not.
            if e.fire_cooldown > 0:
                e.fire_cooldown -= 1
            # Desperate escape?
            if len(alive) == 1 and e in alive and self.last_enemy_since >= 0 \
                    and self.tick_count - self.last_enemy_since > DESPERATE_AFTER:
                e.escape_mode = True
            # Ghost mode?
            if e.ghost_ticks > 0:
                self._step_ghost(e)
                e.ghost_ticks -= 1
                if e.ghost_ticks == 0 and self.grid[e.y][e.x] in PASSABLE_NO_DIG:
                    e.stuck_ticks = 0
                continue
            # Escape → try to move up, digging through dirt.
            if e.escape_mode:
                self._step_escape(e, res)
                continue
            # Normal chase.
            moved = self._step_chase(e)
            if moved:
                e.stuck_ticks = 0
            else:
                e.stuck_ticks += 1
                if e.stuck_ticks >= GHOST_MIN_STUCK:
                    e.ghost_ticks = GHOST_MAX_TICKS
            # Fygar fire attempt.
            if e.kind == "fygar" and e.fire_cooldown == 0:
                if self._try_fire(e):
                    e.fire_cooldown = FYGAR_FIRE_COOLDOWN

    def _step_chase(self, e: Enemy) -> bool:
        """Move the enemy one tile along the BFS path to the player.
        Only traverses TUNNEL/SKY cells. Returns True if it moved."""
        path = self._bfs_tunnel(e.x, e.y, self.dig_dug)
        if not path:
            return False
        nx, ny = path[0]
        # Don't collide with another enemy.
        if self.enemy_at(nx, ny) is not None:
            return False
        # Don't walk onto a rock.
        if self.grid[ny][nx] == ROCK:
            return False
        dx = nx - e.x
        dy = ny - e.y
        if (dx, dy) in (FACE_LEFT, FACE_RIGHT, FACE_UP, FACE_DOWN):
            e.facing = (dx, dy)
        e.x, e.y = nx, ny
        return True

    def _step_ghost(self, e: Enemy) -> None:
        """Ghost-mode: one step (Chebyshev) toward player ignoring
        terrain (can pass through dirt)."""
        tx, ty = self.dig_dug
        dx = (1 if tx > e.x else -1) if tx != e.x else 0
        dy = (1 if ty > e.y else -1) if ty != e.y else 0
        nx, ny = e.x + dx, e.y + dy
        if not (0 <= nx < self.width and 0 <= ny < self.height):
            return
        if self.grid[ny][nx] == ROCK:
            return
        if self.enemy_at(nx, ny) is not None:
            return
        if (dx, dy) in (FACE_LEFT, FACE_RIGHT, FACE_UP, FACE_DOWN):
            e.facing = (dx, dy)
        e.x, e.y = nx, ny

    def _step_escape(self, e: Enemy, res: TickResult) -> None:
        """Desperate escape: head upward, tunneling through dirt."""
        ny = e.y - 1
        if ny < 0:
            # Reached sky — escape!
            self.enemies.remove(e)
            res.escaped += 1
            self.score += _band_score(e.y, self.height) // 2
            return
        if self.grid[ny][e.x] == ROCK:
            return
        if self.enemy_at(e.x, ny) is not None:
            return
        # Dig if dirt.
        if self.grid[ny][e.x] == DIRT:
            self.grid[ny][e.x] = TUNNEL
            self._check_rock_support(e.x, ny)
        e.y = ny
        e.facing = FACE_UP

    def _bfs_tunnel(self, sx: int, sy: int,
                    target: tuple[int, int],
                    max_nodes: int = 400) -> list[tuple[int, int]]:
        """Return a list of tiles from (sx,sy) excluded to target
        inclusive. Only traverses tunnel/sky cells. Empty list if
        unreachable."""
        if (sx, sy) == target:
            return []
        seen: dict[tuple[int, int], tuple[int, int] | None] = {(sx, sy): None}
        q: deque[tuple[int, int]] = deque([(sx, sy)])
        nodes = 0
        found = False
        while q and nodes < max_nodes:
            nodes += 1
            x, y = q.popleft()
            if (x, y) == target:
                found = True
                break
            for dx, dy in (FACE_LEFT, FACE_RIGHT, FACE_UP, FACE_DOWN):
                nx, ny = x + dx, y + dy
                if not (0 <= nx < self.width and 0 <= ny < self.height):
                    continue
                if (nx, ny) in seen:
                    continue
                # Enemies walk only through tunnels/sky; cannot traverse
                # dirt or rocks.
                if self.grid[ny][nx] not in ENEMY_WALKABLE:
                    continue
                seen[(nx, ny)] = (x, y)
                q.append((nx, ny))
        if not found:
            return []
        # Reconstruct path target → start.
        path: list[tuple[int, int]] = []
        cur: tuple[int, int] | None = target
        while cur is not None and cur != (sx, sy):
            path.append(cur)
            cur = seen.get(cur)
        path.reverse()
        return path

    # ---- fire --------------------------------------------------

    def _try_fire(self, e: Enemy) -> bool:
        """Fygar fires horizontally toward the player if they share a
        row and the run of tunnel is clear. Returns True if fired."""
        if e.kind != "fygar":
            return False
        if e.y != self.dig_dug[1]:
            return False
        dx = 1 if self.dig_dug[0] > e.x else -1
        dist = abs(self.dig_dug[0] - e.x)
        if dist > FIRE_REACH + 1:
            return False
        # Clear path? All cells between must be TUNNEL/SKY.
        for step in range(1, dist + 1):
            cx = e.x + dx * step
            if self.grid[e.y][cx] not in PASSABLE_NO_DIG:
                return False
        e.facing = (dx, 0)
        for step in range(1, min(FIRE_REACH, dist) + 1):
            cx = e.x + dx * step
            self.fires.append(Fire(x=cx, y=e.y, ticks=FIRE_LIFETIME))
        return True

    def _tick_fires(self, res: TickResult) -> None:
        surviving: list[Fire] = []
        for f in self.fires:
            f.ticks -= 1
            if f.ticks <= 0:
                continue
            surviving.append(f)
        self.fires = surviving

    # ---- collisions --------------------------------------------

    def _tick_collisions(self, res: TickResult) -> None:
        if not self.alive:
            return
        px, py = self.dig_dug
        # Enemy on player?
        for e in self.enemies:
            if (e.x, e.y) == (px, py):
                # Only lethal if not inflated.
                if e.inflation == 0:
                    self.alive = False
                    res.dead = True
                    return
        # Fire on player?
        for f in self.fires:
            if (f.x, f.y) == (px, py):
                self.alive = False
                res.dead = True
                return

    def _tick_game_state(self, res: TickResult) -> None:
        if not self._had_enemies_at_start:
            return  # engine-unit sandbox; no clear
        alive_enemies = [e for e in self.enemies
                         if e.inflation < PUMP_POP_THRESHOLD]
        if not alive_enemies:
            # Round clear!
            self.round_clear = True
            self.score += 1000
            res.won = True
            return


# --- helpers -------------------------------------------------------

def _band_score(y: int, height: int) -> int:
    """Score multiplier by depth band. Row 0 (sky) = band 0.
    Bands are quartile-split of playable rows."""
    if height <= 1:
        return 100
    # Map y in [1, height-1] to band in [0..3]
    # So row 1 = band 0, up to row (height-1) = band 3.
    play_h = max(1, height - 1)
    bucket = min(3, max(0, ((y - 1) * 4) // play_h))
    return [100, 200, 300, 400][bucket]
