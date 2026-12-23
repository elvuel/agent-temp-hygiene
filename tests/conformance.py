#!/usr/bin/env python3
"""conformance.py — Seat Temp 行为验收套件

规范：core/normative-core.md。每条不变量至少一个场景，三份实现跑同一套。
缺依赖的实现记为 SKIP（不是 PASS，也不是 FAIL）。

    python tests/conformance.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# Windows 上裸 "bash" 可能解析到 WSL 的 System32\bash.exe（不认 D:/ 路径）；优先 git bash
_GIT_BASH = "C:/Program Files/Git/bin/bash.exe"
POSIX_BASH = os.environ.get("BASH_BIN") or (_GIT_BASH if os.path.exists(_GIT_BASH) else "bash")

# 已知抖动豁免：格式 "impl:invariant"，逗号分隔。见 matrix/adapters.md 与 tests/README.md
KNOWN_FLAKES = {s.strip() for s in os.environ.get("KNOWN_FLAKES", "").split(",") if s.strip()}
IMPL = {
    "powershell": REPO / "impl/powershell/seattemp.ps1",
    "posix": REPO / "impl/posix/seattemp.sh",
    "python": REPO / "impl/python/seattemp.py",
}


def has_jq():
    return shutil.which("jq") is not None


class Impl:
    def __init__(self, name):
        self.name = name
        self.path = IMPL[name]

    def available(self):
        if self.name == "posix":
            return has_jq()
        if self.name == "powershell":
            return shutil.which("powershell") is not None
        return True

    def skip_reason(self):
        if self.name == "posix" and not has_jq():
            return "jq not installed"
        return None

    def run(self, verb, root, seat=None, directory=None, consumers=(), running=(), extra=()):
        a = [verb]
        if seat:
            a += ["-Seat", seat]
        if directory:
            a += ["-Dir", directory]
        for c in consumers:
            a += ["-Consumer", c]
        for r in running:
            a += ["-RunningSeats", r]
        a += ["-Root", str(root)]
        a += list(extra)
        if self.name == "posix":
            a = [x.replace("\\", "/") for x in a]   # bash 会把反斜杠当转义
        if self.name == "python":
            cmd = [sys.executable, str(self.path)] + a
        elif self.name == "posix":
            cmd = [POSIX_BASH, str(self.path).replace("\\", "/")] + a
        else:
            q = lambda s: "'" + str(s).replace("'", "''") + "'"
            # 参数名不加引号，只引值；否则 PowerShell 绑定错位
            inner = " ".join(
                (x if x.startswith("-") else q(x)) for x in a
            )
            cmd = ["powershell", "-NoProfile", "-Command",
                   f"& ([scriptblock]::Create((Get-Content -Raw {q(self.path)}))) {inner}"]
        return subprocess.run(cmd, capture_output=True, text=True)


def read_ledger(root):
    p = Path(root) / "ledger.json"
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8-sig") or "{}")


class Ctx:
    def __init__(self, impl):
        self.impl = impl
        self.root = Path(tempfile.mkdtemp(prefix="seatconf-"))

    def cleanup(self):
        shutil.rmtree(self.root, ignore_errors=True)


# ---------------------------------------------------------------- scenarios

def n1_n2_dir_recorded(t):
    d = t.root / "out"
    d.mkdir()
    r = t.impl.run("ref", t.root, seat="s1", directory=str(d))
    assert r.returncode == 0, r.stderr
    got = read_ledger(t.root).get("s1", {}).get("dir")
    # posix 实现收到的是正斜杠形式；两种写法都接受
    assert got in (str(d), str(d).replace("\\", "/")), got


def n3_consumer_dedupe(t):
    t.impl.run("ref", t.root, seat="p", consumers=["c1"])
    t.impl.run("ref", t.root, seat="p", consumers=["c1"])
    assert read_ledger(t.root)["p"]["consumers"].count("c1") == 1


def n4_live_consumer_retains(t):
    d = t.root / "out"
    d.mkdir()
    t.impl.run("ref", t.root, seat="p", directory=str(d), consumers=["c"])
    t.impl.run("gc", t.root, seat="p", running=["c"])
    assert d.exists(), "dir removed while consumer still live"


def n5_last_consumer_reclaims(t):
    d = t.root / "out"
    d.mkdir()
    t.impl.run("ref", t.root, seat="p", directory=str(d), consumers=["c"])
    t.impl.run("gc", t.root, seat="p")          # c 已离场
    assert not d.exists(), "dir retained after last consumer left"


def n6_location_independent(t):
    d = Path(tempfile.mkdtemp(prefix="seatother-"))
    t.impl.run("ref", t.root, seat="p", directory=str(d), consumers=["c"])
    t.impl.run("gc", t.root, seat="p", running=["c"])
    assert d.exists()
    t.impl.run("gc", t.root, seat="p")
    assert not d.exists()
    shutil.rmtree(d, ignore_errors=True)


def n7_self_clean(t):
    d = t.root / "out"
    d.mkdir()
    t.impl.run("ref", t.root, seat="A", directory=str(d))
    t.impl.run("ref", t.root, seat="B", consumers=["A"])
    t.impl.run("ref", t.root, seat="C", consumers=["A"])
    t.impl.run("gc", t.root, seat="A")
    led = read_ledger(t.root)
    assert "A" not in led
    assert "A" not in led["B"]["consumers"]
    assert "A" not in led["C"]["consumers"]


def n8_idempotent(t):
    r = t.impl.run("gc", t.root, seat="ghost")
    assert r.returncode == 0, r.stderr
    r2 = t.impl.run("gc", t.root, seat="ghost")
    assert r2.returncode == 0, r2.stderr


def n9_corrupt_ledger(t):
    (t.root / "ledger.json").write_text("garbage{{{", encoding="utf-8")
    r = t.impl.run("ref", t.root, seat="x")
    assert r.returncode == 0, r.stderr
    assert "x" in read_ledger(t.root)


def n10_default_dir_fallback(t):
    d = t.root / "seat-s"
    d.mkdir()
    t.impl.run("gc", t.root, seat="s")          # 账本里没有 s
    assert not d.exists(), "default seat dir survived gc"


def n11_no_time_trigger(t):
    old = t.root / "seat-old"
    old.mkdir()
    os.utime(old, (time.time() - 90 * 86400, time.time() - 90 * 86400))
    t.impl.run("gc", t.root, seat="other")      # 与 seat-old 无关
    assert old.exists(), "gc touched an unrelated old dir (time-driven leak)"
    t.impl.run("janitor", t.root, extra=["-SweepOrphans"])
    assert not old.exists(), "janitor -SweepOrphans should clear orphans"


def n12_concurrent_refs(t):
    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(lambda i: t.impl.run("ref", t.root, seat=f"c{i}"), range(4)))
    led = read_ledger(t.root)
    assert sorted(led) == ["c0", "c1", "c2", "c3"], f"lost updates: {sorted(led)}"


def n13_exit_codes(t):
    ok = t.impl.run("ref", t.root, seat="z")
    assert ok.returncode == 0, ok.stderr
    bad = t.impl.run("gc", t.root)              # 缺 -Seat
    assert bad.returncode != 0, "missing required arg should fail"


def n14_history_log(t):
    d = t.root / "out"
    d.mkdir()
    t.impl.run("ref", t.root, seat="h1", directory=str(d), consumers=["c"])
    t.impl.run("gc", t.root, seat="h1", running=["c"])   # 推迟：不应写历史
    assert not (t.root / "history.log").exists(), "deferred reclaim wrote history"
    t.impl.run("gc", t.root, seat="h1", extra=["-DryRun"])  # dry-run 不写历史
    assert not (t.root / "history.log").exists(), "dry-run wrote history"
    t.impl.run("gc", t.root, seat="h1")                  # 真回收
    log = (t.root / "history.log").read_text(encoding="utf-8-sig")
    assert "seat=h1" in log, log


def n15_history_clear_and_override(t):
    d = t.root / "out"
    d.mkdir()
    t.impl.run("ref", t.root, seat="h2", directory=str(d))
    t.impl.run("gc", t.root, seat="h2")
    assert "seat=h2" in (t.root / "history.log").read_text(encoding="utf-8-sig")
    out = t.impl.run("history", t.root)
    assert "seat=h2" in out.stdout
    # 覆盖路径：写到别处（如技能安装目录），默认文件不动
    alt = t.root / "skilldir" / "history.log"
    t.impl.run("ref", t.root, seat="h3", directory=str(d), extra=["-History", str(alt)])
    t.impl.run("gc", t.root, seat="h3", extra=["-History", str(alt)])
    assert alt.exists(), "override history path not written"
    assert "seat=h3" in alt.read_text(encoding="utf-8-sig")
    # 未知席位不写历史（N14 证伪）
    t.impl.run("gc", t.root, seat="nope")
    assert "seat=nope" not in (t.root / "history.log").read_text(encoding="utf-8-sig")
    # -Clear 清默认文件
    t.impl.run("history", t.root, extra=["-Clear"])
    assert not (t.root / "history.log").exists()


def n16_seat_history_env(t):
    d = t.root / "out"
    d.mkdir()
    alt = t.root / "envhist" / "history.log"
    import os
    old = os.environ.get("SEAT_HISTORY")
    os.environ["SEAT_HISTORY"] = str(alt).replace("\\", "/") if t.impl.name == "posix" else str(alt)
    try:
        t.impl.run("ref", t.root, seat="e1", directory=str(d))
        t.impl.run("gc", t.root, seat="e1")
    finally:
        if old is None:
            os.environ.pop("SEAT_HISTORY", None)
        else:
            os.environ["SEAT_HISTORY"] = old
    assert alt.exists(), "SEAT_HISTORY override ignored"
    assert not (t.root / "history.log").exists()


SCENARIOS = [
    ("N1/N2", "产物登记", n1_n2_dir_recorded),
    ("N3", "依赖去重", n3_consumer_dedupe),
    ("N4", "在场消费者保留", n4_live_consumer_retains),
    ("N5", "最后消费者回收", n5_last_consumer_reclaims),
    ("N6", "位置无关", n6_location_independent),
    ("N7", "账本自清洁", n7_self_clean),
    ("N8", "幂等", n8_idempotent),
    ("N9", "损坏容错", n9_corrupt_ledger),
    ("N10", "默认目录兜底", n10_default_dir_fallback),
    ("N11", "无时间触发", n11_no_time_trigger),
    ("N12", "并发不丢更新", n12_concurrent_refs),
    ("N13", "退出码", n13_exit_codes),
    ("N14", "历史日志", n14_history_log),
    ("N14b", "历史清除与覆盖路径", n15_history_clear_and_override),
    ("N14c", "SEAT_HISTORY 环境覆盖", n16_seat_history_env),
]


def main():
    results = {name: {} for name in IMPL}
    for name in IMPL:
        impl = Impl(name)
        if not impl.available():
            results[name] = {inv: "SKIP" for inv, _, _ in SCENARIOS}
            continue
        for inv, label, fn in SCENARIOS:
            t = Ctx(impl)
            try:
                fn(t)
                results[name][inv] = "PASS"
            except AssertionError as e:
                # KNOWN_FLAKES="impl:invariant,..." 显式豁免已知抖动：打印但不计红
                results[name][inv] = ("KNOWN: " if f"{name}:{inv}" in KNOWN_FLAKES else "FAIL: ") + str(e)
            except Exception as e:
                results[name][inv] = f"ERROR: {type(e).__name__}: {e}"
            finally:
                t.cleanup()

    invs = [inv for inv, _, _ in SCENARIOS]
    w = max(len(i) for i in invs)
    print(f"{'invariant'.ljust(w)}  " + "  ".join(n.ljust(10) for n in IMPL))
    fails = 0
    for inv in invs:
        row = []
        for n in IMPL:
            v = results[n][inv]
            row.append(v.ljust(10))
            if v.startswith(("FAIL", "ERROR")):
                fails += 1
        print(inv.ljust(w) + "  " + "  ".join(row))
    print()
    for n in IMPL:
        sk = [inv for inv in invs if results[n][inv] == "SKIP"]
        if sk:
            print(f"{n}: SKIP ({Impl(n).skip_reason()}) for {len(sk)} scenarios")
    print(f"\n{fails} failing assertion(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())