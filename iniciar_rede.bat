@echo off
REM Inicia o Assistente de Financas ACESSIVEL PELA REDE INTERNA (para testes com colegas).
REM Link para os colegas: http://%COMPUTERNAME%:8502
REM Quem acessa de outro computador so consulta: incluir/excluir documentos fica so nesta maquina.
REM Fechar esta janela encerra o app. Para uso normal (so nesta maquina), use iniciar.bat.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente nao encontrado. Rode primeiro: instalar.bat
  pause
  exit /b 1
)
echo.
echo Link para os colegas na rede da CASSI:  http://%COMPUTERNAME%:8502
echo Deixe esta janela aberta enquanto o teste estiver acontecendo.
echo.
".venv\Scripts\python.exe" -m streamlit run app\Assistente.py --server.address 0.0.0.0