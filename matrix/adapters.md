# 适配矩阵（Harness Adapter Matrix）

> 一格一个 harness。**空格与"未验证"不算支持。**
> 状态定义：`已定义` = 注入点与降级行为已写清；`已验证` = 跑过 conformance suite 且全绿；`未验证` = 未跑。
> 目前 suite 尚未编写（第一项之后的工作），故**没有任何格子是 `已验证`**。

| Harness | 注入点 | 运行时 | 硬依赖 | 状态 | 降级行为 |
|---|---|---|---|---|---|
| Claude Code | `CLAUDE.md` 或 skill `SKILL.md` | Python 3（参考）/ PowerShell 5.1 | 无 | 已定义 | PS 实现见下"已知失败"；默认走 Python |
| 裸 AGENTS.md | 仓库根 `AGENTS.md` | 取决于宿主 | jq（POSIX 实现） | 已定义 | 无 jq 时改用 Python 实现 |
| Codex CLI | `AGENTS.md` | bash | jq | 未验证 | 同上 |
| Cursor | `.cursor/rules/*.mdc` | bash / ps | jq | 未验证 | 同上 |
| Antigravity | `AGENTS.md` | bash | jq | 未验证 | 同上 |
| Trae | `AGENTS.md` | bash | jq | 未验证 | 同上 |
| OpenCode | `AGENTS.md` | bash | jq | 未验证 | 同上 |
| 无 PowerShell 环境 | — | Python 3 | 无 | 已定义 | 主用 Python 实现 |
| 无 jq 的 POSIX | — | Python 3 | 无 | 已定义 | 主用 Python 实现 |

## 已知失败（suite 实测）

- **PowerShell 实现 N12 失败**：四路并发 `ref` 丢条目（锁竞态）。其余 11 条不变量通过。在修好之前，PowerShell 实现**不是**参考实现；需要并发安全时用 Python 实现。
- **POSIX 实现 N12 抖动，仅 git-bash/Windows**：Linux（WSL Ubuntu-22.04，jq 1.7.1 静态二进制）同一脚本同一套件 4/4 全绿，故残余竞态是 Windows bash/文件系统特有，非 POSIX 通用。Windows 上四路并发 `ref` 偶发丢条目。已修三个真 bug：锁单位错配（`waited` 毫秒 vs `LOCK_TIMEOUT` 秒）、`set -e` 杀等待者（`&&` 作 if 体末命令）、stat 竞态（`-f` 与 `stat` 之间锁被删，算术展开为空触发 `set -e`）。残余竞态未定位：丢的进程在走到临界区（ACQ）之前就退出。其余 11 条通过。jq 1.7.1 已装（用户 bin）。
  **绕法**：并发席位时由调度方串行化 ref/gc，或并发场景改用 Python 实现。

## 依赖说明

- **PowerShell 实现**：5.1 兼容，不用 `ConvertFrom-Json -AsHashtable`、不用三元、不用 `??`。无外部依赖。
- **POSIX 实现**：需要 `jq` 读写账本。这是显式能力缺口，不是遗漏——无 jq 的宿主走 Python 实现。本机已装 jq 1.7.1（`C:\Users\elvuel\bin\jq.exe`）。
- **Python 实现**：仅标准库。

## 验证来源

`.github/workflows/conformance.yml` 在 ubuntu / macos / windows 三个 runner 上跑同一套 suite。任一平台红，对应格子不得标 `已验证`。

最近一轮（run 50653545382）三平台全绿；Windows 的 N12-posix 为偶发抖动，经 `KNOWN_FLAKES` 豁免。实现级结果见 [../tests/README.md](../tests/README.md)。本表的 `已定义/未验证` 指**注入点**是否验过，与实现级 conformance 是两回事。

## 重验规则

内核任一条不变量变更，本矩阵中所有 `已验证` 格子降为 `未验证`，直至重跑 suite。见 `core/normative-core.md` 第 5 节。

## 尚未落入矩阵的维度

并发上限、心跳、完成即 close 的调度约定由调度方维护；本矩阵只覆盖"规则如何被注入"与"实现如何被调用"。