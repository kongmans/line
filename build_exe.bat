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

REM 打包命令
pyinstaller --onefile ^
    --name "局域网设备管理工具" ^
    --add-data "lan_manager.py;." ^
    --icon=NONE ^
    --clean ^
    --noconsole ^
    lan_manager.py

if errorlevel 1 (
    echo.
    echo [错误] 打包失败！
    pause
    exit /b 1
)

echo.
echo [4/4] 打包完成！
echo.
echo ==========================================
echo   可执行文件位置:
echo   dist\局域网设备管理工具.exe
echo ==========================================
echo.

REM 复制到桌面
set "desktop=%USERPROFILE%\Desktop"
if exist "dist\局域网设备管理工具.exe" (
    copy /Y "dist\局域网设备管理工具.exe" "%desktop%\" >nul
    echo [+] 已复制到桌面: %desktop%\局域网设备管理工具.exe
    echo.
)

echo 按任意键退出...
pause >nul
