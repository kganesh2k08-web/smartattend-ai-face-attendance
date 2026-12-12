@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
set /p "STUDENT_NAME=Enter name: "
if "%STUDENT_NAME%"=="" exit /b 1
.venv\Scripts\python.exe register_students.py --webcam "%STUDENT_NAME%"
