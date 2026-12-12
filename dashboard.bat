@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
.venv\Scripts\python.exe -m streamlit run dashboard.py --browser.gatherUsageStats false
