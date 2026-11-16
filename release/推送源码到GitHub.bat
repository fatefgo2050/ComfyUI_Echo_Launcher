@echo off
chcp 65001 >nul
rem ============================================================
rem  Push ComfyUI Echo Launcher source to GitHub (main + tags)
rem
rem  Repo  : https://github.com/fatefgo2050/ComfyUI_Echo_Launcher.git
rem  Proxy : 127.0.0.1:7897 (Clash Verge) -- direct GitHub is unreliable here
rem  Auth  : Git Credential Manager pops up -> "Sign in with your browser"
rem          (or type Username=fatefgo2050 / Password=<Personal Access Token>)
rem
rem  Change VER below when releasing a new version.
rem  The staging repo must already exist AND be committed + tagged, e.g.
rem      release\ComfyUI_Echo_v0.1.1\   (git init / commit / tag v0.1.1)
rem ============================================================
setlocal
set "VER=0.1.1"
set "PROJ=D:\WorkBuddy_Workspace\Comfyui_Echo"
set "REPO=%PROJ%\release\ComfyUI_Echo_v%VER%"
set "PROXY=http://127.0.0.1:7897"

rem ---- pick git: system git first (it has GCM "manager", portable git does not) ----
set "GIT="
for %%G in ("C:\Program Files\Git\cmd\git.exe" "%PROJ%\resources\git\cmd\git.exe") do (
  if not defined GIT if exist %%G set "GIT=%%~G"
)
if not defined GIT (
  echo [x] git not found. Install Git for Windows, or keep portable git under resources\git
  pause & exit /b 2
)
echo git : %GIT%

if not exist "%REPO%\.git" (
  echo [x] staging repo not found: %REPO%
  echo     create it first: clone the repo, copy the source, commit, tag v%VER%
  pause & exit /b 2
)

cd /d "%REPO%"

echo.
echo == Proxy (repo-local) ==
"%GIT%" config --local http.proxy  "%PROXY%"
"%GIT%" config --local https.proxy "%PROXY%"
"%GIT%" config --local --get-regexp "^(http|https)\."

echo.
echo == Remote ==
"%GIT%" remote remove origin >nul 2>&1
"%GIT%" remote add origin https://github.com/fatefgo2050/ComfyUI_Echo_Launcher.git
"%GIT%" remote -v

echo.
echo == Local ==
"%GIT%" --no-pager log --oneline -1
"%GIT%" tag

echo.
echo == Pushing (main + tags) ==
"%GIT%" push -u origin main --tags
set "RC=%ERRORLEVEL%"
echo.
echo Exit code: %RC%   (0 = success)
if not "%RC%"=="0" goto end

echo.
echo == Next: create the Release and upload the ZIP ==
echo    cd /d "%PROJ%"
echo    .venv\Scripts\python.exe release\publish_to_github.py --version %VER% --repo fatefgo2050/ComfyUI_Echo_Launcher --token ^<PAT^> --skip-push
echo   (needs a Personal Access Token with repo / Contents:write)
echo.

:end
pause
