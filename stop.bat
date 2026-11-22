@echo off
chcp 65001 >nul
setlocal
echo ================================================
echo   SSVEP 智能家居仿真平台 - 一键停止
echo ================================================
echo.

echo [1/5] 停止 SCF 刺激呈现（python stimulus.py）...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -in 'python.exe','py.exe' -and $_.CommandLine -match 'stimulus\.py' } | ForEach-Object { taskkill /PID $_.ProcessId /T /F }" >nul 2>&1

echo [2/5] 停止 SCB 意图抽象层（python -m scb.main）...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -in 'python.exe','py.exe' -and $_.CommandLine -match 'scb[.]main' } | ForEach-Object { taskkill /PID $_.ProcessId /T /F }" >nul 2>&1

echo [3/5] 停止 PF 前端开发服务器（node vite :5173）...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'node.exe' -and $_.CommandLine -match 'vite' } | ForEach-Object { taskkill /PID $_.ProcessId /T /F }" >nul 2>&1

echo [4/5] 停止 PB 仿真状态层（bun run dev）...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'bun.exe' -and $_.CommandLine -match 'index\.ts|--hot|run dev' } | ForEach-Object { taskkill /PID $_.ProcessId /T /F }" >nul 2>&1

echo [5/5] 关闭残留命令行窗口...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'cmd.exe' -and ($_.CommandLine -match 'intelligence-house.*(bun run dev|scb[.]main|npm run dev|stimulus[.]py)' -or $_.CommandLine -match 'start-backend|start-frontend') } | ForEach-Object { taskkill /PID $_.ProcessId /T /F }" >nul 2>&1
taskkill /FI "WINDOWTITLE eq PB 仿真状态层*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq SCB 意图抽象层*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq PF 开发服务器*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq SCF 刺激呈现*" /T /F >nul 2>&1

echo.
echo 已全部停止（PB / SCB / PF / SCF）。
pause
