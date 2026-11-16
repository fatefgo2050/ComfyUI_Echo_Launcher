@echo off
rem ============================================================================
rem  ComfyUI Echo 启动器 —— 重建开发环境（.venv）
rem
rem  源码仓里不含 .venv（780MB，由 Python 包组成，可随时重建）。
rem  想从源码跑、跑测试或重新打包时，先跑一次这个脚本。
rem
rem  前置：已安装 Python 3.13（64 位），且 python 在 PATH 里。
rem ============================================================================
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo [x] 找不到 python，请先安装 Python 3.13 64 位并加入 PATH。
    pause
    exit /b 1
)

echo === 1/3 创建 .venv ===
if exist ".venv\Scripts\python.exe" (
    echo     已存在，跳过创建。若要重建请先手动删除 .venv 目录。
) else (
    python -m venv .venv || goto :fail
)

echo === 2/3 升级 pip ===
".venv\Scripts\python.exe" -m pip install --upgrade pip || goto :fail

echo === 3/3 安装依赖（运行 + 打包 + 测试）===
".venv\Scripts\python.exe" -m pip install -r dev-requirements.txt || goto :fail

echo.
echo === 自检 ===
".venv\Scripts\python.exe" main_cli.py selftest

echo.
echo 完成。现在可以：
echo   run.bat                                          从源码启动图形界面
echo   .venv\Scripts\python.exe build_release.py --tool pyinstaller   重新打包
echo   .venv\Scripts\python.exe tests\ui_smoke.py       离屏 UI 冒烟
pause
exit /b 0

:fail
echo.
echo [x] 失败，请检查上面的报错。
pause
exit /b 1
