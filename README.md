# agent-temp-hygiene

English: [README.en.md](README.en.md)

席位临时文件卫生规则（Seat Temp Policy）：多代理/多席位协作时，临时产物不堆积、不吃满系统盘。

触发条件是双重的——**席位完成** 且 **无其他在场席位引用其产物**，才回收；有引用则推迟到最后一个消费者完成。不按天清、不按盘清，因为事件发生在两次清理之间就会堆积，而非系统盘的目录同样会被填满。

规则源自 [agent-registry](https://github.com/elvuel/agent-registry) 多席位迭代期间系统盘被临时产物吃满、中断主线程的真实事故；背景与动机见 [seat-temp-policy.md](seat-temp-policy.md)（英文版 [seat-temp-policy.en.md](seat-temp-policy.en.md)）。

## 仓库结构

| 路径 | 内容 |
|---|---|
| [core/normative-core.md](core/normative-core.md) | 规范内核：N1–N13 不变量，各带证伪方式。无代码。 |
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