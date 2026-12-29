param([Parameter(Mandatory=$true)][string]$Fgx,
      [Parameter(Mandatory=$true)][string]$Report)
$ErrorActionPreference = 'Stop'
$sdk = "C:\Program Files (x86)\Steam\steamapps\common\Sid Meier's Civilization VI SDK\AssetModTools\AssetEditor"
$inputPath = (Resolve-Path -LiteralPath $Fgx).Path
$outputPath = [IO.Path]::GetFullPath($Report)
$buildRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\art\build')) + [IO.Path]::DirectorySeparatorChar
if (-not $outputPath.StartsWith($buildRoot, [StringComparison]::OrdinalIgnoreCase)) { throw 'Report must be inside art/build' }
$localPath = Join-Path ([IO.Path]::GetTempPath()) ('facial_probe_' + [guid]::NewGuid().ToString('N') + '.fgx')
Copy-Item -LiteralPath $inputPath -Destination $localPath
$ctx = $null
try {
    Set-Location -LiteralPath $sdk; [Environment]::CurrentDirectory = $sdk
    [AppDomain]::CurrentDomain.add_AssemblyResolve({
        param($sender, $eventArgs)
        $dllPath = Join-Path $sdk ((New-Object Reflection.AssemblyName($eventArgs.Name)).Name + '.dll')
        if (Test-Path -LiteralPath $dllPath) { [Reflection.Assembly]::LoadFrom($dllPath) } else { $null }
    })
    [void][Reflection.Assembly]::LoadFrom((Join-Path $sdk 'Firaxis.Granny.dll'))
    [void][Reflection.Assembly]::LoadFrom((Join-Path $sdk 'Firaxis.Granny.Impl.dll'))
    $ctx = New-Object Firaxis.Granny.GrannyContext
    try { [void]$ctx.LoadGrannyFile($localPath) } catch {}
    $data = $ctx.LoadGrannyFile($localPath)
    if ($null -eq $data -or $data.Animations.Count -ne 1) { throw 'Expected one loaded animation' }
    $animation = $data.Animations[0]
    $groups = @($animation.TrackGroups | ForEach-Object {
        [ordered]@{name=$_.Name; tracks=@($_.TransformTracks | ForEach-Object { $_.Name })}
    })
    $expected = @('head','jaw','FaceStudy_Upper','FaceStudy_Lower','FaceStudy_CornerL','FaceStudy_CornerR')
    $rootGroup = @($groups | Where-Object { $_.name -eq 'AlexanderII' })
    if ($rootGroup.Count -ne 1) { throw 'Expected AlexanderII track group' }
    $missing = @($expected | Where-Object { $rootGroup[0].tracks -notcontains $_ })
    $rawGroup = @($animation.TrackGroups | Where-Object { $_.Name -eq 'AlexanderII' })[0]
    $controlSamples = @()
    foreach ($name in @('FaceStudy_Upper','FaceStudy_Lower','FaceStudy_CornerL','FaceStudy_CornerR')) {
        $track = @($rawGroup.TransformTracks | Where-Object { $_.Name -eq $name })
        if ($track.Count -ne 1) { throw "Expected one track for $name" }
        $curve = $track[0].PositionCurve
        $method = $curve.GetType().GetMethod('Sample')
        $samples = @()
        foreach ($time in @(0.0,0.25,0.5,0.75,0.9166667,1.0,1.25,1.5,1.75,2.0)) {
            $values = [float[]]$method.Invoke($curve,@([float]$time,[float]$animation.Duration,$false,$false,$false))
            $samples += ,@($values)
        }
        $spans = @(0,1,2 | ForEach-Object {
            $axis = $_; $values = @($samples | ForEach-Object { $_[$axis] })
            ($values | Measure-Object -Maximum).Maximum - ($values | Measure-Object -Minimum).Minimum
        })
        $controlSamples += [ordered]@{name=$name; position_span=$spans; knots=$curve.KnotCount}
        if (($spans | Measure-Object -Maximum).Maximum -lt 0.0001) { throw "No sampled position change for $name" }
    }
    $result = [ordered]@{input=$inputPath; animation=$animation.Name; duration=$animation.Duration;
        groups=$groups; missing_expected_tracks=$missing; sampled_control_curves=$controlSamples;
        limitations='Sampled local position curves and track names only; no skin deformation, binding, cooker or game runtime validation.'}
    $result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $outputPath -Encoding UTF8
    $result | ConvertTo-Json -Depth 8
    if ($missing.Count -gt 0) { throw ('Missing tracks: ' + ($missing -join ', ')) }
} finally {
    if ($null -ne $ctx) { $ctx.Dispose() }
    Remove-Item -LiteralPath $localPath -Force -ErrorAction SilentlyContinue
}
