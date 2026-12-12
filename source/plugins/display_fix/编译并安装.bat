@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 请先关闭游戏，再按任意键开始编译...
pause >nul
dotnet build -c Release
if errorlevel 1 (echo. & echo 编译失败，把上面的报错截图发给 Claude & pause & exit /b 1)
copy /y "out\BluePrinceDisplayFix.dll" "..\..\staging\display_fix\BluePrinceDisplayFix.dll"
copy /y "out\BluePrinceDisplayFix.dll" "E:\YOUXI\steamapps\common\Blue Prince\BepInEx\plugins\BluePrinceZHFixes\BluePrinceDisplayFix.dll"
certutil -hashfile "out\BluePrinceDisplayFix.dll" MD5
echo. & echo 完成，可以开游戏了。
pause
