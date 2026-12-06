# Illustrative standalone validation sample; not the original deployment script.
param([Parameter(Mandatory)][string]$Path)
$ErrorActionPreference = 'Stop'
$manifest = Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
if ($manifest.environment -ne 'development') { throw 'Only development manifests are accepted.' }
$agents = @($manifest.agents)
if ($agents.Count -eq 0) { throw 'No agents specified.' }
$seen = @{}
foreach ($agent in $agents) {
    if ([string]::IsNullOrWhiteSpace($agent.name)) { throw 'Agent name required.' }
    if ($seen.ContainsKey($agent.name)) { throw "Duplicate agent: $($agent.name)" }
    $seen[$agent.name] = $true
    if ($agent.webSearch -isnot [bool] -or $agent.webSearch) { throw "Web search must be explicitly disabled: $($agent.name)" }
    if ($agent.modelKnowledge -isnot [bool] -or $agent.modelKnowledge) { throw "Model knowledge must be explicitly disabled: $($agent.name)" }
}
[pscustomobject]@{ Environment = $manifest.environment; Agents = $agents.Count; Validation = 'Passed' }
