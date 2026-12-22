[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('status', 'read', 'append', 'edit', 'delete', 'restore', 'accept', 'collect', 'cancel')]
    [string]$Action,
    [string]$TargetLabel,
    [string]$SnapshotId,
    [string]$EditId,
    [string]$JobId,
    [string]$JsonFile
)
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$taskConfig = Get-Content -LiteralPath (Join-Path $taskRoot '.local\mcp.config.json') -Raw |
    ConvertFrom-Json
$taskEntry = $taskConfig.mcpServers.'flstudio-phase-a'
if (-not $taskEntry) { throw 'Missing flstudio-phase-a config entry.' }
foreach ($taskName in @('FL_MCP_REQUEST_PORT', 'FL_MCP_RESPONSE_PORT', 'FL_MCP_TIMEOUT',
                       'FL_MCP_PIANO_ROOT', 'FL_MCP_PIANO_STATE', 'FL_MCP_PIANO_RESULTS')) {
    $taskValue = $taskEntry.env.$taskName
    if ($taskValue) { [Environment]::SetEnvironmentVariable($taskName, $taskValue, 'Process') }
}
$taskArguments = @('-m', 'flstudio_mcp', 'piano', $Action)
if ($TargetLabel) { $taskArguments += @('--target-label', $TargetLabel) }
if ($SnapshotId) { $taskArguments += @('--snapshot-id', $SnapshotId) }
if ($EditId) { $taskArguments += @('--edit-id', $EditId) }
if ($JobId) { $taskArguments += @('--job-id', $JobId) }
if ($JsonFile) { $taskArguments += @('--json-file', $JsonFile) }
& (Join-Path $taskRoot '.venv\Scripts\python.exe') @taskArguments
if ($LASTEXITCODE -ne 0) { throw 'Piano assist failed; inspect the error above.' }
