# 局域网设备管理工具 v3.0

功能完整的局域网设备管理与文件传输工具。

## 功能特性

1. **自动发现局域网设备** - LocalSend多播+广播
2. **快速文件传输** - 支持文件夹/多文件
3. **文本消息发送** - 即时通讯
4. **链接分享** - 6位分享码分享文件
5. **网络设备扫描** - 扫描局域网内所有设备
6. **WiFi密码查看** - 查看已保存的WiFi密码 (Windows)
7. **HTTP文件共享** - 通过浏览器分享文件
8. **网络诊断与修复** - 内置一键修复功能

## 使用方法

### 直接运行
```bash
python src/lan_manager_gui_v3.py
```

### 打包为EXE
```bash
scripts\build_exe.bat
```

## 目录结构

```
LAN-Manager/
├── src/
│   └── lan_manager_gui_v3.py              # 主程序源码
├── scripts/
│   ├── build_exe.bat                      # 打包脚本（含LocalSend）
│   ├── cleanup_network.bat                # 网络清理
│   ├── lan_network_diagnose.bat           # 网络诊断
│   └── quick_fix.bat                      # 快速修复
├── docs/
│   ├── 使用说明-局域网设备管理工具_v3.0.md  # 详细使用说明
│   └── version_info.txt                   # 版本信息
├── specs/
│   └── 局域网设备管理工具_v3.0.spec       # PyInstaller配置
└── README.md
```

## 依赖

- Python 3.x
- PyInstaller (打包用)
- scapy (可选，用于高级网络扫描)

## 打包输出

打包后的EXE文件位于上级目录的 `dist/` 文件夹中：
- `dist/局域网设备管理工具_v3.0.exe` (~75MB)
- `dist/LocalSend_Optimized.exe` (~11MB)
