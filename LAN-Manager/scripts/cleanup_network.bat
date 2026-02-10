@echo off
chcp 65001 >nul
echo ==========================================
echo   清理局域网工具网络环境设置
echo ==========================================
echo.

REM 检查是否以管理员身份运行
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [错误] 需要管理员权限运行此脚本
    echo 请右键点击此脚本，选择"以管理员身份运行"
    pause
    exit /b 1
)

echo [1/3] 删除防火墙规则 "LAN Tool"...
netsh advfirewall firewall delete rule name="LAN Tool" 2>nul
if %errorLevel% equ 0 (
    echo [+] 已删除规则: LAN Tool
) else (
    echo [-] 规则不存在或删除失败
)

echo.
echo [2/3] 删除防火墙规则 "LocalSend"...
netsh advfirewall firewall delete rule name="LocalSend" 2>nul
if %errorLevel% equ 0 (
    echo [+] 已删除规则: LocalSend
) else (
    echo [-] 规则不存在或删除失败
)

echo.
echo [3/3] 检查当前防火墙规则...
echo.
echo 当前 LAN Tool 相关规则:
netsh advfirewall firewall show rule name="LAN Tool" 2>nul | findstr "规则名称" || echo (无)
echo.
echo 当前 LocalSend 相关规则:
netsh advfirewall firewall show rule name="LocalSend" 2>nul | findstr "规则名称" || echo (无)

echo.
echo ==========================================
echo   清理完成！
echo ==========================================
echo.
pause
