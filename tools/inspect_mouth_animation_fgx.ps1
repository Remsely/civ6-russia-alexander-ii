param([Parameter(Mandatory=$true)][string]$Fgx,
      [Parameter(Mandatory=$true)][string]$Report)
$ErrorActionPreference = 'Stop'
$sdk = "C:\Program Files (x86)\Steam\steamapps\common\Sid Meier's Civilization VI SDK\AssetModTools\AssetEditor"
$inputPath = (Resolve-Path -LiteralPath $Fgx).Path
$outputPath = [IO.Path]::GetFullPath($Report)
$buildRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\art\build')) + [IO.Path]::DirectorySeparatorChar
if (-not $outputPath.StartsWith($buildRoot, [StringComparison]::OrdinalIgnoreCase)) { throw 'Report must be inside art/build' }
$localPath = Join-Path (Split-Path -Parent $outputPath) ('mouth_anim_' + [guid]::NewGuid().ToString('N') + '.fgx')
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
    $group = @($animation.TrackGroups | Where-Object { $_.Name -eq 'AlexanderII' })
    if ($group.Count -ne 1) { throw 'Expected one AlexanderII track group' }
    $samplesByTrack = @()
    foreach ($name in @('Research_JawOpen','Research_ChinSupport','Research_UpperLipLift')) {
        $track = @($group[0].TransformTracks | Where-Object { $_.Name -eq $name })
        if ($track.Count -ne 1) { throw "Expected one track for $name" }
        $curve = $track[0].PositionCurve; $method = $curve.GetType().GetMethod('Sample'); $samples = @()
        foreach ($fraction in @(0.0,0.25,0.5,0.75,1.0)) {
            $time=[float]($fraction*$animation.Duration)
            $values=[float[]]$method.Invoke($curve,@($time,[float]$animation.Duration,$false,$false,$false))
            $samples += ,@($values)
        }
        $spans = @(0,1,2 | ForEach-Object { $axis=$_; $values=@($samples | ForEach-Object { $_[$axis] }); ($values | Measure-Object -Maximum).Maximum - ($values | Measure-Object -Minimum).Minimum })
        $samplesByTrack += [ordered]@{name=$name; position_span=$spans; knots=$curve.KnotCount; samples=$samples}
    }
    $result=[ordered]@{input=$inputPath; animation=$animation.Name; duration=$animation.Duration; groups=$groups; sampled_controls=$samplesByTrack;
        limitations='Sampled local position curves and names only; no skin deformation, binding, materials, cooker, or game runtime validation.'}
    $result | ConvertTo-Json -Depth 9 | Set-Content -LiteralPath $outputPath -Encoding UTF8
    $result | ConvertTo-Json -Depth 5
} finally {
    if ($null -ne $ctx) { $ctx.Dispose() }
    Remove-Item -LiteralPath $localPath -Force -ErrorAction SilentlyContinue
}
