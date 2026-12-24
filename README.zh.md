# agent-temp-hygiene

> **这是一个 SKILL** —— `seat-temp-hygiene`，通用（harness-agnostic）的席位临时目录卫生技能。本仓库是它的规则、实现、矩阵与验收套件。

[![Conformance](https://github.com/elvuel/agent-temp-hygiene/actions/workflows/conformance.yml/badge.svg)](https://github.com/elvuel/agent-temp-hygiene/actions/workflows/conformance.yml)
![Platforms](https://img.shields.io/badge/platforms-windows%20%7C%20macOS%20%7C%20linux-blue)
![Impls](https://img.shields.io/badge/impls-PowerShell%205.1%20%7C%20POSIX%20sh%20%7C%20Python3-informational)

English: [README.md](README.md)

席位临时文件卫生规则（Seat Temp Policy）：多代理/多席位协作时，临时产物不堆积、不吃满系统盘。

触发条件是双重的——**席位完成** 且 **无其他在场席位引用其产物**，才回收；有引用则推迟到最后一个消费者完成。不按天清、不按盘清，因为事件发生在两次清理之间就会堆积，而非系统盘的目录同样会被填满。

规则源自 [agent-registry](https://github.com/elvuel/agent-registry) 多席位迭代期间系统盘被临时产物吃满、中断主线程的真实事故；背景与动机见 [seat-temp-policy.md](seat-temp-policy.md)（英文版 [seat-temp-policy.en.md](seat-temp-policy.en.md)）。

## 建议改用 seat-protocol-skill

若你本来就在做多席位协作，请改用 [seat-protocol-skill](https://github.com/elvuel/seat-protocol-skill)。它已把本规则吸收为其规则 12（双条件回收、注册制引用、幂等、锁与坏账本语义），自带 Python runner 与验收套件，并且本就拥有这条规则所依赖的周边机制：写域、心跳、归档、临时根解析。两个 skill 同时问临时根与引用语义，正是本仓规则要消除的双源问题。

本仓保留为归档：三套实现矩阵（PowerShell 5.1 / POSIX / Python）、各 harness 适配器矩阵、以及带起源事故的历史政策。

## 仓库结构

| 路径 | 内容 |
|---|---|
| [core/normative-core.md](core/normative-core.md) | 规范内核：N1–N14 不变量，各带证伪方式。无代码。 |
| [impl/](impl/) | 三份参考实现（PowerShell 5.1 / POSIX sh / Python 3），同一 CLI 契约。 |
| [matrix/adapters.md](matrix/adapters.md) | 适配矩阵：各 harness 注入点、依赖、状态、已知失败。 |
| [tests/conformance.py](tests/conformance.py) | 行为验收套件：每条不变量至少一个场景，三实现同跑。 |
| [.github/workflows/conformance.yml](.github/workflows/conformance.yml) | ubuntu / macos / windows 三 runner 跑同一套 suite。 |
| [SKILL.md](SKILL.md) | 技能包：触发条件与调用程序，供 harness 检索调用。 |

## 用法

```
seattemp ref     -Seat <id> [-Dir <path>] [-Consumer <id>]... [-Root <path>]
seattemp gc      -Seat <id> [-RunningSeats <id>]... [-Root <path>]
seattemp janitor [-Root <path>] [-OlderThanDays <n>] [-SweepTemp] [-SweepOrphans] [-DryRun]
```

Root 解析顺序：`-Root` → `$SEAT_TMP_ROOT` → `<cwd>/.seat-tmp`。临时产物写 `<Root>/seat-<seatId>/`，账本在 `<Root>/ledger.json`。

## 安装与使用

**最快：让 harness 自己装。** 往你的 agent 里粘一行：

> 把 `github.com/elvuel/agent-temp-hygiene` 的技能装到本项目的技能目录（Claude Code：`.claude/skills/seat-temp-hygiene/`；其它 harness 见下表），复制 `SKILL.md` 和你需要的 `impl/`，然后告诉我你写到了哪个路径。

**作为 SKILL（Claude Code）**：把本仓库 clone 后，将 `SKILL.md` 放入技能的检索路径，例如 `.claude/skills/seat-temp-hygiene/SKILL.md`；或整仓库作为 plugin 安装。description 行即检索入口。

**作为常驻规则（任意 harness）**：把 [seat-temp-policy.en.md](seat-temp-policy.en.md) 里的 paste block 整块粘进该 harness 的 `AGENTS.md`。

**对话式使用**：首选提法是点名技能——「使用 agent-temp-hygiene skill」或「启用 agent-temp-hygiene skill」；之后用自然语言说要求，它按本技能执行。

> 你：「使用 agent-temp-hygiene skill，刚才那几个跑测试的子席位已经关了，临时目录清一下，别动还在跑的。」
> agent：按技能执行——登记在案、无在场引用的席位目录删除；仍在场的保留。执行 `seattemp gc -Seat pytest-run -RunningSeats lint` 等。

> 你：「C 盘又满了，看看是不是席位临时目录堆的。」
> agent：列 `<Root>` 下各席位目录与账本对照，报出无主目录，必要时 `seattemp janitor -SweepOrphans`。

触发词不限；技能靠 description 检索，对话里提到"席位/临时目录/清理"即命中。

**约定清理方式**：对话开始或中途都可以把约定说死，agent 照办并写进当次会话的约定。

> 你：「这次会话临时目录统一用 <非系统盘>/.seat-tmp，别用系统盘；清理方式不用定时，席位关闭即清；有在场引用的推迟。」
> agent：记为本次约定：Root=<非系统盘>/.seat-tmp；触发=席位完成+无在场引用；不启用 janitor 定时。

> 你：「中途改一下：这轮产物大，改定时兜底，每 30 分钟扫一次超龄项。」
> agent：追加约定：janitor -SweepTemp -OlderThanDays 0 每 30 分钟；主触发不变。

约定优先级：会话内明确约定 > 技能默认（事件触发、无定时）。没约定时按技能默认走。

**作为 CLI 直接使用**：选一份实现执行，无需安装。

```
# 生产席位登记产物目录
python impl/python/seattemp.py ref -Seat build -Dir ./work/tmp/build

# 消费席位登记依赖
python impl/python/seattemp.py ref -Seat build -Consumer test

# build 完成、test 仍在场 → 保留
python impl/python/seattemp.py gc -Seat build -RunningSeats test

# test 也完成 → 回收
python impl/python/seattemp.py gc -Seat build
```

PowerShell 宿主用 `impl/powershell/seattemp.ps1`（默认执行策略 Restricted 时加 `-ExecutionPolicy Bypass`），POSIX 宿主用 `impl/posix/seattemp.sh`（需 jq）。Root 默认 `<cwd>/.seat-tmp`，可用 `-Root` 或环境变量 `SEAT_TMP_ROOT` 覆盖；建议放非系统盘并加进 .gitignore。

**处理历史日志**：回收记录在 `history.log`，可看、可清、可换地方存。

```
# 看历史（默认 <Root>/history.log）
python impl/python/seattemp.py history

# 存到技能安装目录，跨项目保留
python impl/python/seattemp.py gc -Seat build -History <skill目录>/history.log

# 清掉本项目的历史
python impl/python/seattemp.py history -Clear
```


## 跑验收

```
python tests/conformance.py
```

缺依赖的实现记 SKIP，不算 PASS 也不算 FAIL。已知抖动经 `KNOWN_FLAKES="impl:invariant"` 显式豁免：打印但不计红。

## 当前验证状态

| 实现 / 平台 | 结果 |
|---|---|
| Python | 12/12 |
| PowerShell 5.1 | 12/12 |
| POSIX（Linux/WSL） | 12/12 |
| POSIX（git-bash/Windows） | 11/12，N12 偶发抖动（Windows bash 特有） |

细节与绕法见 [tests/README.md](tests/README.md) 与 [matrix/adapters.md](matrix/adapters.md)。