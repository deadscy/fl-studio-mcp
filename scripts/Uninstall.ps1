[CmdletBinding()]
param([string]$ConfigPath, [string]$HardwareRoot)
$ErrorActionPreference = 'Stop'
if (-not $ConfigPath) {
    $ConfigPath = Join-Path (Split-Path -Parent $PSScriptRoot) '.local\mcp.config.json'
}
$ConfigPath = [System.IO.Path]::GetFullPath($ConfigPath)
$taskEntry = (Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json).
    mcpServers.'flstudio-phase-a'
$taskPython = $taskEntry.command
if (-not $taskPython -or $taskEntry.args[0] -ne '-m' -or
    $taskEntry.args[1] -ne 'flstudio_mcp' -or $taskEntry.args[2] -ne 'serve') {
    throw 'Not a managed FL MCP module configuration; nothing removed.'
}
$taskArgs = @('-m', 'flstudio_mcp', '--config-file', $ConfigPath, 'uninstall-bridges')
if ($HardwareRoot) { $taskArgs += @('--hardware-root', $HardwareRoot) }
& $taskPython @taskArgs
if ($LASTEXITCODE -ne 0) { throw 'Bridge preflight/removal failed; package/config retained.' }
& $taskPython -m flstudio_mcp remove-client --path $ConfigPath
if ($LASTEXITCODE -ne 0) { throw 'Config entry removal failed; package retained.' }
& $taskPython -m pip uninstall --yes flstudio-mcp-phase-a
if ($LASTEXITCODE -ne 0) { throw 'Package uninstall failed; data directories retained.' }
Write-Output 'Removed owned bridges, managed config entry and package. State/artifacts/songs/logs/backups/venv dependencies retained.'
