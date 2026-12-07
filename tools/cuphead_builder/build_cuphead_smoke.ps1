param(
    [Parameter(Mandatory=$true)]
    [string]$CupheadBundle,
    [string]$Output = "build/cuphead_player_probe",
    [int]$FramesPerAnimation = 8,
    [string]$DevkitPro = $env:DEVKITPRO
)
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$TestDir = Join-Path $RepoRoot "tests/cuphead_sprite_test"
$OutputPath = Join-Path $RepoRoot $Output

if ($FramesPerAnimation -lt 1) { throw "FramesPerAnimation must be at least 1" }
if (-not (Test-Path $CupheadBundle)) { throw "Cuphead bundle path not found: $CupheadBundle" }
$CupheadBundle = (Resolve-Path $CupheadBundle).Path

# PowerShell may not inherit the devkitPro MSYS2 PATH. Probe common install paths.
$MakeCommand = Get-Command make.exe -ErrorAction SilentlyContinue
if (-not $MakeCommand) { $MakeCommand = Get-Command make -ErrorAction SilentlyContinue }

$MakeCandidates = [System.Collections.Generic.List[string]]::new()
if ($DevkitPro) {
    $MakeCandidates.Add((Join-Path $DevkitPro "msys2\usr\bin\make.exe"))
    $MakeCandidates.Add((Join-Path $DevkitPro "msys\usr\bin\make.exe"))
}
$MakeCandidates.Add("C:\devkitPro\msys2\usr\bin\make.exe")
$MakeCandidates.Add("C:\msys64\usr\bin\make.exe")

if (-not $MakeCommand) {
    foreach ($Candidate in $MakeCandidates) {
        if (Test-Path $Candidate) {
            $MakeCommand = Get-Item $Candidate
            break
        }
    }
}
if (-not $MakeCommand) {
    $Checked = $MakeCandidates -join "; "
    throw "GNU make (make.exe) was not found. Checked PATH and: $Checked. Install devkitPro MSYS2/make, or pass -DevkitPro with its installation folder."
}

$MakePath = $MakeCommand.Source
$MsysBin = Split-Path $MakePath -Parent
$env:PATH = "$MsysBin;$env:PATH"
if ($DevkitPro) {
    $env:DEVKITPRO = $DevkitPro
    $env:DEVKITARM = Join-Path $DevkitPro "devkitARM"
}
if (-not $env:DEVKITPRO -and (Test-Path "C:\devkitPro")) {
    $env:DEVKITPRO = "C:\devkitPro"
}
if (-not $env:DEVKITARM -and $env:DEVKITPRO) {
    $env:DEVKITARM = Join-Path $env:DEVKITPRO "devkitARM"
}
if (-not $env:DEVKITARM -or -not (Test-Path (Join-Path $env:DEVKITARM "3ds_rules"))) {
    throw "devkitARM was not found. Set DEVKITPRO/DEVKITARM or pass -DevkitPro C:\devkitPro. Expected devkitARM\3ds_rules."
}

$Tex3ds = Get-Command tex3ds.exe -ErrorAction SilentlyContinue
if (-not $Tex3ds) { $Tex3ds = Get-Command tex3ds -ErrorAction SilentlyContinue }
if (-not $Tex3ds) {
    $TexCandidates = @(
        (Join-Path $env:DEVKITPRO "tools\bin\tex3ds.exe"),
        (Join-Path $env:DEVKITPRO "msys2\usr\bin\tex3ds.exe")
    )
    foreach ($Candidate in $TexCandidates) {
        if (Test-Path $Candidate) { $Tex3ds = Get-Item $Candidate; break }
    }
}
if (-not $Tex3ds) { throw "tex3ds was not found. Install devkitPro 3ds-tools and ensure its bin folder is in PATH." }

Write-Host "GNU make: $MakePath"
Write-Host "DEVKITPRO: $env:DEVKITPRO"
Write-Host "DEVKITARM: $env:DEVKITARM"
Write-Host "tex3ds: $($Tex3ds.Source)"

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

    & $MakePath -C $TestDir
    if ($LASTEXITCODE -ne 0) { throw "3DS build failed with exit code $LASTEXITCODE" }

    $Artifact = Join-Path $TestDir "CupheadSpriteTest.3dsx"
    if (-not (Test-Path $Artifact)) { throw "Build returned success but .3dsx was not created" }
    Write-Host "3DSX created: $Artifact"
    Write-Host "Copy CupheadSpriteTest.3dsx to the SD card and launch from Homebrew Launcher."
}
finally {
    Pop-Location
}
