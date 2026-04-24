# DOGFOOD — dig-dug

_Session: 2026-04-23T14:35:44, driver: pty, duration: 1.5 min_

**PASS** — ran for 1.1m, captured 18 snap(s), 1 milestone(s), 0 blocker(s), 0 major(s).

## Summary

Ran a rule-based exploratory session via `pty` driver. Found no findings worth flagging. Game reached 127 unique state snapshots. Captured 1 milestone shot(s); top candidates promoted to `screenshots/candidates/`.

## Findings

### Blockers

_None._

### Majors

_None._

### Minors

_None._

### Nits

_None._

### UX (feel-better-ifs)

_None._

## Coverage

- Driver backend: `pty`
- Keys pressed: 673 (unique: 58)
- State samples: 127 (unique: 127)
- Score samples: 0
- Milestones captured: 1
- Phase durations (s): A=40.7, B=16.0, C=9.0
- Snapshots: `/home/brian/AI/projects/tui-dogfood/reports/snaps/dig-dug-20260423-143437`

Unique keys exercised: +, ,, -, ., /, 0, 1, 2, 3, 4, 5, :, ;, =, ?, H, R, [, ], a, b, backspace, c, ctrl+l, d, delete, down, end, enter, escape, f1, f2, h, home, j, k, l, left, m, n ...

## Milestones

| Event | t (s) | Interest | File | Note |
|---|---|---|---|---|
| first_input | 0.1 | 0.0 | `dig-dug-20260423-143437/milestones/first_input.txt` | key=right |
