#!/usr/bin/env bash
# seattemp.sh —
# usage: seattemp.sh ref|gc|janitor|history ... Seat Temp 参考实现（POSIX sh / bash）
# 规范：core/normative-core.md
# 硬依赖：jq（见 matrix/adapters.md 的依赖列）
#
#   seattemp.sh ref     -Seat <id> [-Dir <path>] [-Consumer <id>]... [-Root <path>]
#   seattemp.sh gc      -Seat <id> [-RunningSeats <id>]... [-Root <path>]
#   seattemp.sh janitor [-Root <path>] [-OlderThanDays <n>] [-SweepTemp] [-SweepOrphans] [-DryRun]
set -euo pipefail

VERB="" SEAT="" DIR="" ROOT="" OLDER=7
CONSUMERS=() RUNNING=()
SWEEP_TEMP=0 SWEEP_ORPH=0 DRY=0 HIST="" CLEAR=0

while [ $# -gt 0 ]; do
  case "$1" in
    ref|gc|janitor|history) VERB="$1"; shift ;;
    -Seat) SEAT="${2:-}"; shift 2 ;;
    -Dir) DIR="${2:-}"; shift 2 ;;
    -Consumer) CONSUMERS+=("${2:-}"); shift 2 ;;
    -RunningSeats) RUNNING+=("${2:-}"); shift 2 ;;
    -Root) ROOT="${2:-}"; shift 2 ;;
    -OlderThanDays) OLDER="${2:-7}"; shift 2 ;;
    -SweepTemp) SWEEP_TEMP=1; shift ;;
    -SweepOrphans) SWEEP_ORPH=1; shift ;;
    -History) HIST="${2:-}"; shift 2 ;;
    -Clear) CLEAR=1; shift ;;
    -DryRun) DRY=1; shift ;;
    *) echo "seattemp: unknown arg $1" >&2; exit 2 ;;
  esac
done

[ -n "$VERB" ] || { echo "seattemp: verb required (ref|gc|janitor)" >&2; exit 2; }

# Root 解析（N0）
if [ -z "$ROOT" ]; then ROOT="${SEAT_TMP_ROOT:-}"; fi
if [ -z "$ROOT" ]; then ROOT="$(pwd)/.seat-tmp"; fi

LP="$ROOT/ledger.json"
LOCK="$ROOT/.lock"
LOCK_TIMEOUT=30

mkdir -p "$ROOT"

# --- N12：排他锁 ---
acquire() {
  local waited=0
  # 独占文件创建（noclobber：存在即失败），原子
  while ! ( set -o noclobber; : > "$LOCK" ) 2>/dev/null; do
    if [ $waited -ge $((LOCK_TIMEOUT * 1000)) ]; then   # waited 为毫秒，LOCK_TIMEOUT 为秒
      echo "seattemp: lock timeout ($LOCK)" >&2; exit 3
    fi
    sleep 0.05; waited=$((waited + 50))   # 毫秒整数，避免浮点进 [ ]
    if [ -f "$LOCK" ]; then
      local age
      # stat 兜底 0：-f 测试与 stat 之间锁可能已被持有者删除，算术展开为空会触发 set -e
      age=$(( $(date +%s) - $(stat -c %Y "$LOCK" 2>/dev/null || stat -f %m "$LOCK" 2>/dev/null || echo 0) ))
      # || true：否则条件为假时 if 体返回 1，set -e 会杀掉等待中的进程
      [ "$age" -gt "$LOCK_TIMEOUT" ] && rm -f "$LOCK" || true
    fi
  done
}
HELD=0
# trap 先于 acquire 注册，消除 acquire→trap 之间的泄漏窗口；HELD 保证只删自己的锁
trap 'if [ "$HELD" = 1 ]; then rm -f "$LOCK" 2>/dev/null || true; fi' EXIT
release() { rm -f "$LOCK" 2>/dev/null || true; }

# --- N9：损坏容错 ---
# 去掉可能的 BOM（PowerShell 实现写出的账本带 BOM，jq 不识别）
ledger_raw() {
  # BSD sed does not understand \xHH; strip BOM by byte prefix instead
  if [ "$(head -c3 "$LP" 2>/dev/null | od -An -tx1 | tr -d ' \n')" = "efbbbf" ]; then
    tail -c +4 "$LP" 2>/dev/null || true
  else
    cat "$LP" 2>/dev/null || true
  fi
}
ledger_or_empty() {
  local raw; raw=$(ledger_raw)
  if [ -n "$raw" ] && printf '%s' "$raw" | jq -e . >/dev/null 2>&1; then printf '%s' "$raw"; else echo '{}'; fi
}

rm_seat_dir() {
  local t="$1"
  [ -n "$t" ] || return 0
  [ -e "$t" ] || return 0
  if [ "$DRY" -eq 1 ]; then echo "[dry] rm -rf $t"; return 0; fi
  rm -rf "$t" 2>/dev/null || true
}

command -v jq >/dev/null 2>&1 || { echo "seattemp: jq required (brew/apt install jq), or use impl/python/seattemp.py" >&2; exit 2; }

case "$VERB" in
ref)
  [ -n "$SEAT" ] || { echo "seattemp ref: -Seat is required" >&2; exit 2; }
  acquire; HELD=1
  CJ='[]'
  for c in ${CONSUMERS[@]+"${CONSUMERS[@]}"}; do
    [ -n "$c" ] || continue
    if ! jq -e --arg c "$c" 'index($c)' <<<"$CJ" >/dev/null; then
      CJ=$(jq -c --arg c "$c" '. + [$c]' <<<"$CJ")
    fi
  done
  ledger_or_empty | jq \
    --arg s "$SEAT" --arg d "$DIR" --argjson cs "$CJ" '
      .[$s] //= {dir: null, consumers: []}
      | (if $d == "" then . else .[$s].dir = $d end)
      | .[$s].consumers = (.[$s].consumers + ($cs - .[$s].consumers))
    ' > "$LP.tmp" && mv "$LP.tmp" "$LP"
  ;;

gc)
  [ -n "$SEAT" ] || { echo "seattemp gc: -Seat is required" >&2; exit 2; }
  acquire; HELD=1
  CUR=$(ledger_or_empty)
  DIRV=$(jq -r --arg s "$SEAT" '.[$s].dir // empty' <<<"$CUR")
  CONS=$(jq -r --arg s "$SEAT" '(.[$s].consumers // [])[]' <<<"$CUR")

  REFERENCED=0
  for c in ${CONS}; do
    for r in ${RUNNING[@]+"${RUNNING[@]}"}; do
      [ "$r" = "$SEAT" ] && continue
      [ "$c" = "$r" ] && { REFERENCED=1; break; }
    done
    [ "$REFERENCED" -eq 1 ] && break
  done
  [ "$REFERENCED" -eq 1 ] && exit 0 || true   # N4/N5 推迟

  rm_seat_dir "$DIRV"
  rm_seat_dir "$ROOT/seat-$SEAT"       # N10
  [ "$DRY" -eq 1 ] && exit 0 || true

  jq --arg s "$SEAT" 'del(.[$s]) | with_entries(.value.consumers |= map(select(. != $s)))' \
    <<<"$CUR" > "$LP.tmp" && mv "$LP.tmp" "$LP"
  # N14：只有登记过的席位才算回收，才追加历史行
  HP="${HIST:-${SEAT_HISTORY:-$ROOT/history.log}}"   # N14
  mkdir -p "$(dirname "$HP")"
  if jq -e --arg s "$SEAT" 'has($s)' <<<"$CUR" >/dev/null 2>&1; then
    echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) seat=$SEAT dir=$DIRV consumers=$(echo $CONS | tr ' ' ',')" >> "$HP"
  fi
  ;;

history)
  HP="${HIST:-${SEAT_HISTORY:-$ROOT/history.log}}"   # N14
  if [ "$CLEAR" -eq 1 ]; then rm -f "$HP"; elif [ -f "$HP" ]; then cat "$HP"; fi
  ;;

janitor)
  if [ "$SWEEP_TEMP" -eq 1 ]; then
    TMPD="${TMPDIR:-/tmp}"
    find "$TMPD" -mindepth 1 -maxdepth 1 -mtime "+$OLDER" -print 2>/dev/null |
      while IFS= read -r p; do rm_seat_dir "$p"; done
  fi
  if [ "$SWEEP_ORPH" -eq 1 ]; then
    KNOWN=$(ledger_or_empty | jq -r 'keys[]' 2>/dev/null || true)
    for d in "$ROOT"/seat-*; do
      [ -d "$d" ] || continue
      id=${d##*/seat-}
      printf '%s\n' $KNOWN | grep -Fxq "$id" || rm_seat_dir "$d"
    done
  fi
  ;;
esac
exit 0