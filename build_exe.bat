@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo  压缩包密码恢复工具 - 打包 EXE
echo ============================================

python -m pip install -r requirements.txt
if errorlevel 1 goto :fail

echo.
echo [1/2] 构建单文件版 ...
set ZR_ONEDIR=
pyinstaller --noconfirm --clean --distpath dist\onefile --workpath build\onefile zip_recover.spec
if errorlevel 1 goto :fail

echo.
echo [2/2] 构建文件夹版 ...
set ZR_ONEDIR=1
pyinstaller --noconfirm --clean --distpath dist\onedir --workpath build\onedir zip_recover.spec
if errorlevel 1 goto :fail
set ZR_ONEDIR=

echo.
echo 自检产物 ...
python tools\verify_exe.py dist\onefile\zip_recover.exe --mode onefile
if errorlevel 1 goto :fail
python tools\verify_exe.py dist\onedir\zip_recover\zip_recover.exe --mode onedir
if errorlevel 1 goto :fail

echo.
echo 打包完成:
echo   单文件版  dist\onefile\zip_recover.exe
echo   文件夹版  dist\onedir\zip_recover\zip_recover.exe
pause
exit /b 0

:fail
echo.
echo 打包失败，请检查上方错误信息（需已安装 Python 3.8+ 并加入 PATH）。
pause
exit /b 1
