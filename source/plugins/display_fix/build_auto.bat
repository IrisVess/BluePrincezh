@echo off
cd /d "%~dp0"
dotnet build -c Release > build_log.txt 2>&1
if errorlevel 1 (echo BUILD_FAILED>> build_log.txt & exit /b 1)
copy /y "out\BluePrinceDisplayFix.dll" "..\..\staging\display_fix\BluePrinceDisplayFix.dll" >> build_log.txt
copy /y "out\BluePrinceDisplayFix.dll" "E:\YOUXI\steamapps\common\Blue Prince\BepInEx\plugins\BluePrinceZHFixes\BluePrinceDisplayFix.dll" >> build_log.txt
echo BUILD_AND_COPY_DONE>> build_log.txt
