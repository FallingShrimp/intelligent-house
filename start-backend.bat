@echo off
setlocal
set "ROOT=%~dp0"

echo ================================================
echo   SSVEP 智能家居系统 - 全链路启动
echo   PB-HW:3100（真实硬件）   SCB:mock 模式   SCF:刺激呈现
echo ================================================
echo.

REM ---------- 环境检查 ----------
where bun >nul 2>&1 || (echo [错误] 未检测到 bun，请先安装：https://bun.sh & pause & exit /b 1)
set "PY=python"
where python >nul 2>&1 || set "PY=py"
%PY% --version >nul 2>&1 || (echo [错误] 未检测到 Python，请先安装 Python 3.10+ & pause & exit /b 1)

REM ---------- 依赖安装（缺才装） ----------
if not exist "%ROOT%pb_hw\node_modules" (
  echo [1/3] 安装 PB-HW 依赖...
  pushd "%ROOT%pb_hw" && bun install && popd
)
%PY% -c "import aiohttp,pydantic,numpy,scipy,sklearn" >nul 2>&1 || (
  echo [2/3] 安装 SCB 依赖...
  %PY% -m pip install -r "%ROOT%scb\requirements.txt"
)
%PY% -c "import psychopy,PIL,numpy" >nul 2>&1 || (
  echo [3/3] 安装 SCF 依赖...
  %PY% -m pip install -r "%ROOT%scf\requirements.txt"
)

REM ---------- 启动服务（各自独立窗口，便于查看日志） ----------
echo 启动服务...
start "PB-HW 硬件状态层 :3100" cmd /k "cd /d "%ROOT%pb_hw" && bun run dev"
timeout /t 2 /nobreak >nul
start "SCB 意图抽象层 mock" cmd /k "cd /d "%ROOT%" && %PY% -m scb.main"
timeout /t 2 /nobreak >nul
start "SCF 刺激呈现" cmd /k "cd /d "%ROOT%scf" && %PY% stimulus.py"

echo.
echo 已启动：PB-HW(:3100)  SCB(mock)  SCF(刺激全屏窗口)
echo 状态接口：http://localhost:3100/api/state
echo 硬件端点默认 192.168.43.251:25565，可用环境变量 HARDWARE_HOST/HARDWARE_PORT 覆盖
echo 关闭：逐个关闭弹出的命令行窗口（或窗口内 Ctrl+C）
echo.
