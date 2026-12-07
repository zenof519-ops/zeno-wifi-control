@echo off
title Zeno WiFi Control - Passerelle locale
cd /d "%~dp0"
py -3 bridge.py
if errorlevel 1 (
  echo.
  echo Impossible de lancer la passerelle.
  echo Verifie que Python 3 est installe et que la commande py fonctionne.
  pause
)
