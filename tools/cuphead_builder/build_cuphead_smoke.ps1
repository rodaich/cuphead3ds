param(
    [Parameter(Mandatory=$true)]
    [string]$CupheadBundle,
    [string]$Output = "build/cuphead_player_probe",
    [int]$FramesPerAnimation = 8
)
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$TestDir = Join-Path $RepoRoot "tests/cuphead_sprite_test"
$OutputPath = Join-Path $RepoRoot $Output

if ($FramesPerAnimation -lt 1) { throw "FramesPerAnimation must be at least 1" }
if (-not (Test-Path $CupheadBundle)) { throw "Cuphead bundle path not found: $CupheadBundle" }
$CupheadBundle = (Resolve-Path $CupheadBundle).Path

Push-Location $RepoRoot
try {
    py tools/cuphead_builder/cuphead_asset_pipeline.py $CupheadBundle -o $Output --max-per-prefix $FramesPerAnimation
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

    if (-not (Get-Command make -ErrorAction SilentlyContinue)) {
        throw "GNU make was not found. Install devkitPro/devkitARM and run from its MSYS2 environment."
    }
    make -C $TestDir
    if ($LASTEXITCODE -ne 0) { throw "3DS build failed with exit code $LASTEXITCODE" }

    $Artifact = Join-Path $TestDir "CupheadSpriteTest.3dsx"
    if (-not (Test-Path $Artifact)) { throw "Build returned success but .3dsx was not created" }
    Write-Host "3DSX created: $Artifact"
    Write-Host "Copy CupheadSpriteTest.3dsx to the SD card and launch from Homebrew Launcher."
}
finally {
    Pop-Location
}
