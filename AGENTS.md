# AGENTS.md — agent-temp-hygiene

这个仓库是一条**规则**加它的可验证形态：规范内核（散文）、三份参考实现、适配矩阵、行为验收套件、三平台 CI。改任何一层都要知道另外三层的约束。

## 层级与所有权

- [core/normative-core.md](core/normative-core.md) — 规范内核。N1–N13 不变量，每条带证伪方式。**只有这里能改语义。**
- [impl/](impl/) — 三份实现（PowerShell 5.1 / POSIX sh / Python 3），同一 CLI 契约。**无权改语义**；发现内核欠定义就回抛工单，不就地弱化。
- [matrix/adapters.md](matrix/adapters.md) — 适配矩阵与已知失败。空格与"未验证"不算支持。
- [tests/conformance.py](tests/conformance.py) — 验收套件。语义仲裁者：实现与适配争"算不算通过"时看它。
- [seat-temp-policy.md](seat-temp-policy.md) — 历史记录与事故来源，不是规范。

## 改动纪律

1. 改内核任一条不变量：给证伪场景、bump 次版本、矩阵中所有 `已验证` 降回 `未验证`。
2. 只改实现不改内核：允许。只改内核不改实现：不超过一个发布周期。
3. 散文改动若没动 eval，不发版。
4. 新实现必须过同一套 suite；写什么编码都可以，**读别人写的账本必须容忍 BOM**（见 [impl/README.md](impl/README.md)）。
5. 回归即规范 bug，除非能指出 suite 错在哪。

## 跑验收

```
python tests/conformance.py
```

缺依赖记 SKIP。已知抖动经 `KNOWN_FLAKES="impl:invariant"` 豁免（打印不计红）。当前豁免：`posix:N12`（git-bash/Windows 特有；Linux 全绿）。

## 已踩过的坑（改 bash / PS 实现前必读）

- **`set -e` 杀等待者**：`[ cond ] && cmd` 作 if 体或函数末命令时，条件为假返回 1 会直接杀进程。补 `|| true`。
- **单位错配**：锁等待用毫秒计数就不要和秒阈值比。
- **stat 竞态**：`-f` 测试与 `stat` 之间锁可能已被删；算术展开为空会触发 `set -e`。给 stat 补 `|| echo 0`。
- **PS 5.1 账本带 BOM**：`Set-Content -Encoding utf8` 写 BOM；读取侧用 `utf-8-sig` / 剥 BOM。
- **git-bash ≠ Linux bash**：N12 抖动只在 git-bash 出现；本地验 Linux 用 `wsl -e bash -c ...`（WSL 里 jq 装 `~/bin`，sudo 要密码）。
- **subprocess 的 `bash` 可能解析到 WSL**：套件里 POSIX_BASH 优先 git bash，可用 `BASH_BIN` 覆盖。

## 提交与 CI

- **自动提交时 commit message 必须用英文**（一行主题，必要时正文列要点）；人写的提交不限语言。结尾加 `Co-Authored-By: Claude Code <noreply@anthropic.com>`。
- `.gitattributes` 固定 `.sh` 为 LF；别在 Windows 上把 shell 脚本存成 CRLF。
- CI 在 ubuntu / macos / windows 三 runner 跑同一套 suite；任一平台红，对应矩阵格子不得标 `已验证`。