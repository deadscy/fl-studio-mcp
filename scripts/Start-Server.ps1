[CmdletBinding()]
param([switch]$Simulate, [string]$ConfigPath)
$ErrorActionPreference = 'Stop'
$taskPython = Join-Path (Split-Path -Parent $PSScriptRoot) '.venv\Scripts\python.exe'
if (-not $ConfigPath) {
    $ConfigPath = Join-Path (Split-Path -Parent $PSScriptRoot) '.local\mcp.config.json'
}
if (-not (Test-Path -LiteralPath $ConfigPath)) { throw 'Client config not found; run Install.ps1.' }
$taskConfig = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
$taskPython = $taskConfig.mcpServers.'flstudio-phase-a'.command
if (-not (Test-Path -LiteralPath $taskPython)) { throw 'Configured Python not found.' }
$taskArguments = @('-m', 'flstudio_mcp', '--config-file', $ConfigPath, 'serve')
if ($Simulate) { $taskArguments += '--simulate' }
& $taskPython @taskArguments
exit $LASTEXITCODE
