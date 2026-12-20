# Seat Temp — Normative Core

> This file is the **single source of truth** for the seat-temp rule: harness-agnostic, code-free, behavior-only.
> Reference implementations in [../impl/](../impl/); per-harness landing points in [../matrix/adapters.md](../matrix/adapters.md).
> Background and incident origin in the repo root's `seat-temp-policy.md` (historical record, not spec).
> Language: English only. This file is harness-facing (see AGENTS.md).

## 0. Terms

- **seat**: an agent/sub-agent that produces temp artifacts, identified by a unique `seatId`.
- **producer seat**: produces artifacts. **consumer seat**: references another seat's artifacts.
- **live**: still considered running by the scheduler.
- **ledger**: `<Root>/ledger.json`, recording each seat's artifact directory and consumers.
- **Root**: temp root directory. Resolution order: explicit `-Root` → env `SEAT_TMP_ROOT` → `<cwd>/.seat-tmp`.

## 1. CLI contract

All three implementations must expose the same verbs and flags:

```
seattemp ref      -Seat <id> [-Dir <path>] [-Consumer <id>]... [-Root <path>]
seattemp gc       -Seat <id> [-RunningSeats <id>]... [-Root <path>]
seattemp janitor  [-Root <path>] [-OlderThanDays <n>] [-SweepTemp] [-SweepOrphans] [-DryRun]
seattemp history  [-History <path>] [-Clear] [-Root <path>]
```

## 2. Invariants

Each must be falsifiable by at least one behavioral scenario; an invariant with no falsification is an opinion, not a rule.

**N1 Centralized landing** — seat temp artifacts go to `<Root>/seat-<seatId>/`. Large artifacts must not land directly in the system temp dir.
*Falsified by: an artifact outside Root that was never registered.*

**N2 Artifact registration** — after `ref -Seat <id> -Dir <path>`, the ledger contains that seat with `dir` equal to the path.
*Falsified by: re-reading the ledger after registration and finding `dir` mismatched or the key missing.*

**N3 Dependency registration** — after `ref -Seat <producer> -Consumer <self>`, the producer's ledger `consumers` contains `self`, and repeating the registration produces no duplicate.
*Falsified by: registering twice and seeing a duplicate in `consumers`.*

**N4 Dual reclaim** — reclaim only when the seat has finished **and** no live consumer seat references it. Both conditions required.
*Falsified by: a dir deleted while a consumer is still live (over-reclaim), or retained with no consumers (under-reclaim).*

**N5 Defer to last consumer** — with live references, keep; reclaim only after the last consumer completes.
*Falsified by: three consumers, dir deleted when the first completes.*

**N6 Location independence** — reclaim depends only on reference state, not on which drive or path the directory lives on.
*Falsified by: pointing `dir` at a non-system drive and observing different behavior under the same state.*

**N7 Ledger self-clean** — after reclaiming seat S: S's ledger entry is removed, and S is stripped from **every other seat's** `consumers`.
*Falsified by: S remaining in the ledger after reclaim, or still present in another seat's `consumers`.*

**N8 Idempotence** — `gc` on an unknown or already-reclaimed seat is a no-op with exit code 0, no error.
*Falsified by: a second `gc` on the same seat throwing or exiting non-zero.*

**N9 Corrupt-ledger tolerance** — an unparseable ledger (invalid JSON, misplaced types) is treated as empty and processing continues, no crash.
*Falsified by: writing garbage bytes and having `ref`/`gc` throw.*

**N10 Default-dir fallback** — even with no `dir` in the ledger (or a lost ledger), `gc` still removes `<Root>/seat-<seatId>`.
*Falsified by: deleting the ledger, running `gc`, and finding the default dir still present.*

**N11 Event-driven** — the core contains no time-based or location-based trigger. `janitor` is a fallback, not the primary mechanism.
*Falsified by: a "daily" or "per-drive" trigger appearing in core or adapters.*

**N12 Serialization** — `ref` and `gc` read-modify-write inside an exclusive lock at `<Root>/.lock`; a lock held over 30 seconds is stale and breakable. The lock is an exclusively-created file.
*Falsified by: two concurrent `gc`s losing a ledger entry; or a leftover lock hanging later calls forever.*

**N13 Observability** — success exits 0; lock timeout and unwritable Root exit non-zero with a readable error.
*Falsified by: a failure path still returning 0.*

**N14 History log** — on successful reclaim, append one line to the history file: ISO timestamp, seatId, removed dir, consumers at reclaim time. Append-only; the ledger remains the sole source of truth for current state. The history path defaults to `<Root>/history.log` and may be overridden (`-History` / `SEAT_HISTORY`), e.g. to the installed skill's directory for cross-session retention. `seattemp history -Clear` removes it; `seattemp history` prints it.
*Falsified by: a reclaim that leaves no line in history, or a line for a non-reclaim (dry-run, deferred, unknown seat); or `-Clear` leaving the file.*

## 3. Ledger schema

```json
{ "<seatId>": { "dir": "<path|null>", "consumers": ["<seatId>", ...] } }
```

JSON object keyed by seat identifier. Implementations must read and write this schema; `dir` may be null.

## 4. Explicitly out of core

Concurrency caps, heartbeats, close-on-completion scheduling, artifact content semantics, cross-machine sync. Owned by the scheduler or adapters.

## 5. Revision rule

Changing any invariant here must: supply a falsification scenario, bump the minor version, and mark affected adapters for re-verification in the matrix. Impl-only changes are fine; core-only changes without impl must not exceed one release cycle.