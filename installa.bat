@echo off
setlocal
chcp 65001 >nul
title Installazione MaskScope per DaVinci Resolve

rem Tutto in una sola cartella: %APPDATA%\MaskScope
rem Per disinstallare: cancella quella cartella e il file MaskScope.fuse nella cartella Fuses di DaVinci.
set "DEST=%APPDATA%\MaskScope"
set "VECCHIA=%APPDATA%\ScontornoDavinci"
set "RESOLVE=%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion"
set "FUSES=%RESOLVE%\Fuses"
set "VPY=%DEST%\venv\Scripts\python.exe"
set "UVDIR=%DEST%\uv"
set "UV=%UVDIR%\uv.exe"
set "UV_PYTHON_INSTALL_DIR=%DEST%\python"

echo.
echo  === Installazione MaskScope per DaVinci Resolve ===
echo  Aggiunge il nodo "MaskScope" alla pagina Fusion di DaVinci.
echo  La prima volta ci vogliono 10-20 minuti (circa 3 GB). Non chiudere la finestra.
echo.

rem --- versione precedente ("Scontorno persone"): riusa quello che e' gia' scaricato ---
if exist "%VECCHIA%" if not exist "%DEST%" (
  echo  Trovata la versione precedente: la aggiorno a MaskScope...
  move "%VECCHIA%" "%DEST%" >nul
  rem l'ambiente Python va ricreato nella nuova cartella, i file scaricati restano in cache
  if exist "%DEST%\venv" rmdir /s /q "%DEST%\venv"
  if exist "%DEST%\python" rmdir /s /q "%DEST%\python"
)
if exist "%RESOLVE%\Scripts\Utility\Scontorna persone.lua" del "%RESOLVE%\Scripts\Utility\Scontorna persone.lua"
for /f "usebackq delims=" %%d in (`powershell -NoProfile -Command "[Environment]::GetFolderPath('Desktop')"`) do (
  if exist "%%d\Scontorna persone.lnk" del "%%d\Scontorna persone.lnk"
)

if not exist "%DEST%" mkdir "%DEST%"
copy /y "%~dp0maskscope.py" "%DEST%\" >nul || goto errore
copy /y "%~dp0maskscope_motore.py" "%DEST%\" >nul || goto errore
copy /y "%~dp0socialoverlay.py" "%DEST%\" >nul || goto errore
copy /y "%~dp0aggiorna.ps1" "%DEST%\" >nul || goto errore
copy /y "%~dp0versione.txt" "%DEST%\" >nul || goto errore
copy /y "%~dp0dipendenze.txt" "%DEST%\" >nul || goto errore
if exist "%DEST%\scontorna.py" del "%DEST%\scontorna.py"
if exist "%DEST%\Scontorna persone.bat" del "%DEST%\Scontorna persone.bat"

rem --- 1. gestore di Python (uv): un solo file, nessuna installazione nel sistema ---
if not exist "%UV%" (
  echo  [1/6] Scarico i componenti di base...
  if not exist "%UVDIR%" mkdir "%UVDIR%"
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; Invoke-WebRequest -Uri 'https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip' -OutFile '%UVDIR%\uv.zip'; Expand-Archive -Force '%UVDIR%\uv.zip' '%UVDIR%'"
  if not exist "%UV%" for /r "%UVDIR%" %%f in (uv.exe) do if exist "%%f" set "UV=%%f"
) else (
  echo  [1/6] Componenti di base gia' pronti.
)
if not exist "%UV%" (
  echo  Non riesco a scaricare i componenti di base. Controlla la connessione a Internet.
  goto errore
)

rem --- 2. Python privato, solo per MaskScope ---
if not exist "%VPY%" (
  echo  [2/6] Preparo Python ^(solo per MaskScope^)...
  "%UV%" venv "%DEST%\venv" --python 3.12 --managed-python || goto errore
) else (
  echo  [2/6] Python gia' pronto.
)
"%UV%" pip install --python "%VPY%" -q setuptools wheel || goto errore

rem --- 3. PyTorch: versione per schede NVIDIA se presente, altrimenti CPU ---
echo  [3/6] Installo il motore di intelligenza artificiale ^(PyTorch^)...
where nvidia-smi >nul 2>nul
if %errorlevel%==0 (
  echo        Scheda NVIDIA trovata: uso la scheda video.
  "%UV%" pip install --python "%VPY%" -q torch torchvision --index-url https://download.pytorch.org/whl/cu128
  if errorlevel 1 "%UV%" pip install --python "%VPY%" -q torch torchvision --index-url https://download.pytorch.org/whl/cu126
  if errorlevel 1 goto errore
) else (
  echo        Nessuna scheda NVIDIA: uso il processore ^(sara' piu' lento^).
  "%UV%" pip install --python "%VPY%" -q torch torchvision || goto errore
)

echo  [4/6] Installo SAM 2 e le altre librerie...
set SAM2_BUILD_CUDA=0
"%UV%" pip install --python "%VPY%" -q --no-build-isolation https://github.com/facebookresearch/sam2/archive/refs/heads/main.zip || goto errore
"%UV%" pip install --python "%VPY%" -q opencv-python numpy imageio-ffmpeg || goto errore
"%VPY%" -c "import torch, sam2, cv2; print('        Scheda video in uso:', torch.cuda.is_available())" || goto errore

echo  [5/6] Scarico il modello che riconosce le persone...
"%VPY%" "%DEST%\maskscope.py" --scarica-modello small || goto errore

echo  [6/6] Aggiungo il nodo MaskScope a DaVinci Resolve...
if not exist "%FUSES%" mkdir "%FUSES%"
copy /y "%~dp0MaskScope.fuse" "%FUSES%\" >nul || goto errore
copy /y "%~dp0SocialOverlay.fuse" "%FUSES%\" >nul || goto errore
if not exist "%RESOLVE%\Templates\Edit\Effects" mkdir "%RESOLVE%\Templates\Edit\Effects"
copy /y "%~dp0MaskScope.setting" "%RESOLVE%\Templates\Edit\Effects\" >nul || goto errore
copy /y "%~dp0SocialOverlay.setting" "%RESOLVE%\Templates\Edit\Effects\" >nul || goto errore
mkdir "%ProgramData%\Blackmagic Design\DaVinci Resolve\Fusion\Templates\Edit\Effects" >nul 2>&1
copy /y "%~dp0MaskScope.setting" "%ProgramData%\Blackmagic Design\DaVinci Resolve\Fusion\Templates\Edit\Effects\" >nul 2>&1
copy /y "%~dp0SocialOverlay.setting" "%ProgramData%\Blackmagic Design\DaVinci Resolve\Fusion\Templates\Edit\Effects\" >nul 2>&1

echo.
echo  ===  INSTALLAZIONE COMPLETATA  ===
echo  1. Chiudi e riapri DaVinci Resolve.
echo  2. Seleziona una clip e vai nella pagina Fusion.
echo  3. Premi Shift+Spazio, scrivi MaskScope e aggiungi il nodo tra MediaIn e MediaOut.
echo.
pause
exit /b 0

:errore
echo.
echo  *** Installazione NON riuscita. Fai una foto a questa finestra e mandamela. ***
echo.
pause
exit /b 1
