# agent-temp-hygiene

> **This is a SKILL** — `seat-temp-hygiene`, a harness-agnostic seat temp hygiene skill. The repo is its rule, implementations, matrix and test suite.

[![Conformance](https://github.com/elvuel/agent-temp-hygiene/actions/workflows/conformance.yml/badge.svg)](https://github.com/elvuel/agent-temp-hygiene/actions/workflows/conformance.yml)
![Platforms](https://img.shields.io/badge/platforms-windows%20%7C%20macOS%20%7C%20linux-blue)
![Impls](https://img.shields.io/badge/impls-PowerShell%205.1%20%7C%20POSIX%20sh%20%7C%20Python3-informational)

Seat temp-file hygiene rule: with multi-agent / multi-seat collaboration, temp artifacts do not pile up and fill the system drive.

The trigger is dual — **seat finished** AND **no other live seat references its artifacts** — only then reclaim; with references, defer until the last consumer finishes. Not daily, not per-drive: an event between two cleanups piles up, and non-system-drive directories fill just the same.

The rule originates from a real incident in [agent-registry](https://github.com/elvuel/agent-registry): during multi-seat iteration the system drive was filled by temp artifacts and the main thread's work was interrupted. Background and motivation: [seat-temp-policy.md](seat-temp-policy.md) (English: [seat-temp-policy.en.md](seat-temp-policy.en.md)).

## Prefer seat-protocol-skill

If you are running multi-seat work at all, use [seat-protocol-skill](https://github.com/elvuel/seat-protocol-skill) instead of this skill. It absorbed this rule as its rule 12 (dual-trigger reclaim, registration-based references, idempotence, lock and corrupt-ledger semantics), ships the Python runner and the conformance suite, and already owns the surrounding machinery this rule depends on: write domains, heartbeats, archiving, temp-root resolution. Running both means two skills ask about the same temp root and the same reference semantics, which is exactly the dual-source problem this repo's rules exist to avoid.

This repo stays as the archive: the three-implementation matrix (PowerShell 5.1 / POSIX / Python), the per-harness adapter matrix, and the historical policy with its origin incident.

## Repository layout

| Path | Contents |
|---|---|
| [core/normative-core.md](core/normative-core.md) | Normative core: invariants N1–N14, each with a falsification test. No code. |
| [impl/](impl/) | Three reference implementations (PowerShell 5.1 / POSIX sh / Python 3), one CLI contract. |
| [matrix/adapters.md](matrix/adapters.md) | Adapter matrix: per-harness injection point, dependencies, status, known failures. |
| [tests/conformance.py](tests/conformance.py) | Behavioral conformance suite: at least one scenario per invariant, all three impls run against it. |
| [.github/workflows/conformance.yml](.github/workflows/conformance.yml) | Same suite on ubuntu / macos / windows runners. |
| [SKILL.md](SKILL.md) | Skill package: trigger conditions and call procedure, for harness retrieval. |

## Usage

```
seattemp ref     -Seat <id> [-Dir <path>] [-Consumer <id>]... [-Root <path>]
seattemp gc      -Seat <id> [-RunningSeats <id>]... [-Root <path>]
seattemp janitor [-Root <path>] [-OlderThanDays <n>] [-SweepTemp] [-SweepOrphans] [-DryRun]
seattemp history  [-History <path>] [-Clear] [-Root <path>]
```

Root resolution order: `-Root` → `$SEAT_TMP_ROOT` → `<cwd>/.seat-tmp`. Temp artifacts go to `<Root>/seat-<seatId>/`; the ledger is `<Root>/ledger.json`.

## Install & usage

**Fastest: let the harness do it.** Paste one line into your agent:

> Install the skill from `github.com/elvuel/agent-temp-hygiene` into this project's skill directory for you (Claude Code: `.claude/skills/seat-temp-hygiene/`; other harnesses: see the table below), copy `SKILL.md` and the `impl/` you need, then tell me the path you wrote to.

**As a SKILL (Claude Code)**: clone this repo and place `SKILL.md` in a skill search path, e.g. `.claude/skills/seat-temp-hygiene/SKILL.md`; or install the whole repo as a plugin. The description line is the retrieval entry point.

**As a standing rule (any harness)**: paste the block from [seat-temp-policy.en.md](seat-temp-policy.en.md) into that harness's `AGENTS.md`.

**Conversational use**: the preferred phrasing names the skill — "use the agent-temp-hygiene skill" or "enable the agent-temp-hygiene skill" — then state the request in plain language; it executes per this skill.

> You: "use the agent-temp-hygiene skill — the test sub-seats are closed now; clean their temp dirs but leave the ones still running."
> Agent: reclaims seats with no live consumer, keeps live ones. Runs e.g. `seattemp gc -Seat pytest-run -RunningSeats lint`.

> You: "C: is full again — is it seat temp dirs piling up?"
> Agent: lists seat dirs under `<Root>` against the ledger, reports orphans, runs `seattemp janitor -SweepOrphans` if needed.

Trigger wording is free; the skill is retrieved by its description, so mentioning seats / temp dirs / cleanup in conversation hits it.

**Agreeing on cleanup mode**: state the convention at the start of a conversation or mid-way; the agent honors it for that session.

> You: "for this session use <non-system-drive>/.seat-tmp as the temp root, not the system drive; no scheduled cleanup — reclaim on seat close; defer when referenced."
> Agent: records session convention: Root=<non-system-drive>/.seat-tmp; trigger=seat finished + no live consumer; janitor scheduling off.

> You: "change mid-way: this round's artifacts are big, add a scheduled fallback, sweep over-age items every 30 min."
> Agent: appends convention: janitor -SweepTemp every 30 min; primary trigger unchanged.

Precedence: explicit in-session convention > skill default (event-driven, no scheduling). With no convention, the skill default applies.

**As a CLI directly**: run any implementation; nothing to install.

```
# producer seat registers its artifact dir
python impl/python/seattemp.py ref -Seat build -Dir ./work/tmp/build

# consumer seat registers its dependency
python impl/python/seattemp.py ref -Seat build -Consumer test

# build finished, test still live → keep
python impl/python/seattemp.py gc -Seat build -RunningSeats test

# test finished too → reclaim
python impl/python/seattemp.py gc -Seat build
```

PowerShell hosts use `impl/powershell/seattemp.ps1` (add `-ExecutionPolicy Bypass` when the policy is Restricted); POSIX hosts use `impl/posix/seattemp.sh` (needs jq). Root defaults to `<cwd>/.seat-tmp`, overridable via `-Root` or `SEAT_TMP_ROOT`; prefer a non-system drive and gitignore it.

**Handling the history log**: reclaim records live in `history.log` — view, clear, or store elsewhere.

```
# view history (default <Root>/history.log)
python impl/python/seattemp.py history

# keep it in the skill's install dir, across projects
python impl/python/seattemp.py gc -Seat build -History <skill-dir>/history.log

# clear this project's history
python impl/python/seattemp.py history -Clear
```


## Running conformance

```
python tests/conformance.py
```

Implementations with missing dependencies are recorded as SKIP, never PASS or FAIL. Known flakes are exempted explicitly via `KNOWN_FLAKES="impl:invariant"`: printed, not counted as red.

## Current verification status

| Implementation / platform | Result |
|---|---|
| Python | 16/16 |
| PowerShell 5.1 | 16/16 |
| POSIX (Linux/WSL) | 16/16 |
| POSIX (git-bash/Windows) | 15/16, N12 intermittent flake (git-bash specific) |

Details and workarounds: [tests/README.md](tests/README.md) and [matrix/adapters.md](matrix/adapters.md).

Chinese original: [README.md](README.md). Agent-facing guide: [AGENTS.md](AGENTS.md).