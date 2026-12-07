param(
    [Parameter(Mandatory=$true)]
    [string]$CupheadBundle,
    [string]$Output = "build/cuphead_player_probe",
    [int]$FramesPerAnimation = 8,
    [string]$DevkitPro = $env:DEVKITPRO,
    [string]$PortableToolchain = "tools/toolchain/devkitPro",
    [string]$DevkitProInstaller = "",
    [switch]$SkipToolInstall
)
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$TestDir = Join-Path $RepoRoot "tests/cuphead_sprite_test"
$OutputPath = Join-Path $RepoRoot $Output

if ($FramesPerAnimation -lt 1) { throw "FramesPerAnimation must be at least 1" }
if (-not (Test-Path $CupheadBundle)) { throw "Cuphead bundle path not found: $CupheadBundle" }
$CupheadBundle = (Resolve-Path $CupheadBundle).Path

# Locate a Python launcher and install the extractor's Python dependencies.
$Python = Get-Command py.exe -ErrorAction SilentlyContinue
if (-not $Python) { $Python = Get-Command python.exe -ErrorAction SilentlyContinue }
if (-not $Python) {
    throw "Python 3 was not found. Install Python 3 from https://www.python.org/downloads/windows/ and rerun this builder."
}
Write-Host "[1/5] Installing Python dependencies (UnityPy, Pillow)..."
if ($Python.Name -eq "py.exe") {
    & $Python.Source -3 -m pip install --upgrade UnityPy Pillow
} else {
    & $Python.Source -m pip install --upgrade UnityPy Pillow
}
if ($LASTEXITCODE -ne 0) { throw "Could not install UnityPy/Pillow with pip." }

# Prefer a toolchain stored inside the builder folder, making the project self-contained after first setup.
$PortableToolchainPath = Join-Path $RepoRoot $PortableToolchain
if (-not $DevkitPro -and (Test-Path (Join-Path $PortableToolchainPath "msys2"))) {
    $DevkitPro = (Resolve-Path $PortableToolchainPath).Path
    Write-Host "Using builder-local portable devkitPro: $DevkitPro"
}

# Find an existing system-wide devkitPro installation only as a fallback.
if (-not $DevkitPro) {
    foreach ($Root in @("C:\devkitPro", "C:\Program Files\devkitPro", "$env:USERPROFILE\devkitPro")) {
        if (Test-Path (Join-Path $Root "devkitARM")) { $DevkitPro = $Root; break }
    }
}

# Install or locate devkitPro. Windows requires the official .exe updater; the
# devkitpro-pacman-installer.pkg file is a macOS package and cannot be executed here.
if (-not $DevkitPro -or -not (Test-Path (Join-Path $DevkitPro "msys2"))) {
    if ($SkipToolInstall) {
        throw "devkitPro/MSYS2 not found and -SkipToolInstall was specified."
    }

    if ($DevkitProInstaller) {
        if (-not (Test-Path $DevkitProInstaller)) { throw "Installer file not found: $DevkitProInstaller" }
        $InstallerPath = (Resolve-Path $DevkitProInstaller).Path
        if ([IO.Path]::GetExtension($InstallerPath) -ne ".exe") {
            throw "This builder runs on Windows and requires the devkitPro Windows .exe installer. '$InstallerPath' is not an .exe. The .pkg installer is for macOS."
        }
    } else {
        Write-Host "[2/5] devkitPro not found. Downloading the official Windows updater from GitHub..."
        try {
            $Release = Invoke-RestMethod -Uri "https://api.github.com/repos/devkitPro/installer/releases/latest" -Headers @{ "User-Agent" = "Cuphead3DS-Builder" }
        } catch {
            throw "Could not reach the GitHub devkitPro installer release API. Download the official Windows .exe from https://github.com/devkitPro/installer/releases and rerun with -DevkitProInstaller <path-to-exe>. Details: $($_.Exception.Message)"
        }
        $InstallerAsset = $Release.assets | Where-Object { $_.name -match '^devkitProUpdater-.*\.exe
if (-not $DevkitPro) { throw "devkitPro was not detected after installation. Rerun with -DevkitPro pointing to its install folder." }

$env:DEVKITPRO = $DevkitPro
$env:DEVKITARM = Join-Path $DevkitPro "devkitARM"
$MsysRoot = Join-Path $DevkitPro "msys2"
$PacmanCandidates = @(
    (Join-Path $MsysRoot "usr\bin\pacman.exe"),
    (Join-Path $MsysRoot "usr\bin\dkp-pacman.exe"),
    (Join-Path $DevkitPro "msys\usr\bin\pacman.exe")
)
$PacmanPath = $PacmanCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $PacmanPath) { throw "devkitPro MSYS2 pacman was not found under $DevkitPro. Run the devkitPro Updater and install its MSYS2 base." }

if (-not $SkipToolInstall) {
    Write-Host "[3/5] Installing/updating 3DS toolchain, graphics libraries, make and texture tools..."
    & $PacmanPath -S --needed --noconfirm 3ds-dev 3dstools make
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "pacman package install failed. Attempting a database refresh and retry..."
        & $PacmanPath -Sy --noconfirm
        if ($LASTEXITCODE -ne 0) { throw "pacman database refresh failed." }
        & $PacmanPath -S --needed --noconfirm 3ds-dev 3dstools make
        if ($LASTEXITCODE -ne 0) { throw "Could not install required devkitPro packages: 3ds-dev, 3dstools, make." }
    }
}

# Find the installed native Windows/MSYS2 tools after pacman completes.
$MakeCandidates = @(
    (Join-Path $MsysRoot "usr\bin\make.exe"),
    (Join-Path $DevkitPro "msys\usr\bin\make.exe")
)
$MakeCommand = Get-Command make.exe -ErrorAction SilentlyContinue
if (-not $MakeCommand) {
    $MakePath = $MakeCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
} else { $MakePath = $MakeCommand.Source }
if (-not $MakePath) { throw "make.exe is still missing after installing the 'make' package." }

$TexCandidates = @(
    (Join-Path $DevkitPro "tools\bin\tex3ds.exe"),
    (Join-Path $DevkitPro "msys2\usr\bin\tex3ds.exe")
)
$TexCommand = Get-Command tex3ds.exe -ErrorAction SilentlyContinue
if ($TexCommand) { $TexPath = $TexCommand.Source }
else { $TexPath = $TexCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1 }
if (-not $TexPath) { throw "tex3ds.exe is still missing after installing the '3dstools' package." }
if (-not (Test-Path (Join-Path $env:DEVKITARM "3ds_rules"))) {
    throw "devkitARM/3ds_rules is missing. Ensure the 3DS Development component was selected in devkitPro Updater."
}
if (-not (Test-Path (Join-Path $DevkitPro "libctru\include\3ds.h"))) {
    throw "libctru headers were not found. Re-run pacman -S 3ds-dev."
}

$env:PATH = "$(Split-Path $MakePath -Parent);$(Split-Path $TexPath -Parent);$env:DEVKITARM\bin;$env:PATH"
Write-Host "[4/5] Toolchain ready:"
Write-Host "  DEVKITPRO=$env:DEVKITPRO"
Write-Host "  DEVKITARM=$env:DEVKITARM"
Write-Host "  make=$MakePath"
Write-Host "  tex3ds=$TexPath"

Push-Location $RepoRoot
try {
    Write-Host "[5/5] Extracting Cuphead sprites and compiling the 3DSX..."
    if ($Python.Name -eq "py.exe") {
        & $Python.Source -3 tools/cuphead_builder/cuphead_asset_pipeline.py $CupheadBundle -o $Output --max-per-prefix $FramesPerAnimation
    } else {
        & $Python.Source tools/cuphead_builder/cuphead_asset_pipeline.py $CupheadBundle -o $Output --max-per-prefix $FramesPerAnimation
    }
    if ($LASTEXITCODE -ne 0) { throw "UnityPy extraction failed with exit code $LASTEXITCODE" }

    $Manifest = Get-Content (Join-Path $OutputPath "cuphead-player-assets.json") -Raw | ConvertFrom-Json
    if ($Manifest.exported_count -lt 1) { throw "No player sprites were extracted" }

    $Gfx = Join-Path $TestDir "gfx"
    New-Item -ItemType Directory -Force $Gfx | Out-Null
    $Lines = [System.Collections.Generic.List[string]]::new()
    $Lines.Add("--atlas -f rgba8888 -z auto")
    $Index = 0
    foreach ($Sprite in $Manifest.sprites) {
        $Source = Join-Path $OutputPath $Sprite.image
        $Name = ("cuphead_{0:D3}.png" -f $Index)
        Copy-Item $Source (Join-Path $Gfx $Name) -Force
        $Lines.Add($Name)
        $Index++
    }
    Set-Content -Path (Join-Path $Gfx "cuphead.t3s") -Value $Lines -Encoding ascii

    & $MakePath -C $TestDir
    if ($LASTEXITCODE -ne 0) { throw "3DS build failed with exit code $LASTEXITCODE" }

    $Artifact = Join-Path $TestDir "CupheadSpriteTest.3dsx"
    if (-not (Test-Path $Artifact)) { throw "Build returned success but .3dsx was not created" }
    Write-Host "SUCCESS: $Artifact"
    Write-Host "Copy CupheadSpriteTest.3dsx to the SD card and launch from Homebrew Launcher."
}
finally {
    Pop-Location
}
 } | Select-Object -First 1
        if (-not $InstallerAsset) { throw "Could not locate the official Windows .exe updater in the latest GitHub release." }
        $InstallerPath = Join-Path $env:TEMP $InstallerAsset.name
        try {
            Invoke-WebRequest -Uri $InstallerAsset.browser_download_url -OutFile $InstallerPath
        } catch {
            throw "Could not download the Windows updater from GitHub. Download it in your browser from https://github.com/devkitPro/installer/releases and pass its path with -DevkitProInstaller. Details: $($_.Exception.Message)"
        }
    }

    Write-Host "Launching Windows devkitPro updater. Select '3DS Development' and keep C:\devkitPro if possible."
    Start-Process -FilePath $InstallerPath -Wait
    if (Test-Path "C:\devkitPro\msys2") { $DevkitPro = "C:\devkitPro" }
    if (-not $DevkitPro) {
        foreach ($Root in @("C:\devkitPro", "C:\Program Files\devkitPro", "$env:USERPROFILE\devkitPro")) {
            if (Test-Path (Join-Path $Root "msys2")) { $DevkitPro = $Root; break }
        }
    }
}
if (-not $DevkitPro) { throw "devkitPro was not detected after installation. Rerun with -DevkitPro pointing to its install folder." }

$env:DEVKITPRO = $DevkitPro
$env:DEVKITARM = Join-Path $DevkitPro "devkitARM"
$MsysRoot = Join-Path $DevkitPro "msys2"
$PacmanCandidates = @(
    (Join-Path $MsysRoot "usr\bin\pacman.exe"),
    (Join-Path $MsysRoot "usr\bin\dkp-pacman.exe"),
    (Join-Path $DevkitPro "msys\usr\bin\pacman.exe")
)
$PacmanPath = $PacmanCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $PacmanPath) { throw "devkitPro MSYS2 pacman was not found under $DevkitPro. Run the devkitPro Updater and install its MSYS2 base." }

if (-not $SkipToolInstall) {
    Write-Host "[3/5] Installing/updating 3DS toolchain, graphics libraries, make and texture tools..."
    & $PacmanPath -S --needed --noconfirm 3ds-dev 3dstools make
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "pacman package install failed. Attempting a database refresh and retry..."
        & $PacmanPath -Sy --noconfirm
        if ($LASTEXITCODE -ne 0) { throw "pacman database refresh failed." }
        & $PacmanPath -S --needed --noconfirm 3ds-dev 3dstools make
        if ($LASTEXITCODE -ne 0) { throw "Could not install required devkitPro packages: 3ds-dev, 3dstools, make." }
    }
}

# Find the installed native Windows/MSYS2 tools after pacman completes.
$MakeCandidates = @(
    (Join-Path $MsysRoot "usr\bin\make.exe"),
    (Join-Path $DevkitPro "msys\usr\bin\make.exe")
)
$MakeCommand = Get-Command make.exe -ErrorAction SilentlyContinue
if (-not $MakeCommand) {
    $MakePath = $MakeCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
} else { $MakePath = $MakeCommand.Source }
if (-not $MakePath) { throw "make.exe is still missing after installing the 'make' package." }

$TexCandidates = @(
    (Join-Path $DevkitPro "tools\bin\tex3ds.exe"),
    (Join-Path $DevkitPro "msys2\usr\bin\tex3ds.exe")
)
$TexCommand = Get-Command tex3ds.exe -ErrorAction SilentlyContinue
if ($TexCommand) { $TexPath = $TexCommand.Source }
else { $TexPath = $TexCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1 }
if (-not $TexPath) { throw "tex3ds.exe is still missing after installing the '3dstools' package." }
if (-not (Test-Path (Join-Path $env:DEVKITARM "3ds_rules"))) {
    throw "devkitARM/3ds_rules is missing. Ensure the 3DS Development component was selected in devkitPro Updater."
}
if (-not (Test-Path (Join-Path $DevkitPro "libctru\include\3ds.h"))) {
    throw "libctru headers were not found. Re-run pacman -S 3ds-dev."
}

$env:PATH = "$(Split-Path $MakePath -Parent);$(Split-Path $TexPath -Parent);$env:DEVKITARM\bin;$env:PATH"
Write-Host "[4/5] Toolchain ready:"
Write-Host "  DEVKITPRO=$env:DEVKITPRO"
Write-Host "  DEVKITARM=$env:DEVKITARM"
Write-Host "  make=$MakePath"
Write-Host "  tex3ds=$TexPath"

Push-Location $RepoRoot
try {
    Write-Host "[5/5] Extracting Cuphead sprites and compiling the 3DSX..."
    if ($Python.Name -eq "py.exe") {
        & $Python.Source -3 tools/cuphead_builder/cuphead_asset_pipeline.py $CupheadBundle -o $Output --max-per-prefix $FramesPerAnimation
    } else {
        & $Python.Source tools/cuphead_builder/cuphead_asset_pipeline.py $CupheadBundle -o $Output --max-per-prefix $FramesPerAnimation
    }
    if ($LASTEXITCODE -ne 0) { throw "UnityPy extraction failed with exit code $LASTEXITCODE" }

    $Manifest = Get-Content (Join-Path $OutputPath "cuphead-player-assets.json") -Raw | ConvertFrom-Json
    if ($Manifest.exported_count -lt 1) { throw "No player sprites were extracted" }

    $Gfx = Join-Path $TestDir "gfx"
    New-Item -ItemType Directory -Force $Gfx | Out-Null
    $Lines = [System.Collections.Generic.List[string]]::new()
    $Lines.Add("--atlas -f rgba8888 -z auto")
    $Index = 0
    foreach ($Sprite in $Manifest.sprites) {
        $Source = Join-Path $OutputPath $Sprite.image
        $Name = ("cuphead_{0:D3}.png" -f $Index)
        Copy-Item $Source (Join-Path $Gfx $Name) -Force
        $Lines.Add($Name)
        $Index++
    }
    Set-Content -Path (Join-Path $Gfx "cuphead.t3s") -Value $Lines -Encoding ascii

    & $MakePath -C $TestDir
    if ($LASTEXITCODE -ne 0) { throw "3DS build failed with exit code $LASTEXITCODE" }

    $Artifact = Join-Path $TestDir "CupheadSpriteTest.3dsx"
    if (-not (Test-Path $Artifact)) { throw "Build returned success but .3dsx was not created" }
    Write-Host "SUCCESS: $Artifact"
    Write-Host "Copy CupheadSpriteTest.3dsx to the SD card and launch from Homebrew Launcher."
}
finally {
    Pop-Location
}
