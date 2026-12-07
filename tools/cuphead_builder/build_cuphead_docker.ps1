[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$CupheadBundle,
    [string]$Output = "build/cuphead_player_probe",
    [int]$FramesPerAnimation = 8,
    [string]$DockerImage = "devkitpro/devkitarm:latest",
    [switch]$SkipImagePull
)
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$TestDir = Join-Path $RepoRoot "tests/cuphead_sprite_test"
$OutputPath = Join-Path $RepoRoot $Output
if ($FramesPerAnimation -lt 1) { throw "FramesPerAnimation must be at least 1" }
if (-not (Test-Path $CupheadBundle)) { throw "Cuphead bundle path not found: $CupheadBundle" }
$CupheadBundle = (Resolve-Path $CupheadBundle).Path

$Python = Get-Command py.exe -ErrorAction SilentlyContinue
if (-not $Python) { $Python = Get-Command python.exe -ErrorAction SilentlyContinue }
if (-not $Python) { throw "Python 3 was not found. Install Python 3 and rerun." }
Write-Host "[1/5] Installing/checking Python dependencies..."
if ($Python.Name -eq "py.exe") { & $Python.Source -3 -m pip install --upgrade UnityPy Pillow }
else { & $Python.Source -m pip install --upgrade UnityPy Pillow }
if ($LASTEXITCODE -ne 0) { throw "Could not install UnityPy/Pillow with pip." }

$Docker = Get-Command docker.exe -ErrorAction SilentlyContinue
if (-not $Docker) { $Docker = Get-Command docker -ErrorAction SilentlyContinue }
if (-not $Docker) { throw "Docker CLI not found. Install Docker Desktop for Windows and start its Linux container engine." }
Write-Host "[2/5] Checking Docker Desktop..."
& $Docker.Source info *> $null
if ($LASTEXITCODE -ne 0) { throw "Docker engine is not running. Start Docker Desktop and ensure Linux containers are enabled." }

Push-Location $RepoRoot
try {
    Write-Host "[3/5] Extracting Cuphead sprites..."
    if ($Python.Name -eq "py.exe") { & $Python.Source -3 tools/cuphead_builder/cuphead_asset_pipeline.py $CupheadBundle -o $Output --max-per-prefix $FramesPerAnimation }
    else { & $Python.Source tools/cuphead_builder/cuphead_asset_pipeline.py $CupheadBundle -o $Output --max-per-prefix $FramesPerAnimation }
    if ($LASTEXITCODE -ne 0) { throw "UnityPy extraction failed with exit code $LASTEXITCODE" }

    $ManifestPath = Join-Path $OutputPath "cuphead-player-assets.json"
    if (-not (Test-Path $ManifestPath)) { throw "Sprite manifest not found: $ManifestPath" }
    $Manifest = Get-Content $ManifestPath -Raw | ConvertFrom-Json
    if ($Manifest.exported_count -lt 1) { throw "No player sprites were extracted." }

    $Gfx = Join-Path $TestDir "gfx"
    New-Item -ItemType Directory -Force $Gfx | Out-Null
    Get-ChildItem -Path (Join-Path $Gfx "cuphead_*.png") -File -ErrorAction SilentlyContinue | Remove-Item -Force
    Remove-Item (Join-Path $Gfx "cuphead.t3s"), (Join-Path $Gfx "cuphead.t3x") -Force -ErrorAction SilentlyContinue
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

    if (-not $SkipImagePull) {
        & $Docker.Source image inspect $DockerImage *> $null
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[4/5] Pulling official devkitPro container: $DockerImage"
            & $Docker.Source pull $DockerImage
            if ($LASTEXITCODE -ne 0) { throw "Could not pull $DockerImage from Docker Hub." }
        } else {
            Write-Host "[4/5] Official devkitPro container already present."
        }
    }

    Write-Host "[5/5] Compiling .3dsx inside official devkitPro container..."
    $Mount = "$($TestDir):/work"
    & $Docker.Source run --rm --volume $Mount --workdir /work $DockerImage make
    if ($LASTEXITCODE -ne 0) { throw "Docker/devkitARM build failed with exit code $LASTEXITCODE" }

    $Artifact = Join-Path $TestDir "CupheadSpriteTest.3dsx"
    if (-not (Test-Path $Artifact)) { throw "Container returned success but .3dsx was not created." }
    Write-Host "SUCCESS: $Artifact"
    Write-Host "Toolchain ran in Docker; no Windows devkitPro installation was required."
} finally { Pop-Location }
