# 参考实现（Reference Implementation）

规范：[../core/normative-core.md](../core/normative-core.md)。三份实现暴露**同一 CLI 契约**，行为须逐条一致，由同一套 conformance suite 裁决（suite 见 tests/conformance.py）。

| 实现 | 入口 | 依赖 |
|---|---|---|
| PowerShell 5.1 | `powershell/seattemp.ps1` | 无 |
| POSIX sh/bash | `posix/seattemp.sh` | `jq` |
| Python 3 | `python/seattemp.py` | 无（仅标准库） |

## 调用

```
seattemp ref     -Seat <id> [-Dir <path>] [-Consumer <id>]... [-Root <path>]
seattemp gc      -Seat <id> [-RunningSeats <id>]... [-Root <path>]
seattemp history
seattemp janitor [-Root <path>] [-OlderThanDays <n>] [-SweepTemp] [-SweepOrphans] [-DryRun]
```

Root 解析顺序：`-Root` → `$SEAT_TMP_ROOT` → `<cwd>/.seat-tmp`。

## 实现约束

- 实现组**无权改语义**。发现内核欠定义时提工单回内核组，不就地弱化。
- 三份实现不得各自引入内核未规定的行为（如额外的重试、额外的日志格式）。
- 锁：`<Root>/.lock` **文件**，独占创建（PS `New-Item -ItemType File` / bash noclobber / Python `O_EXCL`），30 秒陈旧可破（N12）。

## 互操作约定

账本编码不一致是实测出来的，不是假设：PowerShell 5.1 的 `Set-Content -Encoding utf8` 会写 UTF-8 BOM，而 jq 与 Python 的默认解码不识别它。因此：

- PowerShell 实现写出的账本**带 BOM**；读取侧必须容忍。
- Python 实现用 `utf-8-sig` 读，可正确读回 PS 写的账本。
- POSIX 实现在交给 jq 前剥掉首行 BOM。
- Python / POSIX 实现写出的账本**不带 BOM**，PS 的 `ConvertFrom-Json` 可正确读回。

新增实现时须遵守同一条：写什么编码都可以，读别人写的必须容忍 BOM。

## 与旧文档的关系

仓库根的 `seat-temp-policy.md` 是规则的最初形态与事故记录，其中内嵌的 `seat_ref.ps1` / `seat_gc.ps1` 已被本目录取代。它仍是背景与动机的来源，但不再是规范。