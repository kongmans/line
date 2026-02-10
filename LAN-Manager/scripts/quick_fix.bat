@echo off
chcp 65001 >nul
echo ==========================================
echo   局域网工具一键修复
echo ==========================================
echo.

REM 检查管理员权限
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [错误] 需要管理员权限！
    echo.
    echo 请右键点击此文件，选择"以管理员身份运行"
    echo.
    pause
    exit /b 1
)

REM 查找程序
set EXE_PATH=
if exist "%~dp0局域网设备管理工具_v3.0.exe" set EXE_PATH=%~dp0局域网设备管理工具_v3.0.exe
if exist "%~dp0LocalSend_Optimized.exe" set EXE_PATH=%~dp0LocalSend_Optimized.exe
if exist "%USERPROFILE%\Desktop\局域网设备管理工具_v3.0.exe" set EXE_PATH=%USERPROFILE%\Desktop\局域网设备管理工具_v3.0.exe
if exist "%USERPROFILE%\Desktop\LocalSend_Optimized.exe" set EXE_PATH=%USERPROFILE%\Desktop\LocalSend_Optimized.exe

if "%EXE_PATH%"=="" (
    echo [错误] 未找到局域网工具程序！
    echo 请将此脚本放在程序同一目录下
    pause
    exit /b 1
)

echo [1/4] 程序路径: %EXE_PATH%
echo.

echo [2/4] 清理旧防火墙规则...
netsh advfirewall firewall delete rule name="LAN Tool" >nul 2>&1
netsh advfirewall firewall delete rule name="LocalSend" >nul 2>&1
echo [+] 完成
echo.

echo [3/4] 添加新防火墙规则...
netsh advfirewall firewall add rule name="LAN Tool" dir=in action=allow program="%EXE_PATH%" enable=yes profile=any >nul 2>&1
if %errorLevel% equ 0 (
    echo [+] 防火墙规则添加成功
echo.
    echo 规则详情:
    netsh advfirewall firewall show rule name="LAN Tool" | findstr "程序\|操作\|方向"
) else (
    echo [!] 添加失败，请手动添加
)
echo.

echo [4/4] 刷新DNS缓存...
ipconfig /flushdns >nul 2>&1
echo [+] 完成
echo.

echo ==========================================
echo   修复完成！
echo ==========================================
echo.
echo 现在请：
echo 1. 关闭并重新打开局域网工具
echo 2. 让对方尝试发送文件
echo 3. 测试分享码功能
echo.
pause
