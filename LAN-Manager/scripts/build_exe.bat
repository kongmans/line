@echo off
chcp 65001 >nul
echo ==========================================
echo   正在打包局域网工具为EXE...
echo ==========================================
echo.

REM 检查Python是否安装
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未检测到Python，请先安装Python
    pause
    exit /b 1
)

echo [1/4] 安装必要依赖...
pip install pyinstaller -q
if errorlevel 1 (
    echo [错误] 安装PyInstaller失败
    pause
    exit /b 1
)

echo [2/4] 安装可选依赖 scapy（用于高级网络扫描）...
pip install scapy -q 2>nul
echo.

echo [3/4] 开始打包... 这可能需要几分钟
echo.

REM 打包局域网设备管理工具 v3.0
pyinstaller --onefile ^
    --name "局域网设备管理工具_v3.0" ^
    --icon=NONE ^
    --clean ^
    --noconsole ^
    --distpath "..\dist" ^
    src\lan_manager_gui_v3.py

if errorlevel 1 (
    echo.
    echo [错误] 打包 局域网设备管理工具_v3.0 失败！
    pause
    exit /b 1
)

REM 打包 LocalSend 优化版
cd ..\LocalSend-Optimized
pyinstaller --onefile ^
    --name "LocalSend_Optimized" ^
    --icon=NONE ^
    --clean ^
    --noconsole ^
    --distpath "..\dist" ^
    src\localsend_optimized.py

cd ..\LAN-Manager

if errorlevel 1 (
    echo.
    echo [错误] 打包 LocalSend_Optimized 失败！
    pause
    exit /b 1
)

echo.
echo [4/4] 打包完成！
echo.
echo ==========================================
echo   可执行文件位置:
echo   dist\局域网设备管理工具_v3.0.exe
echo   dist\LocalSend_Optimized.exe
echo ==========================================
echo.

REM 复制到桌面
set "desktop=%USERPROFILE%\Desktop"
if exist "..\dist\局域网设备管理工具_v3.0.exe" (
    copy /Y "..\dist\局域网设备管理工具_v3.0.exe" "%desktop%\" >nul
    echo [+] 已复制到桌面: %desktop%\局域网设备管理工具_v3.0.exe
)
if exist "..\dist\LocalSend_Optimized.exe" (
    copy /Y "..\dist\LocalSend_Optimized.exe" "%desktop%\" >nul
    echo [+] 已复制到桌面: %desktop%\LocalSend_Optimized.exe
)
echo.

echo 按任意键退出...
pause >nul
