param([string]$GamePath = "")
# Blue Prince 汉化 - 把贴图、场景和过场视频还原成英文原版（文字汉化可在游戏里按 Ctrl 切换）
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
. (Join-Path $Root "common.ps1")

try {
    $GamePath = Find-Game $GamePath $Root
    $Data = Join-Path $GamePath "BLUE PRINCE_Data"
    Write-Host "游戏目录: $GamePath"
    if (Get-Process -Name "BLUE PRINCE" -ErrorAction SilentlyContinue) {
        Write-Host "请先关闭游戏再运行。" -ForegroundColor Red; exit 1
    }
    $m = Get-Content -Raw -Encoding UTF8 (Join-Path $Root "manifest.json") | ConvertFrom-Json
    $entries = @($m.entries)
    $bk = Join-Path $Root "backup"
    $done = 0; $missing = 0
    for ($i = 0; $i -lt $entries.Count; $i++) {
        $e = $entries[$i]
        $target = Join-Path $Data $e.file
        $s = Get-EntryState $Data $e
        if ($s -eq "orig") { continue }
        if ($s -ne "new") { Write-Host "第 $i 项和补丁对不上，跳过（$($e.file)）" -ForegroundColor Yellow; continue }
        $f = Join-Path $bk ("{0:D3}.bin" -f $i)
        if (-not (Test-Path $f)) { $missing++; continue }
        if ((Get-FileSha $f) -ne $e.origSha) { Write-Host "备份 $f 已损坏，跳过" -ForegroundColor Red; continue }
        if ($e.mode -eq "file") {
            Copy-Item -LiteralPath $f -Destination $target -Force
        } else {
            Write-Range $target ([long]$e.offset) ([System.IO.File]::ReadAllBytes($f))
        }
        $done++
    }
    if ($missing -gt 0) {
        Write-Host "有 $missing 项没有备份（不是用 apply.bat 装的），请在 Steam 里对游戏“验证文件完整性”来恢复原版。" -ForegroundColor Yellow
    }
    Write-Host "已还原 $done 项。" -ForegroundColor Green
}
catch {
    Write-Host "出错了: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
