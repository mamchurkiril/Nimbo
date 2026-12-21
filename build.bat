@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=py -3
%PY% --version >nul 2>&1 || set PY=python
%PY% -m venv .venv || goto fail
set V=.venv\Scripts\python.exe
%V% -m pip install --upgrade pip pyinstaller pillow || goto fail
set MEDIA=
%V% -m pip install winrt-runtime winrt-Windows.Foundation winrt-Windows.Foundation.Collections winrt-Windows.Media.Control winrt-Windows.Storage.Streams && set MEDIA=--collect-all winrt
%V% -m PyInstaller --noconfirm --clean --onefile --windowed --name Nimbo --icon Nimbo.ico %MEDIA% nimbo_ui.py || goto fail
echo.
echo Done: dist\Nimbo.exe
pause
exit /b 0
:fail
echo.
echo Build failed. See the messages above.
pause
exit /b 1
