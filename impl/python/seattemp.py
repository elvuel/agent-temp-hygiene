#!/usr/bin/env python3
"""seattemp.py —

usage: seattemp.py ref|gc|janitor|history ... Seat Temp 参考实现（Python 3，仅标准库）

规范：core/normative-core.md

    seattemp.py ref     -Seat <id> [-Dir <path>] [-Consumer <id>]... [-Root <path>]
    seattemp.py gc      -Seat <id> [-RunningSeats <id>]... [-Root <path>]
    seattemp.py janitor [-Root <path>] [-OlderThanDays <n>] [-SweepTemp] [-SweepOrphans] [-DryRun]
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

LOCK_TIMEOUT = 30.0


def resolve_root(explicit):
    # N0：-Root > $SEAT_TMP_ROOT > <cwd>/.seat-tmp
    return Path(explicit or os.environ.get("SEAT_TMP_ROOT") or (Path.cwd() / ".seat-tmp"))


def read_ledger(path):
    # N9：不可解析即视为空账本
    if not path.exists():
        return {}
    try:
        # utf-8-sig：容忍 PowerShell 实现写出的 BOM（跨实现互操作）
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (ValueError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    out = {}
    for seat, entry in data.items():
        if not isinstance(entry, dict):
            continue
        consumers = entry.get("consumers") or []
        out[str(seat)] = {
            "dir": entry.get("dir") or None,
            "consumers": [str(c) for c in consumers],
        }
    return out


def write_ledger(path, ledger):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(ledger, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


class Lock:
    # N12：mkdir 排他锁，超时视为陈旧可破
    def __init__(self, root):
        self.path = root / ".lock"
        self.root = root

    def __enter__(self):
        self.root.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + LOCK_TIMEOUT
        while True:
            try:
                # 独占文件创建：O_EXCL 存在即 FileExistsError，原子
                self._fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                return self
            except FileExistsError:
                if time.monotonic() > deadline:
                    print(f"seattemp: lock timeout ({self.path})", file=sys.stderr); sys.exit(3)
                try:
                    if time.time() - self.path.stat().st_mtime > LOCK_TIMEOUT:
                        os.unlink(self.path)
                except OSError:
                    pass
                time.sleep(0.05)

    def __exit__(self, *exc):
        try:
            os.close(self._fd)
        except OSError:
            pass
        try:
            os.unlink(self.path)
        except OSError:
            pass
        return False


def rm_dir(target, dry):
    if not target:
        return
    p = Path(target)
    if not p.exists():
        return
    if dry:
        print(f"[dry] rm -rf {p}")
        return
    shutil.rmtree(p, ignore_errors=True)


def cmd_ref(a):
    root = resolve_root(a.Root)
    with Lock(root):
        ledger = read_ledger(root / "ledger.json")
        entry = ledger.setdefault(a.Seat, {"dir": None, "consumers": []})
        if a.Dir:
            entry["dir"] = a.Dir                      # N2
        for c in a.Consumer or []:
            if c and c not in entry["consumers"]:     # N3 去重
                entry["consumers"].append(c)
        write_ledger(root / "ledger.json", ledger)


def cmd_gc(a):
    root = resolve_root(a.Root)
    with Lock(root):
        ledger = read_ledger(root / "ledger.json")
        entry = ledger.get(a.Seat)
        consumers = entry["consumers"] if entry else []
        directory = entry["dir"] if entry else None

        live = {r for r in (a.RunningSeats or []) if r and r != a.Seat}
        if live & set(consumers):                     # N4 / N5 推迟
            return

        rm_dir(directory, a.DryRun)
        rm_dir(root / f"seat-{a.Seat}", a.DryRun)     # N10
        if a.DryRun:
            return

        was_registered = a.Seat in ledger             # N14: only a registered seat is a reclaim
        ledger.pop(a.Seat, None)                      # N7
        for other in ledger.values():
            other["consumers"] = [c for c in other["consumers"] if c != a.Seat]
        write_ledger(root / "ledger.json", ledger)
        if was_registered:
            hp = Path(a.History or os.environ.get("SEAT_HISTORY") or (root / "history.log"))   # N14
            hp.parent.mkdir(parents=True, exist_ok=True)
            with open(hp, "a", encoding="utf-8") as fh:
                fh.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} "
                         f"seat={a.Seat} dir={directory or ''} consumers={','.join(consumers)}\n")


def cmd_history(a):
    root = resolve_root(a.Root)
    hp = Path(a.History or os.environ.get("SEAT_HISTORY") or (root / "history.log"))   # N14
    if a.Clear:
        hp.unlink(missing_ok=True)
    elif hp.exists():
        print(hp.read_text(encoding="utf-8-sig"), end="")


def cmd_janitor(a):
    root = resolve_root(a.Root)
    if a.SweepTemp:
        cutoff = time.time() - a.OlderThanDays * 86400
        tmp = Path(tempfile.gettempdir())
        for child in tmp.iterdir() if tmp.exists() else []:
            try:
                if child.stat().st_mtime < cutoff:
                    rm_dir(child, a.DryRun)
            except OSError:
                continue
    if a.SweepOrphans and root.exists():
        known = set(read_ledger(root / "ledger.json"))
        for child in root.glob("seat-*"):
            if child.is_dir() and child.name[len("seat-"):] not in known:
                rm_dir(child, a.DryRun)


def main(argv=None):
    p = argparse.ArgumentParser(prog="seattemp")
    sub = p.add_subparsers(dest="verb", required=True)

    r = sub.add_parser("ref")
    r.add_argument("-Seat", required=True)
    r.add_argument("-Dir")
    r.add_argument("-History")
    r.add_argument("-Consumer", action="append")
    r.add_argument("-Root")
    r.set_defaults(fn=cmd_ref)

    g = sub.add_parser("gc")
    g.add_argument("-Seat", required=True)
    g.add_argument("-RunningSeats", action="append")
    g.add_argument("-Root")
    g.add_argument("-DryRun", action="store_true")
    g.add_argument("-History")
    g.set_defaults(fn=cmd_gc)

    h = sub.add_parser("history")
    h.add_argument("-History")
    h.add_argument("-Clear", action="store_true")
    h.add_argument("-Root")
    h.set_defaults(fn=cmd_history)

    j = sub.add_parser("janitor")
    j.add_argument("-Root")
    j.add_argument("-OlderThanDays", type=int, default=7)
    j.add_argument("-SweepTemp", action="store_true")
    j.add_argument("-SweepOrphans", action="store_true")
    j.add_argument("-DryRun", action="store_true")
    j.set_defaults(fn=cmd_janitor)

    a = p.parse_args(argv)
    a.fn(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())