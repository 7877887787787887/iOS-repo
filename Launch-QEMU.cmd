@echo off
setlocal
set "bundle=%~dp0iphone4s-n94-alpine-nano-sgx.zip"
if not "%~1"=="" set "bundle=%~1"
where py.exe >nul 2>nul
if errorlevel 1 (
    if exist "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" (
        "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" "%~dp0launch.py" --bundle "%bundle%" qemu
    ) else (
        python "%~dp0launch.py" --bundle "%bundle%" qemu
    )
) else (
    py -3 "%~dp0launch.py" --bundle "%bundle%" qemu
)
set "result=%ERRORLEVEL%"
if not "%result%"=="0" pause
exit /b %result%
