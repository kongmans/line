# LocalSend 优化版

LocalSend 风格的局域网文件传输工具，简洁高效。

## 功能特性

- 自动发现局域网设备 (LocalSend多播+广播)
- 快速文件传输 (支持文件夹/多文件)
- 文本消息发送
- 链接分享 (6位分享码)
- 网络诊断与修复

## 使用方法

### 直接运行
```bash
python src/localsend_optimized.py
```

### 打包为EXE
```bash
scripts\build_exe.bat
```

## 目录结构

```
LocalSend-Optimized/
├── src/
│   └── localsend_optimized.py    # 主程序源码
├── scripts/
│   └── build_exe.bat             # 打包脚本
├── specs/
│   └── LocalSend_Optimized.spec  # PyInstaller配置
└── README.md
```

## 依赖

- Python 3.x
- tkinter (GUI库，通常已包含在Python中)

## 说明

此工具为 LocalSend 协议的简化实现，专注于核心的文件传输功能，体积更小 (~11MB)。
