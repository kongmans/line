#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
局域网设备管理工具 - LocalSend优化集成版 v3.0
功能:
1. 自动发现局域网设备 (LocalSend多播+广播)
2. 快速文件传输 (支持文件夹/多文件)
3. 文本消息发送
4. 链接分享 (6位分享码)
5. 网络设备扫描
6. 查看已保存的WiFi密码
7. HTTP文件共享服务
"""

import os
import sys

# 防止命令行弹窗 - 重定向标准输出和错误输出
if hasattr(sys, 'frozen'):
    # PyInstaller打包后的处理
    import io
    sys.stdout = io.StringIO()
    sys.stderr = io.StringIO()
import socket
import threading
import json
import re
import subprocess
import platform
import time
import struct
import random
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, quote
from http.server import HTTPServer, SimpleHTTPRequestHandler
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext
import webbrowser
import ctypes

# 可选导入
try:
    from scapy.all import ARP, Ether, srp
    SCAPY_AVAILABLE = True
except ImportError:
    SCAPY_AVAILABLE = False

# 配置
DISCOVERY_PORT = 53317
TRANSFER_PORT = 53318
LINK_SHARE_PORT = 53320
BROADCAST_INTERVAL = 2
DEVICE_TIMEOUT = 10
MULTICAST_GROUP = '239.255.255.250'

# Windows平台防止弹出终端
CREATE_NO_WINDOW = 0x08000000 if platform.system() == 'Windows' else 0


class FirewallManager:
    """防火墙管理工具 - 增强版"""
    
    @staticmethod
    def is_windows():
        return platform.system() == 'Windows'
    
    @staticmethod
    def check_ports_binding():
        """检查端口是否能成功绑定"""
        ports = {
            '文件传输': TRANSFER_PORT,
            '链接分享': LINK_SHARE_PORT,
            '设备发现': DISCOVERY_PORT
        }
        results = {}
        for name, port in ports.items():
            sock = None
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(('', port))
                results[name] = ('成功', port)
            except Exception as e:
                results[name] = ('失败', str(e))
            finally:
                if sock:
                    sock.close()
        return results
    
    @staticmethod
    def get_executable_path():
        """获取当前可执行文件路径"""
        if hasattr(sys, 'frozen'):
            return sys.executable
        return os.path.abspath(__file__)
    
    @staticmethod
    def check_firewall_service():
        """检查Windows防火墙服务状态"""
        if not FirewallManager.is_windows():
            return True, "非Windows系统"
        try:
            result = subprocess.run(
                ['sc', 'query', 'MpsSvc'],
                capture_output=True, text=True, encoding='utf-8', errors='ignore', creationflags=CREATE_NO_WINDOW
            )
            if 'RUNNING' in result.stdout:
                return True, "防火墙服务正在运行"
            elif 'STOPPED' in result.stdout:
                return False, "防火墙服务已停止"
            else:
                return False, "无法确定防火墙服务状态"
        except Exception as e:
            return False, f"检查服务失败: {e}"
    
    @staticmethod
    def check_firewall_status():
        """检查Windows防火墙状态"""
        if not FirewallManager.is_windows():
            return "not_windows"
        
        try:
            # 检查域网络防火墙
            result = subprocess.run([
                'netsh', 'advfirewall', 'show', 'allprofiles', 'state'
            ], capture_output=True, text=True, encoding='utf-8', errors='ignore',
               creationflags=subprocess.CREATE_NO_WINDOW)
            
            if result.returncode == 0:
                output = result.stdout
                # 检查各个网络的防火墙状态
                domain_enabled = '域配置文件' in output and '状态' in output and '启用' in output
                private_enabled = '专用配置文件' in output and '状态' in output and '启用' in output
                public_enabled = '公用配置文件' in output and '状态' in output and '启用' in output
                
                # 如果任何一个网络启用防火墙，就认为是开启状态
                if domain_enabled or private_enabled or public_enabled:
                    return "enabled"
                else:
                    return "disabled"
            else:
                return "error"
        except:
            return "error"
    
    @staticmethod
    def disable_firewall():
        """禁用Windows防火墙 - 仅关闭域和专用网络，不操作公用网络"""
        if not FirewallManager.is_windows():
            return False
        
        if not FirewallManager.is_admin():
            return False
        
        try:
            # 仅禁用域网络（domain）和专用网络（private）的防火墙
            # 不操作公用网络（public）
            results = []
            
            # 关闭域网络防火墙
            result_domain = subprocess.run([
                'netsh', 'advfirewall', 'set', 'domainprofile', 'state', 'off'
            ], capture_output=True, text=True, encoding='utf-8', errors='ignore',
               creationflags=subprocess.CREATE_NO_WINDOW)
            results.append(result_domain.returncode == 0)
            
            # 关闭专用网络防火墙
            result_private = subprocess.run([
                'netsh', 'advfirewall', 'set', 'privateprofile', 'state', 'off'
            ], capture_output=True, text=True, encoding='utf-8', errors='ignore',
               creationflags=subprocess.CREATE_NO_WINDOW)
            results.append(result_private.returncode == 0)
            
            return all(results)
        except:
            return False
    
    @staticmethod
    def enable_firewall():
        """启用Windows防火墙 - 仅开启域和专用网络，不操作公用网络"""
        if not FirewallManager.is_windows():
            return False
        
        if not FirewallManager.is_admin():
            return False
        
        try:
            # 仅启用域网络（domain）和专用网络（private）的防火墙
            # 不操作公用网络（public）
            results = []
            
            # 开启域网络防火墙
            result_domain = subprocess.run([
                'netsh', 'advfirewall', 'set', 'domainprofile', 'state', 'on'
            ], capture_output=True, text=True, encoding='utf-8', errors='ignore',
               creationflags=subprocess.CREATE_NO_WINDOW)
            results.append(result_domain.returncode == 0)
            
            # 开启专用网络防火墙
            result_private = subprocess.run([
                'netsh', 'advfirewall', 'set', 'privateprofile', 'state', 'on'
            ], capture_output=True, text=True, encoding='utf-8', errors='ignore',
               creationflags=subprocess.CREATE_NO_WINDOW)
            results.append(result_private.returncode == 0)
            
            return all(results)
        except:
            return False
    
    @staticmethod
    def start_firewall_service():
        """尝试启动防火墙服务"""
        if not FirewallManager.is_windows():
            return True, "非Windows系统"
        try:
            result = subprocess.run(
                ['net', 'start', 'MpsSvc'],
                capture_output=True, text=True, encoding='utf-8', errors='ignore', creationflags=CREATE_NO_WINDOW
            )
            if result.returncode == 0:
                return True, "防火墙服务已启动"
            else:
                return False, f"启动失败: {result.stderr}"
        except Exception as e:
            return False, f"启动服务错误: {e}"
    
    @staticmethod
    def check_firewall_enabled():
        """检查防火墙是否启用"""
        if not FirewallManager.is_windows():
            return True, "非Windows系统"
        try:
            result = subprocess.run(
                ['netsh', 'advfirewall', 'show', 'currentprofile'],
                capture_output=True, text=True, encoding='utf-8', errors='ignore', creationflags=CREATE_NO_WINDOW
            )
            if 'State                             ON' in result.stdout or '状态                         启用' in result.stdout:
                return True, "防火墙已启用"
            else:
                return False, "防火墙可能未启用"
        except Exception as e:
            return False, f"检查失败: {e}"
    
    @staticmethod
    def check_firewall_rule_exists():
        """检查是否已存在防火墙规则 - 改进版"""
        if not FirewallManager.is_windows():
            return True
        try:
            exe_path = FirewallManager.get_executable_path()
            # 检查LAN Tool规则
            result = subprocess.run(
                ['netsh', 'advfirewall', 'firewall', 'show', 'rule', 'name="LAN Tool"'],
                capture_output=True, text=True, encoding='utf-8', errors='ignore', creationflags=CREATE_NO_WINDOW
            )
            if result.returncode == 0 and ('规则名称' in result.stdout or 'Rule Name' in result.stdout):
                # 检查路径是否匹配（处理路径中的反斜杠差异）
                normalized_path = exe_path.lower().replace('\\', '/')
                normalized_output = result.stdout.lower().replace('\\', '/')
                if normalized_path in normalized_output:
                    return True
            # 同时检查LocalSend规则（兼容旧版本）
            result2 = subprocess.run(
                ['netsh', 'advfirewall', 'firewall', 'show', 'rule', 'name="LocalSend"'],
                capture_output=True, text=True, encoding='utf-8', errors='ignore', creationflags=CREATE_NO_WINDOW
            )
            if result2.returncode == 0 and ('规则名称' in result2.stdout or 'Rule Name' in result2.stdout):
                return True
            return False
        except:
            return False
    
    @staticmethod
    def add_firewall_rule():
        """添加防火墙规则 - 增强版，返回(success, message, details)"""
        if not FirewallManager.is_windows():
            return True, "非Windows系统，无需添加规则", ""
        
        exe_path = FirewallManager.get_executable_path()
        details = []
        
        # 检查管理员权限
        if not FirewallManager.is_admin():
            return False, "需要管理员权限", "请以管理员身份运行程序"
        
        # 检查防火墙服务
        service_ok, service_msg = FirewallManager.check_firewall_service()
        details.append(f"防火墙服务: {service_msg}")
        if not service_ok:
            # 尝试启动服务
            start_ok, start_msg = FirewallManager.start_firewall_service()
            details.append(f"尝试启动服务: {start_msg}")
            if not start_ok:
                return False, "防火墙服务无法启动", "\n".join(details)
        
        try:
            # 删除所有旧规则
            details.append("正在清理旧规则...")
            for rule_name in ['"LAN Tool"', '"LocalSend"', '"局域网设备管理工具"']:
                subprocess.run(
                    ['netsh', 'advfirewall', 'firewall', 'delete', 'rule', f'name={rule_name}'],
                    capture_output=True, creationflags=CREATE_NO_WINDOW
                )
            
            # 添加入站规则
            details.append("正在添加入站规则...")
            result_in = subprocess.run(
                ['netsh', 'advfirewall', 'firewall', 'add', 'rule',
                 'name="LAN Tool"', 'dir=in', 'action=allow',
                 f'program="{exe_path}"', 'enable=yes', 'profile=any'],
                capture_output=True, text=True, encoding='utf-8', errors='ignore', creationflags=CREATE_NO_WINDOW
            )
            
            if result_in.returncode != 0:
                error_msg = result_in.stderr if result_in.stderr else "未知错误"
                details.append(f"入站规则失败: {error_msg}")
                return False, f"添加入站规则失败", "\n".join(details)
            
            # 添加出站规则
            details.append("正在添加出站规则...")
            result_out = subprocess.run(
                ['netsh', 'advfirewall', 'firewall', 'add', 'rule',
                 'name="LAN Tool Out"', 'dir=out', 'action=allow',
                 f'program="{exe_path}"', 'enable=yes', 'profile=any'],
                capture_output=True, text=True, encoding='utf-8', errors='ignore', creationflags=CREATE_NO_WINDOW
            )
            
            if result_out.returncode != 0:
                error_msg = result_out.stderr if result_out.stderr else "未知错误"
                details.append(f"出站规则失败: {error_msg}")
                # 入站成功但出站失败，也算部分成功
                return True, "入站规则已添加，出站规则失败（可能不影响使用）", "\n".join(details)
            
            details.append("✓ 防火墙规则添加成功")
            return True, "防火墙规则添加成功（入站+出站）", "\n".join(details)
            
        except Exception as e:
            details.append(f"异常: {str(e)}")
            return False, f"添加规则时发生错误: {e}", "\n".join(details)
    
    @staticmethod
    def is_admin():
        """检查是否以管理员权限运行"""
        if not FirewallManager.is_windows():
            return True
        try:
            return ctypes.windll.shell32.IsUserAnAdmin()
        except:
            return False
    
    @staticmethod
    def diagnose_network():
        """全面网络诊断 - 增强版，返回 (results列表, issues列表)"""
        results = []
        issues = []
        
        # 检查管理员权限
        is_admin = FirewallManager.is_admin()
        results.append(f"管理员权限: {'✓ 是' if is_admin else '✗ 否'}")
        if not is_admin:
            issues.append(("提示", "未以管理员权限运行，防火墙相关功能将受限（可点击时自动申请）"))
        
        # 检查防火墙服务
        if FirewallManager.is_windows():
            fw_service_ok, fw_service_msg = FirewallManager.check_firewall_service()
            results.append(f"防火墙服务: {fw_service_msg}")
            if not fw_service_ok:
                issues.append(("严重", f"防火墙服务未运行: {fw_service_msg}"))
        
        # 检查IP地址
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(2)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            results.append(f"本机IP: {ip}")
            
            if ip.startswith("127."):
                issues.append(("严重", f"IP为回环地址 {ip}，网络未连接"))
            elif ip.startswith("169.254."):
                issues.append(("严重", f"IP为自动配置地址 {ip}，DHCP失败"))
            else:
                results.append("✓ IP地址正常")
        except Exception as e:
            issues.append(("严重", f"无法获取IP: {e}"))
        
        # 检查端口绑定
        ports = {'设备发现': DISCOVERY_PORT, '文件传输': TRANSFER_PORT, '链接分享': LINK_SHARE_PORT}
        for name, port in ports.items():
            sock = None
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(('', port))
                results.append(f"✓ {name}端口 {port}: 可用")
            except Exception as e:
                results.append(f"✗ {name}端口 {port}: 被占用")
                issues.append(("严重", f"{name}端口 {port} 被占用"))
            finally:
                if sock:
                    sock.close()
        
        # 检查防火墙规则
        if FirewallManager.is_windows():
            has_rule = FirewallManager.check_firewall_rule_exists()
            results.append(f"防火墙规则: {'✓ 已存在' if has_rule else '✗ 未找到'}")
            if not has_rule:
                if is_admin:
                    issues.append(("警告", "缺少防火墙规则，点击一键修复可自动添加"))
                else:
                    issues.append(("严重", "缺少防火墙规则，需要管理员权限才能添加"))
        
        # 检查网络发现设置
        if FirewallManager.is_windows() and is_admin:
            try:
                result = subprocess.run(
                    ['netsh', 'advfirewall', 'firewall', 'show', 'rule', 'name="网络发现"'],
                    capture_output=True, text=True, encoding='utf-8', errors='ignore', creationflags=CREATE_NO_WINDOW
                )
                if '启用' in result.stdout or 'Enable' in result.stdout:
                    results.append("✓ 网络发现: 已启用")
                else:
                    results.append("⚠ 网络发现: 可能未启用")
            except:
                pass
        
        return results, issues
    
    @staticmethod
    def run_diagnostics_with_gui(parent_root, show_dialog=True):
        """运行诊断并在GUI中显示结果"""
        results, issues = FirewallManager.diagnose_network()
        
        if not show_dialog:
            return results, issues
        
        # 创建诊断结果对话框
        dialog = tk.Toplevel(parent_root)
        dialog.title("网络诊断报告")
        dialog.geometry("550x450")
        dialog.transient(parent_root)
        
        # 标题
        ttk.Label(dialog, text="🔍 网络诊断报告", 
                 font=('Microsoft YaHei', 14, 'bold')).pack(pady=10)
        
        # 结果文本框
        text = scrolledtext.ScrolledText(dialog, wrap=tk.WORD, padx=10, pady=10, height=15)
        text.pack(fill="both", expand=True, padx=15, pady=5)
        
        report = "=" * 45 + "\n"
        report += "诊断结果:\n"
        report += "=" * 45 + "\n\n"
        for r in results:
            report += f"  {r}\n"
        
        if issues:
            report += "\n" + "=" * 45 + "\n"
            report += f"发现 {len(issues)} 个问题:\n"
            report += "=" * 45 + "\n\n"
            for severity, issue in issues:
                icon = "🔴" if severity == "严重" else "⚠️" if severity == "警告" else "ℹ️"
                report += f"  {icon} [{severity}] {issue}\n"
        else:
            report += "\n✓ 未发现明显问题\n"
        
        text.insert('1.0', report)
        text.config(state='disabled')
        
        # 按钮区域
        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(pady=15)
        
        has_issues = len(issues) > 0
        is_admin = FirewallManager.is_admin()
        
        if has_issues and is_admin:
            ttk.Button(btn_frame, text="🔧 一键修复", 
                      command=lambda: [dialog.destroy(), FirewallManager.fix_with_gui(parent_root)]).pack(side="left", padx=5)
        
        ttk.Button(btn_frame, text="关闭", command=dialog.destroy).pack(side="left", padx=5)
        
        return results, issues
    
    @staticmethod
    def fix_with_gui(parent_root):
        """执行修复并在GUI中显示结果"""
        exe_path = FirewallManager.get_executable_path()
        
        progress_dialog = tk.Toplevel(parent_root)
        progress_dialog.title("正在修复...")
        progress_dialog.geometry("400x200")
        progress_dialog.transient(parent_root)
        
        ttk.Label(progress_dialog, text="正在修复网络设置...", 
                 font=('Microsoft YaHei', 12)).pack(pady=20)
        
        progress = ttk.Progressbar(progress_dialog, mode='indeterminate', length=300)
        progress.pack(pady=10)
        progress.start()
        
        status_label = ttk.Label(progress_dialog, text="添加防火墙规则...")
        status_label.pack(pady=10)
        
        def do_fix():
            messages = []
            
            # 1. 添加防火墙规则
            try:
                # 删除旧规则
                subprocess.run(
                    ['netsh', 'advfirewall', 'firewall', 'delete', 'rule', 'name="LAN Tool"'],
                    capture_output=True, creationflags=CREATE_NO_WINDOW
                )
                # 添加新规则
                result = subprocess.run(
                    ['netsh', 'advfirewall', 'firewall', 'add', 'rule',
                     'name="LAN Tool"', 'dir=in', 'action=allow',
                     f'program="{exe_path}"', 'enable=yes', 'profile=any'],
                    capture_output=True, text=True, encoding='utf-8', errors='ignore', creationflags=CREATE_NO_WINDOW
                )
                if result.returncode == 0:
                    messages.append("✓ 防火墙规则添加成功")
                else:
                    messages.append(f"✗ 防火墙规则添加失败: {result.stderr}")
            except Exception as e:
                messages.append(f"✗ 防火墙规则错误: {e}")
            
            # 2. 刷新DNS
            try:
                subprocess.run(['ipconfig', '/flushdns'], 
                              capture_output=True, creationflags=CREATE_NO_WINDOW)
                messages.append("✓ DNS缓存已刷新")
            except:
                messages.append("✗ DNS缓存刷新失败")
            
            parent_root.after(0, lambda: finish_fix(messages))
        
        def finish_fix(messages):
            progress_dialog.destroy()
            
            result_text = "修复结果:\n\n" + "\n".join(messages)
            result_text += "\n\n建议重启程序后测试接收功能。"
            
            messagebox.showinfo("修复完成", result_text)
        
        threading.Thread(target=do_fix, daemon=True).start()


class LanToolGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("局域网设备管理工具 v3.0 - LocalSend集成版")
        self.root.geometry("1100x800")
        self.root.minsize(1000, 700)
        
        # 变量
        self.server_running = False
        self.http_server = None
        self.running = True
        self.devices = {}  # {ip: {name, alias, last_seen, first_seen}}
        self.scanned_devices = []
        self.receive_dir = os.path.join(os.path.expanduser("~"), "Downloads", "LAN_接收文件")
        self.share_code = None
        self.share_files_data = []
        
        # HTTP服务器变量
        self.share_dir_var = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "Desktop"))
        self.port_var = tk.StringVar(value="8080")
        
        # Socket
        self.discovery_sock = None
        self.transfer_sock = None
        self.link_share_sock = None
        
        # 创建接收目录
        if not os.path.exists(self.receive_dir):
            os.makedirs(self.receive_dir)
        
        # 获取本地信息
        # 尝试多次获取有效IP（避免初始化时网络未就绪）
        self.my_ip = self.get_local_ip()
        retry_count = 0
        while self.my_ip == "127.0.0.1" and retry_count < 3:
            import time
            time.sleep(1)
            self.my_ip = self.get_local_ip()
            retry_count += 1
        
        self.my_name = socket.gethostname()
        self.alias = self.my_name
        
        # 创建界面
        self.create_menu()
        self.create_main_frame()
        self.create_status_bar()
        
        self.update_status("就绪 - 本机IP: " + self.my_ip)
        
        # 自动启动服务
        self.root.after(1000, self.start_services)
        
        # 关闭协议
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
    
    def create_menu(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="文件", menu=file_menu)
        file_menu.add_command(label="退出", command=self.on_closing)
        
        # 添加工具菜单
        tools_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="工具", menu=tools_menu)
        tools_menu.add_command(label="🔍 网络诊断", 
                               command=lambda: FirewallManager.run_diagnostics_with_gui(self.root))
        tools_menu.add_separator()
        tools_menu.add_command(label="检查服务状态", command=self.show_service_status)
        tools_menu.add_command(label="测试接收功能", command=self.test_receive_function)
        
        # 添加设置菜单
        settings_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="设置", menu=settings_menu)
        settings_menu.add_command(label="🔧 一键修复网络", 
                                 command=self.one_click_network_fix)
        settings_menu.add_separator()
        settings_menu.add_command(label="添加防火墙规则", command=self.add_firewall_rule_with_ui)
        settings_menu.add_command(label="打开接收文件夹", command=self.open_receive_folder)
        
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="帮助", menu=help_menu)
        help_menu.add_command(label="关于", command=self.show_about)
    
    def create_main_frame(self):
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky="nsew")
        
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(1, weight=1)
        
        # 标题栏
        header = ttk.Frame(main_frame)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        
        left = ttk.Frame(header)
        left.pack(side="left")
        ttk.Label(left, text="📡 局域网设备管理工具 v3.0", 
                 font=('Microsoft YaHei', 16, 'bold')).pack(anchor="w")
        ttk.Label(left, text=f"本机: {self.alias} | IP: {self.my_ip}", 
                 foreground="gray").pack(anchor="w")
        
        right = ttk.Frame(header)
        right.pack(side="right")
        self.alias_var = tk.StringVar(value=self.alias)
        ttk.Entry(right, textvariable=self.alias_var, width=20).pack()
        ttk.Label(right, text="设备名称", font=('Microsoft YaHei', 8),
                 foreground="gray").pack()
        
        # 创建标签页
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.grid(row=1, column=0, sticky="nsew", pady=5)
        
        # 标签页1: LocalSend快速传输
        self.create_localsend_tab()
        
        # 标签页2: 链接分享
        self.create_link_share_tab()
        
        # 标签页3: 设备扫描
        self.create_scanner_tab()
        
        # 标签页4: WiFi密码
        self.create_wifi_tab()
        
        # 标签页5: HTTP文件共享
        self.create_file_server_tab()
    
    def create_localsend_tab(self):
        """LocalSend风格快速传输标签页"""
        tab = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(tab, text="⚡ 快速传输")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(2, weight=1)
        
        # 说明
        info_frame = ttk.LabelFrame(tab, text="使用说明", padding="10")
        info_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        
        ttk.Label(info_frame, text="1. 确保两台电脑在同一WiFi/局域网内\n"
                  "2. 双方都要运行此程序\n"
                  "3. 如果设备不显示，请尝试手动输入IP连接", 
                  foreground="blue", justify="left").pack(anchor="w")
        
        # 手动连接
        manual_frame = ttk.Frame(tab)
        manual_frame.grid(row=1, column=0, sticky="ew", pady=5)
        
        ttk.Label(manual_frame, text="手动连接:").pack(side="left", padx=5)
        self.manual_ip_var = tk.StringVar()
        ttk.Entry(manual_frame, textvariable=self.manual_ip_var, width=20).pack(side="left", padx=5)
        ttk.Button(manual_frame, text="连接", command=self.manual_connect).pack(side="left", padx=5)
        ttk.Label(manual_frame, text="(输入对方IP地址)", foreground="gray").pack(side="left", padx=5)
        
        # 防火墙开关和修复按钮
        firewall_frame = ttk.Frame(manual_frame)
        firewall_frame.pack(side="right", padx=10)
        
        # 防火墙状态显示
        self.firewall_status_var = tk.StringVar(value="检查中...")
        self.firewall_status_label = ttk.Label(firewall_frame, textvariable=self.firewall_status_var, 
                                            foreground="blue")
        self.firewall_status_label.pack(side="left", padx=5)
        
        # 防火墙开关按钮
        self.firewall_toggle_btn = ttk.Button(firewall_frame, text="🔥 关闭防火墙", 
                                            command=self.toggle_firewall)
        self.firewall_toggle_btn.pack(side="left", padx=2)
        
        # 一键修复按钮
        ttk.Button(firewall_frame, text="🔧 一键修复", 
                  command=self.one_click_network_fix).pack(side="left", padx=2)
        ttk.Label(manual_frame, text="连接失败?", foreground="orange").pack(side="right", padx=2)
        
        # 按钮
        btn_frame = ttk.Frame(tab)
        btn_frame.grid(row=2, column=0, sticky="ew", pady=10)
        
        ttk.Button(btn_frame, text="📁 发送文件", 
                  command=self.send_files).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="📂 发送文件夹", 
                  command=self.send_folder).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="📝 发送文本", 
                  command=self.send_text).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="🔄 刷新设备", 
                  command=self.refresh_devices).pack(side="right", padx=5)
        
        # 分割面板
        paned = ttk.PanedWindow(tab, orient="horizontal")
        paned.grid(row=3, column=0, sticky="nsew")
        
        # 左侧设备列表
        left = ttk.LabelFrame(paned, text="在线设备", padding="5")
        paned.add(left, weight=1)
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)
        
        self.device_list = ttk.Treeview(left, columns=('name', 'ip', 'status'), 
                                        show='headings')
        self.device_list.heading('name', text='设备名称')
        self.device_list.heading('ip', text='IP地址')
        self.device_list.heading('status', text='在线时间')
        self.device_list.column('name', width=120)
        self.device_list.column('ip', width=100)
        self.device_list.column('status', width=80)
        self.device_list.grid(row=0, column=0, sticky="nsew")
        
        vsb = ttk.Scrollbar(left, orient="vertical", 
                           command=self.device_list.yview)
        vsb.grid(row=0, column=1, sticky="ns")
        self.device_list.config(yscrollcommand=vsb.set)
        
        # 设备操作按钮
        dev_btn = ttk.Frame(left)
        dev_btn.grid(row=1, column=0, columnspan=2, pady=5)
        ttk.Button(dev_btn, text="发送给选中设备", 
                  command=self.send_to_selected).pack(side="left", padx=2)
        
        self.device_list.bind("<Double-1>", lambda e: self.send_to_selected())
        
        # 右侧日志和传输记录
        right = ttk.LabelFrame(paned, text="传输记录", padding="5")
        paned.add(right, weight=2)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)
        
        self.transfer_log = scrolledtext.ScrolledText(right, wrap=tk.WORD, 
                                                     font=('Consolas', 9))
        self.transfer_log.grid(row=0, column=0, sticky="nsew")
        
        # 接收目录设置
        recv_frame = ttk.LabelFrame(tab, text="接收设置", padding="5")
        recv_frame.grid(row=4, column=0, sticky="ew", pady=5)
        recv_frame.columnconfigure(1, weight=1)
        
        ttk.Label(recv_frame, text="保存到:").grid(row=0, column=0, sticky="w", padx=5)
        
        self.recv_dir_var = tk.StringVar(value=self.receive_dir)
        recv_entry = ttk.Entry(recv_frame, textvariable=self.recv_dir_var)
        recv_entry.grid(row=0, column=1, sticky="ew", padx=5)
        
        ttk.Button(
            recv_frame,
            text="更改...",
            command=self.change_receive_dir
        ).grid(row=0, column=2, padx=5)
        
        ttk.Button(
            recv_frame,
            text="打开文件夹",
            command=self.open_receive_folder
        ).grid(row=0, column=3, padx=5)
    
    def create_link_share_tab(self):
        """链接分享标签页（改进版：在已知设备中搜索，支持单文件下载）"""
        tab = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(tab, text="🔗 链接分享")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)
        
        # 左侧 - 发送方
        send_frame = ttk.LabelFrame(tab, text="发送", padding="10")
        send_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        send_frame.columnconfigure(0, weight=1)
        
        btn_row = ttk.Frame(send_frame)
        btn_row.grid(row=0, column=0, sticky="ew", pady=5)
        
        ttk.Button(btn_row, text="📁 选择文件生成分享码", 
                  command=self.generate_share_code).pack(side="left", padx=5)
        ttk.Button(btn_row, text="📝 分享文本", 
                  command=self.share_text_code).pack(side="left", padx=5)
        
        # 分享码显示区域
        self.share_code_frame = ttk.Frame(send_frame)
        self.share_code_frame.grid(row=1, column=0, sticky="ew", pady=10)
        self.share_code_frame.grid_remove()
        self.share_code_frame.columnconfigure(0, weight=1)
        
        # 分享码
        code_row = ttk.Frame(self.share_code_frame)
        code_row.grid(row=0, column=0, sticky="ew")
        ttk.Label(code_row, text="您的分享码:", 
                 font=('Microsoft YaHei', 12, 'bold')).pack(side="left", padx=5)
        self.share_code_var = tk.StringVar()
        code_label = ttk.Label(code_row, textvariable=self.share_code_var,
                              font=('Consolas', 20, 'bold'), foreground="green")
        code_label.pack(side="left", padx=10)
        ttk.Button(code_row, text="复制", 
                  command=self.copy_share_code).pack(side="left", padx=5)
        ttk.Button(code_row, text="❌ 取消分享", 
                  command=self.cancel_share).pack(side="left", padx=5)
        
        # 分享文件列表（简略显示）
        self.share_files_list_frame = ttk.LabelFrame(self.share_code_frame, text="分享的文件", padding="5")
        self.share_files_list_frame.grid(row=1, column=0, sticky="ew", pady=10)
        self.share_files_list_frame.grid_remove()
        self.share_files_list_frame.columnconfigure(0, weight=1)
        
        self.share_files_list_text = tk.Text(self.share_files_list_frame, wrap=tk.WORD, height=4, 
                                              font=('Microsoft YaHei', 9))
        self.share_files_list_text.pack(fill="both", expand=True, padx=5, pady=2)
        self.share_files_list_text.config(state='disabled')
        
        self.share_files_count_label = ttk.Label(self.share_files_list_frame, text="", foreground="gray")
        self.share_files_count_label.pack(anchor="w", padx=5, pady=(2, 5))
        
        ttk.Label(send_frame, text="将此6位分享码告诉对方，对方输入即可下载",
                 foreground="gray").grid(row=2, column=0, sticky="w")
        
        # 右侧 - 接收方（调整布局确保元素显示完整）
        recv_frame = ttk.LabelFrame(tab, text="接收", padding="10")
        recv_frame.grid(row=1, column=0, sticky="nsew", pady=10)
        recv_frame.columnconfigure(0, weight=1)
        recv_frame.rowconfigure(4, weight=1)
        
        # 输入区域
        input_row = ttk.Frame(recv_frame)
        input_row.grid(row=0, column=0, sticky="ew", pady=5)
        input_row.columnconfigure(1, weight=1)
        
        ttk.Label(input_row, text="输入分享码:").grid(row=0, column=0, padx=5)
        self.recv_code_var = tk.StringVar()
        ttk.Entry(input_row, textvariable=self.recv_code_var, 
                 font=('Consolas', 16), width=10).grid(row=0, column=1, sticky="w", padx=5)
        ttk.Button(input_row, text="获取文件/文本", 
                  command=self.receive_by_code).grid(row=0, column=2, padx=5)
        
        ttk.Label(recv_frame, text="输入对方给的6位分享码，在已发现设备中搜索",
                 foreground="gray").grid(row=1, column=0, sticky="w", pady=(0, 5))
        
        # 搜索进度条区域
        self.recv_progress_frame = ttk.Frame(recv_frame)
        self.recv_progress_frame.grid(row=2, column=0, sticky="ew", pady=5)
        self.recv_progress_frame.grid_remove()
        self.recv_progress_frame.columnconfigure(0, weight=1)
        
        self.recv_progress_var = tk.DoubleVar(value=0)
        self.recv_progress_bar = ttk.Progressbar(self.recv_progress_frame, variable=self.recv_progress_var, maximum=100)
        self.recv_progress_bar.grid(row=0, column=0, sticky="ew", padx=5)
        
        self.recv_progress_label = ttk.Label(self.recv_progress_frame, text="0%", width=5)
        self.recv_progress_label.grid(row=0, column=1, padx=5)
        
        self.recv_progress_status = ttk.Label(self.recv_progress_frame, text="准备就绪", foreground="gray")
        self.recv_progress_status.grid(row=1, column=0, columnspan=2, sticky="w", padx=5)
        
        # 搜索结果区域
        self.recv_result_frame = ttk.LabelFrame(recv_frame, text="搜索结果", padding="10")
        self.recv_result_frame.grid(row=3, column=0, sticky="nsew", pady=5)
        self.recv_result_frame.grid_remove()
        self.recv_result_frame.columnconfigure(0, weight=1)
        self.recv_result_frame.rowconfigure(2, weight=1)
        
        # 发送者信息
        self.recv_sender_label = ttk.Label(self.recv_result_frame, text="", font=('Microsoft YaHei', 10, 'bold'))
        self.recv_sender_label.grid(row=0, column=0, sticky="w", pady=(0, 5))
        
        # 文件信息
        self.recv_files_info_label = ttk.Label(self.recv_result_frame, text="", foreground="gray")
        self.recv_files_info_label.grid(row=1, column=0, sticky="w", pady=(0, 5))
        
        # 文件列表（增加高度，支持选择）
        self.recv_files_tree = ttk.Treeview(self.recv_result_frame, columns=('name', 'size', 'status'), 
                                            show='headings', height=8, selectmode='browse')
        self.recv_files_tree.heading('name', text='文件名')
        self.recv_files_tree.heading('size', text='大小')
        self.recv_files_tree.heading('status', text='状态')
        self.recv_files_tree.column('name', width=350)
        self.recv_files_tree.column('size', width=80, anchor='e')
        self.recv_files_tree.column('status', width=60, anchor='center')
        self.recv_files_tree.grid(row=2, column=0, sticky="nsew")
        
        scrollbar = ttk.Scrollbar(self.recv_result_frame, orient="vertical", command=self.recv_files_tree.yview)
        scrollbar.grid(row=2, column=1, sticky="ns")
        self.recv_files_tree.config(yscrollcommand=scrollbar.set)
        
        # 下载进度条
        self.download_progress_frame = ttk.Frame(self.recv_result_frame)
        self.download_progress_frame.grid(row=3, column=0, sticky="ew", pady=10)
        self.download_progress_frame.grid_remove()
        self.download_progress_frame.columnconfigure(0, weight=1)
        
        self.download_progress_var = tk.DoubleVar(value=0)
        self.download_progress_bar = ttk.Progressbar(self.download_progress_frame, 
                                                      variable=self.download_progress_var, maximum=100)
        self.download_progress_bar.grid(row=0, column=0, sticky="ew", padx=5)
        
        self.download_progress_label = ttk.Label(self.download_progress_frame, text="0%", width=5)
        self.download_progress_label.grid(row=0, column=1, padx=5)
        
        self.download_status_label = ttk.Label(self.download_progress_frame, text="等待下载...", foreground="gray")
        self.download_status_label.grid(row=1, column=0, columnspan=2, sticky="w", padx=5)
        
        # 下载按钮区域（添加下载选中按钮）
        btn_frame = ttk.Frame(self.recv_result_frame)
        btn_frame.grid(row=4, column=0, pady=(10, 0))
        
        ttk.Button(btn_frame, text="⬇️ 下载选中", 
                  command=self.download_selected_file).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="📥 下载全部", 
                  command=self.download_shared_files_embedded).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="❌ 取消", 
                  command=self.clear_recv_result).pack(side="left", padx=5)
        
        # 存储当前搜索结果
        self.current_share_files = []
        self.current_share_sender = ""
        self.current_share_sender_ip = ""
    
    def create_scanner_tab(self):
        scanner_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(scanner_frame, text="设备扫描")
        
        scanner_frame.columnconfigure(0, weight=1)
        scanner_frame.rowconfigure(1, weight=1)
        
        # 控制按钮
        control_frame = ttk.Frame(scanner_frame)
        control_frame.grid(row=0, column=0, sticky="ew", pady=5)
        
        ttk.Button(
            control_frame,
            text="开始扫描",
            command=self.start_scan
        ).pack(side="left", padx=5)
        
        ttk.Button(
            control_frame,
            text="保存结果",
            command=self.save_scan_results
        ).pack(side="left", padx=5)
        
        ttk.Button(
            control_frame,
            text="清空",
            command=self.clear_scan_results
        ).pack(side="left", padx=5)
        
        # 设备列表
        columns = ("no", "ip", "mac", "hostname")
        self.device_tree = ttk.Treeview(
            scanner_frame,
            columns=columns,
            show="headings",
            selectmode="browse"
        )
        
        self.device_tree.heading("no", text="序号")
        self.device_tree.heading("ip", text="IP地址")
        self.device_tree.heading("mac", text="MAC地址")
        self.device_tree.heading("hostname", text="主机名")
        
        self.device_tree.column("no", width=50)
        self.device_tree.column("ip", width=150)
        self.device_tree.column("mac", width=150)
        self.device_tree.column("hostname", width=200)
        
        scrollbar = ttk.Scrollbar(
            scanner_frame,
            orient="vertical",
            command=self.device_tree.yview
        )
        self.device_tree.configure(yscrollcommand=scrollbar.set)
        
        self.device_tree.grid(row=1, column=0, sticky="nsew", pady=5)
        scrollbar.grid(row=1, column=1, sticky="ns", pady=5)
        
        # 日志区域
        log_frame = ttk.LabelFrame(scanner_frame, text="扫描日志", padding="5")
        log_frame.grid(row=2, column=0, columnspan=2, sticky="ew", pady=5)
        log_frame.columnconfigure(0, weight=1)
        
        self.scan_log = scrolledtext.ScrolledText(
            log_frame,
            height=5,
            wrap=tk.WORD
        )
        self.scan_log.grid(row=0, column=0, sticky="ew")
    
    def create_wifi_tab(self):
        wifi_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(wifi_frame, text="WiFi密码")
        
        wifi_frame.columnconfigure(0, weight=1)
        wifi_frame.rowconfigure(1, weight=1)
        
        control_frame = ttk.Frame(wifi_frame)
        control_frame.grid(row=0, column=0, sticky="ew", pady=5)
        
        ttk.Button(
            control_frame,
            text="获取WiFi密码",
            command=self.get_wifi_passwords
        ).pack(side="left", padx=5)
        
        ttk.Button(
            control_frame,
            text="导出",
            command=self.export_wifi_passwords
        ).pack(side="left", padx=5)
        
        ttk.Button(
            control_frame,
            text="清空",
            command=self.clear_wifi_results
        ).pack(side="left", padx=5)
        
        columns = ("no", "ssid", "password")
        self.wifi_tree = ttk.Treeview(
            wifi_frame,
            columns=columns,
            show="headings",
            selectmode="browse"
        )
        
        self.wifi_tree.heading("no", text="序号")
        self.wifi_tree.heading("ssid", text="WiFi名称")
        self.wifi_tree.heading("password", text="密码")
        
        self.wifi_tree.column("no", width=50)
        self.wifi_tree.column("ssid", width=250)
        self.wifi_tree.column("password", width=250)
        
        scrollbar = ttk.Scrollbar(
            wifi_frame,
            orient="vertical",
            command=self.wifi_tree.yview
        )
        self.wifi_tree.configure(yscrollcommand=scrollbar.set)
        
        self.wifi_tree.grid(row=1, column=0, sticky="nsew", pady=5)
        scrollbar.grid(row=1, column=1, sticky="ns", pady=5)
        
        info_label = ttk.Label(
            wifi_frame,
            text="提示：此功能仅在Windows系统上可用，可能需要管理员权限。",
            foreground="gray"
        )
        info_label.grid(row=2, column=0, columnspan=2, pady=5)
        
        self.wifi_data = []
    
    def create_file_server_tab(self):
        # 创建设置选项卡
        self.create_settings_tab()
    
    def create_status_bar(self):
        self.status_var = tk.StringVar(value="就绪")
        status_bar = ttk.Label(
            self.root,
            textvariable=self.status_var,
            relief="sunken",
            anchor="w"
        )
        status_bar.grid(row=1, column=0, sticky="ew")
    
    def update_status(self, message):
        self.status_var.set(message)
        self.root.update_idletasks()
    
    def log_transfer(self, message):
        """添加传输日志"""
        t = datetime.now().strftime('%H:%M:%S')
        self.transfer_log.insert('end', f"[{t}] {message}\n")
        self.transfer_log.see('end')
        # 注释掉print语句避免命令行弹窗
        # print(f"[{t}] {message}")
    
    def log_scan(self, message):
        self.scan_log.insert("end", "[" + datetime.now().strftime('%H:%M:%S') + "] " + message + "\n")
        self.scan_log.see("end")
        self.root.update_idletasks()
    
    # ==================== 网络服务 ====================
    
    def start_services(self):
        """启动服务"""
        self.log_transfer("正在启动服务...")
        
        # 网络诊断信息
        self.log_transfer("🔍 === 设备发现服务启动诊断 ===")
        
        # 检查网络接口
        try:
            local_ips = self.get_all_local_ips()
            self.log_transfer(f"📡 检测到本机IP地址: {', '.join(local_ips) if local_ips else '无'}")
            
            # 检查端口绑定能力
            firewall_status = FirewallManager.check_ports_binding()
            self.log_transfer("🔥 端口绑定检查:")
            for service, (status, info) in firewall_status.items():
                status_icon = "✓" if status == "成功" else "✗"
                if status == "成功":
                    self.log_transfer(f"   {status_icon} {service}: 端口 {info} 可用")
                else:
                    self.log_transfer(f"   {status_icon} {service}: {info}")
            
        except Exception as e:
            self.log_transfer(f"! 网络诊断失败: {e}")
        
        # 检查多播组
        try:
            test_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            test_sock.settimeout(1)
            test_sock.sendto(b"test", (MULTICAST_GROUP, DISCOVERY_PORT))
            test_sock.close()
            self.log_transfer(f"✓ 多播组 {MULTICAST_GROUP}:{DISCOVERY_PORT} 可达")
        except Exception as e:
            self.log_transfer(f"! 多播组测试失败: {e}")
        
        self.log_transfer("🚀 === 启动发现线程 ===")
        
        # 发现服务
        threading.Thread(target=self.discovery_multicast_sender, daemon=True, name="MulticastSender").start()
        self.log_transfer("✓ 多播发送线程已启动")
        
        threading.Thread(target=self.discovery_multicast_receiver, daemon=True, name="MulticastReceiver").start()
        self.log_transfer("✓ 多播接收线程已启动")
        
        threading.Thread(target=self.discovery_udp_sender, daemon=True, name="UDPSender").start()
        self.log_transfer("✓ UDP广播发送线程已启动")
        
        threading.Thread(target=self.discovery_udp_receiver, daemon=True, name="UDPReceiver").start()
        self.log_transfer("✓ UDP广播接收线程已启动")
        
        threading.Thread(target=self.cleanup_devices, daemon=True, name="DeviceCleaner").start()
        self.log_transfer("✓ 设备清理线程已启动")
        
        # 传输服务
        threading.Thread(target=self.transfer_listener, daemon=True, name="TransferListener").start()
        self.log_transfer("✓ 文件传输服务已启动")
        
        # 链接分享服务
        threading.Thread(target=self.link_share_listener, daemon=True, name="LinkShareListener").start()
        self.log_transfer("✓ 链接分享服务已启动")
        
        self.log_transfer(f"🎉 所有服务启动完成 | 本机IP: {self.my_ip}")
        self.log_transfer("💡 提示: 如果30秒内未发现设备，请尝试手动连接或检查防火墙设置")
        
# 延迟检查服务状态和防火墙
        self.root.after(2000, self.check_service_status)
        self.root.after(3000, self.update_firewall_status)
    
    def check_service_status(self):
        """检查服务状态和防火墙 - 静默检查，不弹出警告"""
        # 检查端口绑定
        port_status = FirewallManager.check_ports_binding()
        
        failed_ports = [name for name, (status, _) in port_status.items() if status == '失败']
        
        if failed_ports:
            # 只在日志中记录，不弹窗
            self.log_transfer(f"[!] 端口绑定失败: {', '.join(failed_ports)}")
            return
        
        # 检查防火墙规则 - 只在日志中记录，不弹窗
        if not FirewallManager.check_firewall_rule_exists():
            self.log_transfer("[!] 未找到防火墙规则，其他设备可能无法连接。请到设置-网络修复中一键修复。")
    
    def update_firewall_status(self):
        """更新防火墙状态显示"""
        try:
            if not hasattr(self, 'firewall_status_var'):
                return
                
            # 检查防火墙状态
            status = FirewallManager.check_firewall_status()
            if status == "enabled":
                self.firewall_status_var.set("🔥 域/专用防火墙开启")
                self.firewall_status_label.config(foreground="red")
                if hasattr(self, 'firewall_toggle_btn'):
                    self.firewall_toggle_btn.config(text="🔥 关闭防火墙(域/专用)")
            elif status == "disabled":
                self.firewall_status_var.set("✅ 域/专用防火墙关闭")
                self.firewall_status_label.config(foreground="green")
                if hasattr(self, 'firewall_toggle_btn'):
                    self.firewall_toggle_btn.config(text="🔥 开启防火墙(域/专用)")
            else:
                self.firewall_status_var.set("❓ 状态未知")
                self.firewall_status_label.config(foreground="orange")
                
        except Exception as e:
            if hasattr(self, 'firewall_status_var'):
                self.firewall_status_var.set("❓ 检查失败")
            if hasattr(self, 'firewall_status_label'):
                self.firewall_status_label.config(foreground="red")
    
    def toggle_firewall(self):
        """切换防火墙状态 - 仅操作域和专用网络，支持动态请求管理员权限"""
        # 检查管理员权限
        if not FirewallManager.is_admin():
            return self.restart_as_admin("修改防火墙设置需要管理员权限。")
        
        try:
            # 检查当前状态
            current_status = FirewallManager.check_firewall_status()
            
            if current_status == "enabled":
                # 尝试关闭防火墙
                result = messagebox.askyesno(
                    "关闭防火墙",
                    "确定要关闭Windows防火墙吗？\n\n"
                    "⚠️ 此操作将关闭域网络和专用网络的防火墙，\n"
                    "公用网络防火墙保持不变。\n\n"
                    "关闭后可解决设备发现和文件传输问题，\n"
                    "但可能降低系统安全性。"
                )
                
                if result:
                    success = FirewallManager.disable_firewall()
                    if success:
                        messagebox.showinfo("成功", "防火墙已关闭！\n\n"
                                          "域网络和专用网络的防火墙已关闭，\n"
                                          "公用网络保持不变。")
                        self.log_transfer("✅ 域网络/专用网络防火墙已关闭")
                    else:
                        messagebox.showerror("失败", "关闭防火墙失败！")
                        self.log_transfer("❌ 关闭防火墙失败")
            
            elif current_status == "disabled":
                # 开启防火墙
                result = messagebox.askyesno(
                    "开启防火墙",
                    "确定要开启Windows防火墙吗？\n\n"
                    "将开启域网络和专用网络的防火墙。"
                )
                
                if result:
                    success = FirewallManager.enable_firewall()
                    if success:
                        messagebox.showinfo("成功", "防火墙已开启！\n\n"
                                          "域网络和专用网络的防火墙已开启。")
                        self.log_transfer("✅ 域网络/专用网络防火墙已开启")
                    else:
                        messagebox.showerror("失败", "开启防火墙失败！")
                        self.log_transfer("❌ 开启防火墙失败")
            
            else:
                messagebox.showwarning("状态未知", "无法确定防火墙当前状态，请手动检查。")
            
            # 更新状态显示
            self.update_firewall_status()
            
        except Exception as e:
            messagebox.showerror("错误", f"切换防火墙状态时出错：{e}")
            self.log_transfer(f"! 防火墙切换异常: {e}")
    
    def show_firewall_warning(self):
        """显示防火墙警告对话框"""
        warning_msg = (
            "⚠️ 防火墙检测警告\n\n"
            "系统检测到可能缺少防火墙规则。\n"
            "这可能导致其他设备无法向您发送文件或使用分享码下载。\n\n"
            "原因:\n"
            "• Windows 防火墙可能阻止了入站连接\n"
            "• 其他安全软件可能拦截了连接\n\n"
            "解决方案:\n"
            "1. 点击\"添加防火墙规则\"自动修复（需要管理员权限）\n"
            "2. 或手动在防火墙设置中允许此程序\n"
            "3. 或临时关闭防火墙测试"
        )
        
        result = messagebox.askyesno("防火墙检测", warning_msg + "\n\n是否立即添加防火墙规则？")
        if result:
            self.add_firewall_rule_with_ui()
    
    def restart_as_admin(self, prompt="此操作需要管理员权限"):
        """以管理员权限重新启动程序"""
        try:
            import ctypes
            import sys
            
            result = messagebox.askyesno("需要管理员权限",
                f"{prompt}\n\n"
                "是否立即以管理员身份重新启动程序？\n\n"
                "点击'是'将重启程序（需要管理员权限确认）\n"
                "点击'否'取消操作")
            
            if result:
                # 使用 ShellExecuteW 以管理员权限重新启动
                ctypes.windll.shell32.ShellExecuteW(
                    None, 
                    "runas",  # 请求管理员权限
                    sys.executable,
                    f'"{sys.argv[0]}"',
                    None,
                    1  # SW_SHOWNORMAL
                )
                # 关闭当前实例
                self.root.destroy()
                sys.exit(0)
            
            return False
        except Exception as e:
            messagebox.showerror("错误", f"请求管理员权限失败: {e}")
            return False
    
    def add_firewall_rule_with_ui(self):
        """通过UI添加防火墙规则 - 增强版，支持动态请求管理员权限"""
        if not FirewallManager.is_admin():
            return self.restart_as_admin("添加防火墙规则需要管理员权限。")
        
        success, msg, details = FirewallManager.add_firewall_rule()
        
        # 创建详细结果对话框
        dialog = tk.Toplevel(self.root)
        dialog.title("防火墙规则添加结果")
        dialog.geometry("550x450")
        dialog.transient(self.root)
        
        ttk.Label(dialog, text="防火墙规则添加结果", 
                 font=('Microsoft YaHei', 14, 'bold')).pack(pady=10)
        
        # 结果显示
        result_frame = ttk.LabelFrame(dialog, text="结果", padding=10)
        result_frame.pack(fill="x", padx=15, pady=5)
        
        result_label = ttk.Label(result_frame, text=msg, 
                                foreground="green" if success else "red",
                                font=('Microsoft YaHei', 10, 'bold'))
        result_label.pack()
        
        # 详细信息
        detail_frame = ttk.LabelFrame(dialog, text="详细日志", padding=10)
        detail_frame.pack(fill="both", expand=True, padx=15, pady=5)
        
        detail_text = scrolledtext.ScrolledText(detail_frame, wrap=tk.WORD, height=10)
        detail_text.pack(fill="both", expand=True)
        detail_text.insert('1.0', details)
        detail_text.config(state='disabled')
        
        # 按钮区域
        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(pady=10)
        
        if not success:
            ttk.Button(btn_frame, text="查看手动教程", 
                      command=self.show_manual_firewall_guide).pack(side="left", padx=5)
        
        ttk.Button(btn_frame, text="关闭", command=dialog.destroy).pack(side="left", padx=5)
    
    def show_manual_firewall_guide(self):
        """显示手动添加防火墙规则的教程"""
        exe_path = FirewallManager.get_executable_path()
        guide = f"""手动添加防火墙规则教程

方法一：通过控制面板
1. 打开控制面板 → Windows Defender 防火墙
2. 点击"允许应用或功能通过 Windows Defender 防火墙"
3. 点击"更改设置" → "允许其他应用"
4. 点击"浏览"，选择程序：
   {exe_path}
5. 点击"添加"，确保"专用"和"公用"都勾选
6. 点击"确定"保存

方法二：通过高级设置
1. 打开控制面板 → Windows Defender 防火墙
2. 点击左侧"高级设置"
3. 右键"入站规则" → "新建规则"
4. 选择"程序" → 下一步
5. 选择程序路径：
   {exe_path}
6. 选择"允许连接" → 下一步
7. 勾选"域"、"专用"、"公用" → 下一步
8. 名称填写：LAN Tool → 完成
9. 重复上述步骤创建"出站规则"

方法三：使用命令行（以管理员身份运行CMD）
复制以下命令执行：

netsh advfirewall firewall add rule name="LAN Tool" dir=in action=allow program="{exe_path}" enable=yes profile=any

netsh advfirewall firewall add rule name="LAN Tool Out" dir=out action=allow program="{exe_path}" enable=yes profile=any

如果以上方法都失败，可能是：
• 第三方杀毒软件（如360、火绒）拦截 - 暂时关闭后重试
• 组策略限制 - 联系系统管理员
• 系统文件损坏 - 运行 sfc /scannow 修复
"""
        
        dialog = tk.Toplevel(self.root)
        dialog.title("手动添加防火墙规则教程")
        dialog.geometry("650x550")
        dialog.transient(self.root)
        
        ttk.Label(dialog, text="手动添加防火墙规则教程", 
                 font=('Microsoft YaHei', 14, 'bold')).pack(pady=10)
        
        text = scrolledtext.ScrolledText(dialog, wrap=tk.WORD, padx=10, pady=10)
        text.pack(fill="both", expand=True, padx=15, pady=5)
        text.insert('1.0', guide)
        
        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(pady=10)
        
        ttk.Button(btn_frame, text="复制命令", 
                  command=lambda: [
                      self.root.clipboard_clear(),
                      self.root.clipboard_append(f'netsh advfirewall firewall add rule name="LAN Tool" dir=in action=allow program="{exe_path}" enable=yes profile=any\nnetsh advfirewall firewall add rule name="LAN Tool Out" dir=out action=allow program="{exe_path}" enable=yes profile=any'),
                      messagebox.showinfo("提示", "命令已复制到剪贴板")
                  ]).pack(side="left", padx=5)
        
        ttk.Button(btn_frame, text="关闭", command=dialog.destroy).pack(side="left", padx=5)
    
    def one_click_network_fix(self):
        """一键修复网络 - 整合诊断和修复功能，支持动态请求管理员权限"""
        # 检查管理员权限
        if not FirewallManager.is_admin():
            return self.restart_as_admin("一键修复网络需要管理员权限。")
        
        # 先运行诊断
        results, issues = FirewallManager.diagnose_network()
        
        if not issues:
            messagebox.showinfo("网络状态良好", 
                "✓ 网络诊断完成，未发现明显问题。\n\n"
                "端口绑定: 正常\n"
                "防火墙规则: 正常\n\n"
                "如果仍无法接收文件，请检查双方是否在同一网络。")
            return
        
        # 分析问题的严重程度
        critical_issues = [i for i in issues if i[0] == "严重"]
        warning_issues = [i for i in issues if i[0] == "警告"]
        info_issues = [i for i in issues if i[0] == "提示"]
        
        # 构建问题描述
        issue_text = "发现以下问题:\n\n"
        for severity, issue in issues:
            icon = "🔴" if severity == "严重" else "⚠️" if severity == "警告" else "ℹ️"
            issue_text += f"{icon} [{severity}] {issue}\n"
        
        # 判断是否可以自动修复
        can_auto_fix = any(
            "防火墙" in issue[1] or "端口" in issue[1] for issue in issues
        )
        
        if can_auto_fix:
            issue_text += "\n检测到可以自动修复的问题。\n是否立即一键修复？"
            result = messagebox.askyesno("一键修复网络", issue_text)
            if result:
                self._execute_network_fix(results, issues)
        else:
            if not FirewallManager.is_admin():
                issue_text += "\n\n[!] 需要管理员权限才能自动修复。\n请右键程序图标，选择\"以管理员身份运行\"后重试。"
            messagebox.showwarning("网络诊断结果", issue_text)
    
    def _execute_network_fix(self, results, issues):
        """执行网络修复 - 增强版"""
        # 检查管理员权限
        if not FirewallManager.is_admin():
            messagebox.showerror(
                "需要管理员权限",
                "一键修复网络需要管理员权限才能修改防火墙设置。\n\n"
                "请按以下步骤操作:\n"
                "1. 关闭当前程序\n"
                "2. 右键点击程序图标\n"
                "3. 选择'以管理员身份运行'\n"
                "4. 再次点击'一键修复'按钮"
            )
            return
        
        # 创建进度对话框
        progress_dialog = tk.Toplevel(self.root)
        progress_dialog.title("正在修复网络...")
        progress_dialog.geometry("500x400")
        progress_dialog.transient(self.root)
        progress_dialog.resizable(False, False)
        
        # 标题
        ttk.Label(progress_dialog, text="🔧 一键修复网络", 
                 font=('Microsoft YaHei', 14, 'bold')).pack(pady=10)
        
        # 状态文本
        status_text = scrolledtext.ScrolledText(progress_dialog, wrap=tk.WORD, 
                                                height=12, padx=10, pady=5)
        status_text.pack(fill="both", expand=True, padx=15, pady=5)
        status_text.insert('1.0', "正在初始化...\n")
        
        # 进度条
        progress_bar = ttk.Progressbar(progress_dialog, mode='indeterminate', length=450)
        progress_bar.pack(pady=10, padx=15)
        progress_bar.start()
        
        # 按钮
        close_btn = ttk.Button(progress_dialog, text="关闭", state='disabled',
                              command=progress_dialog.destroy)
        close_btn.pack(pady=5)
        
        def update_status(msg):
            self.root.after(0, lambda: [status_text.insert('end', msg + "\n"), status_text.see('end')])
        
        def do_fix():
            messages = []
            
            # 1. 检查防火墙服务
            update_status("\n[步骤 1/5] 检查防火墙服务...")
            service_ok, service_msg = FirewallManager.check_firewall_service()
            update_status(f"  {service_msg}")
            
            if not service_ok:
                update_status("  尝试启动防火墙服务...")
                start_ok, start_msg = FirewallManager.start_firewall_service()
                update_status(f"  {start_msg}")
                if not start_ok:
                    messages.append(f"✗ 防火墙服务无法启动")
                    messages.append(f"  原因: {start_msg}")
                    messages.append(f"  解决: 按Win+R，输入services.msc")
                    messages.append(f"        找到'Windows Defender 防火墙'服务，手动启动")
                else:
                    messages.append(f"✓ 防火墙服务已启动")
            else:
                messages.append(f"✓ 防火墙服务正常")
            
            # 2. 检查端口绑定
            update_status("\n[步骤 2/5] 检查端口绑定...")
            port_status = FirewallManager.check_ports_binding()
            failed_ports = [name for name, (status, _) in port_status.items() if status == '失败']
            if failed_ports:
                messages.append(f"⚠️ 端口被占用: {', '.join(failed_ports)}")
                messages.append(f"   解决: 关闭占用程序或重启电脑后重试")
            else:
                messages.append(f"✓ 端口绑定正常")
            
            # 3. 添加防火墙规则
            update_status("\n[步骤 3/5] 添加防火墙规则...")
            update_status(f"  程序路径: {FirewallManager.get_executable_path()}")
            
            success, msg, details = FirewallManager.add_firewall_rule()
            update_status(f"  详细日志:\n{details}")
            
            if success:
                messages.append(f"✓ {msg}")
            else:
                messages.append(f"✗ {msg}")
                messages.append(f"\n常见原因和解决方案:")
                messages.append(f"1. 组策略限制 - 联系管理员")
                messages.append(f"2. 第三方杀毒软件 - 暂时关闭后重试")
                messages.append(f"3. 系统文件损坏 - 运行 sfc /scannow")
            
            # 4. 刷新DNS
            update_status("\n[步骤 4/5] 刷新DNS缓存...")
            try:
                result = subprocess.run(['ipconfig', '/flushdns'], 
                                      capture_output=True, text=True, 
                                      creationflags=CREATE_NO_WINDOW)
                if result.returncode == 0:
                    messages.append(f"✓ DNS缓存已刷新")
                else:
                    messages.append(f"⚠️ DNS刷新: {result.stderr}")
            except Exception as e:
                messages.append(f"⚠️ DNS刷新失败: {e}")
            
            # 5. 重置网络套接字
            update_status("\n[步骤 5/5] 重置网络连接...")
            try:
                # 重置Winsock
                result = subprocess.run(['netsh', 'winsock', 'reset'], 
                                      capture_output=True, text=True,
                                      creationflags=CREATE_NO_WINDOW)
                if result.returncode == 0:
                    messages.append(f"✓ Winsock已重置（重启后生效）")
                else:
                    messages.append(f"⚠️ Winsock重置: 需要重启")
            except Exception as e:
                messages.append(f"⚠️ Winsock重置失败: {e}")
            
            # 完成
            self.root.after(0, lambda: finish_fix(messages, success))
        
        def finish_fix(messages, fw_success):
            progress_bar.stop()
            status_text.insert('end', "\n" + "="*50 + "\n")
            status_text.insert('end', "修复结果汇总:\n\n")
            for msg in messages:
                status_text.insert('end', msg + "\n")
            
            if fw_success:
                status_text.insert('end', "\n✅ 防火墙规则添加成功！\n")
                status_text.insert('end', "建议: 重启程序后测试接收功能。\n")
            else:
                status_text.insert('end', "\n❌ 防火墙规则添加失败\n")
                status_text.insert('end', "建议: 手动添加防火墙规则，或联系管理员\n")
            
            status_text.see('end')
            close_btn.config(state='normal')
        
        threading.Thread(target=do_fix, daemon=True).start()
    
    def show_service_status(self):
        """显示服务状态对话框"""
        port_status = FirewallManager.check_ports_binding()
        rule_exists = FirewallManager.check_firewall_rule_exists()
        is_admin = FirewallManager.is_admin()
        
        status_text = "=== 服务状态 ===\n\n"
        
        status_text += "端口绑定状态:\n"
        for name, (status, info) in port_status.items():
            icon = "✓" if status == '成功' else "✗"
            status_text += f"  {icon} {name}: {status}"
            if status == '成功':
                status_text += f" (端口 {info})"
            else:
                status_text += f" ({info})"
            status_text += "\n"
        
        status_text += f"\n防火墙规则: {'✓ 已存在' if rule_exists else '✗ 未找到'}\n"
        status_text += f"管理员权限: {'✓ 是' if is_admin else '✗ 否'}\n"
        status_text += f"\n程序路径:\n{FirewallManager.get_executable_path()}"
        
        # 创建对话框
        dialog = tk.Toplevel(self.root)
        dialog.title("服务状态")
        dialog.geometry("500x350")
        dialog.transient(self.root)
        
        text = scrolledtext.ScrolledText(dialog, wrap=tk.WORD, padx=10, pady=10)
        text.pack(fill="both", expand=True, padx=10, pady=10)
        text.insert('1.0', status_text)
        text.config(state='disabled')
        
        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(pady=10)
        
        ttk.Button(btn_frame, text="添加防火墙规则", 
                  command=lambda: [dialog.destroy(), self.add_firewall_rule_with_ui()]).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="关闭", command=dialog.destroy).pack(side="left", padx=5)
    
    def test_receive_function(self):
        """测试接收功能"""
        # 获取端口绑定状态
        port_status = FirewallManager.check_ports_binding()
        
        failed = []
        for name, (status, _) in port_status.items():
            if status == '失败':
                failed.append(name)
        
        if failed:
            messagebox.showerror("测试失败",
                f"以下服务端口绑定失败: {', '.join(failed)}\n\n"
                f"无法接收文件。请检查端口是否被占用。")
        else:
            messagebox.showinfo("测试通过",
                "端口绑定测试通过！\n\n"
                "如果其他设备仍无法发送文件给您，请检查:\n"
                "1. Windows 防火墙是否允许程序通过\n"
                "2. 双方是否在同一网络\n"
                "3. 其他安全软件（如360、火绒等）是否拦截了连接")
    
    def discovery_multicast_sender(self):
        """多播发送器"""
        while self.running:
            try:
                # 每次广播前动态获取IP
                current_ip = self.get_local_ip()
                
                # 过滤无效IP，不广播127.0.0.1
                if current_ip == "127.0.0.1" or current_ip.startswith("127."):
                    time.sleep(BROADCAST_INTERVAL)
                    continue
                
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
                
                msg = json.dumps({
                    'type': 'discover',
                    'name': self.my_name,
                    'alias': self.alias_var.get(),
                    'ip': current_ip,
                    'port': TRANSFER_PORT
                })
                
                sock.sendto(msg.encode(), (MULTICAST_GROUP, DISCOVERY_PORT))
                sock.close()
                
                time.sleep(BROADCAST_INTERVAL)
            except:
                time.sleep(2)
    
    def discovery_multicast_receiver(self):
        """多播接收器 - 增强版，支持多网卡和网络接口绑定"""
        sock = None
        try:
            # 创建UDP socket
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            
            # 尝试多个绑定策略
            bind_success = False
            bind_attempts = [
                (MULTICAST_GROUP, DISCOVERY_PORT, f"多播组 {MULTICAST_GROUP}"),
                ('', DISCOVERY_PORT, "所有接口"),
                ('0.0.0.0', DISCOVERY_PORT, "通配地址")
            ]
            
            for bind_addr, port, desc in bind_attempts:
                try:
                    sock.bind((bind_addr, port))
                    self.log_transfer(f"✓ 成功绑定到: {desc}:{port}")
                    bind_success = True
                    break
                except Exception as e:
                    self.log_transfer(f"! 绑定 {desc} 失败: {e}")
                    continue
            
            if not bind_success:
                self.log_transfer("!! 所有绑定尝试都失败，多播接收器无法启动")
                return
            
            # 尝试加入多播组 - 改进的多播组成员身份处理
            multicast_success = False
            multicast_groups_joined = []
            
            # 基础多播组加入
            try:
                mreq = struct.pack("4sl", socket.inet_aton(MULTICAST_GROUP), socket.INADDR_ANY)
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
                multicast_success = True
                multicast_groups_joined.append("所有接口(INADDR_ANY)")
                self.log_transfer(f"✓ 已加入多播组 {MULTICAST_GROUP} (所有接口)")
            except Exception as e:
                self.log_transfer(f"! 加入基础多播组失败: {e}")
            
            # 为每个本地IP单独加入多播组
            try:
                local_ips = self.get_all_local_ips()
                for ip in local_ips:
                    if ip != "127.0.0.1" and not ip.startswith("127.") and not ip.startswith("169.254."):
                        try:
                            # 直接使用IP_ADD_MEMBERSHIP与特定接口
                            ip_bytes = socket.inet_aton(ip)
                            interface_addr = struct.unpack("!I", ip_bytes)[0]
                            mreq = struct.pack("4sl", socket.inet_aton(MULTICAST_GROUP), interface_addr)
                            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
                            multicast_success = True
                            multicast_groups_joined.append(f"接口{ip}")
                            self.log_transfer(f"✓ 已加入多播组 {MULTICAST_GROUP} (接口: {ip})")
                        except Exception as e:
                            self.log_transfer(f"! 接口 {ip} 加入多播组失败: {e}")
                            continue
            except Exception as e:
                self.log_transfer(f"! 获取本地接口失败: {e}")
            
            # 报告多播组加入结果
            if multicast_groups_joined:
                self.log_transfer(f"📡 多播组加入完成: {', '.join(multicast_groups_joined)}")
            else:
                self.log_transfer("⚠️ 未能加入任何多播组，将仅接收广播消息")
            
            if not multicast_success:
                self.log_transfer("! 加入多播组失败，将仅接收广播消息")
            else:
                self.log_transfer("✓ 多播接收器启动成功")
            
            # 设置socket选项
            sock.settimeout(1.5)  # 减少超时时间
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 65536)  # 增大接收缓冲区
            
            receive_count = 0
            last_status_time = time.time()
            
            while self.running:
                try:
                    data, addr = sock.recvfrom(2048)  # 增大缓冲区
                    sender_addr = addr[0]
                    receive_count += 1
                    
                    # 定期报告状态
                    current_time = time.time()
                    if current_time - last_status_time > 30:  # 每30秒报告一次
                        self.log_transfer(f"📡 多播接收器运行中 (已接收: {receive_count} 条消息)")
                        last_status_time = current_time
                    
                    try:
                        msg = json.loads(data.decode('utf-8'))
                        if msg.get('type') == 'discover':
                            # 使用消息中声明的IP
                            device_ip = msg.get('ip', sender_addr)
                            
                            # 过滤无效IP
                            if device_ip == "127.0.0.1" or device_ip.startswith("127."):
                                continue
                            if device_ip == self.my_ip or device_ip.startswith("0."):
                                continue
                            
                            is_new = device_ip not in self.devices
                            current_time = time.time()
                            
                            self.devices[device_ip] = {
                                'name': msg.get('name', '未知'),
                                'alias': msg.get('alias', msg.get('name', '未知')),
                                'last_seen': current_time,
                                'first_seen': self.devices.get(device_ip, {}).get('first_seen', current_time),
                                'port': msg.get('port', TRANSFER_PORT)
                            }
                            
                            if is_new:
                                self.log_transfer(f"+ 发现设备: {msg.get('alias', msg.get('name'))} ({device_ip}:{msg.get('port', TRANSFER_PORT)})")
                            
                            self.update_device_list()
                    except (json.JSONDecodeError, UnicodeDecodeError) as e:
                        # 忽略非JSON或损坏的消息
                        continue
                    except Exception as e:
                        # 其他处理异常
                        continue
                        
                except socket.timeout:
                    continue
                except OSError as e:
                    if e.errno == 10054:  # 连接被远程主机重置
                        continue
                    elif e.errno == 10040:  # 消息过长
                        continue
                    else:
                        self.log_transfer(f"! Socket错误: {e}")
                        break
                except Exception as e:
                    self.log_transfer(f"! 接收异常: {e}")
                    break
                    
        except Exception as e:
            self.log_transfer(f"! 多播接收器启动异常: {e}")
        finally:
            if sock:
                try:
                    # 离开多播组
                    sock.setsockopt(socket.IPPROTO_IP, socket.IP_DROP_MEMBERSHIP, 
                                   struct.pack("4sl", socket.inet_aton(MULTICAST_GROUP), socket.INADDR_ANY))
                    sock.close()
                except:
                    pass
                self.log_transfer("📡 多播接收器已关闭")
    
    def discovery_udp_sender(self):
        """UDP广播发送器"""
        while self.running:
            try:
                # 每次广播前动态获取IP
                current_ip = self.get_local_ip()
                
                # 过滤无效IP，不广播127.0.0.1
                if current_ip == "127.0.0.1" or current_ip.startswith("127."):
                    time.sleep(BROADCAST_INTERVAL)
                    continue
                
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                
                msg = json.dumps({
                    'type': 'discover',
                    'name': self.my_name,
                    'alias': self.alias_var.get(),
                    'ip': current_ip,
                    'port': TRANSFER_PORT
                })
                
                sock.sendto(msg.encode(), ('<broadcast>', DISCOVERY_PORT))
                sock.close()
                
                time.sleep(BROADCAST_INTERVAL)
            except:
                time.sleep(2)
    
    def discovery_udp_receiver(self):
        """UDP接收器"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(('', DISCOVERY_PORT))
            sock.settimeout(2)
            
            while self.running:
                try:
                    data, addr = sock.recvfrom(1024)
                    sender_addr = addr[0]
                    
                    try:
                        msg = json.loads(data.decode())
                        if msg.get('type') == 'discover':
                            # 使用消息中声明的IP
                            device_ip = msg.get('ip', sender_addr)
                            
                            # 过滤无效IP
                            if device_ip == "127.0.0.1" or device_ip.startswith("127."):
                                continue
                            if device_ip == self.my_ip or device_ip.startswith("0."):
                                continue
                            
                            is_new = device_ip not in self.devices
                            current_time = time.time()
                            
                            self.devices[device_ip] = {
                                'name': msg.get('name', '未知'),
                                'alias': msg.get('alias', msg.get('name', '未知')),
                                'last_seen': current_time,
                                'first_seen': self.devices.get(device_ip, {}).get('first_seen', current_time)
                            }
                            
                            if is_new:
                                self.log_transfer(f"+ 发现设备: {msg.get('alias', msg.get('name'))} ({device_ip})")
                            
                            self.update_device_list()
                    except:
                        pass
                except socket.timeout:
                    continue
                except:
                    pass
                    
        except Exception as e:
            # print(f"UDP接收器错误: {e}")
            pass  # 静默处理错误，避免命令行弹窗
    
    def manual_connect(self):
        """手动连接"""
        ip = self.manual_ip_var.get().strip()
        if not ip:
            messagebox.showwarning("提示", "请输入IP地址")
            return
        
        def try_connect():
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(3)
                sock.connect((ip, TRANSFER_PORT))
                
                msg = json.dumps({'type': 'ping'})
                data = msg.encode()
                sock.sendall(len(data).to_bytes(4, 'big'))
                sock.sendall(data)
                
                sock.settimeout(5)
                response = sock.recv(1024)
                sock.close()
                
                if response:
                    self.devices[ip] = {
                        'name': f'设备({ip})',
                        'alias': f'设备({ip})',
                        'last_seen': time.time(),
                        'first_seen': time.time()
                    }
                    self.update_device_list()
                    self.log_transfer(f"+ 手动连接设备: {ip}")
                    messagebox.showinfo("成功", f"已连接到: {ip}")
                
            except Exception as e:
                self.log_transfer(f"! 连接失败: {ip}")
                # 检查防火墙规则状态，提供更详细的错误提示
                has_firewall_rule = FirewallManager.check_firewall_rule_exists()
                is_admin = FirewallManager.is_admin()
                fw_service_ok, _ = FirewallManager.check_firewall_service()
                
                error_msg = f"无法连接到 {ip}\n\n"
                error_msg += "可能原因:\n"
                error_msg += "1. 对方设备未运行此程序\n"
                error_msg += "2. 双方不在同一WiFi/局域网内\n"
                
                if not fw_service_ok:
                    error_msg += "3. ⚠️ Windows 防火墙服务未运行\n\n"
                    error_msg += "建议: 点击【一键修复】按钮修复"
                elif not has_firewall_rule:
                    error_msg += "3. ⚠️ Windows 防火墙阻止了连接\n"
                    error_msg += "   (本机缺少防火墙规则)\n\n"
                    error_msg += "建议: 点击【一键修复】按钮添加防火墙规则"
                else:
                    error_msg += "3. 对方防火墙阻止了连接\n\n"
                    error_msg += "建议: 让对方点击【一键修复】按钮"
                
                if not is_admin:
                    error_msg += "\n\n注意: 一键修复需要管理员权限，"
                    error_msg += "请右键程序选择'以管理员身份运行'"
                
                messagebox.showerror("连接失败", error_msg)
        
        threading.Thread(target=try_connect, daemon=True).start()
    
    def cleanup_devices(self):
        """清理离线设备"""
        while self.running:
            now = time.time()
            removed = []
            for ip in list(self.devices.keys()):
                if now - self.devices[ip]['last_seen'] > DEVICE_TIMEOUT:
                    removed.append(ip)
                    del self.devices[ip]
            
            if removed:
                for ip in removed:
                    self.log_transfer(f"- 设备离线: {ip}")
                self.update_device_list()
            
            time.sleep(3)
    
    def update_device_list(self):
        """更新设备列表（防闪动优化版）"""
        # 防止过于频繁的更新
        current_time = time.time()
        if hasattr(self, '_last_update_time') and current_time - self._last_update_time < 0.5:
            return
        self._last_update_time = current_time
        
        def update():
            # 获取当前显示的设备
            current_items = {}
            for item in self.device_list.get_children():
                values = self.device_list.item(item)['values']
                if len(values) >= 2 and values[1] != "-":
                    current_items[values[1]] = item  # IP作为key
            
            # 过滤有效设备
            valid_devices = {}
            for ip, info in self.devices.items():
                # 跳过无效IP
                if not ip or ip == "127.0.0.1" or ip.startswith("127."):
                    continue
                # 跳过本机IP
                if ip == self.my_ip:
                    continue
                valid_devices[ip] = info
            
            # 更新或添加设备
            for ip, info in sorted(valid_devices.items()):
                name = info.get('alias', info.get('name', '未知'))
                # 计算在线时间
                elapsed = int(time.time() - info.get('first_seen', time.time()))
                if elapsed < 60:
                    status = f"{elapsed}s"
                else:
                    status = f"{elapsed//60}m"
                
                if ip in current_items:
                    # 更新现有设备（只更新状态，避免闪烁）
                    self.device_list.item(current_items[ip], values=(name, ip, status))
                    del current_items[ip]
                else:
                    # 添加新设备
                    self.device_list.insert('', 'end', values=(name, ip, status))
            
            # 移除离线设备
            for item in current_items.values():
                self.device_list.delete(item)
            
            # 显示空状态
            if not valid_devices and not self.device_list.get_children():
                self.device_list.insert('', 'end', values=("未发现设备", "-", "-"))
            elif not valid_devices:
                # 清除"未发现设备"的提示
                for item in self.device_list.get_children():
                    values = self.device_list.item(item)['values']
                    if len(values) > 0 and values[0] == "未发现设备":
                        self.device_list.delete(item)
        
        self.root.after(50, update)  # 延迟50ms执行，避免过于频繁
    
    def refresh_devices(self):
        """刷新设备列表"""
        self.devices.clear()
        self.update_device_list()
        self.log_transfer("刷新设备列表...")
    
    # ==================== 文件传输服务 ====================
    
    def transfer_listener(self):
        """监听传输请求"""
        try:
            self.transfer_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.transfer_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.transfer_sock.bind(('', TRANSFER_PORT))
            self.transfer_sock.listen(5)
            
            while self.running:
                try:
                    self.transfer_sock.settimeout(1)
                    conn, addr = self.transfer_sock.accept()
                    threading.Thread(target=self.handle_transfer, args=(conn, addr), daemon=True).start()
                except socket.timeout:
                    continue
        except Exception as e:
            # print(f"传输服务错误: {e}")
            pass  # 静默处理错误，避免命令行弹窗
    
    def handle_transfer(self, conn, addr):
        """处理传输"""
        try:
            conn.settimeout(30)
            header = conn.recv(4)
            if not header:
                conn.close()
                return
            
            msg_len = int.from_bytes(header, 'big')
            data = conn.recv(msg_len)
            msg = json.loads(data.decode())
            
            msg_type = msg.get('type')
            
            if msg_type == 'prepare':
                self.handle_file_transfer(conn, addr, msg)
            elif msg_type == 'text':
                self.handle_text(conn, addr, msg)
            elif msg_type == 'ping':
                conn.sendall(b'pong')
                conn.close()
            elif msg_type == 'download':
                self.handle_download_request(conn, addr, msg)
            else:
                conn.close()
        except Exception as e:
            try:
                conn.close()
            except:
                pass
    
    def handle_file_transfer(self, conn, addr, msg):
        """处理文件传输"""
        sender = msg.get('sender_name', '未知设备')
        files = msg.get('files', [])
        
        def ask():
            if not files:
                conn.sendall(b'NO')
                conn.close()
                return
            
            file_list = "\n".join([f"  • {f.get('name')}" for f in files[:5]])
            if len(files) > 5:
                file_list += f"\n  ... 还有 {len(files)-5} 个文件"
            
            result = messagebox.askyesno(
                "接收文件",
                f"来自: {sender}\n\n{file_list}\n\n是否接收?"
            )
            
            if result:
                conn.sendall(b'OK')
                self.receive_files(conn, files, sender)
            else:
                conn.sendall(b'NO')
                conn.close()
        
        self.root.after(0, ask)
    
    def receive_files(self, conn, files, sender):
        """接收文件"""
        try:
            for file_info in files:
                filename = file_info.get('name', 'unnamed')
                filesize = file_info.get('size', 0)
                
                filepath = os.path.join(self.receive_dir, filename)
                base, ext = os.path.splitext(filename)
                counter = 1
                while os.path.exists(filepath):
                    filepath = os.path.join(self.receive_dir, f"{base}_{counter}{ext}")
                    counter += 1
                
                received = 0
                with open(filepath, 'wb') as f:
                    while received < filesize:
                        chunk = conn.recv(min(8192, filesize - received))
                        if not chunk:
                            break
                        f.write(chunk)
                        received += len(chunk)
                
                self.log_transfer(f"✓ 接收文件: {os.path.basename(filepath)}")
            
            conn.sendall(b'DONE')
            conn.close()
            
            messagebox.showinfo("完成", f"文件已保存到:\n{self.receive_dir}")
            
        except Exception as e:
            self.log_transfer(f"! 接收错误: {e}")
            try:
                conn.close()
            except:
                pass
    
    def handle_text(self, conn, addr, msg):
        """处理文本消息"""
        sender = msg.get('sender_name', '未知设备')
        text = msg.get('text', '')
        
        conn.sendall(b'OK')
        conn.close()
        
        def show():
            dialog = tk.Toplevel(self.root)
            dialog.title(f"来自 {sender} 的消息")
            dialog.geometry("400x300")
            
            ttk.Label(dialog, text=f"来自: {sender}", font=('Microsoft YaHei', 10, 'bold')).pack(pady=10)
            
            text_widget = tk.Text(dialog, wrap=tk.WORD, padx=10, pady=10)
            text_widget.pack(fill="both", expand=True, padx=10, pady=5)
            text_widget.insert('1.0', text)
            text_widget.config(state='disabled')
            
            ttk.Button(dialog, text="关闭", command=dialog.destroy).pack(pady=10)
        
        self.root.after(0, show)
        self.log_transfer(f"✓ 接收文本来自 {sender}")
    
    def handle_download_request(self, conn, addr, msg):
        """处理下载请求"""
        try:
            filename = msg.get('filename', '')
            filepath = msg.get('path', '')
            
            # 验证文件是否存在
            if not filepath or not os.path.exists(filepath):
                conn.sendall(b'NOT_FOUND')
                conn.close()
                return
            
            # 发送文件
            filesize = os.path.getsize(filepath)
            sent = 0
            with open(filepath, 'rb') as f:
                while sent < filesize:
                    chunk = f.read(8192)
                    if not chunk:
                        break
                    conn.sendall(chunk)
                    sent += len(chunk)
            
            conn.close()
            self.log_transfer(f"📤 发送文件 {filename} 给 {addr[0]}")
        except Exception as e:
            self.log_transfer(f"! 发送文件失败: {e}")
            try:
                conn.close()
            except:
                pass
    
    # ==================== 发送功能 ====================
    
    def send_files(self):
        """发送文件"""
        files = filedialog.askopenfilenames(title="选择要发送的文件")
        if files:
            self.selected_files = list(files)
            self.show_send_dialog()
    
    def send_folder(self):
        """发送文件夹"""
        folder = filedialog.askdirectory(title="选择要发送的文件夹")
        if folder:
            files = []
            for root_dir, dirs, filenames in os.walk(folder):
                for filename in filenames:
                    files.append(os.path.join(root_dir, filename))
            self.selected_files = files
            self.show_send_dialog()
    
    def show_send_dialog(self):
        """显示发送对话框"""
        if not self.devices:
            messagebox.showwarning("提示", "未发现设备\n\n请确保双方在同一WiFi网络")
            return
        
        dialog = tk.Toplevel(self.root)
        dialog.title("选择接收设备")
        dialog.geometry("400x350")
        
        ttk.Label(dialog, text="选择接收设备:").pack(pady=10)
        
        tree = ttk.Treeview(dialog, columns=('name', 'ip'), show='headings', height=10)
        tree.heading('name', text='设备名称')
        tree.heading('ip', text='IP地址')
        tree.pack(fill="both", expand=True, padx=10, pady=5)
        
        # 过滤无效IP和本机IP
        valid_devices = [(ip, info) for ip, info in self.devices.items() 
                        if ip and ip != "127.0.0.1" and not ip.startswith("127.") and ip != self.my_ip]
        
        for ip, info in valid_devices:
            name = info.get('alias', info.get('name', '未知'))
            tree.insert('', 'end', values=(name, ip))
        
        def do_send():
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("提示", "请选择一个设备")
                return
            
            item = tree.item(sel[0])
            target_ip = item['values'][1]
            target_name = item['values'][0]
            
            dialog.destroy()
            threading.Thread(target=self.send_to_device, args=(self.selected_files, target_ip, target_name), daemon=True).start()
        
        ttk.Button(dialog, text="发送", command=do_send).pack(pady=10)
    
    def send_to_device(self, files, target_ip, target_name):
        """发送给指定设备"""
        try:
            file_list = []
            for filepath in files:
                file_list.append({
                    'name': os.path.basename(filepath),
                    'size': os.path.getsize(filepath),
                    'path': filepath
                })
            
            self.log_transfer(f"→ 发送给 {target_name}...")
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(10)
            sock.connect((target_ip, TRANSFER_PORT))
            
            prepare_msg = {
                'type': 'prepare',
                'sender_name': self.alias_var.get(),
                'files': [{'name': f['name'], 'size': f['size']} for f in file_list]
            }
            
            data = json.dumps(prepare_msg).encode()
            sock.sendall(len(data).to_bytes(4, 'big'))
            sock.sendall(data)
            
            sock.settimeout(60)
            response = sock.recv(2)
            
            if response == b'OK':
                for file_info in file_list:
                    with open(file_info['path'], 'rb') as f:
                        while True:
                            chunk = f.read(8192)
                            if not chunk:
                                break
                            sock.sendall(chunk)
                    self.log_transfer(f"✓ {file_info['name']}")
                
                sock.settimeout(10)
                sock.recv(4)
                messagebox.showinfo("完成", f"已发送给 {target_name}")
            elif response == b'NO':
                messagebox.showinfo("被拒绝", f"{target_name} 拒绝了传输")
            
            sock.close()
            
        except Exception as e:
            self.log_transfer(f"! 发送失败: {e}")
            messagebox.showerror("错误", f"发送失败:\n{e}")
    
    def send_text(self):
        """发送文本"""
        if not self.devices:
            messagebox.showwarning("提示", "未发现设备")
            return
        
        dialog = tk.Toplevel(self.root)
        dialog.title("发送文本消息")
        dialog.geometry("400x350")
        
        tree = ttk.Treeview(dialog, columns=('name', 'ip'), show='headings', height=5)
        tree.heading('name', text='设备名称')
        tree.heading('ip', text='IP地址')
        tree.pack(fill="x", padx=10, pady=5)
        
        # 过滤无效IP和本机IP
        valid_devices = [(ip, info) for ip, info in self.devices.items() 
                        if ip and ip != "127.0.0.1" and not ip.startswith("127.") and ip != self.my_ip]
        
        for ip, info in valid_devices:
            name = info.get('alias', info.get('name', '未知'))
            tree.insert('', 'end', values=(name, ip))
        
        text_box = tk.Text(dialog, wrap=tk.WORD, height=8)
        text_box.pack(fill="both", expand=True, padx=10, pady=5)
        
        def do_send():
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("提示", "请选择设备")
                return
            
            text = text_box.get('1.0', 'end-1c')
            if not text.strip():
                messagebox.showwarning("提示", "请输入消息")
                return
            
            item = tree.item(sel[0])
            target_ip = item['values'][1]
            target_name = item['values'][0]
            
            dialog.destroy()
            
            def send():
                try:
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    sock.settimeout(10)
                    sock.connect((target_ip, TRANSFER_PORT))
                    
                    msg = {'type': 'text', 'sender_name': self.alias_var.get(), 'text': text}
                    data = json.dumps(msg).encode()
                    sock.sendall(len(data).to_bytes(4, 'big'))
                    sock.sendall(data)
                    
                    sock.settimeout(5)
                    sock.recv(2)
                    sock.close()
                    
                    messagebox.showinfo("完成", "消息已发送")
                except Exception as e:
                    messagebox.showerror("错误", f"发送失败:\n{e}")
            
            threading.Thread(target=send, daemon=True).start()
        
        ttk.Button(dialog, text="发送", command=do_send).pack(pady=10)
    
    def send_to_selected(self):
        """发送给选中的设备"""
        sel = self.device_list.selection()
        if not sel:
            messagebox.showwarning("提示", "请先选择一个设备")
            return
        
        files = filedialog.askopenfilenames(title="选择文件")
        if files:
            item = self.device_list.item(sel[0])
            target_ip = item['values'][1]
            target_name = item['values'][0]
            threading.Thread(target=self.send_to_device, args=(list(files), target_ip, target_name), daemon=True).start()
    
    # ==================== 链接分享服务 ====================
    
    def link_share_listener(self):
        """链接分享服务监听"""
        try:
            self.link_share_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.link_share_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.link_share_sock.bind(('', LINK_SHARE_PORT))
            self.link_share_sock.listen(5)
            
            while self.running:
                try:
                    self.link_share_sock.settimeout(1)
                    conn, addr = self.link_share_sock.accept()
                    threading.Thread(target=self.handle_link_request, args=(conn, addr), daemon=True).start()
                except socket.timeout:
                    continue
        except Exception as e:
            # print(f"链接分享服务错误: {e}")
            pass  # 静默处理错误，避免命令行弹窗
    
    def handle_link_request(self, conn, addr):
        """处理链接分享请求"""
        try:
            conn.settimeout(10)
            header = conn.recv(4)
            if not header:
                conn.close()
                return
            
            msg_len = int.from_bytes(header, 'big')
            data = conn.recv(msg_len)
            msg = json.loads(data.decode())
            
            if msg.get('type') == 'get_share':
                code = msg.get('code', '')
                if code == self.share_code and self.share_files_data:
                    response = {
                        'status': 'ok',
                        'files': self.share_files_data,
                        'sender': self.alias_var.get()
                    }
                    data = json.dumps(response).encode()
                    conn.sendall(len(data).to_bytes(4, 'big'))
                    conn.sendall(data)
                else:
                    conn.sendall(len(b'{"status":"not_found"}').to_bytes(4, 'big'))
                    conn.sendall(b'{"status":"not_found"}')
            
            conn.close()
        except:
            try:
                conn.close()
            except:
                pass
    
    def generate_share_code(self):
        """生成分享码 - 改进版：显示简略文件列表"""
        files = filedialog.askopenfilenames(title="选择要分享的文件")
        if not files:
            return
        
        # 生成6位分享码
        self.share_code = ''.join([str(random.randint(0, 9)) for _ in range(6)])
        
        # 准备文件信息
        self.share_files_data = []
        total_size = 0
        for filepath in files:
            file_size = os.path.getsize(filepath)
            self.share_files_data.append({
                'name': os.path.basename(filepath),
                'size': file_size,
                'path': filepath
            })
            total_size += file_size
        
        # 显示分享码
        self.share_code_var.set(self.share_code)
        self.share_code_frame.grid()
        
        # 显示简略文件列表
        self.share_files_list_frame.grid()
        self.share_files_list_text.config(state='normal')
        self.share_files_list_text.delete('1.0', tk.END)
        
        # 显示前5个文件
        display_files = self.share_files_data[:5]
        for i, file_info in enumerate(display_files):
            size_str = self._format_size(file_info['size'])
            self.share_files_list_text.insert(tk.END, f"  • {file_info['name']} ({size_str})\n")
        
        if len(self.share_files_data) > 5:
            self.share_files_list_text.insert(tk.END, f"  ... 还有 {len(self.share_files_data) - 5} 个文件\n")
        
        self.share_files_list_text.config(state='disabled')
        
        # 更新文件统计
        self.share_files_count_label.config(
            text=f"共 {len(self.share_files_data)} 个文件，总计 {self._format_size(total_size)}"
        )
        
        self.log_transfer(f"分享码: {self.share_code} ({len(files)}个文件)")
        messagebox.showinfo("分享码已生成", 
            f"您的分享码: {self.share_code}\n\n"
            f"请将这个6位数字告诉对方，对方输入即可下载")
    
    def share_text_code(self):
        """直接发送文本给选定设备"""
        if not self.devices:
            messagebox.showwarning("提示", "未发现设备\n\n请确保双方在同一WiFi网络")
            return
        
        dialog = tk.Toplevel(self.root)
        dialog.title("发送文本消息")
        dialog.geometry("400x350")
        
        # 设备列表
        ttk.Label(dialog, text="选择接收设备:").pack(pady=5)
        tree = ttk.Treeview(dialog, columns=('name', 'ip'), show='headings', height=5)
        tree.heading('name', text='设备名称')
        tree.heading('ip', text='IP地址')
        tree.pack(fill="x", padx=10, pady=5)
        
        # 过滤无效IP和本机IP
        valid_devices = [(ip, info) for ip, info in self.devices.items() 
                        if ip and ip != "127.0.0.1" and not ip.startswith("127.") and ip != self.my_ip]
        
        for ip, info in valid_devices:
            name = info.get('alias', info.get('name', '未知'))
            tree.insert('', 'end', values=(name, ip))
        
        # 文本输入框
        ttk.Label(dialog, text="输入要发送的文本:").pack(pady=5)
        text_box = tk.Text(dialog, wrap=tk.WORD, height=8)
        text_box.pack(fill="both", expand=True, padx=10, pady=5)
        
        def do_send():
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("提示", "请选择一个设备")
                return
            
            text = text_box.get('1.0', 'end-1c')
            if not text.strip():
                messagebox.showwarning("提示", "请输入消息")
                return
            
            item = tree.item(sel[0])
            target_ip = item['values'][1]
            target_name = item['values'][0]
            
            dialog.destroy()
            
            def send():
                try:
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    sock.settimeout(10)
                    sock.connect((target_ip, TRANSFER_PORT))
                    
                    msg = {'type': 'text', 'sender_name': self.alias_var.get(), 'text': text}
                    data = json.dumps(msg).encode()
                    sock.sendall(len(data).to_bytes(4, 'big'))
                    sock.sendall(data)
                    
                    sock.settimeout(5)
                    sock.recv(2)
                    sock.close()
                    
                    self.log_transfer(f"✓ 文本已发送给 {target_name}")
                    messagebox.showinfo("完成", f"消息已发送给 {target_name}")
                except Exception as e:
                    self.log_transfer(f"! 发送失败: {e}")
                    messagebox.showerror("错误", f"发送失败:\n{e}")
            
            threading.Thread(target=send, daemon=True).start()
        
        ttk.Button(dialog, text="发送", command=do_send).pack(pady=10)
    
    def copy_share_code(self):
        """复制分享码"""
        self.root.clipboard_clear()
        self.root.clipboard_append(self.share_code_var.get())
        messagebox.showinfo("提示", "分享码已复制")
    
    def cancel_share(self):
        """取消分享"""
        if not self.share_code:
            messagebox.showinfo("提示", "当前没有正在进行的分享")
            return
        
        if messagebox.askyesno("确认", f"确定要取消分享码 {self.share_code} 吗？\n取消后其他人将无法通过此分享码获取文件。"):
            # 清空分享数据
            self.share_code = None
            self.share_files_data = []
            
            # 隐藏分享码显示区域
            self.share_code_frame.grid_remove()
            self.share_files_list_frame.grid_remove()
            
            # 重置分享码变量
            self.share_code_var.set("")
            
            self.log_transfer("分享已取消")
            messagebox.showinfo("提示", "分享已取消")
    
    def receive_by_code(self):
        """通过分享码接收 - 改进版：在界面内显示进度和结果"""
        code = self.recv_code_var.get().strip()
        if len(code) != 6 or not code.isdigit():
            messagebox.showwarning("提示", "请输入6位数字分享码")
            return
        
        # 重置并显示搜索进度区域
        self.clear_recv_result()
        self.recv_progress_frame.grid()
        self.recv_progress_var.set(0)
        self.recv_progress_label.config(text="0%")
        self.recv_progress_status.config(text="正在扫描网络...")
        
        # 在后台线程中执行扫描
        threading.Thread(target=self._receive_by_code_worker, args=(code,), daemon=True).start()
    
    def _receive_by_code_worker(self, code):
        """通过分享码接收的后台工作线程 - 在已发现设备中搜索"""
        self.log_transfer(f"正在在已发现设备中查找分享码: {code}...")
        
        found = False
        share_info = None
        sender_ip = None
        
        # 记录每个设备的错误信息
        device_errors = {}
        error_stats = {
            'connection_refused': 0,  # 连接被拒绝
            'timeout': 0,              # 连接超时
            'not_found': 0,            # 分享码不存在
            'other': 0                 # 其他错误
        }
        
        # 获取已发现的设备IP列表
        device_ips = list(self.devices.keys())
        total_devices = len(device_ips)
        
        # 如果没有发现设备，也尝试本机IP（用于测试）
        if total_devices == 0:
            self.root.after(0, lambda: self.recv_progress_status.config(
                text="未发现设备，请先扫描网络或等待设备上线", foreground="orange"))
            time.sleep(1)
        
        checked_count = 0
        
        # 在已发现的设备中搜索
        for ip in device_ips:
            if not self.running:
                return
            
            checked_count += 1
            # 更新进度条
            progress = (checked_count / total_devices) * 100 if total_devices > 0 else 0
            device_name = self.devices.get(ip, {}).get('alias', ip)
            self.root.after(0, lambda p=progress, n=device_name: self._update_recv_progress(p, n))
            
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(2)
                sock.connect((ip, LINK_SHARE_PORT))
                
                msg = {'type': 'get_share', 'code': code}
                data = json.dumps(msg).encode()
                sock.sendall(len(data).to_bytes(4, 'big'))
                sock.sendall(data)
                
                sock.settimeout(5)
                header = sock.recv(4)
                if header:
                    msg_len = int.from_bytes(header, 'big')
                    response = json.loads(sock.recv(msg_len).decode())
                    
                    if response.get('status') == 'ok':
                        found = True
                        share_info = response
                        sender_ip = ip
                        sock.close()
                        break
                    else:
                        # 分享码不存在
                        device_errors[ip] = '分享码不存在'
                        error_stats['not_found'] += 1
                else:
                    device_errors[ip] = '无响应'
                    error_stats['other'] += 1
                
                sock.close()
            except socket.timeout:
                device_errors[ip] = '连接超时'
                error_stats['timeout'] += 1
            except ConnectionRefusedError:
                device_errors[ip] = '连接被拒绝（对方未开启分享服务）'
                error_stats['connection_refused'] += 1
            except Exception as e:
                error_msg = str(e)
                if 'refused' in error_msg.lower():
                    device_errors[ip] = '连接被拒绝（对方未开启分享服务）'
                    error_stats['connection_refused'] += 1
                elif 'timeout' in error_msg.lower():
                    device_errors[ip] = '连接超时'
                    error_stats['timeout'] += 1
                else:
                    device_errors[ip] = f'连接错误: {error_msg}'
                    error_stats['other'] += 1
        
        # 在主线程中更新UI显示结果
        self.root.after(0, lambda: self._show_recv_result(found, share_info, sender_ip, code, 
                                                          device_errors, error_stats, total_devices))
    
    def _update_progress(self, progress, current_ip=None):
        """更新进度条（旧版弹窗用）"""
        if hasattr(self, 'progress_var') and self.progress_var:
            self.progress_var.set(progress)
            if hasattr(self, 'progress_label') and self.progress_label:
                self.progress_label.config(text=f"{int(progress)}%")
            if hasattr(self, 'progress_status') and self.progress_status and current_ip:
                self.progress_status.config(text=f"正在扫描: {current_ip}")
    
    def _close_progress(self):
        """关闭进度条窗口（旧版弹窗用）"""
        if hasattr(self, 'progress_dialog') and self.progress_dialog:
            try:
                self.progress_dialog.destroy()
            except:
                pass
            self.progress_dialog = None
    
    def _analyze_share_code_error(self, code, device_errors, error_stats, total_devices):
        """分析分享码搜索失败的详细原因"""
        analysis = []
        analysis.append("=" * 50)
        analysis.append("🔍 分享码搜索失败分析报告")
        analysis.append("=" * 50)
        analysis.append("")
        analysis.append(f"分享码: {code}")
        analysis.append(f"搜索设备数: {total_devices}")
        analysis.append("")
        
        # 统计信息
        if error_stats:
            analysis.append("📊 错误统计:")
            total_errors = sum(error_stats.values())
            
            if error_stats.get('connection_refused', 0) > 0:
                analysis.append(f"  • 连接被拒绝: {error_stats['connection_refused']} 台设备")
                analysis.append("    → 对方可能未开启分享服务或防火墙阻止")
            
            if error_stats.get('timeout', 0) > 0:
                analysis.append(f"  • 连接超时: {error_stats['timeout']} 台设备")
                analysis.append("    → 网络延迟高或设备离线")
            
            if error_stats.get('not_found', 0) > 0:
                analysis.append(f"  • 分享码不存在: {error_stats['not_found']} 台设备")
                analysis.append("    → 分享码已过期或被取消")
            
            if error_stats.get('other', 0) > 0:
                analysis.append(f"  • 其他错误: {error_stats['other']} 台设备")
            
            analysis.append("")
        
        # 具体问题分析
        if total_devices == 0:
            analysis.append("🔴 严重问题: 未发现任何设备")
            analysis.append("")
            analysis.append("可能原因:")
            analysis.append("  1. 双方不在同一WiFi/局域网")
            analysis.append("  2. 对方程序未启动")
            analysis.append("  3. 网络交换机/路由器阻止广播")
            analysis.append("")
            analysis.append("建议操作:")
            analysis.append("  • 确认双方连接到同一个WiFi")
            analysis.append("  • 在'快速传输'页面等待设备出现")
            analysis.append("  • 尝试手动输入对方IP连接")
        
        elif error_stats.get('connection_refused', 0) == total_devices:
            analysis.append("🔴 可能原因: 防火墙阻止连接")
            analysis.append("")
            analysis.append("所有设备都拒绝连接，可能是:")
            analysis.append("  1. 本机防火墙阻止出站连接")
            analysis.append("  2. 对方防火墙阻止入站连接")
            analysis.append("  3. 对方未开启链接分享服务")
            analysis.append("")
            analysis.append("建议操作:")
            analysis.append("  • 点击'一键修复网络'按钮")
            analysis.append("  • 检查Windows防火墙设置")
            analysis.append("  • 让对方检查程序是否正常运行")
        
        elif error_stats.get('not_found', 0) > 0 and error_stats.get('not_found', 0) >= total_devices / 2:
            analysis.append("🟡 可能原因: 分享码错误或已过期")
            analysis.append("")
            analysis.append("多数设备响应但分享码不存在:")
            analysis.append("  1. 分享码输入错误")
            analysis.append("  2. 分享码已过期或被取消")
            analysis.append("  3. 对方已关闭分享")
            analysis.append("")
            analysis.append("建议操作:")
            analysis.append("  • 核对分享的6位数字是否正确")
            analysis.append("  • 让对方重新生成分享码")
            analysis.append("  • 确认对方仍处于分享状态")
        
        else:
            analysis.append("🟡 混合错误，可能原因:")
            analysis.append("")
            
            # 根据主要错误类型给出建议
            max_error = max(error_stats, key=error_stats.get) if error_stats else 'other'
            
            if max_error == 'timeout':
                analysis.append("主要问题: 网络连接超时")
                analysis.append("  • 网络不稳定或延迟过高")
                analysis.append("  • 设备响应缓慢")
                analysis.append("")
                analysis.append("建议操作:")
                analysis.append("  • 检查网络连接稳定性")
                analysis.append("  • 靠近WiFi路由器")
            
            elif max_error == 'connection_refused':
                analysis.append("主要问题: 连接被拒绝")
                analysis.append("  • 对方防火墙阻止连接")
                analysis.append("  • 对方程序服务未正常启动")
                analysis.append("")
                analysis.append("建议操作:")
                analysis.append("  • 点击'一键修复网络'")
                analysis.append("  • 让对方重启程序")
            
            else:
                analysis.append("  • 网络环境复杂，存在多种问题")
                analysis.append("  • 建议逐一排查上述可能原因")
        
        # 详细设备错误列表（如果设备不多）
        if device_errors and len(device_errors) <= 5 and total_devices > 0:
            analysis.append("")
            analysis.append("📋 各设备详细状态:")
            for ip, error in device_errors.items():
                device_name = self.devices.get(ip, {}).get('alias', ip)
                analysis.append(f"  • {device_name} ({ip}): {error}")
        
        analysis.append("")
        analysis.append("=" * 50)
        analysis.append("💡 通用排查步骤:")
        analysis.append("  1. 确认分享码正确无误")
        analysis.append("  2. 确认双方在同一WiFi网络")
        analysis.append("  3. 点击'一键修复网络'检查防火墙")
        analysis.append("  4. 尝试手动输入对方IP连接")
        analysis.append("  5. 重启双方程序后重试")
        analysis.append("=" * 50)
        
        return "\n".join(analysis)
    
    def _update_recv_progress(self, progress, device_name=None):
        """更新接收进度条（界面内显示，防闪动优化）"""
        # 限制更新频率
        current_time = time.time()
        if hasattr(self, '_last_recv_progress_update') and current_time - self._last_recv_progress_update < 0.3:
            return
        self._last_recv_progress_update = current_time
        
        self.recv_progress_var.set(progress)
        self.recv_progress_label.config(text=f"{int(progress)}%")
        if device_name:
            self.recv_progress_status.config(text=f"正在搜索: {device_name}")
    
    def _show_recv_result(self, found, share_info, sender_ip, code, 
                          device_errors=None, error_stats=None, total_devices=0):
        """在界面内显示搜索结果 - 增强版，显示具体错误分析"""
        # 隐藏搜索进度条
        self.recv_progress_frame.grid_remove()
        
        if not found or not share_info:
            # 构建详细的错误分析
            error_analysis = self._analyze_share_code_error(code, device_errors, error_stats, total_devices)
            
            # 创建详细错误对话框
            dialog = tk.Toplevel(self.root)
            dialog.title(f"未找到分享码: {code}")
            dialog.geometry("550x450")
            dialog.transient(self.root)
            
            # 标题
            ttk.Label(dialog, text="❌ 未找到分享码", 
                     font=('Microsoft YaHei', 14, 'bold'), foreground='red').pack(pady=10)
            
            # 错误分析文本框
            text = scrolledtext.ScrolledText(dialog, wrap=tk.WORD, padx=10, pady=10, height=15)
            text.pack(fill="both", expand=True, padx=15, pady=5)
            text.insert('1.0', error_analysis)
            text.config(state='disabled')
            
            # 按钮区域
            btn_frame = ttk.Frame(dialog)
            btn_frame.pack(pady=10)
            
            ttk.Button(btn_frame, text="🔧 一键修复网络", 
                      command=lambda: [dialog.destroy(), self.one_click_network_fix()]).pack(side="left", padx=5)
            ttk.Button(btn_frame, text="关闭", command=dialog.destroy).pack(side="left", padx=5)
            
            return
        
        files = share_info.get('files', [])
        sender = share_info.get('sender', '未知')
        
        # 检查是否为文本分享
        if files and files[0].get('type') == 'text':
            self.show_received_text(sender, files[0].get('content', ''))
            return
        
        # 保存当前分享信息
        self.current_share_files = files
        self.current_share_sender = sender
        self.current_share_sender_ip = sender_ip
        
        # 显示结果区域
        self.recv_result_frame.grid()
        sender_name = self.devices.get(sender_ip, {}).get('alias', sender)
        self.recv_sender_label.config(text=f"来自: {sender_name} ({sender_ip})")
        
        # 清空并填充文件列表
        for item in self.recv_files_tree.get_children():
            self.recv_files_tree.delete(item)
        
        total_size = 0
        for idx, file_info in enumerate(files):
            filename = file_info.get('name', '未知')
            filesize = file_info.get('size', 0)
            total_size += filesize
            size_str = self._format_size(filesize)
            self.recv_files_tree.insert('', 'end', iid=str(idx), values=(filename, size_str, '等待'))
        
        # 更新文件信息
        self.recv_files_info_label.config(text=f"共 {len(files)} 个文件，总计 {self._format_size(total_size)}")
        
        # 重置下载进度
        self.download_progress_frame.grid_remove()
        self.download_progress_var.set(0)
        self.download_progress_label.config(text="0%")
        self.download_status_label.config(text="等待下载...")
        
        self.log_transfer(f"✓ 找到分享: {sender_name} ({len(files)}个文件)")
    
    def clear_recv_result(self):
        """清空接收结果区域"""
        self.recv_result_frame.grid_remove()
        self.current_share_files = []
        self.current_share_sender = ""
        self.current_share_sender_ip = ""
        for item in self.recv_files_tree.get_children():
            self.recv_files_tree.delete(item)
        self.download_progress_frame.grid_remove()
    
    def show_share_files_dialog(self, sender, files, sender_ip):
        """显示分享的文件列表对话框"""
        if not files:
            messagebox.showinfo("提示", "分享内容为空")
            return
        
        # 检查是否为文本分享
        if files[0].get('type') == 'text':
            self.show_received_text(sender, files[0].get('content', ''))
            return
        
        # 创建文件列表对话框
        dialog = tk.Toplevel(self.root)
        dialog.title(f"来自 {sender} 的分享")
        dialog.geometry("500x400")
        dialog.transient(self.root)
        
        ttk.Label(dialog, text=f"来自: {sender}", font=('Microsoft YaHei', 12, 'bold')).pack(pady=10)
        ttk.Label(dialog, text=f"共 {len(files)} 个文件", foreground="gray").pack(pady=5)
        
        # 文件列表
        file_frame = ttk.Frame(dialog)
        file_frame.pack(fill="both", expand=True, padx=20, pady=10)
        file_frame.columnconfigure(0, weight=1)
        file_frame.rowconfigure(0, weight=1)
        
        # 创建Treeview
        tree = ttk.Treeview(file_frame, columns=('name', 'size'), show='headings', height=10)
        tree.heading('name', text='文件名')
        tree.heading('size', text='大小')
        tree.column('name', width=350)
        tree.column('size', width=100)
        tree.grid(row=0, column=0, sticky="nsew")
        
        scrollbar = ttk.Scrollbar(file_frame, orient="vertical", command=tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        tree.config(yscrollcommand=scrollbar.set)
        
        # 添加文件到列表
        total_size = 0
        for file_info in files:
            filename = file_info.get('name', '未知')
            filesize = file_info.get('size', 0)
            total_size += filesize
            size_str = self._format_size(filesize)
            tree.insert('', 'end', values=(filename, size_str))
        
        ttk.Label(dialog, text=f"总大小: {self._format_size(total_size)}", font=('Microsoft YaHei', 9)).pack(pady=5)
        
        # 按钮区域
        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(pady=15)
        
        def download_all():
            dialog.destroy()
            self.download_shared_files(sender, files, sender_ip)
        
        ttk.Button(btn_frame, text="📥 下载全部", command=download_all).pack(side="left", padx=10)
        ttk.Button(btn_frame, text="❌ 取消", command=dialog.destroy).pack(side="left", padx=10)
    
    def _format_size(self, size_bytes):
        """格式化文件大小"""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"
    
    def get_network_ips(self):
        """获取网段内所有IP"""
        ip_parts = self.my_ip.split('.')
        ips = []
        for i in range(1, 255):
            ips.append(f"{ip_parts[0]}.{ip_parts[1]}.{ip_parts[2]}.{i}")
        return ips
    
    def show_received_text(self, sender, text):
        """显示接收的文本"""
        dialog = tk.Toplevel(self.root)
        dialog.title(f"来自 {sender} 的文本")
        dialog.geometry("400x300")
        
        ttk.Label(dialog, text=f"来自: {sender}", font=('Microsoft YaHei', 10, 'bold')).pack(pady=10)
        
        text_widget = tk.Text(dialog, wrap=tk.WORD, padx=10, pady=10)
        text_widget.pack(fill="both", expand=True, padx=10, pady=5)
        text_widget.insert('1.0', text)
        text_widget.config(state='disabled')
        
        ttk.Button(dialog, text="复制文本", 
                  command=lambda: [self.root.clipboard_clear(), 
                                  self.root.clipboard_append(text),
                                  messagebox.showinfo("提示", "已复制")]).pack(side="left", padx=10, pady=10)
        ttk.Button(dialog, text="关闭", command=dialog.destroy).pack(side="right", padx=10, pady=10)
        
        self.log_transfer(f"✓ 接收文本来自 {sender}")
    
    def download_shared_files(self, sender, files, sender_ip):
        """下载分享的文件（旧版弹窗用）"""
        # 选择保存目录
        save_dir = filedialog.askdirectory(title="选择保存位置", initialdir=self.receive_dir)
        if not save_dir:
            return
        
        def download():
            downloaded = 0
            for file_info in files:
                try:
                    filename = file_info.get('name', 'unnamed')
                    filesize = file_info.get('size', 0)
                    filepath = file_info.get('path', '')
                    
                    # 连接发送方下载
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    sock.settimeout(10)
                    sock.connect((sender_ip, TRANSFER_PORT))
                    
                    # 发送下载请求
                    msg = {'type': 'download', 'filename': filename, 'path': filepath}
                    data = json.dumps(msg).encode()
                    sock.sendall(len(data).to_bytes(4, 'big'))
                    sock.sendall(data)
                    
                    # 接收文件
                    save_path = os.path.join(save_dir, filename)
                    base, ext = os.path.splitext(filename)
                    counter = 1
                    while os.path.exists(save_path):
                        save_path = os.path.join(save_dir, f"{base}_{counter}{ext}")
                        counter += 1
                    
                    received = 0
                    with open(save_path, 'wb') as f:
                        while received < filesize:
                            chunk = sock.recv(min(8192, filesize - received))
                            if not chunk:
                                break
                            f.write(chunk)
                            received += len(chunk)
                    
                    sock.close()
                    downloaded += 1
                    self.log_transfer(f"✓ {filename}")
                    
                except Exception as e:
                    self.log_transfer(f"! 下载失败: {e}")
            
            self.root.after(0, lambda: messagebox.showinfo("完成", 
                f"已下载 {downloaded}/{len(files)} 个文件\n保存到: {save_dir}"))
        
        threading.Thread(target=download, daemon=True).start()
    
    def download_shared_files_embedded(self):
        """下载分享的文件 - 改进版：在界面内显示进度"""
        if not self.current_share_files or not self.current_share_sender_ip:
            messagebox.showwarning("提示", "没有可下载的文件")
            return
        
        # 选择保存目录
        save_dir = filedialog.askdirectory(title="选择保存位置", initialdir=self.receive_dir)
        if not save_dir:
            return
        
        # 显示下载进度区域
        self.download_progress_frame.grid()
        self.download_progress_var.set(0)
        self.download_progress_label.config(text="0%")
        self.download_status_label.config(text="准备下载...")
        
        files = self.current_share_files
        sender_ip = self.current_share_sender_ip
        total_files = len(files)
        total_size = sum(f.get('size', 0) for f in files)
        
        def download():
            downloaded_count = 0
            downloaded_size = 0
            
            for file_info in files:
                try:
                    filename = file_info.get('name', 'unnamed')
                    filesize = file_info.get('size', 0)
                    filepath = file_info.get('path', '')
                    
                    # 更新状态
                    self.root.after(0, lambda f=filename: self.download_status_label.config(
                        text=f"正在下载: {f}..."
                    ))
                    
                    # 连接发送方下载
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    sock.settimeout(10)
                    sock.connect((sender_ip, TRANSFER_PORT))
                    
                    # 发送下载请求
                    msg = {'type': 'download', 'filename': filename, 'path': filepath}
                    data = json.dumps(msg).encode()
                    sock.sendall(len(data).to_bytes(4, 'big'))
                    sock.sendall(data)
                    
                    # 接收文件
                    save_path = os.path.join(save_dir, filename)
                    base, ext = os.path.splitext(filename)
                    counter = 1
                    while os.path.exists(save_path):
                        save_path = os.path.join(save_dir, f"{base}_{counter}{ext}")
                        counter += 1
                    
                    received = 0
                    with open(save_path, 'wb') as f:
                        while received < filesize:
                            chunk = sock.recv(min(8192, filesize - received))
                            if not chunk:
                                break
                            f.write(chunk)
                            received += len(chunk)
                            
                            # 更新进度（减少频率，避免闪动）
                            if received % 81920 == 0:  # 每10个chunk更新一次
                                current_total = downloaded_size + received
                                progress = (current_total / total_size) * 100 if total_size > 0 else 0
                                self.root.after(0, lambda p=progress: self._update_download_progress(p))
                    
                    sock.close()
                    downloaded_count += 1
                    downloaded_size += filesize
                    self.log_transfer(f"✓ {filename}")
                    
                except Exception as e:
                    self.log_transfer(f"! 下载失败: {e}")
            
            # 下载完成
            self.root.after(0, lambda: self._download_complete(downloaded_count, total_files, save_dir))
        
        threading.Thread(target=download, daemon=True).start()
    
    def _update_download_progress(self, progress):
        """更新下载进度（防闪动优化）"""
        # 限制更新频率
        current_time = time.time()
        if hasattr(self, '_last_download_progress_update') and current_time - self._last_download_progress_update < 0.2:
            return
        self._last_download_progress_update = current_time
        
        self.download_progress_var.set(progress)
        self.download_progress_label.config(text=f"{int(progress)}%")
    
    def _download_complete(self, downloaded, total, save_dir):
        """下载完成处理"""
        self.download_progress_var.set(100)
        self.download_progress_label.config(text="100%")
        self.download_status_label.config(text=f"下载完成 ({downloaded}/{total})")
        messagebox.showinfo("完成", 
            f"已下载 {downloaded}/{total} 个文件\n保存到: {save_dir}")
    
    def download_selected_file(self):
        """下载选中的单个文件"""
        selection = self.recv_files_tree.selection()
        if not selection:
            messagebox.showwarning("提示", "请先选择要下载的文件")
            return
        
        idx = int(selection[0])
        if idx < 0 or idx >= len(self.current_share_files):
            messagebox.showwarning("提示", "选择的文件无效")
            return
        
        file_info = self.current_share_files[idx]
        
        # 选择保存目录
        save_dir = filedialog.askdirectory(title="选择保存位置", initialdir=self.receive_dir)
        if not save_dir:
            return
        
        # 显示下载进度区域
        self.download_progress_frame.grid()
        self.download_progress_var.set(0)
        self.download_progress_label.config(text="0%")
        self.download_status_label.config(text="准备下载...")
        
        sender_ip = self.current_share_sender_ip
        
        def download():
            try:
                filename = file_info.get('name', 'unnamed')
                filesize = file_info.get('size', 0)
                filepath = file_info.get('path', '')
                
                # 更新状态
                self.root.after(0, lambda: [
                    self.download_status_label.config(text=f"正在下载: {filename}..."),
                    self.recv_files_tree.set(str(idx), 'status', '下载中')
                ])
                
                # 连接发送方下载
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(10)
                sock.connect((sender_ip, TRANSFER_PORT))
                
                # 发送下载请求
                msg = {'type': 'download', 'filename': filename, 'path': filepath}
                data = json.dumps(msg).encode()
                sock.sendall(len(data).to_bytes(4, 'big'))
                sock.sendall(data)
                
                # 接收文件
                save_path = os.path.join(save_dir, filename)
                base, ext = os.path.splitext(filename)
                counter = 1
                while os.path.exists(save_path):
                    save_path = os.path.join(save_dir, f"{base}_{counter}{ext}")
                    counter += 1
                
                received = 0
                with open(save_path, 'wb') as f:
                    while received < filesize:
                        chunk = sock.recv(min(8192, filesize - received))
                        if not chunk:
                            break
                        f.write(chunk)
                        received += len(chunk)
                        
                        # 更新进度（减少频率，避免闪动）
                        if received % 81920 == 0:  # 每10个chunk更新一次
                            progress = (received / filesize) * 100 if filesize > 0 else 0
                            self.root.after(0, lambda p=progress: self._update_download_progress(p))
                
                sock.close()
                
                # 更新文件列表状态
                self.root.after(0, lambda: [
                    self.recv_files_tree.set(str(idx), 'status', '✓完成'),
                    self.download_status_label.config(text=f"下载完成: {filename}")
                ])
                
                self.log_transfer(f"✓ {filename}")
                
                self.root.after(0, lambda: messagebox.showinfo("完成", 
                    f"文件已下载\n保存到: {save_path}"))
                
            except Exception as e:
                self.log_transfer(f"! 下载失败: {e}")
                self.root.after(0, lambda: [
                    self.recv_files_tree.set(str(idx), 'status', '✗失败'),
                    self.download_status_label.config(text=f"下载失败: {e}")
                ])
                messagebox.showerror("错误", f"下载失败:\n{e}")
        
        threading.Thread(target=download, daemon=True).start()
    
    # ==================== 工具函数 ====================
    
    def get_all_local_ips(self):
        """获取所有本地IP地址列表"""
        ips = []
        try:
            hostname = socket.gethostname()
            addr_info = socket.getaddrinfo(hostname, None)
            for info in addr_info:
                ip = info[4][0]
                if isinstance(ip, str) and ':' not in ip and not ip.startswith('127.') and not ip.startswith('169.254.'):
                    if ip not in ips:
                        ips.append(ip)
        except:
            pass
        
        # 如果上述方法失败，尝试通过接口获取
        if not ips:
            try:
                import netifaces
                interfaces = netifaces.interfaces()
                for interface in interfaces:
                    if interface != 'lo':
                        addrs = netifaces.ifaddresses(interface)
                        if netifaces.AF_INET in addrs:
                            for addr in addrs[netifaces.AF_INET]:
                                ip = addr['addr']
                                if isinstance(ip, str) and not ip.startswith('127.') and not ip.startswith('169.254.'):
                                    if ip not in ips:
                                        ips.append(ip)
            except ImportError:
                pass
            except:
                pass
        
        return ips
    
    def get_local_ip(self):
        """获取本地IP - 优先获取物理网卡IP，过滤虚拟机网卡"""
        import subprocess
        import re
        
        # 虚拟机网卡关键词
        vm_keywords = ['vmware', 'virtual', 'vbox', 'hyper-v', 'vmnet', 
                       'virtualbox', 'docker', 'wsl', 'loopback', 'pseudo']
        
        # 方法1: 通过UDP连接
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(2)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            if ip and not ip.startswith('127.') and not ip.startswith('169.254.'):
                if not self._is_vm_ip(ip, vm_keywords):
                    return ip
        except:
            pass
        
        # 方法2: 通过ipconfig解析
        try:
            result = subprocess.run(['ipconfig'], capture_output=True, text=True, 
                                   encoding='utf-8', errors='ignore', creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode == 0:
                lines = result.stdout.split('\n')
                current_adapter = ""
                for line in lines:
                    line_lower = line.lower()
                    if '适配器' in line or 'adapter' in line_lower:
                        current_adapter = line_lower
                    ipv4_match = re.search(r'ipv4.*[\s:]+(\d+\.\d+\.\d+\.\d+)', line_lower)
                    if ipv4_match:
                        ip = ipv4_match.group(1)
                        if ip.startswith('127.') or ip.startswith('169.254.'):
                            continue
                        is_vm = any(kw in current_adapter for kw in vm_keywords)
                        if not is_vm:
                            return ip
        except:
            pass
        
        # 方法3: 备用
        try:
            return socket.gethostbyname(socket.gethostname())
        except:
            return "127.0.0.1"
    
    def _is_vm_ip(self, ip, vm_keywords=None):
        """检查IP是否属于虚拟机网卡"""
        import subprocess
        if vm_keywords is None:
            vm_keywords = ['vmware', 'virtual', 'vbox', 'hyper-v', 'vmnet', 
                          'virtualbox', 'docker', 'wsl', 'loopback']
        try:
            result = subprocess.run(['ipconfig'], capture_output=True, text=True,
                                   encoding='utf-8', errors='ignore', creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode == 0:
                lines = result.stdout.split('\n')
                current_adapter = ""
                for line in lines:
                    if '适配器' in line or 'adapter' in line.lower():
                        current_adapter = line.lower()
                    if ip in line:
                        return any(kw in current_adapter for kw in vm_keywords)
        except:
            pass
        return False
    
    def get_hostname(self, ip):
        """获取主机名"""
        try:
            return socket.gethostbyaddr(ip)[0]
        except:
            return "未知"
    
    def format_size(self, size):
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return str(round(size, 2)) + " " + unit
            size /= 1024
        return str(round(size, 2)) + " TB"
    
    def change_receive_dir(self):
        """更改接收目录"""
        directory = filedialog.askdirectory()
        if directory:
            self.receive_dir = directory
            self.recv_dir_var.set(directory)
            self.log_transfer("接收目录已更改为: " + directory)
    
    def open_receive_folder(self):
        """打开接收文件夹"""
        if os.path.exists(self.receive_dir):
            os.startfile(self.receive_dir)
    
    # ==================== 扫描器功能（修复终端弹出） ====================
    
    def start_scan(self):
        thread = threading.Thread(target=self.scan_network, daemon=True)
        thread.start()
    
    def scan_network(self):
        """扫描网络 - 修复终端弹出问题"""
        self.log_scan("开始扫描网络...")
        self.update_status("正在扫描网络设备...")
        
        for item in self.device_tree.get_children():
            self.device_tree.delete(item)
        
        self.scanned_devices = []
        ip_parts = self.get_local_ip().split('.')
        network_base = '.'.join(ip_parts[:3])
        
        found_devices = []
        threads = []
        lock = threading.Lock()
        
        def ping_host(ip):
            try:
                param = '-n' if platform.system().lower() == 'windows' else '-c'
                timeout_param = '-w' if platform.system().lower() == 'windows' else '-W'
                
                # 修复：添加creationflags防止弹出终端窗口
                kwargs = {}
                if platform.system().lower() == 'windows':
                    kwargs['creationflags'] = CREATE_NO_WINDOW
                
                result = subprocess.run(
                    ['ping', param, '1', timeout_param, '1000', ip],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    **kwargs
                )
                
                if result.returncode == 0:
                    hostname = self.get_hostname(ip)
                    with lock:
                        found_devices.append({'ip': ip, 'hostname': hostname})
                    self.root.after(0, lambda ip=ip, h=hostname: self.log_scan("发现: " + ip + " (" + h + ")"))
            except:
                pass
        
        for i in range(1, 255):
            ip = network_base + "." + str(i)
            t = threading.Thread(target=ping_host, args=(ip,))
            threads.append(t)
        
        batch_size = 50
        for i in range(0, len(threads), batch_size):
            batch = threads[i:i+batch_size]
            for t in batch:
                t.start()
            for t in batch:
                t.join()
            
            progress = min(100, int((i + batch_size) / len(threads) * 100))
            self.update_status("扫描进度: " + str(progress) + "%")
        
        self.scanned_devices = found_devices
        for idx, device in enumerate(found_devices, 1):
            self.root.after(0, lambda idx=idx, d=device: self.device_tree.insert(
                "", "end", values=(idx, d['ip'], "N/A", d['hostname'])
            ))
        
        self.log_scan("扫描完成。发现 " + str(len(found_devices)) + " 个设备")
        self.update_status("扫描完成 - 发现 " + str(len(found_devices)) + " 个设备")
    
    def save_scan_results(self):
        if not self.scanned_devices:
            messagebox.showwarning("警告", "没有可保存的扫描结果")
            return
        
        filename = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON文件", "*.json"), ("所有文件", "*.*")]
        )
        
        if filename:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(self.scanned_devices, f, ensure_ascii=False, indent=2)
            messagebox.showinfo("成功", "结果已保存到:\n" + filename)
    
    def clear_scan_results(self):
        for item in self.device_tree.get_children():
            self.device_tree.delete(item)
        self.scanned_devices = []
        self.scan_log.delete(1.0, "end")
    
    # ==================== WiFi功能（修复终端弹出） ====================
    
    def get_wifi_passwords(self):
        if platform.system() != 'Windows':
            messagebox.showerror("错误", "此功能仅在Windows系统上可用")
            return
        
        thread = threading.Thread(target=self._get_wifi_passwords_thread, daemon=True)
        thread.start()
    
    def _get_wifi_passwords_thread(self):
        """获取WiFi密码 - 修复终端弹出问题"""
        self.update_status("正在获取WiFi密码...")
        
        for item in self.wifi_tree.get_children():
            self.wifi_tree.delete(item)
        self.wifi_data = []
        
        try:
            # 修复：添加creationflags防止弹出终端窗口
            kwargs = {'capture_output': True, 'shell': True}
            if platform.system().lower() == 'windows':
                kwargs['creationflags'] = CREATE_NO_WINDOW
            
            command = "netsh wlan show profiles"
            result = subprocess.run(command, **kwargs)
            
            output = None
            for encoding in ['utf-8', 'gbk', 'gb2312', 'cp936']:
                try:
                    output = result.stdout.decode(encoding, errors='ignore')
                    break
                except:
                    continue
            
            if not output:
                self.update_status("无法解码命令输出")
                return
            
            profiles = re.findall(r"All User Profile\s*:\s(.*)", output)
            if not profiles:
                profiles = re.findall(r"所有用户配置文件\s*:\s(.*)", output)
            
            wifi_names = [p.strip() for p in profiles if p.strip()]
            
            if not wifi_names:
                self.update_status("未找到WiFi配置文件")
                return
            
            self.update_status("找到 " + str(len(wifi_names)) + " 个WiFi配置")
            
            for idx, wifi_name in enumerate(wifi_names, 1):
                try:
                    safe_name = wifi_name.replace('"', '\\"')
                    command = 'netsh wlan show profile name="' + safe_name + '" key=clear'
                    
                    # 修复：添加creationflags防止弹出终端窗口
                    kwargs = {'capture_output': True, 'shell': True}
                    if platform.system().lower() == 'windows':
                        kwargs['creationflags'] = CREATE_NO_WINDOW
                    
                    result = subprocess.run(command, **kwargs)
                    
                    profile_output = None
                    for encoding in ['utf-8', 'gbk', 'gb2312', 'cp936']:
                        try:
                            profile_output = result.stdout.decode(encoding, errors='ignore')
                            break
                        except:
                            continue
                    
                    if not profile_output:
                        continue
                    
                    password = None
                    match = re.search(r"Key Content\s*:\s*(.+)", profile_output)
                    if match:
                        password = match.group(1).strip()
                    
                    if not password:
                        match = re.search(r"关键内容\s*:\s*(.+)", profile_output)
                        if match:
                            password = match.group(1).strip()
                    
                    if not password:
                        match = re.search(r"Security key\s*:\s*(.+)", profile_output)
                        if match:
                            password = match.group(1).strip()
                    
                    if not password:
                        if "Open" in profile_output or "开放" in profile_output:
                            password = "(开放网络)"
                        else:
                            password = "(无法获取 - 可能需要管理员权限)"
                    
                    self.wifi_data.append({'name': wifi_name, 'password': password})
                    self.wifi_tree.insert("", "end", values=(idx, wifi_name, password))
                    
                    self.update_status("[" + str(idx) + "/" + str(len(wifi_names)) + "] " + wifi_name)
                    
                except Exception as e:
                    self.wifi_tree.insert("", "end", values=(idx, wifi_name, "(获取失败)"))
            
            self.update_status("已获取 " + str(len(wifi_names)) + " 个WiFi密码")
            
        except Exception as e:
            messagebox.showerror("错误", "获取WiFi密码失败:\n" + str(e) + "\n\n请以管理员身份运行程序")
            self.update_status("获取失败 - 请使用管理员权限运行")
    
    def export_wifi_passwords(self):
        if not self.wifi_data:
            messagebox.showwarning("警告", "没有可导出的WiFi密码")
            return
        
        filename = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON文件", "*.json"), ("所有文件", "*.*")]
        )
        
        if filename:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(self.wifi_data, f, ensure_ascii=False, indent=2)
            messagebox.showinfo("成功", "WiFi密码已导出到:\n" + filename)
    
    def clear_wifi_results(self):
        for item in self.wifi_tree.get_children():
            self.wifi_tree.delete(item)
        self.wifi_data = []
    
    # ==================== 文件服务器功能 ====================
    
    def select_share_directory(self):
        directory = filedialog.askdirectory()
        if directory:
            self.share_dir_var.set(directory)
    
    def toggle_file_server(self):
        if self.server_running:
            self.stop_file_server()
        else:
            self.start_file_server()
    
    def start_file_server(self):
        try:
            port = int(self.port_var.get())
            shared_dir = self.share_dir_var.get()
            
            if not os.path.exists(shared_dir):
                os.makedirs(shared_dir)
            
            self.http_server = CustomHTTPServer(
                ('0.0.0.0', port),
                FileServerHandler,
                shared_dir
            )
            
            thread = threading.Thread(target=self.http_server.serve_forever, daemon=True)
            thread.start()
            
            self.server_running = True
            # 更新按钮状态
            if hasattr(self, 'settings_server_btn'):
                self.settings_server_btn.config(text="停止服务器")
            if hasattr(self, 'settings_status_label'):
                self.settings_status_label.config(text="服务器运行中", foreground="green")
            if hasattr(self, 'settings_url_label'):
                url = "http://" + self.get_local_ip() + ":" + str(port)
                self.settings_url_label.config(text="访问地址: " + url)
            self.update_status("文件服务器运行中: " + url)
            
        except Exception as e:
            messagebox.showerror("错误", "启动服务器失败:\n" + str(e))
    
    def stop_file_server(self):
        if self.http_server:
            self.http_server.shutdown()
            self.http_server = None
        
        self.server_running = False
        # 更新按钮状态
        if hasattr(self, 'settings_server_btn'):
            self.settings_server_btn.config(text="启动服务器")
        if hasattr(self, 'settings_status_label'):
            self.settings_status_label.config(text="服务器已停止", foreground="red")
        if hasattr(self, 'settings_url_label'):
            self.settings_url_label.config(text="")
        self.update_status("文件服务器已停止")
    
    def open_in_browser(self):
        if self.server_running:
            url = "http://" + self.get_local_ip() + ":" + self.port_var.get()
            webbrowser.open(url)
        else:
            messagebox.showwarning("警告", "服务器未运行")
    
    # ==================== 清理 ====================
    
    def on_closing(self):
        """程序关闭时清理"""
        self.running = False
        
        if self.transfer_sock:
            self.transfer_sock.close()
        if self.link_share_sock:
            self.link_share_sock.close()
        if self.http_server:
            self.http_server.shutdown()
        
        self.root.destroy()
    
    def show_about(self):
        messagebox.showinfo(
            "关于",
            "局域网设备管理工具 v3.0 - LocalSend集成版\n\n"
            "功能:\n"
            "- 自动发现局域网设备 (LocalSend多播+广播)\n"
            "- 快速文件传输 (支持文件夹/多文件)\n"
            "- 文本消息发送\n"
            "- 链接分享 (6位分享码)\n"
            "- 网络设备扫描\n"
            "- 查看已保存的WiFi密码\n"
            "- HTTP文件共享服务\n\n"
            "注意: WiFi功能需要管理员权限"
        )
    
    def create_settings_tab(self):
        """创建设置选项卡"""
        settings_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(settings_frame, text="⚙️ 设置")
        
        settings_frame.columnconfigure(0, weight=1)
        
        # 基本设置
        basic_frame = ttk.LabelFrame(settings_frame, text="基本设置", padding="10")
        basic_frame.grid(row=0, column=0, sticky="ew", pady=5)
        basic_frame.columnconfigure(1, weight=1)
        
        # 设备名称
        ttk.Label(basic_frame, text="设备名称:").grid(row=0, column=0, sticky="w", pady=5)
        self.settings_device_name = tk.StringVar(value=self.alias)
        ttk.Entry(basic_frame, textvariable=self.settings_device_name, width=30).grid(row=0, column=1, sticky="ew", padx=5)
        
        # 接收文件夹
        ttk.Label(basic_frame, text="接收文件夹:").grid(row=1, column=0, sticky="w", pady=5)
        recv_dir_frame = ttk.Frame(basic_frame)
        recv_dir_frame.grid(row=1, column=1, sticky="ew", padx=5)
        recv_dir_frame.columnconfigure(0, weight=1)
        
        self.settings_recv_dir = tk.StringVar(value=self.receive_dir)
        ttk.Entry(recv_dir_frame, textvariable=self.settings_recv_dir).grid(row=0, column=0, sticky="ew")
        ttk.Button(recv_dir_frame, text="浏览...", command=lambda: self.browse_folder(self.settings_recv_dir)).grid(row=0, column=1, padx=5)
        
        # HTTP服务器设置
        http_frame = ttk.LabelFrame(settings_frame, text="HTTP文件共享", padding="10")
        http_frame.grid(row=1, column=0, sticky="ew", pady=5)
        http_frame.columnconfigure(1, weight=1)
        
        # 共享目录
        ttk.Label(http_frame, text="共享目录:").grid(row=0, column=0, sticky="w", pady=5)
        share_dir_frame = ttk.Frame(http_frame)
        share_dir_frame.grid(row=0, column=1, sticky="ew", padx=5)
        share_dir_frame.columnconfigure(0, weight=1)
        
        self.settings_share_dir = tk.StringVar(value=self.share_dir_var.get())
        ttk.Entry(share_dir_frame, textvariable=self.settings_share_dir).grid(row=0, column=0, sticky="ew")
        ttk.Button(share_dir_frame, text="浏览...", command=lambda: self.browse_folder(self.settings_share_dir)).grid(row=0, column=1, padx=5)
        
        # 端口号
        ttk.Label(http_frame, text="端口号:").grid(row=1, column=0, sticky="w", pady=5)
        self.settings_port = tk.StringVar(value=self.port_var.get())
        ttk.Entry(http_frame, textvariable=self.settings_port, width=10).grid(row=1, column=1, sticky="w", padx=5)
        
        # HTTP服务器控制按钮
        http_btn_frame = ttk.Frame(http_frame)
        http_btn_frame.grid(row=2, column=0, columnspan=2, pady=10)
        
        self.settings_server_btn = ttk.Button(
            http_btn_frame,
            text="启动服务器",
            command=self.toggle_file_server
        )
        self.settings_server_btn.pack(side="left", padx=5)
        
        ttk.Button(
            http_btn_frame,
            text="在浏览器中打开",
            command=self.open_in_browser
        ).pack(side="left", padx=5)
        
        # 状态显示
        self.settings_status_label = ttk.Label(
            http_frame,
            text="服务器已停止",
            foreground="red"
        )
        self.settings_status_label.grid(row=3, column=0, columnspan=2, sticky="w", pady=5)
        
        self.settings_url_label = ttk.Label(http_frame, text="")
        self.settings_url_label.grid(row=4, column=0, columnspan=2, sticky="w")
        
        # 保存按钮
        save_btn_frame = ttk.Frame(settings_frame)
        save_btn_frame.grid(row=2, column=0, pady=20)
        
        ttk.Button(
            save_btn_frame,
            text="💾 保存设置",
            command=self.save_settings
        ).pack(side="left", padx=5)
        
        ttk.Button(
            save_btn_frame,
            text="🔄 重置为默认",
            command=self.reset_settings
        ).pack(side="left", padx=5)
    
    def browse_folder(self, var):
        """浏览选择文件夹"""
        folder = filedialog.askdirectory()
        if folder:
            var.set(folder)
    
    def save_settings(self):
        """保存设置"""
        try:
            # 更新设备名称
            self.alias = self.settings_device_name.get()
            self.alias_var.set(self.alias)
            
            # 更新接收目录
            new_recv_dir = self.settings_recv_dir.get()
            if new_recv_dir and os.path.exists(new_recv_dir):
                self.receive_dir = new_recv_dir
                self.recv_dir_var.set(new_recv_dir)
            
            # 更新HTTP共享目录
            new_share_dir = self.settings_share_dir.get()
            if new_share_dir:
                self.share_dir_var.set(new_share_dir)
            
            # 更新端口
            new_port = self.settings_port.get()
            if new_port.isdigit():
                self.port_var.set(new_port)
            
            # 保存到配置文件
            self.save_config_to_file()
            
            messagebox.showinfo("成功", "设置已保存")
            self.log_transfer("✓ 设置已保存")
        except Exception as e:
            messagebox.showerror("错误", f"保存设置失败:\n{e}")
    
    def reset_settings(self):
        """重置为默认设置"""
        result = messagebox.askyesno("确认", "确定要重置为默认设置吗？")
        if result:
            self.settings_device_name.set(socket.gethostname())
            self.settings_recv_dir.set(os.path.join(os.path.expanduser("~"), "Downloads", "LAN_接收文件"))
            self.settings_share_dir.set(os.path.join(os.path.expanduser("~"), "Desktop"))
            self.settings_port.set("8080")
            messagebox.showinfo("提示", "已重置为默认值，请点击'保存设置'按钮应用")
    
    def save_config_to_file(self):
        """保存配置到文件"""
        config = {
            'device_name': self.alias,
            'receive_dir': self.receive_dir,
            'share_dir': self.share_dir_var.get(),
            'port': self.port_var.get()
        }
        config_path = os.path.join(os.path.expanduser("~"), "LAN_Tool_Config.json")
        try:
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
        except Exception as e:
            # print(f"保存配置失败: {e}")
            pass  # 静默处理错误，避免命令行弹窗
    
    def load_config_from_file(self):
        """从文件加载配置"""
        config_path = os.path.join(os.path.expanduser("~"), "LAN_Tool_Config.json")
        if os.path.exists(config_path):
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                return config
            except Exception as e:
                # print(f"加载配置失败: {e}")
                pass  # 静默处理错误，避免命令行弹窗
        return None
    
    def clear_log(self):
        """清空日志"""
        if hasattr(self, 'log_text'):
            self.log_text.delete('1.0', 'end')
    
    def save_log(self):
        """保存日志到文件"""
        log_content = self.log_text.get('1.0', 'end-1c')
        if not log_content.strip():
            messagebox.showinfo("提示", "日志为空")
            return
        
        filepath = filedialog.asksaveasfilename(
            title="保存日志",
            defaultextension=".txt",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")],
            initialfile=f"LAN_Tool_Log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        )
        
        if filepath:
            try:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(log_content)
                messagebox.showinfo("成功", f"日志已保存到:\n{filepath}")
            except Exception as e:
                messagebox.showerror("错误", f"保存失败:\n{e}")


class FileServerHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass
    
    def do_GET(self):
        if self.path == '/' or self.path == '/list':
            self.send_file_list()
        elif self.path.startswith('/download/'):
            filepath = unquote(self.path[10:])
            if os.path.exists(filepath) and os.path.isfile(filepath):
                self.send_file(filepath)
            else:
                self.send_error(404)
        else:
            super().do_GET()
    
    def do_POST(self):
        if self.path == '/upload':
            self.handle_upload()
        else:
            self.send_error(404)
    
    def send_file(self, filepath):
        try:
            with open(filepath, 'rb') as f:
                content = f.read()
            
            filename = os.path.basename(filepath)
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Disposition', 'attachment; filename="' + filename + '"')
            self.send_header('Content-Length', str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        except Exception as e:
            self.send_error(500, str(e))
    
    def send_file_list(self):
        server = self.server
        shared_dir = getattr(server, 'shared_directory', '.')
        
        html = """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>文件共享</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 40px; background: #f5f5f5; }
        .container { max-width: 800px; margin: 0 auto; background: white; padding: 20px; border-radius: 8px; }
        h1 { color: #333; border-bottom: 2px solid #4CAF50; padding-bottom: 10px; }
        .upload-section { background: #e8f5e9; padding: 20px; border-radius: 8px; margin: 20px 0; }
        .file-list { margin-top: 20px; }
        .file-item { padding: 10px; border-bottom: 1px solid #eee; display: flex; justify-content: space-between; }
        .btn { background: #4CAF50; color: white; padding: 8px 16px; text-decoration: none; border-radius: 4px; border: none; cursor: pointer; }
        .btn:hover { background: #45a049; }
    </style>
</head>
<body>
    <div class="container">
        <h1>文件共享</h1>
        <p>服务器: """ + self.server.server_address[0] + """:""" + str(self.server.server_address[1]) + """</p>
        <p>目录: """ + os.path.abspath(shared_dir) + """</p>
        <div class="upload-section">
            <h3>上传文件</h3>
            <form action="/upload" method="post" enctype="multipart/form-data">
                <input type="file" name="file" multiple>
                <button type="submit" class="btn">上传</button>
            </form>
        </div>
        <div class="file-list">
            <h3>文件列表</h3>
"""
        
        try:
            files = []
            for item in os.listdir(shared_dir):
                item_path = os.path.join(shared_dir, item)
                if os.path.isfile(item_path):
                    size = os.path.getsize(item_path)
                    size_str = self.format_size(size)
                    files.append((item, size_str, item_path))
            
            if files:
                for filename, size, filepath in files:
                    encoded_path = quote(filepath)
                    html += '<div class="file-item"><span>' + filename + ' (' + size + ')</span><a href="/download/' + encoded_path + '" class="btn">下载</a></div>'
            else:
                html += '<p style="color: #999;">目录为空</p>'
        except Exception as e:
            html += '<p style="color: red;">错误: ' + str(e) + '</p>'
        
        html += """</div></div></body></html>"""
        
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(html.encode('utf-8'))
    
    def handle_upload(self):
        server = self.server
        shared_dir = getattr(server, 'shared_directory', '.')
        
        try:
            content_type = self.headers['Content-Type']
            if not content_type.startswith('multipart/form-data'):
                self.send_error(400, "Invalid content type")
                return
            
            boundary = content_type.split('boundary=')[1].encode()
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            parts = post_data.split(b'--' + boundary)
            
            for part in parts:
                if b'Content-Disposition' in part and b'filename=' in part:
                    header_end = part.find(b'\r\n\r\n')
                    if header_end == -1:
                        continue
                    
                    headers = part[:header_end].decode('utf-8', errors='ignore')
                    filename_match = re.search(r'filename="([^"]+)"', headers)
                    if not filename_match:
                        continue
                    
                    filename = os.path.basename(filename_match.group(1))
                    content_start = header_end + 4
                    content_end = part.rfind(b'\r\n')
                    if content_end == -1:
                        content_end = len(part)
                    
                    file_content = part[content_start:content_end]
                    filepath = os.path.join(shared_dir, filename)
                    
                    with open(filepath, 'wb') as f:
                        f.write(file_content)
            
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write("<html><body><h1>上传成功!</h1><a href='/'>返回</a></body></html>".encode('utf-8'))
            
        except Exception as e:
            self.send_error(500, str(e))
    
    def format_size(self, size):
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return str(round(size, 2)) + " " + unit
            size /= 1024
        return str(round(size, 2)) + " TB"


class CustomHTTPServer(HTTPServer):
    def __init__(self, server_address, RequestHandlerClass, shared_directory='.'):
        super().__init__(server_address, RequestHandlerClass)
        self.shared_directory = shared_directory


def main():
    root = tk.Tk()
    app = LanToolGUI(root)
    root.mainloop()


if __name__ == '__main__':
    main()
