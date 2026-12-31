# Installs what is missing, then starts Zubda.   .\run.ps1
# Anything after it goes to the command line:    .\run.ps1 run "<YouTube link>" --lang ar
# Nothing has to be installed first: without a suitable Python, it fetches one into this folder.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # the progress bar makes downloads many times slower
$root = $PSScriptRoot

# Some packages have long file names, and Windows refuses paths over 260 characters.
$venv = $env:ZUBDA_VENV
if (-not $venv) {
    $venv = Join-Path $root '.venv'
    if ($venv.Length -gt 100) { $venv = Join-Path $env:LOCALAPPDATA 'zubda\venv' }
}
$python = Join-Path $venv 'Scripts\python.exe'
$wanted = Join-Path $root 'requirements.txt'
$stamp = Join-Path $venv 'installed.txt'

# A Python that every package in requirements.txt exists for: 3.11 to 3.14, in 64 bits.
function Find-Python {
    $test = 'import sys, sysconfig, ensurepip; print((3, 11) <= sys.version_info[:2] <= (3, 14) ' +
        'and sysconfig.get_platform() == ''win-amd64'')'
    foreach ($try in 'py -3.13', 'py -3.14', 'py -3.12', 'py -3.11', 'python') {
        $exe, $flag = $try -split ' '
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        $ErrorActionPreference = 'Continue'
        $answer = & $exe (@($flag, '-c', $test) | Where-Object { $_ }) 2>$null
        if ($answer -eq 'True') { return $try }
    }
}

# Python's own package for Windows, unpacked next to the environment. Deleting it undoes it.
function Get-Python {
    $version = '3.13.17'
    # What api.nuget.org lists as the SHA-512 of exactly this file.
    $expected = '0E667928BB4F19573C6CD88F65133B2E07B243A5C716F335B56AA66BB9EC6F82' +
        '328256D22C3A29E23A0276AC5C6A6D786211FEAB524890AD1E56629196C6B29C'
    $target = Join-Path (Split-Path $venv) '.zubda-python'
    $exe = Join-Path $target 'tools\python.exe'
    if (-not (Test-Path -LiteralPath $exe)) {
        Write-Host "No suitable Python here, so fetching a private copy of Python $version (14 MB)..."
        [Net.ServicePointManager]::SecurityProtocol = 'Tls12'
        New-Item -ItemType Directory -Force (Split-Path $target) | Out-Null
        $part = "$target.part"
        foreach ($old in $target, $part) {
            if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Recurse -Force }
        }
        $url = "https://www.nuget.org/api/v2/package/python/$version"
        try { Invoke-WebRequest $url -OutFile "$part.zip" -UseBasicParsing } catch {
            throw "Could not fetch Python from nuget.org: $_ Check the internet connection, or " +
                'install Python 3.13 from https://www.python.org/downloads/ and start again.'
        }
        if ((Get-FileHash -LiteralPath "$part.zip" -Algorithm SHA512).Hash -ne $expected) {
            Remove-Item -LiteralPath "$part.zip"
            throw 'The Python that arrived is not the file its publisher made, so it was deleted. ' +
                'Start again, or install Python 3.13 from https://www.python.org/downloads/.'
        }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::ExtractToDirectory("$part.zip", $part)
        Remove-Item -LiteralPath "$part.zip"
        Move-Item -LiteralPath $part -Destination $target
    }
    return $exe
}

# An environment breaks when its folder is moved or its Python is removed, so try it first.
function Test-Environment {
    if (-not (Test-Path -LiteralPath $python)) { return $false }
    $ErrorActionPreference = 'Continue'
    return (& $python -c 'import pip; print(1)' 2>$null) -eq '1'
}
if (-not (Test-Environment)) {
    $found = Find-Python
    if ($found) { $exe, $flag = $found -split ' ' } else { $exe, $flag = (Get-Python), $null }
    & $exe (@($flag, '-m', 'venv', '--clear', $venv) | Where-Object { $_ })
    if ($LASTEXITCODE) { throw "Could not create $venv" }
}

# Install again only when requirements.txt has changed.
$same = (Test-Path -LiteralPath $stamp) -and
    (Get-FileHash -LiteralPath $wanted).Hash -eq (Get-FileHash -LiteralPath $stamp).Hash
if (-not $same) {
    Write-Host 'Installing packages (about 550 MB, once). This takes a few quiet minutes...'
    & $python -m pip install --quiet --disable-pip-version-check -r $wanted
    if ($LASTEXITCODE) { throw 'Installing the packages failed. The reason is above.' }
    Copy-Item -LiteralPath $wanted -Destination $stamp
}

$command = @(if ($args.Count) { $args } else { 'serve' })  # @() keeps one word a list
Push-Location -LiteralPath (Join-Path $root 'backend')
try { & $python -X utf8 -m zubda @command } finally { Pop-Location }
exit $LASTEXITCODE
