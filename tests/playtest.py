"""Interactive playtest via Textual Pilot.

Boots DigDugApp on round 1, walks Dig Dug around, pumps a Pooka, toggles
pause, and quits. Saves a screenshot after the pump so we can eyeball
the inflated enemy + score flash. Run:

    python -m tests.playtest
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from burrow_pop_tui import engine as E
from burrow_pop_tui.app import DigDugApp

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)


async def _playtest() -> int:
    # Slow tick so pilot key presses are deterministic; we drive the
    # engine manually via app.game.tick() for the pump sequence.
    app = DigDugApp(round_number=1, tick_rate=1.0)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert app.game is not None, "game failed to load"
        g = app.game
        start_pos = g.dig_dug
        start_score = g.score

        # 1. Boot screenshot.
        app.save_screenshot(str(OUT / "playtest_01_boot.svg"))

        # 2. Dig a short tunnel down by sending direction keys; tick the
        # sim between each press so _pending_action is applied.
        for _ in range(3):
            await pilot.press("down")
            await pilot.pause()
            g.tick(app._pending_action)
            app._pending_action = E.ACT_NONE
        assert g.dig_dug != start_pos, "Dig Dug did not move"
        app.save_screenshot(str(OUT / "playtest_02_dug.svg"))

        # 3. Park Dig Dug next to a Pooka in a controlled sandbox.
        # Easier than navigating round 1: swap the game to a tight
        # layout and verify pump + pop + score delta from zero.
        from burrow_pop_tui.engine import Game, RoundDef
        layout = [
            "        ",
            " D P    ",
            "........",
        ]
        rd = RoundDef(number=1, title="pump-test",
                      width=8, height=3, layout=layout)
        app.game = Game.from_round(rd)
        g = app.game
        score_before = g.score
        # Step into the tunnel so we're adjacent, facing right.
        g.tick(E.ACT_RIGHT)
        # Four pumps to pop.
        for _ in range(4):
            g.tick(E.ACT_PUMP)
        assert not g.enemies, f"Pooka didn't pop (enemies={g.enemies})"
        assert g.score > score_before, "no score delta on pop"
        assert g.round_clear, "round_clear not set after last enemy popped"
        app._refresh_all()
        app.save_screenshot(str(OUT / "playtest_03_popped.svg"))

        # 4. Pause toggle via key.
        # reset to a fresh round first so round_clear doesn't block input
        app.game = Game.from_round(rd)
        await pilot.pause()
        await pilot.press("p")
        await pilot.pause()
        # Screen stack should now contain PauseScreen.
        from burrow_pop_tui.screens import PauseScreen
        assert any(isinstance(s, PauseScreen) for s in app.screen_stack), \
            "pause screen did not open"
        app.save_screenshot(str(OUT / "playtest_04_paused.svg"))
        await pilot.press("escape")
        await pilot.pause()

        # 5. Quit.
        await pilot.press("q")
        await pilot.pause()

    print("playtest: all steps OK — screenshots in tests/out/playtest_*.svg")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_playtest()))
