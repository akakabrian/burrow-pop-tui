"""Textual TUI for Dig Dug.

Widgets:
  * PlayfieldView — Strip-based renderer reading Game state per frame.
  * StatusPanel — score, lives, round, enemies remaining.
  * ControlsPanel — key legend.
  * RichLog — event log (pops, rock falls, round clears).
  * flash bar — single-line transient message.

The game ticks on a `set_interval(0.1, _tick)` loop (10 Hz). The player's
pressed-direction is latched; each tick we advance the sim with that
direction. Pump is a one-shot action (latched then cleared each tick).
"""

from __future__ import annotations

from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.geometry import Size
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import Footer, Header, RichLog, Static

from . import rl_hooks
from . import tiles
from . import engine as E
from .engine import (
    ACT_DOWN, ACT_LEFT, ACT_NONE, ACT_PUMP, ACT_RIGHT, ACT_UP,
    Enemy, Game, TickResult,
)
from .rounds import ROUNDS, round_by_number
from .screens import GameOverScreen, HelpScreen, PauseScreen


# Key → direction tuple. We use same mapping for arrows / hjkl / wasd.
_DIR_KEYS = {
    "up":    ACT_UP,
    "down":  ACT_DOWN,
    "left":  ACT_LEFT,
    "right": ACT_RIGHT,
    "k":     ACT_UP,
    "j":     ACT_DOWN,
    "h":     ACT_LEFT,
    "l":     ACT_RIGHT,
    "w":     ACT_UP,
    "s":     ACT_DOWN,
    "a":     ACT_LEFT,
    "d":     ACT_RIGHT,
}


class PlayfieldView(Widget):
    """Render the current Game state. The board is typically 32×20 —
    fits comfortably; no viewport cropping needed."""

    DEFAULT_CSS = ""

    def __init__(self, app_ref: "DigDugApp", **kw) -> None:
        super().__init__(**kw)
        self._app = app_ref

    def get_content_width(self, container: Size, viewport: Size) -> int:
        g = self._app.game
        return max((g.width if g else 32) + 2, 10)

    def get_content_height(
        self, container: Size, viewport: Size, width: int
    ) -> int:
        g = self._app.game
        return max((g.height if g else 20) + 2, 10)

    # --- core render path -------------------------------------

    def render_line(self, y: int) -> Strip:
        g = self._app.game
        if g is None:
            return Strip.blank(self.size.width)

        widget_w = self.size.width
        widget_h = self.size.height
        pad_x = max(0, (widget_w - g.width) // 2)
        pad_y = max(0, (widget_h - g.height) // 2)

        board_y = y - pad_y
        if board_y < 0 or board_y >= g.height:
            return Strip.blank(widget_w, tiles.S_TUNNEL)

        segments: list[Segment] = []
        if pad_x > 0:
            segments.append(Segment(" " * pad_x, tiles.S_TUNNEL))

        row_segs: list[Segment] = []
        for x in range(g.width):
            glyph, style = _cell_glyph(g, x, board_y)
            row_segs.append(Segment(glyph, style))
        segments.extend(_rle(row_segs))

        used = pad_x + g.width
        if used < widget_w:
            segments.append(Segment(" " * (widget_w - used), tiles.S_TUNNEL))
        return Strip(segments)


def _cell_glyph(g: Game, x: int, y: int) -> tuple[str, Style]:
    """Compose terrain + entity layers. Entity (Dig Dug / enemy / fire)
    wins over terrain."""
    # Player on top.
    if g.dig_dug == (x, y) and g.alive:
        return tiles.dig_dug_glyph(g.dig_dug_facing), tiles.S_DIG_DUG

    # Enemy on top of terrain.
    e = g.enemy_at(x, y)
    if e is not None:
        return tiles.enemy_glyph(e), tiles.enemy_style(e, x)

    # Fire on top of terrain.
    for f in g.fires:
        if (f.x, f.y) == (x, y):
            dist = 1 if f.ticks >= E.FIRE_LIFETIME - 1 else 2
            glyph, style = tiles.fire_glyph_and_style(dist)
            return glyph, style

    # Terrain.
    t = g.grid[y][x]
    if t == E.ROCK:
        r = g.rock_at(x, y)
        state = r.state if r else "idle"
        return "●", tiles.rock_style(state)
    if t == E.SKY:
        return " ", tiles.S_SKY
    if t == E.TUNNEL:
        return "·", tiles.S_TUNNEL
    # DIRT
    return tiles.dirt_glyph(x, y), tiles.dirt_style(x, y, g.height)


def _rle(segs: list[Segment]) -> list[Segment]:
    if not segs:
        return segs
    out = [segs[0]]
    for s in segs[1:]:
        last = out[-1]
        if s.style == last.style:
            out[-1] = Segment(last.text + s.text, last.style)
        else:
            out.append(s)
    return out


# --- side panels ----------------------------------------------------

class StatusPanel(Static):
    def __init__(self, app_ref: "DigDugApp") -> None:
        super().__init__("", id="status")
        self._app = app_ref
        self._last: tuple | None = None

    def refresh_panel(self) -> None:
        a = self._app
        g = a.game
        if g is None:
            return
        alive_enemies = g.active_enemies()
        pooka = sum(1 for e in alive_enemies if e.kind == "pooka")
        fygar = sum(1 for e in alive_enemies if e.kind == "fygar")
        snap = (g.score, g.lives, g.round_number, pooka, fygar,
                g.alive, g.round_clear, g.game_over)
        if snap == self._last:
            return
        self._last = snap
        t = Text()
        t.append("DIG  DUG\n", style="bold rgb(255,220,80)")
        t.append(f"Score   ", style="rgb(150,150,170)")
        t.append(f"{g.score:>6}\n", style="bold rgb(230,230,240)")
        t.append(f"Lives   ", style="rgb(150,150,170)")
        t.append(f"{'►' * g.lives}{' ·' * (3 - g.lives)}\n",
                 style="bold rgb(255,255,255)")
        t.append(f"Round   ", style="rgb(150,150,170)")
        t.append(f"{g.round_number}\n\n",
                 style="bold rgb(230,230,240)")
        t.append("Pooka   ", style="rgb(150,150,170)")
        t.append(f"{pooka}  ", style="bold rgb(255,120,80)")
        t.append("◉\n", style="bold rgb(255,120,80)")
        t.append("Fygar   ", style="rgb(150,150,170)")
        t.append(f"{fygar}  ", style="bold rgb(120,230,90)")
        t.append("◈", style="bold rgb(120,230,90)")
        if g.round_clear:
            t.append("\n\n★ ROUND CLEAR", style="bold rgb(255,220,80)")
        elif g.game_over:
            t.append("\n\n✖ GAME OVER", style="bold rgb(255,100,80)")
        elif not g.alive:
            t.append("\n\n— lost a life —", style="bold rgb(255,160,80)")
        self.update(t)


class ControlsPanel(Static):
    def __init__(self) -> None:
        t = Text()
        t.append("Controls\n", style="bold rgb(180,200,240)")
        rows = [
            ("arrows / hjkl", "move / dig"),
            ("space / z", "pump"),
            ("p", "pause"),
            ("r", "retry"),
            ("?", "help"),
            ("q", "quit"),
        ]
        for k, desc in rows:
            t.append(f"  {k:<14}", style="bold rgb(255,220,80)")
            t.append(f"{desc}\n", style="rgb(200,200,215)")
        super().__init__(t, id="controls")


# --- app ------------------------------------------------------------

class DigDugApp(App):
    CSS_PATH = "tui.tcss"
    TITLE = "Dig Dug TUI"
    SUB_TITLE = ""

    BINDINGS = [
        # Movement (priority so siblings can't steal arrows).
        *[Binding(k, f"set_dir('{k}')", show=False, priority=True)
          for k in _DIR_KEYS],
        Binding("space", "pump", "pump", priority=True),
        Binding("z", "pump", "pump", priority=True),
        Binding("p", "pause", "pause"),
        Binding("r", "retry", "retry"),
        Binding("question_mark", "help", "help"),
        Binding("q", "quit", "quit"),
    ]

    def __init__(self, round_number: int = 1,
                 tick_rate: float = 0.12) -> None:
        super().__init__()
        self._tick_rate = tick_rate
        self._start_round = round_number
        self.game: Game | None = None
        # Latched direction: cleared each tick so you re-press to keep
        # moving. Feels more like classic Dig Dug where a tap gives you
        # one cell.
        self._pending_action: int = ACT_NONE
        # Widgets.
        self.playfield: PlayfieldView | None = None
        self.status_panel: StatusPanel | None = None
        self.flash_bar: Static | None = None
        self.message_log: RichLog | None = None

    # --- compose ---------------------------------------------

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        self.playfield = PlayfieldView(self, id="playfield")
        self.status_panel = StatusPanel(self)
        self.flash_bar = Static("", id="flash")
        self.message_log = RichLog(id="log", max_lines=500, wrap=True, markup=True)
        with Vertical(id="left"):
            yield self.playfield
            yield self.flash_bar
        with Vertical(id="right"):
            yield self.status_panel
            yield ControlsPanel()
            yield self.message_log
        yield Footer()

    def on_mount(self) -> None:
        self._load_round(self._start_round)
        self.set_interval(self._tick_rate, self._on_tick)

    # --- state management ------------------------------------

    def _load_round(self, round_number: int) -> None:
        rd = round_by_number(round_number)
        # Preserve score/lives if we already have a game going.
        prev_score = self.game.score if self.game else 0
        prev_lives = self.game.lives if self.game else 3
        self.game = Game.from_round(rd, score=prev_score, lives=prev_lives)
        self._pending_action = ACT_NONE
        self.sub_title = f"Round {round_number} — {rd.title}"
        self._refresh_all()
        if self.message_log:
            self.message_log.write(
                f"[bold rgb(180,200,240)]▶ Round {round_number}[/] — "
                f"{rd.title} "
                f"([rgb(255,120,80)]{sum(1 for e in self.game.enemies if e.kind == 'pooka')} Pooka[/], "
                f"[rgb(120,230,90)]{sum(1 for e in self.game.enemies if e.kind == 'fygar')} Fygar[/])"
            )

    def _flash(self, msg: str) -> None:
        if self.flash_bar:
            self.flash_bar.update(msg)

    def _refresh_all(self) -> None:
        if self.playfield:
            self.playfield.refresh()
        if self.status_panel:
            self.status_panel.refresh_panel()

    # --- tick loop -------------------------------------------

    def _on_tick(self) -> None:
        g = self.game
        if g is None or g.game_over or g.round_clear:
            return
        if not g.alive:
            # Death → lose a life, then retry or game-over.
            g.lives -= 1
            if g.lives <= 0:
                g.game_over = True
                if self.message_log:
                    self.message_log.write(
                        f"[bold rgb(255,100,80)]✖ game over[/] — "
                        f"final score {g.score}"
                    )
                self._refresh_all()
                self.push_screen(GameOverScreen(g.score, g.round_number))
                return
            if self.message_log:
                self.message_log.write(
                    f"[rgb(255,160,80)]– lost a life (lives: {g.lives})[/]"
                )
            g.reset_round()
            self._refresh_all()
            return

        action = self._pending_action
        self._pending_action = ACT_NONE
        result: TickResult = g.tick(action)
        self._on_tick_events(result)
        self._refresh_all()

        if g.round_clear:
            if self.message_log:
                self.message_log.write(
                    f"[bold rgb(255,220,80)]★ round {g.round_number} clear[/] — "
                    f"score {g.score}"
                )
            # Queue a level advance.
            self.set_timer(1.2, self._advance_round)

    def _on_tick_events(self, r: TickResult) -> None:
        if r.popped:
            self._flash(f"pop! +{r.score_delta}")
            if self.message_log:
                self.message_log.write(
                    f"[rgb(255,220,120)]pop[/] +{r.score_delta}"
                )
        elif r.crushed:
            if self.message_log:
                self.message_log.write(
                    f"[bold rgb(255,180,120)]crush ×{r.crushed}[/] +{1000 * r.crushed}"
                )
            self._flash(f"crush ×{r.crushed}!")
        elif r.escaped:
            if self.message_log:
                self.message_log.write(
                    f"[rgb(180,180,220)]enemy escaped[/]"
                )
        elif r.score_delta:
            self._flash(f"+{r.score_delta}")

    def _advance_round(self) -> None:
        g = self.game
        if g is None:
            return
        self._load_round(g.round_number + 1)

    # --- actions ---------------------------------------------

    def action_set_dir(self, key: str) -> None:
        act = _DIR_KEYS.get(key, ACT_NONE)
        # Overwrite — if user mashes keys, last one wins for the next tick.
        self._pending_action = act

    def action_pump(self) -> None:
        self._pending_action = ACT_PUMP

    def action_pause(self) -> None:
        self.push_screen(PauseScreen())

    def action_retry(self) -> None:
        if self.game is None:
            return
        self.game.reset_round()
        self._pending_action = ACT_NONE
        self._refresh_all()
        if self.message_log:
            self.message_log.write("[rgb(220,180,90)]↺ retry[/]")

    def action_help(self) -> None:
        self.push_screen(HelpScreen())

    def action_restart_game(self) -> None:
        """From the GameOver modal — wipe state and start fresh at round 1."""
        self.game = None
        self._load_round(1)
        assert self.game is not None
        # _load_round carried score/lives from the prior game; reset.
        self.game.score = 0
        self.game.lives = 3
        self.game.game_over = False
        self._refresh_all()


    # --- RL exposure (side-effect-free) -------------------------------

    def game_state_vector(self):
        return rl_hooks.state_vector(self.game)

    def game_reward(self, prev_score: int, prev_alive: bool) -> float:
        return rl_hooks.compute_reward(prev_score, prev_alive, self.game)

    def is_terminal(self) -> bool:
        return rl_hooks.is_terminal(self.game)

    def reset_game(self) -> None:
        if self.game is not None:
            self.game.reset_round()
            self.game.game_over = False
            self.game.round_clear = False
            self._pending_action = ACT_NONE


def run(round_number: int = 1, tick_rate: float = 0.12) -> None:
    DigDugApp(round_number=round_number, tick_rate=tick_rate).run()
