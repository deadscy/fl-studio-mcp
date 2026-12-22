[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('arrangement_caps', 'read_arrangement', 'list_playlist_tracks',
                 'set_playback_mode', 'set_song_position')]
    [string]$Operation,
    [Parameter(Mandatory)][string]$JsonFile
)
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$taskConfig = Get-Content -LiteralPath (Join-Path $taskRoot '.local\mcp.config.json') -Raw |
    ConvertFrom-Json
$taskEntry = $taskConfig.mcpServers.'flstudio-phase-a'
if (-not $taskEntry) { throw 'Missing flstudio-phase-a config entry.' }
foreach ($taskName in @('FL_MCP_REQUEST_PORT', 'FL_MCP_RESPONSE_PORT', 'FL_MCP_TIMEOUT')) {
    if ($taskEntry.env.$taskName) {
        [Environment]::SetEnvironmentVariable($taskName, $taskEntry.env.$taskName, 'Process')
    }
}
& (Join-Path $taskRoot '.venv\Scripts\python.exe') -m flstudio_mcp arrangement $Operation --json-file $JsonFile
if ($LASTEXITCODE -ne 0) { throw 'Arrangement operation failed; reread before retrying a write.' }
