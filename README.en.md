# agent-temp-hygiene

Seat temp-file hygiene rule: with multi-agent / multi-seat collaboration, temp artifacts do not pile up and fill the system drive.

The trigger is dual — **seat finished** AND **no other live seat references its artifacts** — only then reclaim; with references, defer until the last consumer finishes. Not daily, not per-drive: an event between two cleanups piles up, and non-system-drive directories fill just the same.

The rule originates from a real incident in [agent-registry](https://github.com/elvuel/agent-registry): during multi-seat iteration the system drive was filled by temp artifacts and the main thread's work was interrupted. Background and motivation: [seat-temp-policy.md](seat-temp-policy.md) (English: [seat-temp-policy.en.md](seat-temp-policy.en.md)).

## Repository layout

| Path | Contents |
|---|---|
| [core/normative-core.md](core/normative-core.md) | Normative core: invariants N1–N13, each with a falsification test. No code. |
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
```

Root resolution order: `-Root` → `$SEAT_TMP_ROOT` → `<cwd>/.seat-tmp`. Temp artifacts go to `<Root>/seat-<seatId>/`; the ledger is `<Root>/ledger.json`.

## Running conformance

```
python tests/conformance.py
```

Implementations with missing dependencies are recorded as SKIP, never PASS or FAIL. Known flakes are exempted explicitly via `KNOWN_FLAKES="impl:invariant"`: printed, not counted as red.

## Current verification status

| Implementation / platform | Result |
|---|---|
| Python | 12/12 |
| PowerShell 5.1 | 12/12 |
| POSIX (Linux/WSL) | 12/12 |
| POSIX (git-bash/Windows) | 11/12, N12 intermittent flake (git-bash specific) |

Details and workarounds: [tests/README.md](tests/README.md) and [matrix/adapters.md](matrix/adapters.md).

Chinese original: [README.md](README.md). Agent-facing guide: [AGENTS.md](AGENTS.md).