@echo off
rem Simulates a day of traffic (05:00-23:00) under all three signal modes and
rem opens the comparison. Asks for the settings; press Enter to keep a default.
rem Results go to testsuite\results\<date>_<time>\.
setlocal
set "HERE=%~dp0"
set "PY=%HERE%..\..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=py"
"%PY%" "%HERE%run_suite.py" %*
echo.
pause
