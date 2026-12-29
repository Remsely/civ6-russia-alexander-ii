param(
    [Parameter(Mandatory=$true)][string]$Wig,
    [Parameter(Mandatory=$true)][string]$Report
)
$ErrorActionPreference = 'Stop'
$sdkWigAssembly = "C:\Program Files (x86)\Steam\steamapps\common\Sid Meier's Civilization VI SDK\AssetModTools\AssetEditor\Firaxis.Wig.dll"
[void][System.Reflection.Assembly]::LoadFrom($sdkWigAssembly)
$inputPath = (Resolve-Path -LiteralPath $Wig).Path
$reportPath = [IO.Path]::GetFullPath($Report)
$buildRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\art\build')) + [IO.Path]::DirectorySeparatorChar
if (-not $reportPath.StartsWith($buildRoot, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Report must be inside art/build'
}
$wigData = [Firaxis.Wig.WigLoader]::loadWigFile($inputPath)
if ($null -eq $wigData -or $null -eq $wigData.hairData) { throw 'SDK loader returned no WIG data' }
$groupReports = @()
foreach ($group in $wigData.hairData.HairSystemList) {
    if ($group.numberOfHairStrands -ne $group.HairStrandList.Count) { throw "Strand count mismatch: $($group.name)" }
    $pointTotal = 0
    $worstError = 0.0
    $bones = [System.Collections.Generic.HashSet[string]]::new()
    $weightedBones = [System.Collections.Generic.HashSet[string]]::new()
    foreach ($strand in $group.HairStrandList) {
        if ($strand.numberOfBoneNames -ne $strand.BoneNameList.Count) { throw "Bone count mismatch: $($strand.name)" }
        if ($strand.numberOfControlPoints -ne $strand.ControlPointList.Count) { throw "Point count mismatch: $($strand.name)" }
        foreach ($bone in $strand.BoneNameList) { [void]$bones.Add($bone) }
        foreach ($point in $strand.ControlPointList) {
            $pointTotal++
            foreach ($coordinate in $point.position) {
                if ([float]::IsNaN($coordinate) -or [float]::IsInfinity($coordinate)) { throw "Invalid coordinate: $($strand.name)" }
            }
            $sum = 0.0
            for ($i=0; $i -lt $point.boneWeights.Length; $i++) {
                $weight = $point.boneWeights[$i]
                if ([float]::IsNaN($weight) -or $weight -lt 0 -or $weight -gt 1.0001) { throw "Invalid weight: $($strand.name)" }
                if ($weight -gt 0 -and ($point.boneIndices[$i] -lt 0 -or $point.boneIndices[$i] -ge $strand.numberOfBoneNames)) {
                    throw "Invalid bone index: $($strand.name)"
                }
                if ($weight -gt 0) { [void]$weightedBones.Add($strand.BoneNameList[$point.boneIndices[$i]]) }
                $sum += $weight
            }
            $worstError = [Math]::Max($worstError,[Math]::Abs($sum-1.0))
            if ([Math]::Abs($sum-1.0) -gt 0.0001) { throw "Weights do not sum to 1: $($strand.name)" }
        }
    }
    $groupReports += [ordered]@{name=$group.name; strands=$group.numberOfHairStrands; points=$pointTotal;
        max_weight_sum_error=$worstError; bones=@($bones | Sort-Object); weighted_bones=@($weightedBones | Sort-Object)}
}
$result = [ordered]@{input=$inputPath; sdk_loader=$sdkWigAssembly; exporter_version=$wigData.exporterVersion;
    root=$wigData.hairData.name; groups=$groupReports;
    limitations='SDK WIG reader only; no FGX/GEO/AST binding or Civ VI runtime test'}
$result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $reportPath -Encoding UTF8
$result | ConvertTo-Json -Depth 8
