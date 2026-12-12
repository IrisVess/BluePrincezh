# 共用函数（apply.ps1 / restore.ps1 都会加载）
function Read-Range([string]$path, [long]$off, [int]$len) {
    $fs = [System.IO.File]::Open($path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
    try {
        [void]$fs.Seek($off, [System.IO.SeekOrigin]::Begin)
        $buf = New-Object byte[] $len
        $got = 0
        while ($got -lt $len) {
            $n = $fs.Read($buf, $got, $len - $got)
            if ($n -le 0) { throw "文件太短: $path" }
            $got += $n
        }
        return ,$buf
    } finally { $fs.Close() }
}

function Write-Range([string]$path, [long]$off, [byte[]]$data) {
    $fs = [System.IO.File]::Open($path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
    try {
        [void]$fs.Seek($off, [System.IO.SeekOrigin]::Begin)
        $fs.Write($data, 0, $data.Length)
        $fs.Flush()
    } finally { $fs.Close() }
}

$script:Sha = [System.Security.Cryptography.SHA256]::Create()
function Get-Sha([byte[]]$b) {
    return ([System.BitConverter]::ToString($script:Sha.ComputeHash($b))).Replace("-", "").ToLower()
}

function Get-FileSha([string]$path) {
    return (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToLower()
}

# 补丁数据：一段补丁可能分布在多个 data\*.bin 分片里（segments = [分片名, 分片内偏移, 长度]）
function Get-EntryBytes($Root, $e) {
    $ms = New-Object System.IO.MemoryStream
    foreach ($s in $e.segments) {
        $b = Read-Range (Join-Path $Root ("data\" + $s[0])) ([long]$s[1]) ([int]$s[2])
        $ms.Write($b, 0, $b.Length)
    }
    return ,$ms.ToArray()
}

# 当前游戏文件相对这一项补丁的状态：new（已汉化）/ orig（原版）/ other（对不上）
function Get-EntryState($Data, $e) {
    $target = Join-Path $Data $e.file
    if ($e.mode -eq "file") {
        $cur = Get-FileSha $target
    } else {
        $cur = Get-Sha (Read-Range $target ([long]$e.offset) ([int]$e.length))
    }
    if ($cur -eq $e.newSha) { return "new" }
    if ($cur -eq $e.origSha) { return "orig" }
    return "other"
}

function Find-Game([string]$GamePath, [string]$Root) {
    if ($GamePath -ne "" -and (Test-Path (Join-Path $GamePath "BLUE PRINCE_Data"))) { return $GamePath }
    $cands = New-Object System.Collections.ArrayList
    [void]$cands.Add((Join-Path $Root ".."))
    # Steam 库（包括其他盘的库）
    try {
        $steam = (Get-ItemProperty -Path "HKCU:\Software\Valve\Steam" -ErrorAction Stop).SteamPath
        if ($steam) {
            $steam = $steam -replace "/", "\"
            [void]$cands.Add((Join-Path $steam "steamapps\common\Blue Prince"))
            $vdf = Join-Path $steam "steamapps\libraryfolders.vdf"
            if (Test-Path $vdf) {
                foreach ($mm in [regex]::Matches((Get-Content -Raw $vdf), '"path"\s+"([^"]+)"')) {
                    $lib = $mm.Groups[1].Value -replace "\\\\", "\"
                    [void]$cands.Add((Join-Path $lib "steamapps\common\Blue Prince"))
                }
            }
        }
    } catch { }
    foreach ($c in $cands) {
        if (Test-Path (Join-Path $c "BLUE PRINCE_Data")) { return (Resolve-Path $c).Path }
    }
    while ($true) {
        $p = (Read-Host "请输入游戏目录（包含 BLUE PRINCE.exe 的文件夹）").Trim().Trim('"')
        if ($p -ne "" -and (Test-Path (Join-Path $p "BLUE PRINCE_Data"))) { return $p }
        Write-Host "这个目录里没有 BLUE PRINCE_Data，请重新输入。" -ForegroundColor Yellow
    }
}

# 覆盖安装：新版本解压到旧版本文件夹里，用旧版本留下的 backup 先把旧补丁还原成原版。
# 旧版本的清单在 old_manifests 里；备份按内容（SHA-256）对应，校验不过的不写。
function Restore-OldPatch($Root, $Data) {
    $bk = Join-Path $Root "backup"
    $od = Join-Path $Root "old_manifests"
    if (-not (Test-Path $bk) -or -not (Test-Path $od)) { return 0 }
    $pool = @{}
    foreach ($f in (Get-ChildItem -LiteralPath $bk -Filter "*.bin" -File)) { $pool[(Get-FileSha $f.FullName)] = $f.FullName }
    $done = 0
    foreach ($mf in (Get-ChildItem -LiteralPath $od -Filter "*.json" -File)) {
        $om = Get-Content -Raw -Encoding UTF8 -LiteralPath $mf.FullName | ConvertFrom-Json
        foreach ($e in @($om.entries)) {
            if (-not $pool.ContainsKey($e.origSha)) { continue }
            if (-not (Test-Path (Join-Path $Data $e.file))) { continue }
            try { $s = Get-EntryState $Data $e } catch { continue }
            if ($s -ne "new") { continue }
            $target = Join-Path $Data $e.file
            if ($e.mode -eq "file") {
                Copy-Item -LiteralPath $pool[$e.origSha] -Destination $target -Force
            } else {
                Write-Range $target ([long]$e.offset) ([System.IO.File]::ReadAllBytes($pool[$e.origSha]))
            }
            $done++
        }
    }
    return $done
}
