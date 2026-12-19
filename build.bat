@echo off
setlocal
pushd "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo Set up .venv and install requirements.txt first. See README.md.
    goto fail
)
"%PY%" -m pip check || goto fail
"%PY%" -m unittest discover -s tests -q || goto fail
"%PY%" -m PyInstaller --noconfirm --windowed --onefile --noupx ^
    --name Ghostie --icon "assets\icons\ghostie.ico" ^
    --add-data "assets;assets" --collect-data customtkinter ^
    --collect-submodules winrt --collect-binaries winrt ^
    --hidden-import pystray._win32 main.py || goto fail
"%PY%" packaging\stage.py || goto fail
echo Ready: dist\Ghostie.exe and dist\GhostieApp\AppxManifest.xml
popd
exit /b 0
:fail
echo Ghostie build failed. Check the messages above.
popd
exit /b 1
