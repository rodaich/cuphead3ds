param(
    [Parameter(Mandatory=$true)][string]$CupheadBundle,
    [string]$Output = "build/cuphead_player_probe",
    [int]$FramesPerAnimation = 8,
    [string]$DevkitPro = "",
    [string]$PortableToolchain = "tools/toolchain/devkitPro",
    [string]$DevkitProInstaller = "",
    [switch]$SkipToolInstall
)
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$TestDir = Join-Path $RepoRoot "tests/cuphead_sprite_test"
$OutputPath = Join-Path $RepoRoot $Output
$PortableToolchainPath = Join-Path $RepoRoot $PortableToolchain

if ($FramesPerAnimation -lt 1) { throw "FramesPerAnimation must be at least 1" }
if (-not (Test-Path $CupheadBundle)) { throw "Cuphead bundle path not found: $CupheadBundle" }
$CupheadBundle = (Resolve-Path $CupheadBundle).Path

# Python dependencies are installed into the user's Python environment.
$Python = Get-Command py.exe -ErrorAction SilentlyContinue
if (-not $Python) { $Python = Get-Command python.exe -ErrorAction SilentlyContinue }
if (-not $Python) { throw "Python 3 was not found. Install Python 3 and rerun." }
Write-Host "[1/5] Checking Python dependencies..."
if ($Python.Name -eq "py.exe") { & $Python.Source -3 -m pip install --upgrade UnityPy Pillow }
else { & $Python.Source -m pip install --upgrade UnityPy Pillow }
if ($LASTEXITCODE -ne 0) { throw "Could not install UnityPy/Pillow with pip." }

# Toolchain priority: builder-local installation, explicit parameter, environment, known system paths.
if (-not $DevkitPro -and (Test-Path (Join-Path $PortableToolchainPath "msys2"))) {
    $DevkitPro = (Resolve-Path $PortableToolchainPath).Path
}
if (-not $DevkitPro -and $env:DEVKITPRO -and (Test-Path (Join-Path $env:DEVKITPRO "msys2"))) {
    $DevkitPro = $env:DEVKITPRO
}
if (-not $DevkitPro) {
    foreach ($Root in @("C:\devkitPro", "C:\Program Files\devkitPro", "$env:USERPROFILE\devkitPro")) {
        if (Test-Path (Join-Path $Root "msys2")) { $DevkitPro = $Root; break }
    }
}

# First-time provisioning. The official updater must be installed to the builder-local folder.
if (-not $DevkitPro -or -not (Test-Path (Join-Path $DevkitPro "msys2"))) {
    if ($SkipToolInstall) { throw "No local/system devkitPro found and -SkipToolInstall was specified." }
    if ($DevkitProInstaller) {
        if (-not (Test-Path $DevkitProInstaller)) { throw "Installer not found: $DevkitProInstaller" }
        $InstallerPath = (Resolve-Path $DevkitProInstaller).Path
        if ([IO.Path]::GetExtension($InstallerPath) -ne ".exe") {
            throw "Windows needs the devkitProUpdater .exe. The devkitpro-pacman-installer.pkg is a macOS package."
        }
    } else {
        try {
            $Release = Invoke-RestMethod -Uri "https://api.github.com/repos/devkitPro/installer/releases/latest" -Headers @{ "User-Agent" = "Cuphead3DS-Builder" }
            $Asset = $Release.assets | Where-Object { $_.name -like "devkitProUpdater-*.exe" } | Select-Object -First 1
            if (-not $Asset) { throw "No Windows updater .exe found in the latest release." }
            $InstallerPath = Join-Path $env:TEMP $Asset.name
            Invoke-WebRequest -Uri $Asset.browser_download_url -OutFile $InstallerPath
        } catch {
            throw "Cannot download the Windows updater automatically. Download the official .exe from https://github.com/devkitPro/installer/releases and rerun with -DevkitProInstaller <path>. $($_.Exception.Message)"
        }
    }
    New-Item -ItemType Directory -Force $PortableToolchainPath | Out-Null
    Write-Host "Install destination for this builder: $PortableToolchainPath"
    Write-Host "In the updater, choose 3DS Development and set the installation directory to the path above."
    Start-Process -FilePath $InstallerPath -Wait
    if (Test-Path (Join-Path $PortableToolchainPath "msys2")) {
        $DevkitPro = (Resolve-Path $PortableToolchainPath).Path
    } else {
        throw "The updater finished, but no MSYS2 folder was found at $PortableToolchainPath. Re-run it and set that exact destination."
    }
}

$env:DEVKITPRO = $DevkitPro
$env:DEVKITARM = Join-Path $DevkitPro "devkitARM"
$MsysRoot = Join-Path $DevkitPro "msys2"
$PacmanCandidates = @((Join-Path $MsysRoot "usr\bin\pacman.exe"), (Join-Path $DevkitPro "msys\usr\bin\pacman.exe"))
$PacmanPath = $PacmanCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $PacmanPath) { throw "pacman.exe not found under $DevkitPro." }

if (-not $SkipToolInstall) {
    Write-Host "[3/5] Ensuring required devkitPro packages are installed..."
    & $PacmanPath -S --needed --noconfirm 3ds-dev 3dstools make
    if ($LASTEXITCODE -ne 0) {
        throw "pacman could not install 3ds-dev/3dstools/make. The official package server may be returning HTTP 403. The builder cannot include or bypass those repository downloads."
    }
}

$MakeCandidates = @((Join-Path $MsysRoot "usr\bin\make.exe"), (Join-Path $DevkitPro "msys\usr\bin\make.exe"))
$MakeCommand = Get-Command make.exe -ErrorAction SilentlyContinue
$MakePath = if ($MakeCommand) { $MakeCommand.Source } else { $MakeCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1 }
$TexCandidates = @((Join-Path $DevkitPro "tools\bin\tex3ds.exe"), (Join-Path $MsysRoot "usr\bin\tex3ds.exe"))
$TexCommand = Get-Command tex3ds.exe -ErrorAction SilentlyContinue
$TexPath = if ($TexCommand) { $TexCommand.Source } else { $TexCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1 }
if (-not $MakePath) { throw "make.exe not found. Ensure package 'make' is installed." }
if (-not $TexPath) { throw "tex3ds.exe not found. Ensure package '3dstools' is installed." }
if (-not (Test-Path (Join-Path $env:DEVKITARM "3ds_rules"))) { throw "devkitARM/3ds_rules is missing. Install 3DS Development." }
if (-not (Test-Path (Join-Path $DevkitPro "libctru\include\3ds.h"))) { throw "libctru headers missing. Install 3ds-dev." }

$env:PATH = "$(Split-Path $MakePath -Parent);$(Split-Path $TexPath -Parent);$env:DEVKITARM\bin;$env:PATH"
Write-Host "[4/5] Toolchain ready: $DevkitPro"
Write-Host "This builder uses its local toolchain when present; copy the whole builder folder to another Windows PC to carry it."

Push-Location $RepoRoot
try {
    Write-Host "[5/5] Extracting Cuphead sprites and compiling the 3DSX..."
    if ($Python.Name -eq "py.exe") { & $Python.Source -3 tools/cuphead_builder/cuphead_asset_pipeline.py $CupheadBundle -o $Output --max-per-prefix $FramesPerAnimation }
    else { & $Python.Source tools/cuphead_builder/cuphead_asset_pipeline.py $CupheadBundle -o $Output --max-per-prefix $FramesPerAnimation }
    if ($LASTEXITCODE -ne 0) { throw "UnityPy extraction failed with exit code $LASTEXITCODE" }
    $Manifest = Get-Content (Join-Path $OutputPath "cuphead-player-assets.json") -Raw | ConvertFrom-Json
    if ($Manifest.exported_count -lt 1) { throw "No player sprites were extracted." }
    $Gfx = Join-Path $TestDir "gfx"
    New-Item -ItemType Directory -Force $Gfx | Out-Null
    $Lines = [System.Collections.Generic.List[string]]::new()
    $Lines.Add("--atlas -f rgba8888 -z auto")
    $Index = 0
    foreach ($Sprite in $Manifest.sprites) {
        $Source = Join-Path $OutputPath $Sprite.image
        $Name = "cuphead_{0:D3}.png" -f $Index
        Copy-Item $Source (Join-Path $Gfx $Name) -Force
        $Lines.Add($Name)
        $Index++
    }
    Set-Content -Path (Join-Path $Gfx "cuphead.t3s") -Value $Lines -Encoding ascii
    & $MakePath -C $TestDir
    if ($LASTEXITCODE -ne 0) { throw "3DS build failed with exit code $LASTEXITCODE" }
    $Artifact = Join-Path $TestDir "CupheadSpriteTest.3dsx"
    if (-not (Test-Path $Artifact)) { throw "Build returned success but .3dsx was not created." }
    Write-Host "SUCCESS: $Artifact"
} finally { Pop-Location }
