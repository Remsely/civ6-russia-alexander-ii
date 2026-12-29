param([Parameter(Mandatory=$true)][string]$Fgx,
      [Parameter(Mandatory=$true)][string]$Report)
$ErrorActionPreference = 'Stop'
$fgxPath=(Resolve-Path -LiteralPath $Fgx).Path
$reportPath=[IO.Path]::GetFullPath($Report)
$tempReport=Join-Path (Split-Path -Parent $reportPath) 'fgx-api-base.json'
. (Join-Path $PSScriptRoot 'fgx_info.ps1') -Fgx $fgxPath -Out $tempReport
$mesh=@($model.MeshBindings)[0]
$result=[ordered]@{type=$mesh.GetType().FullName;members=@($mesh | Get-Member | ForEach-Object { [ordered]@{name=$_.Name;kind=$_.MemberType.ToString();definition=$_.Definition} })}
$result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $reportPath -Encoding UTF8
Write-Output "mesh api: $($mesh.GetType().FullName) -> $reportPath"
