# Windows entry point. The harness only needs the Python standard library.
$ErrorActionPreference = 'Stop'
$candidates = @("$PSScriptRoot\.venv\Scripts\python.exe")
$node = Get-Command node.exe -ErrorAction SilentlyContinue
if ($node -and $node.Source -like '*\OpenAI.CodexPrimaryRuntime.*\dependencies\node\bin\node.exe') {
    $deps = Split-Path (Split-Path (Split-Path $node.Source))
    $candidates += "$deps\python\python.exe"
}
$candidates += (Get-Command python.exe -ErrorAction SilentlyContinue).Source
# PowerShell parses an unquoted decimal comma as a two-element array.
if ($args.Count -eq 2 -and $args[0] -eq 'frame' -and $args[1] -is [array] -and $args[1].Count -eq 2) {
    [Console]::Error.WriteLine('Use a decimal point or quote the time, e.g. frame 3.25 or frame "3,05".')
    exit 2
}
foreach ($exe in $candidates) {
    if (!$exe -or !(Test-Path -LiteralPath $exe -PathType Leaf) -or $exe -like '*\Microsoft\WindowsApps\python.exe') { continue }
    try {
        & $exe -I -B -c "import sys; sys.exit(sys.version_info < (3,11))" 2>$null
        if ($LASTEXITCODE -ne 0) { continue }
    } catch { continue }
    & $exe -I -B -X utf8 "$PSScriptRoot\tools\harness.py" @args
    exit $LASTEXITCODE
}
throw 'Python 3.11+ required. Run python tools/harness.py with a working interpreter.'
