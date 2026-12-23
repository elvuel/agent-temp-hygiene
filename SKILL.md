---
name: seat-temp-hygiene
description: Harness-agnostic seat temp hygiene. Reclaim seat temp artifacts only when a seat has finished AND no live seat references its artifacts. Use when spawning/closing sub-agent seats that produce temp files, or when temp dirs are filling the system drive. Works in any harness that can run a shell command.
---

# Seat Temp GC

**This is a general skill, not tied to any harness.** It assumes nothing about the runtime beyond "a shell command can be run and a filesystem exists". Per-harness landing points (where the rule text gets injected) live in [matrix/adapters.md](matrix/adapters.md); the skill body itself is harness-agnostic.

Multi-seat agents produce temp artifacts (scratch scripts, test basetemp dirs, download caches, intermediate reports). Nothing reclaims them on seat close, so they fill the system drive and interrupt work. This skill reclaims them on the right trigger.

## Trigger (dual, both required)

Reclaim a seat's artifacts only when:

1. the seat has **finished** its work, AND
2. **no other live seat** references its artifacts.

With live references, defer until the last consumer finishes. Never trigger by day or by drive — an event between two cleanups piles up, and non-system-drive directories fill just the same.

## Convention gate (precondition, runs on every activation)

Before touching anything, check two conventions:

1. **temp root** — where session temp artifacts land.
2. **cleanup mode** — scheduled sweep, reclaim-on-seat-close, or harness-managed.

Look for them in, in order: this session's earlier statements, then the harness's AGENTS.md / standing rules.

- **Both present** → skip the gate, proceed silently.
- **Either missing** → ask the user once, in one short question, offering defaults (root: `<cwd>/.seat-tmp`; mode: reclaim-on-seat-close, no scheduling). Do not proceed until answered. Do not re-ask about what is already stated.

The gate is a question, not a command: it never deletes, registers, or sweeps before it passes.

## Override levels

Three layers, highest wins:

1. **Per-call**: `-Root <path>` overrides this invocation only.
2. **Session convention**: root / cleanup mode stated in conversation; holds for this session.
3. **Standing convention**: AGENTS.md or harness standing rules; holds for all sessions.

Changing a convention does not retroact: already-reclaimed dirs stay reclaimed. Switching cleanup mode adds or removes a mechanism (scheduling on/off); the event trigger is always present.

## Procedure

1. Land temp artifacts in `<Root>/seat-<seatId>/` (default `<workspace>/.seat-tmp`, non-system drive, gitignored). Never drop large artifacts into the system temp dir.
2. Producer registers: `seattemp ref -Seat <id> -Dir <path>`.
3. Consumer registers: `seattemp ref -Seat <producer> -Consumer <self>`.
4. On seat completion: `seattemp gc -Seat <finished> -RunningSeats <live seat ids>`. No live reference deletes the seat dir and clears its ledger entry; with reference, keep. Each successful reclaim appends one line to `<Root>/history.log` (timestamp, seat, dir, consumers) — append-only; the ledger stays the source of truth for current state.
5. Optional fallback: `seattemp janitor -SweepTemp` sweeps over-age system-temp items. Not the primary mechanism.

Root resolution: `-Root` → `$SEAT_TMP_ROOT` → `<cwd>/.seat-tmp`. Ledger: `<Root>/ledger.json`, schema `<seatId> -> {dir, consumers[]}`.

## Implementations

`impl/` holds three reference implementations of one CLI contract: PowerShell 5.1, POSIX sh (needs jq), Python 3. Pick by host; on hosts without PowerShell or jq use Python. Reading a ledger written by another implementation must tolerate a BOM.

## Invariants

N1–N14 in `core/normative-core.md`, each with a falsification test. `tests/conformance.py` runs all three implementations against them; CI runs the same suite on ubuntu / macos / windows.

## Not in this skill

Concurrency caps, heartbeats, close-on-completion scheduling, artifact content semantics, cross-machine sync — owned by the scheduler.