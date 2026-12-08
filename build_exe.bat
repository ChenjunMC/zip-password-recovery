@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo  压缩包密码恢复工具 - 打包 EXE
echo ============================================

python -m pip install -r requirements.txt
if errorlevel 1 goto :fail

pyinstaller --noconfirm --clean zip_recover.spec
if errorlevel 1 goto :fail

echo.
echo 打包完成: dist\zip_recover.exe
pause
exit /b 0

:fail
echo.
echo 打包失败，请检查上方错误信息（需已安装 Python 3.8+ 并加入 PATH）。
pause
exit /b 1
