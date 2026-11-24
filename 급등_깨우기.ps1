# 급등 일지 20:20 기록을 위해 PC 를 깨워 두는 작업(예약 작업 GiupChujeok_SurgeWake, 평일 20:15, WakeToRun).
# 2026-11-24: 11-23 은 19:00 에 PC 가 절전 → 다음날 12:02 까지 안 깨서 20:20 기록이 통째로 비었다(키움 순위 API 는 오늘 단면만 → 지난날은 못 만든다).
# 하는 일: ① 절전으로 못 들어가게 잡고(SetThreadExecutionState) ② 뷰어(예약 작업 GiupChujeok_Viewer)가 안 떠 있으면 띄우고
#          ③ 오늘 기록이 확정될 때까지(또는 SURGE_LAST 쯤인 22:30 까지) 기다린 뒤 놓아 준다. 기록 자체는 뷰어의 자동 루프가 한다(서버.py _surge_auto_loop).
# 완전히 꺼진 PC(시작 메뉴 '전원 끄기' = 하이브리드 종료)는 못 깨운다 — 절전 · 최대 절전만(PC · BIOS 가 절전 해제 타이머를 허용해야).
param([int]$Port = 8765, [string]$Until = '22:30')
$ErrorActionPreference = 'Continue'
Add-Type -Namespace Win -Name Pwr -MemberDefinition '[System.Runtime.InteropServices.DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
$ES_CONT = [uint32]2147483648; $ES_SYS = [uint32]1
[void][Win.Pwr]::SetThreadExecutionState($ES_CONT -bor $ES_SYS)      # 이 스크립트가 도는 동안 절전 금지
$log = Join-Path $PSScriptRoot '개인\급등일지\wake.log'
function W($m) { try { Add-Content -LiteralPath $log -Value ("{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $m) -Encoding UTF8 } catch {} }
function Surge { try { Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/surge" -TimeoutSec 8 } catch { $null } }
try {
    W '깸 — 뷰어 확인'
    $s = Surge
    if (-not $s) {
        W '뷰어 응답 없음 — GiupChujeok_Viewer 시작'
        try { Start-ScheduledTask -TaskName GiupChujeok_Viewer } catch { W ('시작 실패: ' + $_.Exception.Message) }
    }
    $end = [datetime]::ParseExact((Get-Date -Format 'yyyy-MM-dd') + ' ' + $Until, 'yyyy-MM-dd HH:mm', $null)
    while ((Get-Date) -lt $end) {
        Start-Sleep -Seconds 45
        $s = Surge
        # 20:10 뒤인데 아직 만들 때(due)가 아니면 = 오늘 기록 확정(또는 휴장)
        if ($s -and (Get-Date).TimeOfDay -ge [timespan]'20:10' -and -not $s.due) { W ('오늘 기록 확정 — 그만 잡는다 (today_rec=' + $s.today_rec + ')'); break }
    }
    if ((Get-Date) -ge $end) { W ('기다림 끝 ' + $Until + ' — 놓아 준다') }
} finally {
    [void][Win.Pwr]::SetThreadExecutionState($ES_CONT)
}
