# 行为验收套件（Conformance Suite）

    python tests/conformance.py

每条不变量（N1–N13）至少一个场景，三份实现跑同一套。缺依赖的实现记 **SKIP**，不算 PASS 也不算 FAIL。

当前实测（2026-12-20）：

| 实现 | 结果 |
|---|---|
| Python | 12/12 PASS |
| PowerShell | 12/12 PASS（锁换独占文件创建后） |
| POSIX（git-bash/Windows） | 11/12，N12 抖动（偶发丢条目/锁超时） |
| POSIX（Linux/WSL Ubuntu-22.04） | 12/12，4/4 全绿 |

锁已从 mkdir 目录换成独占文件创建。PowerShell 随之转绿。POSIX 在 Windows 上仍抖动，但 Linux 同一脚本全绿——残余竞态是 git-bash/Windows 特有，非 POSIX 通用。已修单位错配、set -e 末命令、stat 竞态三个 bug。并发安全场景以 Python 为准；绕法是调度方串行化 ref/gc。

规则：任何一格从 FAIL/SKIP 变 PASS 才能升 `已验证`；内核改动后所有 `已验证` 降回 `未验证`。