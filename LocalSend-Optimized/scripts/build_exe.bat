@echo off
chcp 65001 >nul
echo ==========================================
echo   正在打包 LocalSend_Optimized 为EXE...
echo ==========================================
echo.

REM 检查Python是否安装
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未检测到Python，请先安装Python
    pause
    exit /b 1
)

echo [1/3] 安装必要依赖...
pip install pyinstaller -q
if errorlevel 1 (
    echo [错误] 安装PyInstaller失败
    pause
    exit /b 1
)

echo.
echo [2/3] 开始打包... 这可能需要几分钟
echo.

pyinstaller --onefile ^
    --name "LocalSend_Optimized" ^
    --icon=NONE ^
    --clean ^
    --noconsole ^
    --distpath "..\dist" ^
    src\localsend_optimized.py

if errorlevel 1 (
    echo.
    echo [错误] 打包失败！
    pause
    exit /b 1
)

echo.
echo [3/3] 打包完成！
echo.
echo ==========================================
echo   可执行文件位置:
echo   dist\LocalSend_Optimized.exe
echo ==========================================
echo.

REM 复制到桌面
set "desktop=%USERPROFILE%\Desktop"
if exist "..\dist\LocalSend_Optimized.exe" (
    copy /Y "..\dist\LocalSend_Optimized.exe" "%desktop%\" >nul
    echo [+] 已复制到桌面: %desktop%\LocalSend_Optimized.exe
)
echo.

echo 按任意键退出...
pause >nul
