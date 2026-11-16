@echo off
chcp 65001 >nul
rem ============================================================
rem  把 ComfyUI Echo 启动器的源码推送到 GitHub（main + tags）
rem
rem  Repo  : https://github.com/fatefgo2050/ComfyUI_Echo_Launcher.git
rem  Proxy : 127.0.0.1:7897 (Clash Verge) —— 本机直连 GitHub 不稳
rem  Auth  : git push 时不带凭据，靠 Git Credential Manager 弹窗
rem          （浏览器登录，或手填 Username=fatefgo2050 / Password=<PAT>）
rem
rem  ⚠ 2026-11-16 起：**项目根就是源码仓**（根目录有 .git，分支 main），
rem     不再有 release\ComfyUI_Echo_v<版本>\ 那种发布暂存仓。
rem     发新版本时只改下面的 VER，并确保已 git commit。
rem ============================================================
setlocal
set "VER=0.1.6"
set "PROJ=%~dp0.."
set "PROXY=http://127.0.0.1:7897"

rem ---- 选 git：优先系统 git（带 GCM 凭据管理器），退回随包便携 git ----
set "GIT="
for %%G in ("C:\Program Files\Git\cmd\git.exe" "%PROJ%\resources\git\cmd\git.exe") do (
  if not defined GIT if exist %%G set "GIT=%%~G"
)
if not defined GIT (
  echo [x] 找不到 git。装 Git for Windows，或把便携 git 放回 resources\git
  pause & exit /b 2
)
echo git  : %GIT%

if not exist "%PROJ%\.git" (
  echo [x] %PROJ% 不是 git 仓库
  pause & exit /b 2
)

cd /d "%PROJ%"

echo.
echo == 代理（仓库本地配置）==
"%GIT%" config --local http.proxy  "%PROXY%"
"%GIT%" config --local https.proxy "%PROXY%"
"%GIT%" config --local --get-regexp "^(http|https)\."

echo.
echo == 远端 ==
"%GIT%" remote remove origin >nul 2>&1
"%GIT%" remote add origin https://github.com/fatefgo2050/ComfyUI_Echo_Launcher.git
"%GIT%" remote -v

echo.
echo == 本地 ==
"%GIT%" --no-pager log --oneline -1
"%GIT%" tag

echo.
echo == 打 tag v%VER%（已存在则跳过）==
"%GIT%" rev-parse -q --verify "refs/tags/v%VER%" >nul 2>&1
if errorlevel 1 (
  "%GIT%" tag -a "v%VER%" -m "ComfyUI Echo 启动器 v%VER%"
  echo 已创建 tag v%VER%
) else (
  echo tag v%VER% 已存在
)

echo.
echo == 推送 main + tags ==
"%GIT%" push -u origin main --tags
set "RC=%ERRORLEVEL%"
echo.
echo Exit code: %RC%   (0 = 成功)

if not "%RC%"=="0" goto end

echo.
echo == 下一步：创建 Release 并上传 ZIP ==
echo    cd /d "%PROJ%"
echo    python release\make_zip.py --version %VER% --no-stage
echo    python release\publish_to_github.py --version %VER% --repo fatefgo2050/ComfyUI_Echo_Launcher --token ^<PAT^> --skip-push
echo   （需要 Personal Access Token，权限 repo / Contents:write）
echo.

:end
pause
