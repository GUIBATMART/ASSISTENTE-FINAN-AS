@echo off
REM Inicia o Assistente de Financas (somente nesta maquina: http://localhost:8502)
REM Deixe esta janela aberta enquanto usar o app; fechar a janela encerra o app.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente nao encontrado. Rode primeiro: instalar.bat
  pause
  exit /b 1
)
echo Abrindo o assistente... o navegador abre sozinho quando estiver pronto.
echo Deixe esta janela aberta enquanto usar o app.
start "" /min powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 90;$i++){try{if((Invoke-WebRequest http://127.0.0.1:8502/_stcore/health -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200){Start-Process http://localhost:8502;break}}catch{};Start-Sleep 2}"
".venv\Scripts\python.exe" -m streamlit run app\Assistente.py
