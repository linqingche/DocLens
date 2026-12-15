@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
echo DocLens - http://127.0.0.1:8765
powershell.exe -NoProfile -Command "$saved = [Environment]::GetEnvironmentVariable('DEEPSEEK_API_KEY', 'User'); if ($saved) { $env:DEEPSEEK_API_KEY = $saved }; & .\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8765; exit $LASTEXITCODE"
if errorlevel 1 pause

