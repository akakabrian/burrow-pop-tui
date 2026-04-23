# DOGFOOD — dig-dug

_Session: 2026-04-23T12:57:18, driver: pty, duration: 3.0 min_

**PASS** — ran for 0.7m, captured 10 snap(s), 1 milestone(s), 0 blocker(s), 0 major(s).

## Summary

Ran a rule-based exploratory session via `pty` driver. Found 2 UX note(s). Game reached 21 unique state snapshots. Captured 1 milestone shot(s); top candidates promoted to `screenshots/candidates/`. 2 coverage note(s) — see Coverage section.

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
- **[U1] score never changes during normal play**
  - All 19 score samples read '0'. Either scoring requires specific triggers or it's not wired to state().
- **[U2] Score never changed in state() during session**
  - Consider exposing score in /state or App attributes so agent-driven QA can verify progress.

## Coverage

- Driver backend: `pty`
- Keys pressed: 274 (unique: 12)
- State samples: 33 (unique: 21)
- Score samples: 20
- Milestones captured: 1
- Phase durations (s): A=20.5, B=5.9, C=18.0
- Snapshots: `/home/brian/AI/projects/tui-dogfood/reports/snaps/dig-dug-20260423-125631`

Unique keys exercised: ?, R, down, enter, escape, left, n, p, r, right, space, up

### Coverage notes

- **[CN1] Phase A exited early due to saturation**
  - State hash unchanged for 10 consecutive samples after 28 golden-path loop(s); no further learning expected.
- **[CN2] Phase B exited early due to saturation**
  - State hash unchanged for 10 consecutive samples during the stress probe; remaining keys skipped.

## Milestones

| Event | t (s) | Interest | File | Note |
|---|---|---|---|---|
| first_input | 0.4 | 0.0 | `dig-dug-20260423-125631/milestones/first_input.txt` | key=right |
