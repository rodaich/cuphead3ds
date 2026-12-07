@echo off
setlocal
title Cuphead3DS Portable Packager
echo ==========================================
echo      CUPHEAD3DS PORTABLE PACKAGER
echo ==========================================
echo.
set SCRIPT=%~dp0Pack-CupheadPortableBuilder.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%"
set RESULT=%ERRORLEVEL%
echo.
if not "%RESULT%"=="0" (
  echo Nao foi possivel gerar o pacote portatil.
) else (
  echo Pacote criado em dist\Cuphead3DS-Portable-Windows.zip
)
pause
exit /b %RESULT%
