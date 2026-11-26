# Richtet die Python-Umgebung für den Aufgaben-Löser ein (wird vom Installer aufgerufen).
# 1. Python 3.10+ mit tkinter suchen, sonst Python 3.12 von python.org (nur für diesen Benutzer) installieren
# 2. .venv im Programmordner anlegen und die Pakete installieren
param([Parameter(Mandatory = $true)][string]$AppDir)

$ErrorActionPreference = "Stop"
$log = Join-Path $AppDir "setup.log"
function Log($msg) { Add-Content -Path $log -Value ("[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $msg) -Encoding utf8 }

function Test-Python($exe, $prefix) {
    try {
        $a = @($prefix) + @("-c", "import sys, tkinter, venv; assert sys.version_info >= (3, 10); print(sys.executable)")
        $out = & $exe @a 2>$null
        if ($LASTEXITCODE -eq 0 -and $out) { return ($out | Select-Object -Last 1).Trim() }
    } catch {}
    return $null
}

function Find-Python {
    $cands = @()
    foreach ($v in "3.13", "3.12", "3.11", "3.10") { $cands += , @("py", "-$v") }
    Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe", "$env:ProgramFiles\Python3*\python.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | ForEach-Object { $cands += , @($_.FullName, $null) }
    $cands += , @("python", $null)
    foreach ($c in $cands) {
        $exe, $prefix = $c
        if ($exe -eq "python") {
            $cmd = Get-Command python -ErrorAction SilentlyContinue
            if (-not $cmd -or $cmd.Source -like "*WindowsApps*") { continue }  # Store-Platzhalter überspringen
        }
        $found = Test-Python $exe ($(if ($prefix) { $prefix } else { @() }))
        if ($found) { return $found }
    }
    return $null
}

try {
    Set-Content -Path $log -Value "Einrichtung gestartet" -Encoding utf8
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $py = Find-Python
    if (-not $py) {
        $arch = if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") { "arm64" } else { "amd64" }
        $url = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-$arch.exe"
        $inst = Join-Path $env:TEMP "python-3.12.10-$arch.exe"
        Log "Python nicht gefunden - lade $url"
        Invoke-WebRequest -Uri $url -OutFile $inst -UseBasicParsing
        Log "Installiere Python"
        $p = Start-Process -FilePath $inst -Wait -PassThru -ArgumentList "/quiet", "InstallAllUsers=0", "Include_launcher=0", "Include_test=0", "Include_tcltk=1", "Include_pip=1", "PrependPath=0", "Shortcuts=0", "AssociateFiles=0"
        Log "Python-Installer beendet mit Code $($p.ExitCode)"
        Remove-Item $inst -ErrorAction SilentlyContinue
        $py = Find-Python
        if (-not $py) { throw "Python konnte nicht installiert werden." }
    }
    Log "Benutze Python: $py"

    $venv = Join-Path $AppDir ".venv"
    $vpy = Join-Path $venv "Scripts\python.exe"
    if (-not (Test-Path $vpy)) {
        Log "Lege virtuelle Umgebung an"
        & $py -m venv $venv
        if ($LASTEXITCODE -ne 0) { throw "venv konnte nicht angelegt werden." }
    }
    Log "Installiere Pakete"
    & $vpy -m pip install --disable-pip-version-check -q --upgrade pip 2>&1 | ForEach-Object { Log $_ }
    & $vpy -m pip install --disable-pip-version-check -q -r (Join-Path $AppDir "app\requirements-win.txt") 2>&1 | ForEach-Object { Log $_ }
    if ($LASTEXITCODE -ne 0) { throw "Pakete konnten nicht installiert werden (Internet?)." }
    & $vpy -c "import anthropic, google.genai, PIL, tkinter"
    if ($LASTEXITCODE -ne 0) { throw "Prüfung der Pakete fehlgeschlagen." }
    Log "Fertig"
    exit 0
} catch {
    Log "FEHLER: $_"
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show("Die Einrichtung ist fehlgeschlagen:`n$_`n`nDetails: $log", "Aufgaben-Löser", "OK", "Error") | Out-Null
    exit 1
}
