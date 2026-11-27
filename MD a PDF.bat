@echo off
setlocal
cd /d "%~dp0"
set "APP=%~dp0dist\MD a PDF.exe"
if "%~1"=="" (
    if exist "%APP%" (
        start "" "%APP%"
    ) else (
        start "" pythonw "%~dp0md_a_pdf.py"
    )
    exit /b 0
)
if exist "%APP%" (
    start "" "%APP%" --abrir %*
) else (
    python "%~dp0md_a_pdf.py" --abrir %*
    if errorlevel 1 pause
)
endlocal
