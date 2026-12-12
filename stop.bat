@echo off
setlocal
echo ================================================
echo   SSVEP ÖÇÄÜ¼Ò¾Ó - Ò»¼üÍ£Ö¹
echo ================================================
echo.

echo [1/4] Í£Ö¹ SCF ´Ì¼¤³ÊÏÖ£¨python stimulus.py£©...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -in 'python.exe','py.exe' -and $_.CommandLine -match 'stimulus\.py' } | ForEach-Object { taskkill /PID $_.ProcessId /T /F }" >nul 2>&1

echo [2/4] Í£Ö¹ SCB ÒâÍ¼³éÏó²ã£¨python -m scb.main£©...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -in 'python.exe','py.exe' -and $_.CommandLine -match 'scb[.]main' } | ForEach-Object { taskkill /PID $_.ProcessId /T /F }" >nul 2>&1

echo [3/4] Í£Ö¹ PB-HW Ó²¼þ×´Ì¬²ã£¨bun run dev£©...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'bun.exe' -and $_.CommandLine -match 'index\.ts|--hot|run dev' } | ForEach-Object { taskkill /PID $_.ProcessId /T /F }" >nul 2>&1

echo [4/4] ¹Ø±Õ²ÐÁôÃüÁîÐÐ´°¿Ú...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'cmd.exe' -and ($_.CommandLine -match 'intelligence-house.*(bun run dev|scb[.]main|stimulus[.]py)' -or $_.CommandLine -match 'start-backend') } | ForEach-Object { taskkill /PID $_.ProcessId /T /F }" >nul 2>&1
taskkill /FI "WINDOWTITLE eq PB-HW Ó²¼þ×´Ì¬²ã*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq SCB ÒâÍ¼³éÏó²ã*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq SCF ´Ì¼¤³ÊÏÖ*" /T /F >nul 2>&1

echo.
echo ÒÑÈ«²¿Í£Ö¹£¨PB-HW / SCB / SCF£©¡£
pause
