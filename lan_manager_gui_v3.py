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
        
        # Socket
        self.discovery_sock = None
        self.transfer_sock = None
        self.link_share_sock = None
        
        # 创建接收目录
        if not os.path.exists(self.receive_dir):
            os.makedirs(self.receive_dir)
        
        # 获取本地信息
        self.my_ip = self.get_local_ip()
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
        """链接分享标签页 - LocalSend风格"""
        tab = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(tab, text="🔗 链接分享")
        tab.columnconfigure(0, weight=1)
        
        # 说明
        info_frame = ttk.LabelFrame(tab, text="LocalSend风格分享", padding="10")
        info_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        
        ttk.Label(info_frame, text="生成分享码，对方输入分享码即可接收文件\n"
                  "支持文字分享和文件分享，对方无需安装程序", 
                  foreground="blue", justify="left").pack(anchor="w")
        
        # 左侧 - 发送方
        send_frame = ttk.LabelFrame(tab, text="发送", padding="10")
        send_frame.grid(row=1, column=0, sticky="ew", pady=10)
        send_frame.columnconfigure(0, weight=1)
        
        btn_row = ttk.Frame(send_frame)
        btn_row.grid(row=0, column=0, sticky="ew", pady=5)
        
        ttk.Button(btn_row, text="📁 选择文件生成分享码", 
                  command=self.generate_share_code).pack(side="left", padx=5)
        ttk.Button(btn_row, text="📝 分享文本", 
                  command=self.share_text_code).pack(side="left", padx=5)
        
        # 分享码显示
        self.share_code_frame = ttk.Frame(send_frame)
        self.share_code_frame.grid(row=1, column=0, sticky="ew", pady=10)
        self.share_code_frame.grid_remove()
        
        ttk.Label(self.share_code_frame, text="您的分享码:", 
                 font=('Microsoft YaHei', 12, 'bold')).pack(side="left", padx=5)
        self.share_code_var = tk.StringVar()
        code_label = ttk.Label(self.share_code_frame, textvariable=self.share_code_var,
                              font=('Consolas', 20, 'bold'), foreground="green")
        code_label.pack(side="left", padx=10)
        ttk.Button(self.share_code_frame, text="复制", 
                  command=self.copy_share_code).pack(side="left", padx=5)
        
        ttk.Label(send_frame, text="将此6位分享码告诉对方，对方输入即可下载",
                 foreground="gray").grid(row=2, column=0, sticky="w")
        
        # 右侧 - 接收方
        recv_frame = ttk.LabelFrame(tab, text="接收", padding="10")
        recv_frame.grid(row=2, column=0, sticky="ew", pady=10)
        recv_frame.columnconfigure(1, weight=1)
        
        ttk.Label(recv_frame, text="输入分享码:").grid(row=0, column=0, sticky="w", pady=5)
        self.recv_code_var = tk.StringVar()
        ttk.Entry(recv_frame, textvariable=self.recv_code_var, 
                 font=('Consolas', 16), width=10).grid(row=0, column=1, sticky="w", padx=5)
        ttk.Button(recv_frame, text="获取文件/文本", 
                  command=self.receive_by_code).grid(row=0, column=2, padx=5)
        
        ttk.Label(recv_frame, text="输入对方给的6位分享码，点击获取",
                 foreground="gray").grid(row=1, column=0, columnspan=3, sticky="w", pady=5)
    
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
        server_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(server_frame, text="HTTP文件共享")
        
        server_frame.columnconfigure(1, weight=1)
        
        ttk.Label(server_frame, text="共享目录:").grid(
            row=0, column=0, sticky="w", pady=5
        )
        
        dir_frame = ttk.Frame(server_frame)
        dir_frame.grid(row=0, column=1, sticky="ew", pady=5)
        dir_frame.columnconfigure(0, weight=1)
        
        self.share_dir_var = tk.StringVar(
            value=os.path.join(os.path.expanduser("~"), "Desktop")
        )
        dir_entry = ttk.Entry(dir_frame, textvariable=self.share_dir_var)
        dir_entry.grid(row=0, column=0, sticky="ew", padx=5)
        
        ttk.Button(
            dir_frame,
            text="浏览...",
            command=self.select_share_directory
        ).grid(row=0, column=1)
        
        ttk.Label(server_frame, text="端口号:").grid(
            row=1, column=0, sticky="w", pady=5
        )
        self.port_var = tk.StringVar(value="8080")
        ttk.Entry(server_frame, textvariable=self.port_var, width=10).grid(
            row=1, column=1, sticky="w", pady=5, padx=5
        )
        
        btn_frame = ttk.Frame(server_frame)
        btn_frame.grid(row=2, column=0, columnspan=2, pady=10)
        
        self.server_btn = ttk.Button(
            btn_frame,
            text="启动服务器",
            command=self.toggle_file_server
        )
        self.server_btn.pack(side="left", padx=5)
        
        ttk.Button(
            btn_frame,
            text="在浏览器中打开",
            command=self.open_in_browser
        ).pack(side="left", padx=5)
        
        status_frame = ttk.LabelFrame(server_frame, text="服务器状态", padding="10")
        status_frame.grid(row=3, column=0, columnspan=2, sticky="ew", pady=10)
        status_frame.columnconfigure(0, weight=1)
        
        self.server_status_label = ttk.Label(
            status_frame,
            text="服务器已停止",
            foreground="red"
        )
        self.server_status_label.grid(row=0, column=0, sticky="w")
        
        self.server_url_label = ttk.Label(status_frame, text="")
        self.server_url_label.grid(row=1, column=0, sticky="w", pady=5)
    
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
        self.root.update_idletasks()
        print(f"[{t}] {message}")
    
    def log_scan(self, message):
        self.scan_log.insert("end", "[" + datetime.now().strftime('%H:%M:%S') + "] " + message + "\n")
        self.scan_log.see("end")
        self.root.update_idletasks()
    
    # ==================== 网络服务 ====================
    
    def start_services(self):
        """启动所有服务"""
        self.log_transfer("正在启动LocalSend服务...")
        
        # 发现服务
        threading.Thread(target=self.discovery_multicast_sender, daemon=True).start()
        threading.Thread(target=self.discovery_multicast_receiver, daemon=True).start()
        threading.Thread(target=self.discovery_udp_sender, daemon=True).start()
        threading.Thread(target=self.discovery_udp_receiver, daemon=True).start()
        threading.Thread(target=self.cleanup_devices, daemon=True).start()
        
        # 传输服务
        threading.Thread(target=self.transfer_listener, daemon=True).start()
        
        # 链接分享服务
        threading.Thread(target=self.link_share_listener, daemon=True).start()
        
        self.log_transfer(f"服务已启动 | IP: {self.my_ip}")
        self.update_status("服务运行中 - 本机IP: " + self.my_ip)
    
    def discovery_multicast_sender(self):
        """多播发送器"""
        while self.running:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
                
                msg = json.dumps({
                    'type': 'discover',
                    'name': self.my_name,
                    'alias': self.alias_var.get(),
                    'ip': self.my_ip,
                    'port': TRANSFER_PORT
                })
                
                sock.sendto(msg.encode(), (MULTICAST_GROUP, DISCOVERY_PORT))
                sock.close()
                
                time.sleep(BROADCAST_INTERVAL)
            except:
                time.sleep(2)
    
    def discovery_multicast_receiver(self):
        """多播接收器"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(('', DISCOVERY_PORT))
            
            mreq = struct.pack("4sl", socket.inet_aton(MULTICAST_GROUP), socket.INADDR_ANY)
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
            
            sock.settimeout(2)
            
            while self.running:
                try:
                    data, addr = sock.recvfrom(1024)
                    ip = addr[0]
                    
                    if ip == self.my_ip:
                        continue
                    
                    try:
                        msg = json.loads(data.decode())
                        if msg.get('type') == 'discover':
                            is_new = ip not in self.devices
                            current_time = time.time()
                            
                            self.devices[ip] = {
                                'name': msg.get('name', '未知'),
                                'alias': msg.get('alias', msg.get('name', '未知')),
                                'last_seen': current_time,
                                'first_seen': self.devices.get(ip, {}).get('first_seen', current_time)
                            }
                            
                            if is_new:
                                self.log_transfer(f"+ 发现设备: {msg.get('alias', msg.get('name'))} ({ip})")
                            
                            self.update_device_list()
                    except:
                        pass
                except socket.timeout:
                    continue
                except:
                    pass
                    
        except Exception as e:
            print(f"多播接收器错误: {e}")
    
    def discovery_udp_sender(self):
        """UDP广播发送器"""
        while self.running:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                
                msg = json.dumps({
                    'type': 'discover',
                    'name': self.my_name,
                    'alias': self.alias_var.get(),
                    'ip': self.my_ip,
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
                    ip = addr[0]
                    
                    if ip == self.my_ip:
                        continue
                    
                    try:
                        msg = json.loads(data.decode())
                        if msg.get('type') == 'discover':
                            is_new = ip not in self.devices
                            current_time = time.time()
                            
                            self.devices[ip] = {
                                'name': msg.get('name', '未知'),
                                'alias': msg.get('alias', msg.get('name', '未知')),
                                'last_seen': current_time,
                                'first_seen': self.devices.get(ip, {}).get('first_seen', current_time)
                            }
                            
                            if is_new:
                                self.log_transfer(f"+ 发现设备: {msg.get('alias', msg.get('name'))} ({ip})")
                            
                            self.update_device_list()
                    except:
                        pass
                except socket.timeout:
                    continue
                except:
                    pass
                    
        except Exception as e:
            print(f"UDP接收器错误: {e}")
    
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
                messagebox.showerror("失败", f"无法连接到 {ip}")
        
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
        """更新设备列表"""
        def update():
            for item in self.device_list.get_children():
                self.device_list.delete(item)
            
            for ip, info in sorted(self.devices.items()):
                name = info.get('alias', info.get('name', '未知'))
                elapsed = int(time.time() - info.get('first_seen', time.time()))
                if elapsed < 60:
                    status = f"{elapsed}s"
                else:
                    status = f"{elapsed//60}m"
                self.device_list.insert('', 'end', values=(name, ip, status))
            
            if not self.devices:
                self.device_list.insert('', 'end', values=("未发现设备", "-", "-"))
        
        self.root.after(0, update)
    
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
            print(f"传输服务错误: {e}")
    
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
        
        for ip, info in self.devices.items():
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
        
        for ip, info in self.devices.items():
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
            print(f"链接分享服务错误: {e}")
    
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
        """生成分享码"""
        files = filedialog.askopenfilenames(title="选择要分享的文件")
        if not files:
            return
        
        # 生成6位分享码
        self.share_code = ''.join([str(random.randint(0, 9)) for _ in range(6)])
        
        # 准备文件信息
        self.share_files_data = []
        for filepath in files:
            self.share_files_data.append({
                'name': os.path.basename(filepath),
                'size': os.path.getsize(filepath),
                'path': filepath
            })
        
        # 显示分享码
        self.share_code_var.set(self.share_code)
        self.share_code_frame.grid()
        
        self.log_transfer(f"分享码: {self.share_code} ({len(files)}个文件)")
        messagebox.showinfo("分享码已生成", 
            f"您的分享码: {self.share_code}\n\n"
            f"请将这个6位数字告诉对方，对方输入即可下载")
    
    def share_text_code(self):
        """分享文本"""
        dialog = tk.Toplevel(self.root)
        dialog.title("分享文本")
        dialog.geometry("400x300")
        
        ttk.Label(dialog, text="输入要分享的文本:").pack(pady=10)
        
        text_box = tk.Text(dialog, wrap=tk.WORD, height=10)
        text_box.pack(fill="both", expand=True, padx=10, pady=5)
        
        def do_share():
            text = text_box.get('1.0', 'end-1c')
            if not text.strip():
                messagebox.showwarning("提示", "请输入文本")
                return
            
            # 生成分享码
            self.share_code = ''.join([str(random.randint(0, 9)) for _ in range(6)])
            
            self.share_files_data = [{
                'type': 'text',
                'content': text,
                'sender': self.alias_var.get()
            }]
            
            dialog.destroy()
            
            self.share_code_var.set(self.share_code)
            self.share_code_frame.grid()
            
            self.log_transfer(f"文本分享码: {self.share_code}")
            messagebox.showinfo("分享码已生成", f"分享码: {self.share_code}")
        
        ttk.Button(dialog, text="生成分享码", command=do_share).pack(pady=10)
    
    def copy_share_code(self):
        """复制分享码"""
        self.root.clipboard_clear()
        self.root.clipboard_append(self.share_code_var.get())
        messagebox.showinfo("提示", "分享码已复制")
    
    def receive_by_code(self):
        """通过分享码接收"""
        code = self.recv_code_var.get().strip()
        if len(code) != 6 or not code.isdigit():
            messagebox.showwarning("提示", "请输入6位数字分享码")
            return
        
        # 扫描局域网查找分享
        self.log_transfer(f"正在查找分享码: {code}...")
        
        found = False
        for ip in self.get_network_ips():
            if ip == self.my_ip:
                continue
            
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
                        files = response.get('files', [])
                        sender = response.get('sender', '未知')
                        
                        sock.close()
                        
                        # 处理接收
                        if files and files[0].get('type') == 'text':
                            # 文本消息
                            self.show_received_text(sender, files[0].get('content', ''))
                        else:
                            # 文件
                            self.download_shared_files(sender, files, ip)
                        break
                
                sock.close()
            except:
                pass
        
        if not found:
            messagebox.showerror("未找到", 
                f"未找到分享码: {code}\n\n"
                f"请确保:\n"
                f"1. 分享码输入正确\n"
                f"2. 对方程序正在运行\n"
                f"3. 双方在同一网络")
    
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
        """下载分享的文件"""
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
    
    # ==================== 工具函数 ====================
    
    def get_local_ip(self):
        """获取本地IP"""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            try:
                return socket.gethostbyname(socket.gethostname())
            except:
                return "127.0.0.1"
    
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
            self.server_btn.config(text="停止服务器")
            self.server_status_label.config(text="服务器运行中", foreground="green")
            
            url = "http://" + self.get_local_ip() + ":" + str(port)
            self.server_url_label.config(text="访问地址: " + url)
            self.update_status("文件服务器运行中: " + url)
            
        except Exception as e:
            messagebox.showerror("错误", "启动服务器失败:\n" + str(e))
    
    def stop_file_server(self):
        if self.http_server:
            self.http_server.shutdown()
            self.http_server = None
        
        self.server_running = False
        self.server_btn.config(text="启动服务器")
        self.server_status_label.config(text="服务器已停止", foreground="red")
        self.server_url_label.config(text="")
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
