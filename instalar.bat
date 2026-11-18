@echo off
setlocal
REM ===========================================================================
REM  Instalador do Assistente de Financas (CASSI)
REM
REM  Pode ser executado direto da pasta da rede. Ele:
REM    1. copia o app para esta maquina (%USERPROFILE%\agente-financas-cassi)
REM    2. instala o Python 3.12 se faltar (winget, sem administrador)
REM    3. cria o ambiente Python do app e instala as dependencias
REM    4. cria o atalho "Assistente Financas" na area de trabalho
REM  Rodar de novo atualiza o app (indice, auditoria e .env locais sao mantidos).
REM
REM  Este arquivo usa so ASCII de proposito (acentos quebram no cmd).
REM ===========================================================================

if defined AGENTE_DESTINO (set "DESTINO=%AGENTE_DESTINO%") else (set "DESTINO=%USERPROFILE%\agente-financas-cassi")

echo.
echo [1/4] Copiando o app para %DESTINO% ...
pushd "%~dp0" || (echo Nao foi possivel acessar a pasta do instalador. & pause & exit /b 1)
set "ORIGEM=%CD%"
if /i not "%ORIGEM%"=="%DESTINO%" (
  robocopy "%ORIGEM%" "%DESTINO%" /E /XD .venv dados documentos __pycache__ .pytest_cache /XF .env *.pyc /R:1 /W:1 /NFL /NDL /NJH /NJS /NP >nul
  if errorlevel 8 (popd & echo Falha ao copiar os arquivos. & pause & exit /b 1)
)
popd
cd /d "%DESTINO%"
if not exist "documentos" mkdir documentos

echo [2/4] Procurando o Python 3.12 ...
set "PYEXE="
for /f "delims=" %%i in ('py -3.12 -c "import sys; print(sys.executable)" 2^>nul') do set "PYEXE=%%i"
if not defined PYEXE if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PYEXE (
  echo       Python 3.12 nao encontrado. Instalando para este usuario, aguarde ...
  winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
  if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
)
if not defined PYEXE (
  echo.
  echo Nao foi possivel instalar o Python automaticamente.
  echo Instale o Python 3.12 pelo Portal da Empresa/TI ou em python.org e rode este instalador de novo.
  pause & exit /b 1
)
echo       Usando: %PYEXE%

echo [3/4] Instalando as dependencias (pode levar alguns minutos na primeira vez) ...
if not exist ".venv\Scripts\python.exe" "%PYEXE%" -m venv .venv
if not exist ".venv\Scripts\python.exe" (echo Falha ao criar o ambiente Python. & pause & exit /b 1)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
  echo.
  echo Falha ao instalar as dependencias. Causas comuns:
  echo  - sem acesso a internet/proxy: verifique a conexao e rode de novo;
  echo  - caminho da pasta muito longo, erro WinError 206: instale numa pasta de nome curto.
  pause & exit /b 1
)

echo [4/4] Criando o atalho na area de trabalho ...
if not defined AGENTE_SEM_ATALHO (
  powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Assistente Financas.lnk'); $s.TargetPath='%DESTINO%\iniciar.bat'; $s.WorkingDirectory='%DESTINO%'; $s.IconLocation='%DESTINO%\app\static\favicon.ico'; $s.Save()"
)

echo.
echo Pronto! Para abrir use o atalho "Assistente Financas" na area de trabalho
echo (ou o arquivo iniciar.bat em %DESTINO%).
if not defined AGENTE_SEM_PAUSA pause
endlocal
