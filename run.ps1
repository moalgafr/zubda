# Installs what is missing, then starts Zubda.   .\run.ps1
# Anything after it goes to the command line:    .\run.ps1 run "<YouTube link>" --lang ar
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

# Some packages have long file names, and Windows refuses paths over 260 characters.
$venv = $env:ZUBDA_VENV
if (-not $venv) {
    $venv = Join-Path $root '.venv'
    if ($venv.Length -gt 100) { $venv = Join-Path $env:LOCALAPPDATA 'zubda\venv' }
}
$python = Join-Path $venv 'Scripts\python.exe'

if (-not (Test-Path -LiteralPath $python)) {
    $found = $null
    foreach ($try in @('py -3.13', 'py -3.12', 'py -3.11', 'python')) {
        $exe, $flag = $try -split ' '
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        $check = @($flag, '-c', 'import sys; print(sys.version_info >= (3, 11))') | Where-Object { $_ }
        $ErrorActionPreference = 'Continue'
        $answer = & $exe @check 2>$null
        $ErrorActionPreference = 'Stop'
        if ($answer -eq 'True') { $found = $try; break }
    }
    if (-not $found) { throw 'Zubda needs Python 3.11 or newer: https://www.python.org/downloads/' }
    $exe, $flag = $found -split ' '
    & $exe (@($flag, '-m', 'venv', $venv) | Where-Object { $_ })
    if ($LASTEXITCODE) { throw "Could not create $venv" }
}

# Install again only when requirements.txt has changed.
$wanted = Join-Path $root 'requirements.txt'
$stamp = Join-Path $venv 'installed.txt'
$same = (Test-Path -LiteralPath $stamp) -and
    (Get-FileHash -LiteralPath $wanted).Hash -eq (Get-FileHash -LiteralPath $stamp).Hash
if (-not $same) {
    Write-Host 'Installing packages (about 550 MB, once)...'
    & $python -m pip install --quiet --disable-pip-version-check -r $wanted
    if ($LASTEXITCODE) { throw 'Installing the packages failed. The reason is above.' }
    Copy-Item -LiteralPath $wanted -Destination $stamp
}

$command = @(if ($args.Count) { $args } else { 'serve' })  # @() keeps one word a list
Push-Location -LiteralPath (Join-Path $root 'backend')
try { & $python -X utf8 -m zubda @command } finally { Pop-Location }
exit $LASTEXITCODE
