# Seat Temp Policy — seat temp-file rule (portable edition)

> **Historical record, not the spec.** The normative core lives in [core/normative-core.md](core/normative-core.md), implementations in [impl/](impl/), conformance in [tests/](tests/).
> This file is kept as the rule's origin and war story (background and motivation, old embedded scripts). The paste block is aligned with the new CLI (`seattemp ref/gc/janitor`).
> Chinese original: [seat-temp-policy.md](seat-temp-policy.md).

> Purpose: a rule block for a **skill**, or for pasting into another harness's **AGENTS.md**.
> Goal: with multi-agent / multi-seat collaboration, temp files do not pile up and fill the system drive.
> Location-independent: cleanup is triggered by "seat finished + no live references", not by day or by drive.

## Background and motivation
This rule originates from real incidents and retrospectives during multi-seat autonomous iteration in the agent-registry project.

- **Incident**: the scheduler opened several expert seats (sub-agents) concurrently for code, test and docs work. Seats produce many temp artifacts — pytest `--basetemp` dirs, scratch scripts, download caches, intermediate reports — mostly in the system temp dir, also scattered on other drives. After a seat finished and was closed, nothing reclaimed these files; over time they filled the system drive and interrupted the main thread's iteration.
- **Root cause**: nobody owned the temp-file lifecycle. The harness only spawns/closes seats and never cleans on close; the OS does not consider these files reclaimable; and "delete on completion" alone misfires — a producer seat's artifacts may still be referenced by a live consumer seat, and deleting them breaks ongoing collaboration.
- **Therefore the trigger must be dual**: reclaim only when the seat has finished its work **and** no other live seat references its artifacts; with references, defer until the last consumer finishes. This is why the two scripts exist: seat_ref (register artifacts and dependencies) and seat_gc (reclaim on completion by reference).
- **Why not daily cleanup, why not per-drive**: time-driven (daily) and location-driven (a given drive) both leak — an event between two cleanups piles up, and non-system-drive directories fill just the same. Triggering on the "seat finished" event, independent of location, is what covers every case.
- **Positioning**: this is a cross-harness hygiene rule. It can be retrieved as a SKILL (proposed names agent-temp-hygiene / seat-temp-gc), or pasted whole into another harness's AGENTS.md as a standing rule. This repo (agent-temp-hygiene) is the single source of truth; later revisions, script evolution and adaptation cases accumulate here.

## When it applies
- Any agent/seat that produces temp files (scripts, intermediate artifacts, downloads, caches).
- Any scheduler reclaiming a seat, or a seat reporting completion.

## Rule (imperative)
1. **Centralized landing**: temp artifacts go to `<SEAT-TMP-ROOT>/seat-<seatId>/` (default `<workspace>/.seat-tmp`, preferably a non-system drive, gitignored). Never drop large artifacts straight into the system temp dir.
2. **Register artifacts**: producer seat runs `seat_ref.ps1 -Seat <id> -Dir <path>`.
3. **Register dependencies**: consumer seat runs `seat_ref.ps1 -Seat <producer> -Consumer <self>`.
4. **Reclaim on completion**: on seat completion the scheduler runs `seat_gc.ps1 -Seat <finished> -RunningSeats <still-running seat ids,...>`.
   - No live reference → delete that seat's directory (wherever it is) and clear the ledger entry.
   - Live reference → keep, until the last consumer completes.
5. **Fallback (optional)**: `janitor_temp.ps1 -SweepTemp` sweeps over-age system-temp items; not the primary mechanism.

## Ledger
`<SEAT-TMP-ROOT>/ledger.json`: `<seatId> -> { dir, consumers[] }`. PS 5.1 compatible (do not use `ConvertFrom-Json -AsHashtable`).

## Scripts (drop-in, override path with -SeatTmp)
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

## AGENTS.md paste block
```md
## Seat Temp Policy
- Temp artifacts go to <workspace>/.seat-tmp/seat-<id>/, never the system temp dir.
- Producer registers with seattemp ref -Seat <id> -Dir <path>; consumer with seattemp ref -Seat <producer> -Consumer <self>.
- On seat completion run seattemp gc -Seat <finished> -RunningSeats <live seats>; no reference deletes its dir, with reference defer to the last consumer.
- Ledger at .seat-tmp/ledger.json; implementations in impl/ (PS5.1 / POSIX / Python 3).
```

## Adaptation notes
- Replace `<SEAT-TMP-ROOT>` with the target harness's workspace / non-system-drive path; pass it to scripts via `-SeatTmp`.
- Non-PowerShell environments: implement ref/gc equivalently in any language against the ledger schema.
- Concurrency caps, heartbeats, close-on-completion and other scheduling conventions are owned by the scheduler, not by this rule.