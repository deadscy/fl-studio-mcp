[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('read_target', 'read_solo_bank', 'read_steps', 'read_mixer_route',
                 'rename_target', 'color_target', 'solo_target', 'route_channel',
                 'write_steps', 'connect_mixer_route', 'select_pattern',
                 'create_pattern', 'clone_pattern', 'open_piano')]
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
    $taskValue = $taskEntry.env.$taskName
    if ($taskValue) { [Environment]::SetEnvironmentVariable($taskName, $taskValue, 'Process') }
}
& (Join-Path $taskRoot '.venv\Scripts\python.exe') -m flstudio_mcp workflow $Operation --json-file $JsonFile
if ($LASTEXITCODE -ne 0) { throw 'Workflow failed; read the target before any write retry.' }
