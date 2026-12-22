[CmdletBinding()]
param(
    [string]$Python,
    [string]$VenvPath,
    [string]$ConfigPath,
    [string]$DataRoot,
    [string]$HardwareRoot,
    [string]$PianoRoot,
    [ValidateSet('dialog', 'file')][string]$PianoResults,
    [switch]$SkipController,
    [switch]$SkipPiano,
    [switch]$ForceController
)
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
if (-not $VenvPath) { $VenvPath = Join-Path $taskRoot '.venv' }
if (-not $ConfigPath) { $ConfigPath = Join-Path $taskRoot '.local\mcp.config.json' }
$VenvPath = [System.IO.Path]::GetFullPath($VenvPath)
$ConfigPath = [System.IO.Path]::GetFullPath($ConfigPath)
$taskVenvPython = Join-Path $VenvPath 'Scripts\python.exe'
if (Test-Path -LiteralPath $ConfigPath) {
    if ((Get-Item -LiteralPath $ConfigPath).Length -gt 1MB) {
        throw 'Existing config exceeds 1 MiB; nothing installed.'
    }
    $taskDocument = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $taskDocument.mcpServers) { throw 'Config requires an mcpServers object.' }
    $taskPrevious = $taskDocument.mcpServers.'flstudio-phase-a'
    if ($taskPrevious -and ($taskPrevious.args[0] -ne '-m' -or
        $taskPrevious.args[1] -ne 'flstudio_mcp' -or $taskPrevious.args[2] -ne 'serve')) {
        throw 'Existing entry is not the managed FL MCP module; nothing installed.'
    }
    foreach ($taskName in @('FL_MCP_REQUEST_PORT', 'FL_MCP_RESPONSE_PORT', 'FL_MCP_TIMEOUT',
        'FL_MCP_LOG_DIR', 'FL_MCP_PIANO_ROOT', 'FL_MCP_PIANO_STATE', 'FL_MCP_PIANO_RESULTS',
        'FL_MCP_ARTIFACT_ROOT', 'FL_MCP_SONG_ROOT', 'FL_MCP_FFMPEG')) {
        if (-not [Environment]::GetEnvironmentVariable($taskName, 'Process') -and
            $taskPrevious.env.$taskName) {
            [Environment]::SetEnvironmentVariable($taskName, $taskPrevious.env.$taskName, 'Process')
        }
    }
}
if ($DataRoot) {
    $DataRoot = [System.IO.Path]::GetFullPath($DataRoot)
    $env:FL_MCP_LOG_DIR = Join-Path $DataRoot 'logs'
    $env:FL_MCP_PIANO_STATE = Join-Path $DataRoot 'piano'
    $env:FL_MCP_ARTIFACT_ROOT = Join-Path $DataRoot 'artifacts'
    $env:FL_MCP_SONG_ROOT = Join-Path $DataRoot 'songs'
} else {
    $taskData = Join-Path $taskRoot '.local\data'
    if (-not $env:FL_MCP_LOG_DIR) { $env:FL_MCP_LOG_DIR = Join-Path $taskData 'logs' }
    if (-not $env:FL_MCP_PIANO_STATE) { $env:FL_MCP_PIANO_STATE = Join-Path $taskData 'piano' }
    if (-not $env:FL_MCP_ARTIFACT_ROOT) { $env:FL_MCP_ARTIFACT_ROOT = Join-Path $taskData 'artifacts' }
    if (-not $env:FL_MCP_SONG_ROOT) { $env:FL_MCP_SONG_ROOT = Join-Path $taskData 'songs' }
}
if ($PianoRoot) { $env:FL_MCP_PIANO_ROOT = [System.IO.Path]::GetFullPath($PianoRoot) }
if ($PianoResults) { $env:FL_MCP_PIANO_RESULTS = $PianoResults }
if (-not $Python) {
    if (Test-Path -LiteralPath $taskVenvPython) { $Python = $taskVenvPython }
    else {
        $taskCandidates = @(
            "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
            "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
            "$env:LOCALAPPDATA\Programs\Python\Python310\python.exe")
        $Python = $taskCandidates | Where-Object { Test-Path -LiteralPath $_ } |
            Select-Object -First 1
    }
}
if (-not $Python) { throw 'Pass -Python with Windows x64 Python3.10..3.12.' }
& $Python (Join-Path $PSScriptRoot 'Verify-Runtime.py')
if ($LASTEXITCODE -ne 0) { throw 'Unsupported Python runtime.' }
$taskOffline = Test-Path -LiteralPath (Join-Path $taskRoot 'release-manifest.json')
if ($taskOffline) {
    & $Python (Join-Path $PSScriptRoot 'Verify-Release.py') $taskRoot
    if ($LASTEXITCODE -ne 0) { throw 'Offline release integrity/runtime verification failed.' }
}
if (-not (Test-Path -LiteralPath $taskVenvPython)) {
    & $Python -m venv $VenvPath
    if ($LASTEXITCODE -ne 0) { throw 'venv creation failed.' }
}
& $taskVenvPython (Join-Path $PSScriptRoot 'Verify-Runtime.py')
if ($LASTEXITCODE -ne 0) { throw 'Unsupported existing venv.' }
if ($taskOffline) {
    & $taskVenvPython (Join-Path $PSScriptRoot 'Verify-Release.py') $taskRoot
    if ($LASTEXITCODE -ne 0) { throw 'Release does not match existing venv runtime.' }
    & $taskVenvPython -m pip install --no-index --find-links (Join-Path $taskRoot 'wheels') `
        --require-hashes -r (Join-Path $taskRoot 'requirements-hashed.lock')
} else {
    & $taskVenvPython -m pip install -r (Join-Path $taskRoot 'requirements.lock')
    if ($LASTEXITCODE -ne 0) { throw 'Pinned dependency install failed.' }
    & $taskVenvPython -m pip install --no-deps $taskRoot
}
if ($LASTEXITCODE -ne 0) { throw 'Package installation failed; existing data/config retained.' }
& $taskVenvPython -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependency check failed.' }
if (-not $SkipController) {
    $taskArguments = @('-m', 'flstudio_mcp', 'install-controller')
    if ($HardwareRoot) { $taskArguments += @('--hardware-root', $HardwareRoot) }
    if ($ForceController) { $taskArguments += '--force' }
    & $taskVenvPython @taskArguments
    if ($LASTEXITCODE -ne 0) { throw 'Controller install failed; inspect ownership/backup.' }
}
if (-not $SkipPiano) {
    & $taskVenvPython -m flstudio_mcp install-piano
    if ($LASTEXITCODE -ne 0) { throw 'Piano install failed; existing user files preserved.' }
}
& $taskVenvPython -m flstudio_mcp configure-client --path $ConfigPath
if ($LASTEXITCODE -ne 0) { throw 'Config merge failed; existing config/backup retained.' }
Write-Output "Installed. Config: $ConfigPath. FL mapping is a separate supervised UI step."
