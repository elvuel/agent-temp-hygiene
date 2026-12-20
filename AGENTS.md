# AGENTS.md — agent-temp-hygiene

This repo is a **rule** plus its verifiable form: a normative core (prose), three reference implementations, an adapter matrix, a behavioral conformance suite, and three-platform CI. Changing any layer means knowing the constraints of the other three.

## Layers and ownership

- [core/normative-core.md](core/normative-core.md) — the normative core. Invariants N1–N13, each with a falsification test. **Only this file may change semantics.**
- [impl/](impl/) — three implementations (PowerShell 5.1 / POSIX sh / Python 3), one CLI contract. **No right to change semantics**; if the core is under-specified, file a ticket back, do not weaken it in place.
- [matrix/adapters.md](matrix/adapters.md) — adapter matrix and known failures. Blank cells and "unverified" do not count as support.
- [tests/conformance.py](tests/conformance.py) — the conformance suite. It is the semantic arbiter: when impl and adapter disagree about what counts as passing, look here.
- [seat-temp-policy.md](seat-temp-policy.md) — historical record and war story, not the spec.
- [SKILL.md](SKILL.md) is a **general** skill: harness-agnostic by design; per-harness injection points live in the matrix, not in the skill.

## Language

- **Harness-facing files are English-only**: [SKILL.md](SKILL.md), [AGENTS.md](AGENTS.md), [core/normative-core.md](core/normative-core.md), and the AGENTS.md paste blocks. New files of this kind default to English.
- Human-facing files (README, tests/README, matrix, seat-temp-policy history) may stay Chinese or be bilingual.

## Change discipline

1. Changing any core invariant: supply a falsification scenario, bump the minor version, and drop every `verified` cell in the matrix back to `unverified`.
2. Changing impl without changing core: allowed. Changing core without changing impl: no longer than one release cycle.
3. A prose change that does not touch an eval does not ship.
4. A new implementation must pass the same suite; whatever encoding it writes, **reading someone else's ledger must tolerate a BOM** (see [impl/README.md](impl/README.md)).
5. A regression is a spec bug, unless you can point at where the suite is wrong.

## Running the suite

```
python tests/conformance.py
```

Missing dependencies are recorded as SKIP, never as PASS or FAIL. Known flakes are exempted explicitly via `KNOWN_FLAKES="impl:invariant"` (printed, not counted as red). Current exemption: `posix:N12` (git-bash/Windows only; Linux is fully green).

## Traps already hit (read before touching the bash / PS impls)

- **`set -e` kills the waiter**: `[ cond ] && cmd` as the last command of an if-body or function returns 1 when the condition is false, which kills the process. Append `|| true`.
- **Unit mismatch**: if the lock wait counts milliseconds, do not compare it against a seconds threshold.
- **stat race**: between the `-f` test and `stat` the lock may already be gone; an empty arithmetic expansion triggers `set -e`. Give stat a `|| echo 0` fallback.
- **A statement on the line after a Chinese comment can be swallowed**: in `seattemp.ps1`, an `Add-Content`/`Write-*` call placed directly under a CJK comment line did not execute when run via a scriptblock; inserting any statement between comment and code fixed it. Keep CJK comments on their own line with code after a blank line, or put the comment at line end.
- **PS 5.1 ledger carries a BOM**: `Set-Content -Encoding utf8` writes one; readers must use `utf-8-sig` / strip it.
- **git-bash ≠ Linux bash**: the N12 flake appears only under git-bash; verify Linux locally with `wsl -e bash -c ...` (in WSL, put jq in `~/bin`; sudo wants a password).
- **subprocess `bash` may resolve to WSL**: the suite prefers git bash via POSIX_BASH, overridable with `BASH_BIN`.

## Commits and CI

- **Auto-commits must use English commit messages** (one-line subject, body bullets if needed); human-written commits are unrestricted.
- **No harness contributor trailer**: commit messages carry no `Co-Authored-By:` line naming the harness. History was stripped of them on 2026-12-21.
- `.gitattributes` pins `.sh` to LF; never store shell scripts as CRLF on Windows.
- CI runs the same suite on ubuntu / macos / windows runners; if any platform is red, the corresponding matrix cell must not be marked `verified`.