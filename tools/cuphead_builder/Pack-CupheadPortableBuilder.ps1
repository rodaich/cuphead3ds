[CmdletBinding()]
param(
    [string]$Output = "dist/Cuphead3DS-Portable-Windows.zip",
    [string]$Toolchain = "tools/toolchain/devkitPro"
)
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$ToolchainPath = Join-Path $RepoRoot $Toolchain
$OutputPath = Join-Path $RepoRoot $Output
if (-not (Test-Path $ToolchainPath)) {
    throw "Toolchain local nao encontrada: $ToolchainPath. Prepare primeiro tools/toolchain/devkitPro com o componente 3DS Development."
}
$Required = @(
    "msys2/usr/bin/pacman.exe",
    "devkitARM/3ds_rules",
    "devkitARM/bin/arm-none-eabi-gcc.exe",
    "libctru/include/3ds.h",
    "tools/bin/tex3ds.exe"
)
$Missing = @($Required | Where-Object { -not (Test-Path (Join-Path $ToolchainPath $_)) })
$MakeCandidates = @(
    (Join-Path $ToolchainPath "msys2/usr/bin/make.exe"),
    (Join-Path $ToolchainPath "msys/usr/bin/make.exe")
)
$MakePath = $MakeCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($Missing.Count -gt 0 -or -not $MakePath) {
    $Details = @($Missing)
    if (-not $MakePath) { $Details += "msys2/usr/bin/make.exe (ou msys/usr/bin/make.exe)" }
    $DetailsText = $Details -join [Environment]::NewLine
    throw ("Toolchain incompleta. Itens ausentes:" + [Environment]::NewLine + $DetailsText + [Environment]::NewLine + "Execute o builder com acesso aos repositorios oficiais do devkitPro e tente novamente.")
}
$Stage = Join-Path $env:TEMP ("Cuphead3DS-Portable-" + [guid]::NewGuid().ToString("N"))
$StageRoot = Join-Path $Stage "Cuphead3DS"
try {
    New-Item -ItemType Directory -Force $StageRoot | Out-Null
    $BuilderDest = Join-Path $StageRoot "tools/cuphead_builder"
    New-Item -ItemType Directory -Force $BuilderDest | Out-Null
    $BuilderFiles = @(
        "Build-Cuphead3DS.bat",
        "build_cuphead_smoke.ps1",
        "cuphead_asset_pipeline.py",
        "unitypy_export_sprites.py",
        "unitypy_inventory.py",
        "build_cuphead_docker.ps1",
        "Build-Cuphead3DS-Docker.bat",
        "Pack-CupheadPortableBuilder.ps1",
        "Pack-CupheadPortableBuilder.bat"
    )
    foreach ($File in $BuilderFiles) {
        $Source = Join-Path $PSScriptRoot $File
        if (-not (Test-Path $Source)) { throw "Arquivo do builder ausente: $Source" }
        Copy-Item $Source $BuilderDest
    }
    $TestDest = Join-Path $StageRoot "tests/cuphead_sprite_test"
    New-Item -ItemType Directory -Force (Join-Path $TestDest "source") | Out-Null
    Copy-Item (Join-Path $RepoRoot "tests/cuphead_sprite_test/Makefile") $TestDest
    Copy-Item (Join-Path $RepoRoot "tests/cuphead_sprite_test/source/main.c") (Join-Path $TestDest "source")
    $DocsDest = Join-Path $StageRoot "docs"
    New-Item -ItemType Directory -Force $DocsDest | Out-Null
    Copy-Item (Join-Path $RepoRoot "docs/TMNT_EXTRACTOR_CUPHEAD_ADAPTATION.md") $DocsDest
    Write-Host "Copiando toolchain local completa. Isso pode levar alguns minutos..."
    $ToolchainDest = Join-Path $StageRoot "tools/toolchain"
    New-Item -ItemType Directory -Force $ToolchainDest | Out-Null
    Copy-Item $ToolchainPath (Join-Path $ToolchainDest "devkitPro") -Recurse
    $Readme = @'
CUPHEAD3DS PORTABLE BUILDER (WINDOWS)
1. Instale Python 3.10+ e marque "Add Python to PATH".
2. Execute tools\cuphead_builder\Build-Cuphead3DS.bat.
3. Informe o caminho do bundle atlas_player da sua instalacao legal do Cuphead.
4. O builder instala UnityPy/Pillow e executa a etapa de extracao/build.
A toolchain devkitPro 3DS esta incluida em tools\toolchain\devkitPro.
Mantenha a pasta no mesmo caminho relativo dentro desta pasta Cuphead3DS.
Nao mova a pasta devkitPro isoladamente: MSYS2 pode depender do caminho de instalacao.
Este pacote nao inclui Cuphead, bundles, sprites, audio, fases ou quaisquer
arquivos proprietarios do jogo. Cada usuario deve fornecer seus proprios arquivos.
REQUISITOS/LIMITACOES:
- Windows 10/11 x64.
- Python 3 e acesso ao PyPI na primeira execucao para UnityPy/Pillow.
- O teste atual gera um .3dsx de validacao de sprites, nao o jogo Cuphead completo.
- A build deve ser executada no computador de destino e testada no Azahar/console.
'@
    Set-Content -Path (Join-Path $StageRoot "LEIA-ME.txt") -Value $Readme -Encoding UTF8
    $OutputDir = Split-Path $OutputPath -Parent
    New-Item -ItemType Directory -Force $OutputDir | Out-Null
    if (Test-Path $OutputPath) { Remove-Item $OutputPath -Force }
    Compress-Archive -Path $StageRoot -DestinationPath $OutputPath -CompressionLevel Optimal
    $Zip = Get-Item $OutputPath
    Write-Host "PACOTE CRIADO: $($Zip.FullName)"
    Write-Host ("Tamanho: {0:N1} MB" -f ($Zip.Length / 1MB))
    Write-Host "Conteudo: fontes do builder + teste nativo + documentacao + devkitPro local."
    Write-Host "Arquivos do jogo e saidas geradas foram excluidos."
}
finally {
    if (Test-Path $Stage) { Remove-Item $Stage -Recurse -Force }
}
