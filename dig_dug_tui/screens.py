"""Modal screens: Help, Pause, GameOver."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Static

if TYPE_CHECKING:
    from .app import DigDugApp


class HelpScreen(ModalScreen):
    BINDINGS = [
        Binding("escape", "app.pop_screen", "close"),
        Binding("question_mark", "app.pop_screen", "close"),
        Binding("q", "app.pop_screen", "close"),
    ]

    def compose(self) -> ComposeResult:
        t = Text()
        t.append("Dig Dug — Controls\n\n", style="bold rgb(255,220,80)")
        rows = [
            ("Move / dig",   "arrows · h j k l · w a s d"),
            ("Pump",         "space · z"),
            ("Pause",        "p"),
            ("Retry round",  "r"),
            ("Help",         "?"),
            ("Quit",         "q"),
        ]
        for k, v in rows:
            t.append(f"  {k:<14}", style="rgb(200,200,220)")
            t.append(f"{v}\n", style="bold rgb(255,255,255)")
        t.append("\nGlyphs\n", style="bold rgb(180,200,240)")
        t.append("  ► you     ◉ Pooka     ◈ Fygar\n", style="rgb(220,220,235)")
        t.append("  ● rock    ✦ fire      ▓ dirt\n", style="rgb(220,220,235)")
        t.append("\nPump to inflate enemies — 4 pumps pops them.\n",
                 style="rgb(200,200,220)")
        t.append("Drop rocks for bonus crush score (1000).\n",
                 style="rgb(200,200,220)")
        t.append("\nesc / ? to close",
                 style="rgb(150,150,170)")
        yield Vertical(Static(t), id="help-panel")


class PauseScreen(ModalScreen):
    BINDINGS = [
        Binding("p", "app.pop_screen", "resume"),
        Binding("escape", "app.pop_screen", "resume"),
    ]

    def compose(self) -> ComposeResult:
        t = Text()
        t.append("⏸  PAUSED\n\n", style="bold rgb(255,220,80)")
        t.append("press p or esc to resume", style="rgb(180,200,240)")
        yield Vertical(Static(t), id="pause-panel")


class GameOverScreen(ModalScreen):
    BINDINGS = [
        Binding("r", "restart", "restart"),
        Binding("q", "app.exit", "quit"),
        Binding("escape", "app.exit", "quit"),
    ]

    def __init__(self, score: int, round_num: int) -> None:
        super().__init__()
        self.score = score
        self.round_num = round_num

    def compose(self) -> ComposeResult:
        t = Text()
        t.append("✖  GAME OVER\n\n", style="bold rgb(255,100,80)")
        t.append(f"Final score: {self.score}\n", style="bold rgb(255,255,255)")
        t.append(f"Round reached: {self.round_num}\n\n",
                 style="rgb(220,220,220)")
        t.append("r restart · q quit",
                 style="rgb(180,200,240)")
        yield Vertical(Static(t), id="gameover-panel")

    def action_restart(self) -> None:
        from .app import DigDugApp
        app = cast(DigDugApp, self.app)
        app.pop_screen()
        app.action_restart_game()
