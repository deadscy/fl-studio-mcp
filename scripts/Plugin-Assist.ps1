[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('plugin_caps', 'read_plugin', 'list_plugin_params', 'read_plugin_param',
                 'set_plugin_param', 'open_plugin', 'read_audio_levels')]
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
& (Join-Path $taskRoot '.venv\Scripts\python.exe') -m flstudio_mcp plugin $Operation --json-file $JsonFile
if ($LASTEXITCODE -ne 0) { throw 'Plugin operation failed; read the target before retrying writes.' }
