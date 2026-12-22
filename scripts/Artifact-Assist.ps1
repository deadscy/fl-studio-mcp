[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('prepare-copy', 'collect-copy', 'prepare-render', 'collect-render',
                 'prepare-selection-render', 'analyze-render', 'analysis-capabilities')]
    [string]$Action,
    [string]$Label,
    [string]$JobId,
    [int]$SampleRate = 44100,
    [ValidateRange(1, 2)][int]$Channels = 2,
    [double]$MaxSilenceSeconds = 2.0,
    [ValidateSet('cut', 'leave', 'wrap')][string]$TailMode = 'cut',
    [ValidateRange(0.001, 60)][double]$MaxTailSeconds = 10.0,
    [string]$ExpectedToken,
    [double]$SelectionDurationSeconds
)
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$taskConfig = Get-Content -LiteralPath (Join-Path $taskRoot '.local\mcp.config.json') -Raw |
    ConvertFrom-Json
$taskEntry = $taskConfig.mcpServers.'flstudio-phase-a'
if (-not $taskEntry) { throw 'Missing flstudio-phase-a config entry.' }
foreach ($taskName in @('FL_MCP_REQUEST_PORT', 'FL_MCP_RESPONSE_PORT', 'FL_MCP_TIMEOUT',
                       'FL_MCP_ARTIFACT_ROOT', 'FL_MCP_FFMPEG')) {
    if ($taskEntry.env.$taskName) {
        [Environment]::SetEnvironmentVariable($taskName, $taskEntry.env.$taskName, 'Process')
    }
}
if (-not $env:FL_MCP_ARTIFACT_ROOT) {
    $env:FL_MCP_ARTIFACT_ROOT = Join-Path $taskRoot '.local\artifacts'
}
$taskArguments = @('-m', 'flstudio_mcp', 'artifact', $Action)
if ($Action -eq 'prepare-copy') {
    if (-not $Label) { throw 'Pass -Label for prepare-copy.' }
    $taskArguments += @('--label', $Label)
} elseif ($Action -ne 'analysis-capabilities') {
    if (-not $JobId) { throw 'Pass -JobId returned by prepare.' }
    $taskArguments += @('--job-id', $JobId)
}
if ($Action -in @('prepare-render', 'prepare-selection-render')) {
    $taskArguments += @('--sample-rate', [string]$SampleRate, '--channels', [string]$Channels,
                       '--max-silence-seconds', $MaxSilenceSeconds.ToString([cultureinfo]::InvariantCulture),
                       '--tail-mode', $TailMode, '--max-tail-seconds',
                       $MaxTailSeconds.ToString([cultureinfo]::InvariantCulture))
}
if ($Action -eq 'prepare-selection-render') {
    if (-not $ExpectedToken -or $SelectionDurationSeconds -le 0) {
        throw 'Pass -ExpectedToken from arrangement read and -SelectionDurationSeconds from FL export.'
    }
    $taskArguments += @('--expected-token', $ExpectedToken, '--selection-duration-seconds',
                       $SelectionDurationSeconds.ToString([cultureinfo]::InvariantCulture))
}
& (Join-Path $taskRoot '.venv\Scripts\python.exe') @taskArguments
if ($LASTEXITCODE -ne 0) { throw 'Artifact job needs review; output files are retained.' }
