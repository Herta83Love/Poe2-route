param([Parameter(Mandatory)][string]$ExpectedVersion)
$ErrorActionPreference = 'Stop'
$stage = Join-Path $(if ($env:RUNNER_TEMP) {$env:RUNNER_TEMP} else {$env:TEMP}) ('poe2-smoke-' + [guid]::NewGuid())
$null = New-Item -ItemType Directory -Path $stage
$env:APPDATA = Join-Path $stage config
$install = Join-Path $stage app
$setup = (Resolve-Path 'dist\installer\PoE2RouteSetup.exe').Path
$sample = (Resolve-Path 'samples\campaign-en.log').Path
function Run($file, $arguments) {
    $p = Start-Process -FilePath $file -ArgumentList $arguments -WindowStyle Hidden -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw "$file exited with $($p.ExitCode)" }
}
try {
    $flags = @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',('/DIR="{0}"' -f $install),'/NOICONS')
    Run $setup $flags
    $exe = Join-Path $install PoE2LevelingOverlay.exe
    $ini = Join-Path $install installed-release.ini
    if (-not ((Get-Content -LiteralPath $ini) -contains "Version=$ExpectedVersion")) { throw 'Missing installed release version' }
    Run $exe '--validate'
    $cfg = Join-Path $env:APPDATA 'poe2-leveling-overlay\settings.json'
    $null = New-Item -ItemType Directory -Path (Split-Path -Parent $cfg) -Force
    $seed = '{"font_size":19,"width":520,"height":240,"opacity":0.65,"progress":{"cursor":9}}'
    [IO.File]::WriteAllText($cfg, $seed)
    (Get-Content -LiteralPath $ini -Raw).Replace("Version=$ExpectedVersion","Version=0.1.0") | Set-Content -LiteralPath $ini
    Run $setup ($flags + @('/NOCLOSEAPPLICATIONS','/NORESTARTAPPLICATIONS','/AUTOUPDATE=1','/RELAUNCH=0'))
    if (-not ((Get-Content -LiteralPath $ini) -contains "Version=$ExpectedVersion")) { throw 'Upgrade did not write new version' }
    if ((Get-Content -LiteralPath $cfg -Raw) -ne $seed) { throw 'Upgrade modified user settings/progress' }

    $replay = Join-Path $stage replay.json
    Run $exe @('--replay',('"{0}"' -f $sample),'--headless','--interval','0','--settings',('"{0}"' -f $replay))
    $state = Get-Content -LiteralPath $replay -Raw | ConvertFrom-Json
    if ($state.progress.cursor -lt 130) { throw "Replay ended early at $($state.progress.cursor)" }
    Write-Host "Verified setup $ExpectedVersion, silent upgrade, unchanged settings and replay ($($state.progress.cursor))."
} finally {
    $uninstall = Join-Path $install unins000.exe
    if (Test-Path -LiteralPath $uninstall) { Run $uninstall @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART') }
}
