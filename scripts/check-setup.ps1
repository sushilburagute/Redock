# Reports whether each tool Redock needs is ready. Changes nothing.
$ErrorActionPreference = 'Continue'
$cargoBin = Join-Path $env:USERPROFILE '.cargo\bin'
if (Test-Path $cargoBin) { $env:PATH = "$cargoBin;$env:PATH" }

$tools = @(
    @{ Name = 'uv';      Args = '--version'; For = 'Python packages' }
    @{ Name = 'node';    Args = '--version'; For = 'interface' }
    @{ Name = 'pnpm';    Args = '--version'; For = 'interface' }
    @{ Name = 'cargo';   Args = '--version'; For = 'desktop app' }
    @{ Name = 'ffmpeg';  Args = '-version';  For = 'media conversion' }
    @{ Name = 'ffprobe'; Args = '-version';  For = 'media conversion' }
    @{ Name = 'fpcalc';  Args = '-version';  For = 'recognizing songs by sound' }
)
$missing = 0
foreach ($tool in $tools) {
    if (Get-Command $tool.Name -ErrorAction SilentlyContinue) {
        $version = (& $tool.Name $tool.Args | Select-Object -First 1)
        '{0,-9} ready    {1}' -f $tool.Name, $version
    } else {
        $missing++
        '{0,-9} MISSING  needed for {1}' -f $tool.Name, $tool.For
    }
}
$engine = Join-Path $PSScriptRoot '..\vendor\iopenpod\src\iPodDB'
if (Test-Path $engine) { '{0,-9} ready' -f 'engine' }
else { $missing++; '{0,-9} MISSING  run: git submodule update --init' -f 'engine' }
exit $missing
