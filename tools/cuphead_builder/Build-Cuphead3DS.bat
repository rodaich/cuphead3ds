@echo off
setlocal
title Cuphead3DS Builder
echo ==========================================
echo          CUPHEAD 3DS BUILDER
echo ==========================================
echo.
set /p CUPHEAD_BUNDLE=Informe o caminho do bundle atlas_player do Cuphead: 
if "%CUPHEAD_BUNDLE%"=="" (
  echo Caminho nao informado.
  pause
  exit /b 2
)
echo.
echo Se ja baixou o instalador OFICIAL do devkitPro para Windows (.exe),
echo informe o caminho. Deixe vazio para o builder tentar baixa-lo pelo GitHub.
set /p DEVKIT_INSTALLER=Caminho do devkitProUpdater .exe (opcional): 
set SCRIPT=%~dp0build_cuphead_smoke.ps1
if "%DEVKIT_INSTALLER%"=="" (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%" -CupheadBundle "%CUPHEAD_BUNDLE%"
) else (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%" -CupheadBundle "%CUPHEAD_BUNDLE%" -DevkitProInstaller "%DEVKIT_INSTALLER%"
)
set RESULT=%ERRORLEVEL%
echo.
if not "%RESULT%"=="0" (
  echo O builder terminou com erro: %RESULT%
) else (
  echo Build concluida. Verifique tests\cuphead_sprite_test\CupheadSpriteTest.3dsx
)
pause
exit /b %RESULT%
