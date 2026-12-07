[CmdletBinding()]
param(
    [string]$BuildOutput = "build\cuphead3ds",
    [string]$Preview3dsxPath = "",
    [string]$AzaharExe = "",
    [string]$AzaharUserData = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$buildRoot = if ([IO.Path]::IsPathRooted($BuildOutput)) { $BuildOutput } else { Join-Path $repoRoot $BuildOutput }
$sourceSd = Join-Path $buildRoot "sdcard\3ds\Cuphead3DS"

if (-not (Test-Path $sourceSd -PathType Container)) {
    throw "Cuphead SD package not found: $sourceSd. Run the Cuphead asset pipeline first."
}

$manifest = Join-Path $sourceSd "cuphead-preview-animations.txt"
if (-not (Test-Path $manifest -PathType Leaf)) {
    throw "Animation manifest is missing: $manifest"
}
$frames = @(Get-Content $manifest | Where-Object { $_.Trim() -ne "" })
$t3x = @(Get-ChildItem -Path $sourceSd -Filter "*.t3x" -File)
if ($frames.Count -eq 0 -or $t3x.Count -eq 0) {
    throw "No converted animation frames were staged. Install tex3ds and rebuild assets before launching."
}

$target3dsx = Join-Path $sourceSd "cuphead_preview.3dsx"
if ($Preview3dsxPath) {
    if (-not (Test-Path $Preview3dsxPath -PathType Leaf)) { throw "3DSX not found: $Preview3dsxPath" }
    Copy-Item -LiteralPath $Preview3dsxPath -Destination $target3dsx -Force
}
if (-not (Test-Path $target3dsx -PathType Leaf)) {
    throw "cuphead_preview.3dsx is missing. Build it with devkitPro or pass -Preview3dsxPath with the CI artifact's extracted 3DSX."
}

if (-not $AzaharUserData) {
    $AzaharUserData = Join-Path $env:APPDATA "Azahar"
}
$sdmc = Join-Path $AzaharUserData "sdmc"
$destination = Join-Path $sdmc "3ds\Cuphead3DS"
New-Item -ItemType Directory -Force -Path $destination | Out-Null
Copy-Item -Path (Join-Path $sourceSd "*") -Destination $destination -Recurse -Force

if (-not $AzaharExe) {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Azahar\Azahar.exe"),
        (Join-Path $env:ProgramFiles "Azahar\Azahar.exe"),
        (Join-Path $env:ProgramFiles "Azahar\azahar.exe")
    ) | Where-Object { $_ -and (Test-Path $_ -PathType Leaf) }
    if ($candidates.Count -gt 0) { $AzaharExe = $candidates[0] }
}
if ($AzaharExe -and (Test-Path $AzaharExe -PathType Leaf)) {
    Start-Process -FilePath $AzaharExe
} else {
    Write-Warning "Azahar executable was not found automatically. Open Azahar manually."
}

Write-Host ""
Write-Host "Cuphead test files copied to:" -ForegroundColor Green
Write-Host $destination
Write-Host ""
Write-Host "In Azahar, choose File > Load File... and select:" -ForegroundColor Cyan
Write-Host (Join-Path $destination "cuphead_preview.3dsx")
Write-Host ""
Write-Host ("Validated {0} T3X textures and {1} animation entries." -f $t3x.Count, $frames.Count)
Write-Host "This is the native renderer/movement preview, not the complete Cuphead game."
