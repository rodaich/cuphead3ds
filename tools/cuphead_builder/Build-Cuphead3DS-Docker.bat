@echo off
setlocal
title Cuphead3DS Docker Builder
echo ==========================================
echo       CUPHEAD3DS DOCKER BUILDER
echo ==========================================
echo.
echo Requer Docker Desktop instalado e iniciado.
echo O devkitARM sera obtido da imagem oficial devkitpro/devkitarm.
echo.
set /p CUPHEAD_BUNDLE=Informe o caminho do bundle atlas_player do Cuphead: 
if "%CUPHEAD_BUNDLE%"=="" (
  echo Caminho nao informado.
  pause
  exit /b 2
)
set SCRIPT=%~dp0build_cuphead_docker.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%" -CupheadBundle "%CUPHEAD_BUNDLE%"
set RESULT=%ERRORLEVEL%
echo.
if not "%RESULT%"=="0" (
  echo O builder Docker terminou com erro: %RESULT%
) else (
  echo Build concluida. Verifique tests\cuphead_sprite_test\CupheadSpriteTest.3dsx
)
pause
exit /b %RESULT%
