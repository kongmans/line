@echo off
chcp 65001 >nul
echo ==========================================
echo   局域网工具网络诊断与修复工具
echo ==========================================
echo.

set LOG_FILE=%TEMP%\lan_network_diag.log
echo 诊断时间: %date% %time% > "%LOG_FILE%"
echo ======================================== >> "%LOG_FILE%"

REM 检查是否以管理员身份运行
net session >nul 2>&1
set IS_ADMIN=0
if %errorLevel% equ 0 set IS_ADMIN=1

echo [检测项 1/8] 检查管理员权限...
if %IS_ADMIN% equ 1 (
    echo [+] 当前以管理员权限运行
echo [管理员] 是 >> "%LOG_FILE%"
) else (
    echo [-] 当前未以管理员权限运行（部分修复功能将不可用）
    echo [管理员] 否 >> "%LOG_FILE%"
)
echo.

REM 检查可执行文件路径
echo [检测项 2/8] 查找局域网工具程序...
echo.
set EXE_PATH1=%~dp0局域网设备管理工具_v3.0.exe
set EXE_PATH2=%~dp0LocalSend_Optimized.exe
set EXE_PATH3=%USERPROFILE%\Desktop\局域网设备管理工具_v3.0.exe
set EXE_PATH4=%USERPROFILE%\Desktop\LocalSend_Optimized.exe

set FOUND_EXE=
if exist "%EXE_PATH1%" (
    echo [+] 找到程序: %EXE_PATH1%
    set FOUND_EXE=%EXE_PATH1%
echo [程序路径] %EXE_PATH1% >> "%LOG_FILE%"
) else if exist "%EXE_PATH2%" (
    echo [+] 找到程序: %EXE_PATH2%
    set FOUND_EXE=%EXE_PATH2%
echo [程序路径] %EXE_PATH2% >> "%LOG_FILE%"
) else if exist "%EXE_PATH3%" (
    echo [+] 找到程序: %EXE_PATH3%
    set FOUND_EXE=%EXE_PATH3%
echo [程序路径] %EXE_PATH3% >> "%LOG_FILE%"
) else if exist "%EXE_PATH4%" (
    echo [+] 找到程序: %EXE_PATH4%
    set FOUND_EXE=%EXE_PATH4%
echo [程序路径] %EXE_PATH4% >> "%LOG_FILE%"
) else (
    echo [!] 未找到局域网工具程序，请将此脚本放在程序同一目录下
    echo [程序路径] 未找到 >> "%LOG_FILE%"
)
echo.

REM 获取IP地址
echo [检测项 3/8] 获取网络配置...
echo.
echo 正在获取IP地址...
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr "IPv4"') do (
    set IP=%%a
    set IP=!IP: =!
    echo   - 发现IP: !IP!
)
echo.

REM 获取主网络适配器信息
for /f "tokens=*" %%a in ('ipconfig ^| findstr /B "以太网 Wi-Fi WLAN"') do (
    echo [网卡] %%a >> "%LOG_FILE%"
)
echo. >> "%LOG_FILE%"

REM 检查端口占用
echo [检测项 4/8] 检查端口占用情况...
echo.
echo 端口 53317 (设备发现):
netstat -ano | findstr ":53317" && (
    echo [!] 端口 53317 被占用，可能导致设备发现失败
    echo [端口53317] 被占用 >> "%LOG_FILE%"
) || (
    echo [+] 端口 53317 可用
    echo [端口53317] 可用 >> "%LOG_FILE%"
)

echo.
echo 端口 53318 (文件传输):
netstat -ano | findstr ":53318" && (
    echo [!] 端口 53318 被占用，可能导致无法接收文件
    echo [端口53318] 被占用 >> "%LOG_FILE%"
) || (
    echo [+] 端口 53318 可用
    echo [端口53318] 可用 >> "%LOG_FILE%"
)

echo.
echo 端口 53320 (链接分享):
netstat -ano | findstr ":53320" && (
    echo [!] 端口 53320 被占用，可能导致分享码无法使用
    echo [端口53320] 被占用 >> "%LOG_FILE%"
) || (
    echo [+] 端口 53320 可用
    echo [端口53320] 可用 >> "%LOG_FILE%"
)
echo.

REM 检查防火墙状态
echo [检测项 5/8] 检查防火墙状态...
echo.
netsh advfirewall show currentprofile | findstr "状态" && (
    echo.
    netsh advfirewall show currentprofile | findstr "Firewall Policy"
)
echo.

REM 检查现有规则
echo [检测项 6/8] 检查防火墙规则...
echo.
echo 检查 "LAN Tool" 规则:
netsh advfirewall firewall show rule name="LAN Tool" >nul 2>&1
if %errorLevel% equ 0 (
    echo [+] 规则 "LAN Tool" 已存在
    echo [LAN Tool规则] 已存在 >> "%LOG_FILE%"
    netsh advfirewall firewall show rule name="LAN Tool" | findstr "程序"
) else (
    echo [-] 规则 "LAN Tool" 不存在
    echo [LAN Tool规则] 不存在 >> "%LOG_FILE%"
)

echo.
echo 检查 "LocalSend" 规则:
netsh advfirewall firewall show rule name="LocalSend" >nul 2>&1
if %errorLevel% equ 0 (
    echo [+] 规则 "LocalSend" 已存在
    echo [LocalSend规则] 已存在 >> "%LOG_FILE%"
    netsh advfirewall firewall show rule name="LocalSend" | findstr "程序"
) else (
    echo [-] 规则 "LocalSend" 不存在
    echo [LocalSend规则] 不存在 >> "%LOG_FILE%"
)
echo.

REM 检查网络连接
echo [检测项 7/8] 检查网络连通性...
echo.
echo 测试网关连通性:
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr "默认网关"') do (
    set GATEWAY=%%a
    set GATEWAY=!GATEWAY: =!
    ping -n 1 -w 1000 !GATEWAY! >nul 2>&1
    if !errorLevel! equ 0 (
        echo [+] 网关 !GATEWAY! 连通正常
        echo [网关] !GATEWAY! 连通 >> "%LOG_FILE%"
    ) else (
        echo [!] 网关 !GATEWAY! 无法连通
        echo [网关] !GATEWAY! 不通 >> "%LOG_FILE%"
    )
)
echo.

REM 总结问题
echo [检测项 8/8] 生成诊断报告...
echo.
echo ==========================================
echo   诊断结果摘要
echo ==========================================
echo.

set ISSUES=0

REM 检查是否有管理员权限
if %IS_ADMIN% equ 0 (
    echo [!] 问题 1: 未以管理员权限运行
    echo     影响: 无法自动添加防火墙规则
    echo     解决: 右键脚本选择"以管理员身份运行"
    echo.
    set /a ISSUES+=1
)

REM 检查端口占用
netstat -ano | findstr ":53318" >nul && (
    echo [!] 问题 2: 端口 53318 (文件传输) 被占用
    echo     解决: 关闭占用该端口的程序或重启电脑
    echo.
    set /a ISSUES+=1
)

netstat -ano | findstr ":53320" >nul && (
    echo [!] 问题 3: 端口 53320 (链接分享) 被占用
    echo     解决: 关闭占用该端口的程序或重启电脑
    echo.
    set /a ISSUES+=1
)

REM 检查防火墙规则
netsh advfirewall firewall show rule name="LAN Tool" >nul 2>&1
if %errorLevel% neq 0 (
    netsh advfirewall firewall show rule name="LocalSend" >nul 2>&1
    if !errorLevel! neq 0 (
        echo [!] 问题 4: 缺少防火墙规则
        echo     影响: 其他设备无法向本机发送文件
        echo     解决: 运行修复功能添加规则
        echo.
        set /a ISSUES+=1
    )
)

if %ISSUES% equ 0 (
    echo [✓] 未发现明显问题
    echo     如果仍无法接收文件，请检查:
    echo     1. 双方是否在同一WiFi/局域网
    echo     2. 其他安全软件(360/火绒等)是否拦截
    echo     3. 网络是否被设置为"公用网络"模式
) else (
    echo 发现 %ISSUES% 个问题，建议运行自动修复
)
echo.

REM 询问是否修复
if %ISSUES% gtr 0 (
    if %IS_ADMIN% equ 1 (
        echo.
        set /p FIX="是否运行自动修复? (Y/N): "
        if /i "!FIX!"=="Y" goto :DO_FIX
    ) else (
        echo [提示] 请以管理员身份运行此脚本以启用自动修复功能
    )
)

goto :END

:DO_FIX
echo.
echo ==========================================
echo   开始自动修复
echo ==========================================
echo.

REM 添加防火墙规则
if not "%FOUND_EXE%"=="" (
    echo [修复 1/2] 添加防火墙规则...
    
    REM 删除旧规则
    netsh advfirewall firewall delete rule name="LAN Tool" >nul 2>&1
    netsh advfirewall firewall delete rule name="LocalSend" >nul 2>&1
    
    REM 添加新规则
    netsh advfirewall firewall add rule name="LAN Tool" dir=in action=allow program="%FOUND_EXE%" enable=yes profile=any >nul 2>&1
    if %errorLevel% equ 0 (
        echo [+] 防火墙规则添加成功
        echo.
        echo 规则详情:
        netsh advfirewall firewall show rule name="LAN Tool" | findstr "程序\|操作\|方向"
    ) else (
        echo [!] 防火墙规则添加失败
    )
) else (
    echo [!] 跳过: 未找到程序文件
)

echo.
echo [修复 2/2] 重置网络适配器...
echo   (这将尝试修复可能的网络配置问题)
echo.
ipconfig /flushdns >nul 2>&1
if %errorLevel% equ 0 (
    echo [+] DNS缓存已刷新
) else (
    echo [-] DNS缓存刷新失败
)

echo.
echo ==========================================
echo   修复完成！
echo ==========================================
echo.
echo 请重启局域网工具程序，然后测试:
echo 1. 设备发现是否正常
echo 2. 对方是否能发送文件
echo 3. 分享码是否能正常使用
echo.

goto :END

:END
echo.
echo 详细诊断日志保存在:
echo %LOG_FILE%
echo.
echo 按任意键退出...
pause >nul
