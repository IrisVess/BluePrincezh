@echo off
rem Build BluePrinceToggleFix. Output goes to ..\..\staging only; the game folder is not touched.
cd /d "%~dp0"
if exist out rmdir /s /q out
dotnet build BluePrinceToggleFix.csproj -c Release -o out > build_log.txt 2>&1
if errorlevel 1 (echo BUILD FAILED>> build_log.txt) else (echo BUILD OK>> build_log.txt)
if not exist "..\..\staging\toggle_fix" mkdir "..\..\staging\toggle_fix"
if exist out\BluePrinceToggleFix.dll copy /y out\BluePrinceToggleFix.dll "..\..\staging\toggle_fix\" >> build_log.txt
type build_log.txt
pause
