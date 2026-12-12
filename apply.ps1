param([string]$GamePath = "")
# Blue Prince 简体中文汉化（完整版）- 一键安装：文字 + 房间卡片/标志等贴图 + 场景标题 + 过场视频字幕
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

    # 解除“来自网络”的锁定标记（从 GitHub 下载的 zip 解压后都会带）
    Get-ChildItem -Path $Root -Recurse -File -Force | Unblock-File -ErrorAction SilentlyContinue

    $m = Get-Content -Raw -Encoding UTF8 (Join-Path $Root "manifest.json") | ConvertFrom-Json
    $entries = @($m.entries)

    # 1. 先检查补丁数据完整（不完整就什么都不改）
    Write-Host "[1/5] 检查补丁数据..."
    foreach ($p in $m.parts) {
        $pp = Join-Path $Root ("data\" + $p.name)
        if (-not (Test-Path $pp)) { Write-Host "缺少 data\$($p.name)，请重新下载完整的包。" -ForegroundColor Red; exit 1 }
        if ((Get-FileSha $pp) -ne $p.sha) {
            Write-Host "data\$($p.name) 已损坏，请重新下载。" -ForegroundColor Red; exit 1
        }
    }

    # 2. 检查游戏文件：原版 / 已汉化 / 对不上（游戏更新过）
    Write-Host "[2/5] 检查游戏文件..."
    $state = New-Object System.Collections.ArrayList
    foreach ($e in $entries) {
        if (-not (Test-Path (Join-Path $Data $e.file))) { Write-Host "找不到游戏文件 $($e.file)" -ForegroundColor Red; exit 1 }
        [void]$state.Add((Get-EntryState $Data $e))
    }
    if ($state -contains "other") {
        # 装着旧版本：先用旧版本留下的 backup 还原成原版，再重新检查
        $k = Restore-OldPatch $Root $Data
        if ($k -gt 0) { Write-Host "      检测到旧版本汉化，已用 backup 还原 $k 项，继续安装新版本。" }
        $state = New-Object System.Collections.ArrayList
        foreach ($e in $entries) { [void]$state.Add((Get-EntryState $Data $e)) }
    }
    if ($state -contains "other") {
        $bad = $entries[$state.IndexOf("other")]
        Write-Host "游戏文件 $($bad.file) 和补丁对不上，已停止，没有写入新补丁。" -ForegroundColor Red
        Write-Host "装过旧版本的话：把新版本解压到旧版本的文件夹里（重名文件全部替换），再运行 apply.bat；" -ForegroundColor Yellow
        Write-Host "旧版本文件夹已经删了的话：先在 Steam 里「验证游戏文件完整性」，再运行 apply.bat。" -ForegroundColor Yellow
        exit 1
    }

    # 3. 文字汉化：BepInEx (be.793) + 原版 BluePrinceJP + 三个修复插件 + 中文翻译表 + 字体，逐个文件复制到游戏目录
    #    修复插件职责：
    #    - BluePrinceToggleFix.dll    ：按左 Ctrl 切换中英时清理残留旧提示
    #    - BluePrinceLogicReadFix.dll ：修复 12 处游戏逻辑读取中文 UI 文本导致的术语表/蓝图/解谜异常
    #    - BluePrinceDisplayFix.dll   ：【必装】展示层修正 + 2 项与翻译表强依赖（《黑桥的诅咒》隐藏首字下沉、第二版《奥林迪亚史》按版次隔离涂黑）
    Write-Host "[3/5] 安装文字汉化（BepInEx be.793、原版 BluePrinceJP、修复插件、翻译表、字体）..."
    $gf = (Resolve-Path (Join-Path $Root "game_files")).Path
    $fixesDir = Join-Path $gf "BepInEx\plugins\BluePrinceZHFixes"
    if (Test-Path $fixesDir) {
        foreach ($reqDll in @("BluePrinceLogicReadFix.dll", "BluePrinceDisplayFix.dll")) {
            if (-not (Test-Path (Join-Path $fixesDir $reqDll))) {
                Write-Host "缺少必装修复插件 $reqDll（DisplayFix 与翻译表存在强依赖，不可省略），请重新下载完整包。" -ForegroundColor Red
                exit 1
            }
        }
        Write-Host "      修复插件：LogicReadFix（逻辑读文本）+ DisplayFix（必装展示修正）+ ToggleFix（Ctrl 切换）"
    }
    $n = 0
    foreach ($f in (Get-ChildItem -Path $gf -Recurse -File -Force)) {
        $rel = $f.FullName.Substring($gf.Length).TrimStart("\")
        $dst = Join-Path $GamePath $rel
        $dir = Split-Path -Parent $dst
        if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
        Copy-Item -LiteralPath $f.FullName -Destination $dst -Force
        $n++
    }
    Write-Host "      已复制 $n 个文件。"

    # 4. 备份将被覆盖的原始数据（还原用），然后写入补丁
    if ($state -contains "orig") {
        Write-Host "[4/5] 备份原始数据..."
        $bk = Join-Path $Root "backup"
        New-Item -ItemType Directory -Force -Path $bk | Out-Null
        for ($i = 0; $i -lt $entries.Count; $i++) {
            if ($state[$i] -ne "orig") { continue }
            $e = $entries[$i]
            $f = Join-Path $bk ("{0:D3}.bin" -f $i)
            if ((Test-Path $f) -and ((Get-FileSha $f) -eq $e.origSha)) { continue }   # 旧版本留下的同名备份内容不同，重写
            if ($e.mode -eq "file") {
                Copy-Item -LiteralPath (Join-Path $Data $e.file) -Destination $f -Force
            } else {
                [System.IO.File]::WriteAllBytes($f, (Read-Range (Join-Path $Data $e.file) ([long]$e.offset) ([int]$e.length)))
            }
        }
        Write-Host "[5/5] 写入贴图、场景和视频补丁..."
        for ($i = 0; $i -lt $entries.Count; $i++) {
            if ($state[$i] -ne "orig") { continue }
            $e = $entries[$i]
            $bytes = Get-EntryBytes $Root $e
            if ((Get-Sha $bytes) -ne $e.newSha) { Write-Host "补丁数据校验失败（第 $i 项）" -ForegroundColor Red; exit 1 }
            $target = Join-Path $Data $e.file
            if ($e.mode -eq "file") {
                [System.IO.File]::WriteAllBytes($target, $bytes)
            } else {
                Write-Range $target ([long]$e.offset) $bytes
            }
        }
        for ($i = 0; $i -lt $entries.Count; $i++) {
            if ((Get-EntryState $Data $entries[$i]) -ne "new") {
                Write-Host "写入后校验失败: $($entries[$i].file)，请运行 restore.bat" -ForegroundColor Red; exit 1
            }
        }
    } else {
        Write-Host "[4/5][5/5] 贴图、场景和视频已经是汉化版，跳过。"
    }

    Write-Host ""
    Write-Host "全部完成！文字、贴图、场景标题和过场视频字幕都已换成中文。" -ForegroundColor Green
    Write-Host "第一次启动游戏会比平时慢一两分钟（BepInEx 在生成文件），属正常现象。"
    Write-Host "原始数据备份在本文件夹的 backup 里，想恢复英文请运行 restore.bat，不要删 backup。"
}
catch {
    Write-Host "出错了: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
