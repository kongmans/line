# 局域网工具集

Created on 2026-02-09

本项目包含两个独立的局域网工具：

## 📦 工具清单

| 工具 | 大小 | 功能 | 目录 |
|------|------|------|------|
| **局域网设备管理工具 v3.0** | ~75MB | 完整版：设备发现、文件传输、链接分享、设备扫描、WiFi密码查看、HTTP共享 | `LAN-Manager/` |
| **LocalSend 优化版** | ~11MB | 精简版：专注文件传输，LocalSend风格界面 | `LocalSend-Optimized/` |

## 📁 项目结构

```
lan_tool/
├── LAN-Manager/                    # 局域网设备管理工具（完整版）
│   ├── src/
│   │   └── lan_manager_gui_v3.py   # 主程序源码
│   ├── scripts/                    # 批处理脚本
│   │   ├── build_exe.bat           # 打包脚本（两个工具一起打包）
│   │   ├── cleanup_network.bat     # 网络清理
│   │   ├── lan_network_diagnose.bat # 网络诊断
│   │   └── quick_fix.bat           # 快速修复
│   ├── docs/                       # 文档说明
│   │   ├── 使用说明-局域网设备管理工具_v3.0.md
│   │   └── version_info.txt        # 版本信息
│   ├── specs/                      # PyInstaller配置
│   │   └── 局域网设备管理工具_v3.0.spec
│   └── README.md
│
├── LocalSend-Optimized/            # LocalSend优化版（精简版）
│   ├── src/
│   │   └── localsend_optimized.py  # 主程序源码
│   ├── scripts/
│   │   └── build_exe.bat           # 单独打包脚本
│   ├── specs/
│   │   └── LocalSend_Optimized.spec
│   └── README.md
│
├── dist/                           # 打包输出目录（EXE文件）
│   ├── 局域网设备管理工具_v3.0.exe
│   └── LocalSend_Optimized.exe
│
├── README.md                       # 本文件
└── .gitignore
```

## 🚀 快速开始

### 运行源码

**局域网设备管理工具:**
```bash
cd LAN-Manager
python src/lan_manager_gui_v3.py
```

**LocalSend 优化版:**
```bash
cd LocalSend-Optimized
python src/localsend_optimized.py
```

### 打包为EXE

**打包两个工具:**
```bash
LAN-Manager\scripts\build_exe.bat
```

**只打包 LocalSend:**
```bash
LocalSend-Optimized\scripts\build_exe.bat
```

打包后的文件将输出到 `dist/` 目录。

## 📖 详细文档

- [局域网设备管理工具使用说明](LAN-Manager/docs/使用说明-局域网设备管理工具_v3.0.md)
- [LAN-Manager README](LAN-Manager/README.md)
- [LocalSend-Optimized README](LocalSend-Optimized/README.md)

## 🔧 依赖

- Python 3.x
- PyInstaller (打包用)
- scapy (可选，用于高级网络扫描)

## ⚡ 功能对比

| 功能 | LAN-Manager | LocalSend-Optimized |
|------|-------------|---------------------|
| 自动发现设备 | ✅ | ✅ |
| 文件传输 | ✅ | ✅ |
| 文本消息 | ✅ | ✅ |
| 链接分享 | ✅ | ✅ |
| 网络设备扫描 | ✅ | ❌ |
| WiFi密码查看 | ✅ | ❌ |
| HTTP文件共享 | ✅ | ❌ |
| 网络诊断修复 | ✅ | ✅ |
| 体积 | ~75MB | ~11MB |
