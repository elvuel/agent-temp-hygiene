# Seat Temp Policy — 席位临时文件规则（便携版）

> **历史记录，不是规范。** 规范内核已移至 [core/normative-core.md](core/normative-core.md)，实现见 [impl/](impl/)，验收见 [tests/](tests/)。
> 本文件保留为规则的起源与事故记录（背景与动机、旧版内嵌脚本）。粘贴块已对齐新 CLI（`seattemp ref/gc/janitor`）。

> 用途：作为 **skill** 或写入其它 harness 的 **AGENTS.md** 的规则块。
> 目标：多代理/多席位协作时，临时文件不堆积、吃满系统盘。
> 与落盘位置无关：清理由“席位完成 + 无在场引用”触发，而非按天、按盘。

## 背景与动机
本规则源自 agent-registry 项目（d:\projects\agent-registry）多席位自主迭代期间的真实事故与复盘。

- **事故现象**：调度方并发开启多个专家席位（sub-agent）做代码、测试、文档工作。席位会产生大量临时产物——pytest 的 --basetemp 目录、scratch 脚本、下载缓存、中间报告——主要堆积在 %APPDATA%\Local\Temp，也有散落在 D: 等盘的工作目录。席位完成、被 close 之后，这些文件没有任何机制回收，日积月累把 C: 盘吃满，直接中断了主线程的迭代工作。
- **根因**：临时文件的生命周期无人管理。harness 只负责 spawn/close 席位，不会在 close 时清盘；操作系统也不认为这些文件是"可回收"的；而"完成即删"若单独使用又会误伤——生产席位的产物可能仍被在场消费席位引用，直接删会破坏正在进行的协作。
- **因此触发条件必须是双重的**：席位完成对应事项 **且** 无其他在场席位引用其产物，才回收；有引用则推迟到最后一个 consumer 完成。这正是 seat_ref（登记产物与依赖）+ seat_gc（完成时按引用判断回收）两条脚本存在的原因。
- **为什么不做每日清理、不按盘清理**：时间驱动（每日）与位置驱动（某盘）都会漏——事件发生在两次清理之间就会堆积，而非系统盘的目录同样会被填满。规则以"席位完成"这一事件为触发、与落盘位置无关，才能覆盖所有场景。
- **定位**：这是一条跨 harness 的通用卫生规则，既可作为 SKILL（拟名 agent-temp-hygiene / seat-temp-gc）被检索调用，也可整块粘贴进其它 harness 的 AGENTS.md 作为常驻规则。本仓库（agent-temp-hygiene）是该规则的唯一事实源，后续对规则的修订、脚本演进、适配案例都在此累积。
## 何时生效
- 任何代理/席位会产生临时文件（脚本、中间产物、下载、缓存）时。
- 任何调度方回收席位、或席位自报完成时。

## 规则（ imperative ）
1. **集中落盘**：临时产物写入 `<SEAT-TMP-ROOT>/seat-<seatId>/`（默认 `<workspace>/.seat-tmp`，建议放非系统盘，加入 .gitignore）。禁止把大产物直接丢进系统 `%TEMP%`。
2. **登记产物**：生产席位登记目录 `seat_ref.ps1 -Seat <id> -Dir <path>`。
3. **登记依赖**：消费席位登记 `seat_ref.ps1 -Seat <producer> -Consumer <self>`。
4. **完成即清**：席位完成时调度方执行 `seat_gc.ps1 -Seat <finished> -RunningSeats <仍在运行的席位id,...>`。
   - 无在场引用 → 删除该席位目录（无论位置）并清账本。
   - 有在场引用 → 保留，待最后 consumer 完成再清。
5. **兜底（可选）**：`janitor_temp.ps1 -SweepTemp` 清系统 `%TEMP%` 超龄临时项；非主机制。

## 账本
`<SEAT-TMP-ROOT>/ledger.json`：`<seatId> -> { dir, consumers[] }`。PS5.1 兼容（勿用 `ConvertFrom-Json -AsHashtable`）。

## 脚本（可直接落地，路径用 -SeatTmp 覆盖）
### seat_ref.ps1
```powershell
param([Parameter(Mandatory)][string]$Seat,[string]$Dir,[string[]]$Consumer=@(),
      [string]$SeatTmp='<SEAT-TMP-ROOT>')
$lp=Join-Path $SeatTmp 'ledger.json'; $h=@{}
if(Test-Path $lp){ try{ $o=Get-Content $lp -Raw|ConvertFrom-Json
  foreach($p in $o.PSObject.Properties){ $h[$p.Name]=@{dir=$p.Value.dir;consumers=@($p.Value.consumers)} } }catch{ $h=@{} } }
if(-not $h.ContainsKey($Seat)){ $h[$Seat]=@{dir=$Dir;consumers=@()} }
if($Dir){ $h[$Seat].dir=$Dir }
foreach($c in $Consumer){ if($h[$Seat].consumers -notcontains $c){ $h[$Seat].consumers+=$c } }
New-Item -ItemType Directory -Path $SeatTmp -Force|Out-Null
$h|ConvertTo-Json -Depth 6|Set-Content $lp -Encoding utf8
```
### seat_gc.ps1
```powershell
param([Parameter(Mandatory)][string]$Seat,[string[]]$RunningSeats=@(),
      [string]$SeatTmp='<SEAT-TMP-ROOT>')
$lp=Join-Path $SeatTmp 'ledger.json'; $h=@{}
if(Test-Path $lp){ try{ $o=Get-Content $lp -Raw|ConvertFrom-Json
  foreach($p in $o.PSObject.Properties){ $h[$p.Name]=@{dir=$p.Value.dir;consumers=@($p.Value.consumers)} } }catch{ $h=@{} } }
$consumers=@(); $dir=$null
if($h.ContainsKey($Seat)){ $consumers=@($h[$Seat].consumers); $dir=$h[$Seat].dir }
$live=@($RunningSeats|Where-Object{$_ -and $_ -ne $Seat}); $ref=$false
foreach($c in $consumers){ if($live -contains $c){$ref=$true;break} }
if(-not $ref){
  if($dir -and (Test-Path $dir)){ Remove-Item $dir -Recurse -Force }
  $def=Join-Path $SeatTmp ('seat-'+$Seat); if(Test-Path $def){ Remove-Item $def -Recurse -Force }
  if($h.ContainsKey($Seat)){ $h.Remove($Seat) }
  foreach($p in @($h.Keys)){ $h[$p].consumers=@($h[$p].consumers|Where-Object{$_ -ne $Seat}) }
  $h|ConvertTo-Json -Depth 6|Set-Content $lp -Encoding utf8
}
```

## AGENTS.md 粘贴块
```md
## Seat Temp Policy
- 临时产物写 <workspace>/.seat-tmp/seat-<id>/，勿丢系统 %TEMP%。
- 生产登记 seattemp ref -Seat <id> -Dir <path>；消费登记 seattemp ref -Seat <producer> -Consumer <self>。
- 席位完成即 seattemp gc -Seat <finished> -RunningSeats <在场席位>；无引用则删其目录，有引用待最后 consumer。
- 账本 .seat-tmp/ledger.json；实现见 impl/（PS5.1 / POSIX / Python 3）。
```

## 适配说明
- `<SEAT-TMP-ROOT>` 换成目标 harness 的工作区/非系统盘路径；脚本用 `-SeatTmp` 传。
- 非 PowerShell 环境：按账本 schema 用任意语言实现 ref/gc 等价逻辑。
- 并发上限、心跳、完成即 close 等调度约定由调度方另行维护，不在本规则内。


