[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('validate', 'create', 'list', 'status', 'begin', 'checkpoint', 'recover')]
    [string]$Action,
    [Parameter(Mandatory)][string]$JsonFile
)
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$taskConfig = Get-Content -LiteralPath (Join-Path $taskRoot '.local\mcp.config.json') -Raw |
    ConvertFrom-Json
$taskEntry = $taskConfig.mcpServers.'flstudio-phase-a'
if (-not $taskEntry) { throw 'Missing flstudio-phase-a config entry.' }
foreach ($taskName in @('FL_MCP_REQUEST_PORT', 'FL_MCP_RESPONSE_PORT', 'FL_MCP_TIMEOUT',
                       'FL_MCP_PIANO_ROOT', 'FL_MCP_PIANO_STATE', 'FL_MCP_PIANO_RESULTS',
                       'FL_MCP_ARTIFACT_ROOT', 'FL_MCP_SONG_ROOT')) {
    if ($taskEntry.env.$taskName) {
        [Environment]::SetEnvironmentVariable($taskName, $taskEntry.env.$taskName, 'Process')
    }
}
if (-not $env:FL_MCP_SONG_ROOT) { $env:FL_MCP_SONG_ROOT = Join-Path $taskRoot '.local\songs' }
& (Join-Path $taskRoot '.venv\Scripts\python.exe') -m flstudio_mcp song $Action --json-file $JsonFile
if ($LASTEXITCODE -ne 0) { throw 'Song action failed; read status. Do not replay DAW writes.' }
