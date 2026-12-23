# seattemp.ps1 —
# usage: seattemp.ps1 ref|gc|janitor|history ... Seat Temp 参考实现（PowerShell 5.1 兼容）
# 规范：core/normative-core.md
<#
  seattemp ref     -Seat <id> [-Dir <path>] [-Consumer <id>]... [-Root <path>]
  seattemp gc      -Seat <id> [-RunningSeats <id>]... [-Root <path>]
  seattemp janitor [-Root <path>] [-OlderThanDays <n>] [-SweepTemp] [-SweepOrphans] [-DryRun]
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory)][ValidateSet('ref','gc','janitor','history')][string]$Verb,
  [string]$History,
  [switch]$Clear,
  [string]$Seat,
  [string]$Dir,
  [string[]]$Consumer = @(),
  [string[]]$RunningSeats = @(),
  [string]$Root,
  [int]$OlderThanDays = 7,
  [switch]$SweepTemp,
  [switch]$SweepOrphans,
  [switch]$DryRun
)

$ErrorActionPreference = 'Stop'

# --- Root 解析（N0）：-Root > $env:SEAT_TMP_ROOT > <cwd>/.seat-tmp ---
if (-not $Root) { $Root = $env:SEAT_TMP_ROOT }
if (-not $Root) { $Root = Join-Path (Get-Location).Path '.seat-tmp' }

$LedgerPath = Join-Path $Root 'ledger.json'
$LockPath   = Join-Path $Root '.lock'

# --- N12：排他锁（mkdir 原子性），30s 陈旧可破 ---
function Enter-SeatLock {
  param([string]$Path, [string]$RootDir, [int]$TimeoutSec = 30)
  if (Test-Path -LiteralPath $RootDir -PathType Leaf) { throw "seattemp: root is not a directory ($RootDir)" }
  if (-not (Test-Path -LiteralPath $RootDir)) {
    New-Item -ItemType Directory -Path $RootDir -Force | Out-Null
  }
  $sw = [Diagnostics.Stopwatch]::StartNew()
  while ($true) {
    try { New-Item -ItemType File -Path $Path -ErrorAction Stop | Out-Null; return }
    catch {
      if ($sw.Elapsed.TotalSeconds -gt $TimeoutSec) { [Console]::Error.WriteLine("seattemp: lock timeout ($Path)"); exit 3 }
      $it = Get-Item -LiteralPath $Path -ErrorAction SilentlyContinue
      if ($it -and ((Get-Date) - $it.LastWriteTime).TotalSeconds -gt $TimeoutSec) {
        Remove-Item -LiteralPath $Path -Recurse -Force -ErrorAction SilentlyContinue
      }
      Start-Sleep -Milliseconds 50
    }
  }
}
function Release-SeatLock { param([string]$Path)
  Remove-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue }

# --- N9：损坏容错；不可解析即视为空账本 ---
function Read-Ledger {
  param([string]$Path)
  $h = [ordered]@{}
  if (-not (Test-Path -LiteralPath $Path)) { return $h }
  try {
    $o = Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
    if ($null -eq $o) { return $h }
    foreach ($p in $o.PSObject.Properties) {
      $c = @()
      if ($p.Value.consumers) { $c = @($p.Value.consumers | ForEach-Object { [string]$_ }) }
      $d = $null
      if ($p.Value.PSObject.Properties['dir'] -and $p.Value.dir) { $d = [string]$p.Value.dir }
      $h[$p.Name] = @{ dir = $d; consumers = $c }
    }
  } catch { $h = [ordered]@{} }
  return $h
}

function Write-Ledger {
  param([string]$Path, $Ledger)
  # PS5.1 的 Set-Content -Encoding utf8 带 BOM；读取侧须容忍（见 impl/README.md 互操作约定）
  # 临时文件 + 原子替换：避免并发下截断成 0 字节；IOException 重试
  $tmp = "$Path.$PID.tmp"
  for ($i = 0; $i -lt 10; $i++) {
    try {
      $Ledger | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $tmp -Encoding utf8
      Move-Item -LiteralPath $tmp -Destination $Path -Force
      return
    } catch [System.IO.IOException] {
      Start-Sleep -Milliseconds 20
    }
  }
  throw "seattemp: ledger write failed after retries ($Path)"
}

function Remove-SeatDir {
  param([string]$Target, [switch]$IsDry)
  if (-not $Target) { return }
  if (-not (Test-Path -LiteralPath $Target)) { return }
  if ($IsDry) { Write-Host "[dry] rm -rf $Target"; return }
  Remove-Item -LiteralPath $Target -Recurse -Force -ErrorAction SilentlyContinue
}

switch ($Verb) {

  'ref' {
    if (-not $Seat) { throw 'seattemp ref: -Seat is required' }
    Enter-SeatLock -Path $LockPath -RootDir $Root
    try {
      $h = Read-Ledger -Path $LedgerPath
      if (-not $h.Contains($Seat)) { $h[$Seat] = @{ dir = $null; consumers = @() } }
      if ($Dir) { $h[$Seat].dir = $Dir }                       # N2
      foreach ($c in $Consumer) {                              # N3 去重
        if ($c -and $h[$Seat].consumers -notcontains $c) { $h[$Seat].consumers += $c }
      }
      Write-Ledger -Path $LedgerPath -Ledger $h
    } finally { Release-SeatLock -Path $LockPath }
  }

  'gc' {
    if (-not $Seat) { throw 'seattemp gc: -Seat is required' }
    Enter-SeatLock -Path $LockPath -RootDir $Root
    try {
      $h = Read-Ledger -Path $LedgerPath
      $consumers = @(); $dir = $null
      if ($h.Contains($Seat)) { $consumers = @($h[$Seat].consumers); $dir = $h[$Seat].dir }

      # N4：仅当无在场消费者才回收
      $live = @($RunningSeats | Where-Object { $_ -and $_ -ne $Seat })
      $referenced = $false
      foreach ($c in $consumers) { if ($live -contains $c) { $referenced = $true; break } }
      if ($referenced) { return }                              # N5 推迟

      Remove-SeatDir -Target $dir -IsDry:$DryRun
      Remove-SeatDir -Target (Join-Path $Root ('seat-' + $Seat)) -IsDry:$DryRun   # N10
      if ($DryRun) { return }

      $wasRegistered = $h.Contains($Seat)                       # N14: only a registered seat is a reclaim
      if ($wasRegistered) { $h.Remove($Seat) }                  # N7
      foreach ($k in @($h.Keys)) {
        $h[$k].consumers = @($h[$k].consumers | Where-Object { $_ -ne $Seat })   # N7
      }
      Write-Ledger -Path $LedgerPath -Ledger $h
      if ($wasRegistered) {
        $hp = if ($History) { $History } else { if ($env:SEAT_HISTORY) { $env:SEAT_HISTORY } else { Join-Path $Root 'history.log' } }   # N14
        $par = Split-Path -Parent $hp
        if ($par) { New-Item -ItemType Directory -Force -Path $par | Out-Null }
        $line = ((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')) + " seat=$Seat dir=$dir consumers=$($consumers -join ',')"
        [IO.File]::AppendAllText($hp, $line + [Environment]::NewLine, (New-Object Text.UTF8Encoding($false)))
      }
    } finally { Release-SeatLock -Path $LockPath }
  }

  'history' {
    $hp = if ($History) { $History } else { Join-Path $Root 'history.log' }   # N14
    if ($Clear) { Remove-Item -LiteralPath $hp -Force -ErrorAction SilentlyContinue }
    elseif (Test-Path -LiteralPath $hp) { Get-Content -LiteralPath $hp }
  }

  'janitor' {
    # N11：兜底，非主机制
    if ($SweepTemp) {
      $tmp = [System.IO.Path]::GetTempPath()
      $cutoff = (Get-Date).AddDays(-$OlderThanDays)
      Get-ChildItem -LiteralPath $tmp -Force -ErrorAction SilentlyContinue |
        Where-Object { $_.LastWriteTime -lt $cutoff } |
        ForEach-Object { Remove-SeatDir -Target $_.FullName -IsDry:$DryRun }
    }
    if ($SweepOrphans -and (Test-Path -LiteralPath $Root)) {
      $known = @((Read-Ledger -Path $LedgerPath).Keys)
      Get-ChildItem -LiteralPath $Root -Directory -Filter 'seat-*' -ErrorAction SilentlyContinue |
        ForEach-Object {
          $id = $_.Name.Substring(5)
          if ($known -notcontains $id) { Remove-SeatDir -Target $_.FullName -IsDry:$DryRun }
        }
    }
  }
}
exit 0