@echo off
rem Build BluePrinceLogicReadFix. Output goes to ..\..\staging only; the game folder is not touched.
cd /d "%~dp0"
if exist out rmdir /s /q out
dotnet build BluePrinceLogicReadFix.csproj -c Release -o out > build_log.txt 2>&1
if errorlevel 1 (echo BUILD FAILED>> build_log.txt) else (echo BUILD OK>> build_log.txt)
if not exist "..\..\staging\logic_read_fix" mkdir "..\..\staging\logic_read_fix"
if exist out\BluePrinceLogicReadFix.dll copy /y out\BluePrinceLogicReadFix.dll "..\..\staging\logic_read_fix\" >> build_log.txt
type build_log.txt
