#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LAN Device Manager - GUI Version
局域网设备管理工具 - 图形界面版
"""

import os
import sys
import socket
import threading
import json
import re
import subprocess
import platform
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, quote
from http.server import HTTPServer, SimpleHTTPRequestHandler
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext
import webbrowser

# Optional imports
try:
    from scapy.all import ARP, Ether, srp
    SCAPY_AVAILABLE = True
except ImportError:
    SCAPY_AVAILABLE = False

class LanToolGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("局域网设备管理工具 v1.0")
        self.root.geometry("900x700")
        self.root.minsize(800, 600)
        
        # Variables
        self.server_running = False
        self.http_server = None
        self.file_receiver_running = False
        self.file_receiver_socket = None
        self.scanned_devices = []
        
        # Create UI
        self.create_menu()
        self.create_main_frame()
        self.create_status_bar()
        
        # Get local info
        self.local_ip = self.get_local_ip()
        self.update_status(f"Ready - Local IP: {self.local_ip}")
    
    def create_menu(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        
        # File menu
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="文件", menu=file_menu)
        file_menu.add_command(label="退出", command=self.root.quit)
        
        # Help menu
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="帮助", menu=help_menu)
        help_menu.add_command(label="关于", command=self.show_about)
    
    def create_main_frame(self):
        # Main container
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky="nsew")
        
        # Configure grid weights
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(1, weight=1)
        
        # Title
        title_label = ttk.Label(
            main_frame, 
            text="局域网设备管理工具",
            font=("Microsoft YaHei", 16, "bold")
        )
        title_label.grid(row=0, column=0, pady=10)
        
        # Create Notebook (tabs)
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.grid(row=1, column=0, sticky="nsew", pady=5)
        
        # Tab 1: Device Scanner
        self.create_scanner_tab()
        
        # Tab 2: WiFi Passwords
        self.create_wifi_tab()
        
        # Tab 3: File Server
        self.create_file_server_tab()
        
        # Tab 4: File Transfer
        self.create_file_transfer_tab()
    
    def create_scanner_tab(self):
        scanner_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(scanner_frame, text="设备扫描")
        
        scanner_frame.columnconfigure(0, weight=1)
        scanner_frame.rowconfigure(1, weight=1)
        
        # Control frame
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
        
        # Device list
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
        
        # Scrollbar
        scrollbar = ttk.Scrollbar(
            scanner_frame,
            orient="vertical",
            command=self.device_tree.yview
        )
        self.device_tree.configure(yscrollcommand=scrollbar.set)
        
        self.device_tree.grid(row=1, column=0, sticky="nsew", pady=5)
        scrollbar.grid(row=1, column=1, sticky="ns", pady=5)
        
        # Log area
        log_frame = ttk.LabelFrame(scanner_frame, text="日志", padding="5")
        log_frame.grid(row=2, column=0, columnspan=2, sticky="ew", pady=5)
        log_frame.columnconfigure(0, weight=1)
        
        self.scan_log = scrolledtext.ScrolledText(
            log_frame,
            height=6,
            wrap=tk.WORD
        )
        self.scan_log.grid(row=0, column=0, sticky="ew")
    
    def create_wifi_tab(self):
        wifi_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(wifi_frame, text="WiFi密码")
        
        wifi_frame.columnconfigure(0, weight=1)
        wifi_frame.rowconfigure(1, weight=1)
        
        # Control frame
        control_frame = ttk.Frame(wifi_frame)
        control_frame.grid(row=0, column=0, sticky="ew", pady=5)
        
        ttk.Button(
            control_frame,
            text="获取WiFi密码",
            command=self.get_wifi_passwords
        ).pack(side="left", padx=5)
        
        ttk.Button(
            control_frame,
            text="导出到文件",
            command=self.export_wifi_passwords
        ).pack(side="left", padx=5)
        
        ttk.Button(
            control_frame,
            text="清空",
            command=self.clear_wifi_results
        ).pack(side="left", padx=5)
        
        # WiFi list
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
        
        # Info label
        info_label = ttk.Label(
            wifi_frame,
            text="提示：此功能仅在Windows系统上可用，且可以查看已保存的WiFi密码",
            foreground="gray"
        )
        info_label.grid(row=2, column=0, columnspan=2, pady=5)
        
        self.wifi_data = []
    
    def create_file_server_tab(self):
        server_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(server_frame, text="文件共享")
        
        server_frame.columnconfigure(1, weight=1)
        
        # Directory selection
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
        
        # Port
        ttk.Label(server_frame, text="端口号:").grid(
            row=1, column=0, sticky="w", pady=5
        )
        self.port_var = tk.StringVar(value="8080")
        ttk.Entry(server_frame, textvariable=self.port_var, width=10).grid(
            row=1, column=1, sticky="w", pady=5, padx=5
        )
        
        # Control buttons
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
        
        # Status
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
        
        # Instructions
        instructions = ttk.LabelFrame(server_frame, text="使用说明", padding="10")
        instructions.grid(row=4, column=0, columnspan=2, sticky="ew", pady=5)
        
        ttk.Label(
            instructions,
            text="1. 选择要共享的目录\n2. 设置端口号（默认8080）\n3. 点击启动服务器按钮\n4. 在同局域网的其他设备上通过浏览器访问上面的URL\n5. 可以上传和下载文件",
            justify="left"
        ).pack(anchor="w")
    
    def create_file_transfer_tab(self):
        transfer_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(transfer_frame, text="文件传输")
        
        transfer_frame.columnconfigure(0, weight=1)
        
        # Send File Section
        send_frame = ttk.LabelFrame(transfer_frame, text="发送文件", padding="10")
        send_frame.grid(row=0, column=0, sticky="ew", pady=5)
        send_frame.columnconfigure(1, weight=1)
        
        # Target IP
        ttk.Label(send_frame, text="目标IP:").grid(row=0, column=0, sticky="w", pady=5)
        self.target_ip_var = tk.StringVar()
        ttk.Entry(send_frame, textvariable=self.target_ip_var).grid(
            row=0, column=1, sticky="ew", padx=5, pady=5
        )
        
        # File selection
        ttk.Label(send_frame, text="文件:").grid(row=1, column=0, sticky="w", pady=5)
        file_frame = ttk.Frame(send_frame)
        file_frame.grid(row=1, column=1, sticky="ew", pady=5)
        file_frame.columnconfigure(0, weight=1)
        
        self.send_file_var = tk.StringVar()
        ttk.Entry(file_frame, textvariable=self.send_file_var).grid(
            row=0, column=0, sticky="ew", padx=5
        )
        ttk.Button(
            file_frame,
            text="浏览...",
            command=self.select_send_file
        ).grid(row=0, column=1)
        
        ttk.Button(
            send_frame,
            text="发送文件",
            command=self.send_file
        ).grid(row=2, column=1, sticky="w", padx=5, pady=10)
        
        # Receive File Section
        receive_frame = ttk.LabelFrame(transfer_frame, text="接收文件", padding="10")
        receive_frame.grid(row=1, column=0, sticky="ew", pady=10)
        receive_frame.columnconfigure(1, weight=1)
        
        # Save directory
        ttk.Label(receive_frame, text="保存目录:").grid(row=0, column=0, sticky="w", pady=5)
        save_frame = ttk.Frame(receive_frame)
        save_frame.grid(row=0, column=1, sticky="ew", pady=5)
        save_frame.columnconfigure(0, weight=1)
        
        self.receive_dir_var = tk.StringVar(value=os.getcwd())
        ttk.Entry(save_frame, textvariable=self.receive_dir_var).grid(
            row=0, column=0, sticky="ew", padx=5
        )
        ttk.Button(
            save_frame,
            text="浏览...",
            command=self.select_receive_directory
        ).grid(row=0, column=1)
        
        # Port
        ttk.Label(receive_frame, text="端口:").grid(row=1, column=0, sticky="w", pady=5)
        self.receive_port_var = tk.StringVar(value="9000")
        ttk.Entry(receive_frame, textvariable=self.receive_port_var, width=10).grid(
            row=1, column=1, sticky="w", padx=5, pady=5
        )
        
        # Control
        self.receive_btn = ttk.Button(
            receive_frame,
            text="启动接收服务",
            command=self.toggle_file_receiver
        )
        self.receive_btn.grid(row=2, column=1, sticky="w", padx=5, pady=10)
        
        self.receive_status_label = ttk.Label(
            receive_frame,
            text="接收服务已停止",
            foreground="red"
        )
        self.receive_status_label.grid(row=3, column=1, sticky="w", padx=5)
        
        # Log
        log_frame = ttk.LabelFrame(transfer_frame, text="传输日志", padding="5")
        log_frame.grid(row=2, column=0, sticky="nsew", pady=5)
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        transfer_frame.rowconfigure(2, weight=1)
        
        self.transfer_log = scrolledtext.ScrolledText(
            log_frame,
            height=8,
            wrap=tk.WORD
        )
        self.transfer_log.grid(row=0, column=0, sticky="nsew")
    
    def create_status_bar(self):
        self.status_var = tk.StringVar(value="Ready")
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
    
    def log_scan(self, message):
        self.scan_log.insert("end", f"[{datetime.now().strftime('%H:%M:%S')}] {message}\n")
        self.scan_log.see("end")
        self.root.update_idletasks()
    
    def log_transfer(self, message):
        self.transfer_log.insert("end", f"[{datetime.now().strftime('%H:%M:%S')}] {message}\n")
        self.transfer_log.see("end")
        self.root.update_idletasks()
    
    # Utility functions
    def get_local_ip(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            return "127.0.0.1"
    
    def get_hostname(self, ip):
        try:
            return socket.gethostbyaddr(ip)[0]
        except:
            return "Unknown"
    
    # Scanner functions
    def start_scan(self):
        thread = threading.Thread(target=self.scan_network, daemon=True)
        thread.start()
    
    def scan_network(self):
        self.log_scan("开始扫描网络...")
        self.update_status("正在扫描网络设备...")
        
        # Clear previous results
        for item in self.device_tree.get_children():
            self.device_tree.delete(item)
        
        self.scanned_devices = []
        ip_parts = self.get_local_ip().split('.')
        network_base = '.'.join(ip_parts[:3])
        
        # Scan using ping
        found_devices = []
        threads = []
        
        def ping_host(ip):
            try:
                param = '-n' if platform.system().lower() == 'windows' else '-c'
                timeout_param = '-w' if platform.system().lower() == 'windows' else '-W'
                
                result = subprocess.run(
                    ['ping', param, '1', timeout_param, '1', ip],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                
                if result.returncode == 0:
                    hostname = self.get_hostname(ip)
                    found_devices.append({'ip': ip, 'hostname': hostname})
                    self.log_scan(f"发现设备: {ip} ({hostname})")
            except:
                pass
        
        # Create threads
        for i in range(1, 255):
            ip = f"{network_base}.{i}"
            t = threading.Thread(target=ping_host, args=(ip,))
            threads.append(t)
        
        # Start in batches
        batch_size = 50
        for i in range(0, len(threads), batch_size):
            batch = threads[i:i+batch_size]
            for t in batch:
                t.start()
            for t in batch:
                t.join()
            
            progress = min(100, int((i + batch_size) / len(threads) * 100))
            self.update_status(f"扫描进度: {progress}%")
        
        # Update UI
        self.scanned_devices = found_devices
        for idx, device in enumerate(found_devices, 1):
            self.device_tree.insert(
                "",
                "end",
                values=(idx, device['ip'], "N/A", device['hostname'])
            )
        
        self.log_scan(f"扫描完成，发现 {len(found_devices)} 个设备")
        self.update_status(f"扫描完成 - 发现 {len(found_devices)} 个设备")
    
    def save_scan_results(self):
        if not self.scanned_devices:
            messagebox.showwarning("警告", "没有可保存的扫描结果")
            return
        
        filename = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        
        if filename:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(self.scanned_devices, f, ensure_ascii=False, indent=2)
            messagebox.showinfo("成功", f"结果已保存到:\n{filename}")
    
    def clear_scan_results(self):
        for item in self.device_tree.get_children():
            self.device_tree.delete(item)
        self.scanned_devices = []
        self.scan_log.delete(1.0, "end")
    
    # WiFi functions
    def get_wifi_passwords(self):
        if platform.system() != 'Windows':
            messagebox.showerror("错误", "此功能仅在Windows系统上可用")
            return
        
        thread = threading.Thread(target=self._get_wifi_passwords_thread, daemon=True)
        thread.start()
    
    def _get_wifi_passwords_thread(self):
        self.update_status("正在获取WiFi密码...")
        
        # Clear previous
        for item in self.wifi_tree.get_children():
            self.wifi_tree.delete(item)
        self.wifi_data = []
        
        try:
            # Get profiles using netsh
            command = "netsh wlan show profiles"
            result = subprocess.run(command, capture_output=True, shell=True)
            
            # Decode output with different encodings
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
            
            # Find WiFi names - support both English and Chinese
            profiles = re.findall(r"All User Profile\s*:\s(.*)", output)
            if not profiles:
                profiles = re.findall(r"所有用户配置文件\s*:\s(.*)", output)
            
            wifi_names = [p.strip() for p in profiles if p.strip()]
            
            if not wifi_names:
                self.update_status("未找到WiFi配置文件")
                return
            
            self.update_status(f"找到 {len(wifi_names)} 个WiFi配置")
            
            for idx, wifi_name in enumerate(wifi_names, 1):
                try:
                    # Escape special characters in WiFi name
                    safe_name = wifi_name.replace('"', '\\"')
                    command = f'netsh wlan show profile name="{safe_name}" key=clear'
                    result = subprocess.run(command, capture_output=True, shell=True)
                    
                    # Decode output
                    profile_output = None
                    for encoding in ['utf-8', 'gbk', 'gb2312', 'cp936']:
                        try:
                            profile_output = result.stdout.decode(encoding, errors='ignore')
                            break
                        except:
                            continue
                    
                    if not profile_output:
                        continue
                    
                    # Find password - try multiple patterns
                    password = None
                    
                    # Pattern 1: Key Content (English)
                    match = re.search(r"Key Content\s*:\s*(.+)", profile_output)
                    if match:
                        password = match.group(1).strip()
                    
                    # Pattern 2: 关键内容 (Chinese)
                    if not password:
                        match = re.search(r"关键内容\s*:\s*(.+)", profile_output)
                        if match:
                            password = match.group(1).strip()
                    
                    # Pattern 3: Security key (alternative)
                    if not password:
                        match = re.search(r"Security key\s*:\s*(.+)", profile_output)
                        if match:
                            password = match.group(1).strip()
                    
                    # If no password found, check if it's open network
                    if not password:
                        if "Open" in profile_output or "开放" in profile_output:
                            password = "(开放网络)"
                        else:
                            password = "(无法获取 - 可能需要管理员权限)"
                    
                    self.wifi_data.append({'name': wifi_name, 'password': password})
                    self.wifi_tree.insert("", "end", values=(idx, wifi_name, password))
                    
                    self.update_status(f"[{idx}/{len(wifi_names)}] {wifi_name}")
                    
                except Exception as e:
                    self.wifi_data.append({'name': wifi_name, 'password': f"(错误: {str(e)})"})
                    self.wifi_tree.insert("", "end", values=(idx, wifi_name, "(获取失败)"))
            
            self.update_status(f"已获取 {len(wifi_names)} 个WiFi信息")
            
        except Exception as e:
            messagebox.showerror("错误", f"获取WiFi密码失败:\n{str(e)}\n\n请以管理员身份运行程序")
            self.update_status("获取WiFi密码失败 - 请使用管理员权限运行")
    
    def export_wifi_passwords(self):
        if not self.wifi_data:
            messagebox.showwarning("警告", "没有可导出的WiFi密码")
            return
        
        filename = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        
        if filename:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(self.wifi_data, f, ensure_ascii=False, indent=2)
            messagebox.showinfo("成功", f"WiFi密码已导出到:\n{filename}")
    
    def clear_wifi_results(self):
        for item in self.wifi_tree.get_children():
            self.wifi_tree.delete(item)
        self.wifi_data = []
    
    # File server functions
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
            
            url = f"http://{self.get_local_ip()}:{port}"
            self.server_url_label.config(text=f"访问地址: {url}")
            self.update_status(f"文件服务器运行中: {url}")
            
        except Exception as e:
            messagebox.showerror("错误", f"启动服务器失败:\n{str(e)}")
    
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
            url = f"http://{self.get_local_ip()}:{self.port_var.get()}"
            webbrowser.open(url)
        else:
            messagebox.showwarning("警告", "服务器未运行")
    
    # File transfer functions
    def select_send_file(self):
        filename = filedialog.askopenfilename()
        if filename:
            self.send_file_var.set(filename)
    
    def select_receive_directory(self):
        directory = filedialog.askdirectory()
        if directory:
            self.receive_dir_var.set(directory)
    
    def send_file(self):
        target_ip = self.target_ip_var.get().strip()
        file_path = self.send_file_var.get().strip()
        
        if not target_ip:
            messagebox.showwarning("警告", "请输入目标IP地址")
            return
        
        if not file_path or not os.path.exists(file_path):
            messagebox.showwarning("警告", "请选择有效的文件")
            return
        
        thread = threading.Thread(
            target=self._send_file_thread,
            args=(file_path, target_ip, 9000),
            daemon=True
        )
        thread.start()
    
    def _send_file_thread(self, file_path, target_ip, target_port):
        try:
            self.log_transfer(f"开始发送文件到 {target_ip}:{target_port}")
            
            filename = os.path.basename(file_path)
            filesize = os.path.getsize(file_path)
            
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(10)
            sock.connect((target_ip, target_port))
            
            file_info = f"{filename}|{filesize}".encode('utf-8')
            sock.sendall(len(file_info).to_bytes(4, 'big'))
            sock.sendall(file_info)
            
            sent = 0
            with open(file_path, 'rb') as f:
                while True:
                    chunk = f.read(8192)
                    if not chunk:
                        break
                    sock.sendall(chunk)
                    sent += len(chunk)
                    progress = (sent / filesize) * 100
                    self.update_status(f"发送进度: {progress:.1f}%")
            
            sock.close()
            self.log_transfer(f"文件发送成功: {filename}")
            messagebox.showinfo("成功", f"文件发送成功:\n{filename}")
            
        except Exception as e:
            self.log_transfer(f"发送失败: {str(e)}")
            messagebox.showerror("错误", f"发送失败:\n{str(e)}")
    
    def toggle_file_receiver(self):
        if self.file_receiver_running:
            self.stop_file_receiver()
        else:
            self.start_file_receiver()
    
    def start_file_receiver(self):
        try:
            port = int(self.receive_port_var.get())
            save_dir = self.receive_dir_var.get()
            
            if not os.path.exists(save_dir):
                os.makedirs(save_dir)
            
            self.file_receiver_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.file_receiver_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.file_receiver_socket.bind(('0.0.0.0', port))
            self.file_receiver_socket.listen(5)
            self.file_receiver_socket.settimeout(1)
            
            self.file_receiver_running = True
            self.receive_btn.config(text="停止接收服务")
            self.receive_status_label.config(
                text=f"接收服务运行中 - 地址: {self.get_local_ip()}:{port}",
                foreground="green"
            )
            
            self.log_transfer(f"接收服务启动: {self.get_local_ip()}:{port}")
            self.update_status(f"文件接收服务运行中: {self.get_local_ip()}:{port}")
            
            # Start receiver thread
            thread = threading.Thread(target=self._file_receiver_loop, args=(save_dir,), daemon=True)
            thread.start()
            
        except Exception as e:
            messagebox.showerror("错误", f"启动接收服务失败:\n{str(e)}")
    
    def _file_receiver_loop(self, save_dir):
        while self.file_receiver_running:
            try:
                client, addr = self.file_receiver_socket.accept()
                self.log_transfer(f"连接来自: {addr[0]}")
                
                thread = threading.Thread(
                    target=self._handle_incoming_file,
                    args=(client, save_dir),
                    daemon=True
                )
                thread.start()
            except socket.timeout:
                continue
            except Exception as e:
                if self.file_receiver_running:
                    self.log_transfer(f"接收错误: {str(e)}")
                break
    
    def _handle_incoming_file(self, client_socket, save_dir):
        try:
            info_len = int.from_bytes(client_socket.recv(4), 'big')
            file_info = client_socket.recv(info_len).decode('utf-8')
            filename, filesize = file_info.split('|')
            filesize = int(filesize)
            
            filename = os.path.basename(filename)
            filepath = os.path.join(save_dir, filename)
            
            self.log_transfer(f"接收文件: {filename} ({filesize} bytes)")
            
            received = 0
            with open(filepath, 'wb') as f:
                while received < filesize:
                    chunk = client_socket.recv(8192)
                    if not chunk:
                        break
                    f.write(chunk)
                    received += len(chunk)
            
            self.log_transfer(f"文件接收完成: {filepath}")
            messagebox.showinfo("成功", f"接收到文件:\n{filename}")
            
        except Exception as e:
            self.log_transfer(f"接收失败: {str(e)}")
        finally:
            client_socket.close()
    
    def stop_file_receiver(self):
        self.file_receiver_running = False
        if self.file_receiver_socket:
            self.file_receiver_socket.close()
            self.file_receiver_socket = None
        
        self.receive_btn.config(text="启动接收服务")
        self.receive_status_label.config(text="接收服务已停止", foreground="red")
        self.log_transfer("接收服务已停止")
        self.update_status("文件接收服务已停止")
    
    def show_about(self):
        messagebox.showinfo(
            "关于",
            "局域网设备管理工具 v1.0\n\n"
            "功能:\n"
            "- 扫描局域网设备\n"
            "- 查看已保存的WiFi密码\n"
            "- HTTP文件共享服务\n"
            "- 设备间文件传输\n\n"
            "注意: 部分功能需要管理员权限"
        )


class FileServerHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # Disable default logging
    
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
            self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
            self.send_header('Content-Length', str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        except Exception as e:
            self.send_error(500, str(e))
    
    def send_file_list(self):
        server = self.server
        shared_dir = getattr(server, 'shared_directory', '.')
        
        html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>File Sharing</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 40px; background: #f5f5f5; }}
        .container {{ max-width: 800px; margin: 0 auto; background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        h1 {{ color: #333; border-bottom: 2px solid #4CAF50; padding-bottom: 10px; }}
        .upload-section {{ background: #e8f5e9; padding: 20px; border-radius: 8px; margin: 20px 0; }}
        .file-list {{ margin-top: 20px; }}
        .file-item {{ padding: 10px; border-bottom: 1px solid #eee; display: flex; justify-content: space-between; align-items: center; }}
        .file-item:hover {{ background: #f9f9f9; }}
        .btn {{ background: #4CAF50; color: white; padding: 8px 16px; text-decoration: none; border-radius: 4px; display: inline-block; margin: 5px; border: none; cursor: pointer; }}
        .btn:hover {{ background: #45a049; }}
        .info {{ color: #666; font-size: 14px; margin: 10px 0; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>File Sharing</h1>
        <div class="info">
            <p><strong>Server:</strong> {self.server.server_address[0]}:{self.server.server_address[1]}</p>
            <p><strong>Directory:</strong> {os.path.abspath(shared_dir)}</p>
        </div>
        <div class="upload-section">
            <h3>Upload File</h3>
            <form action="/upload" method="post" enctype="multipart/form-data">
                <input type="file" name="file" multiple>
                <button type="submit" class="btn">Upload</button>
            </form>
        </div>
        <div class="file-list">
            <h3>File List</h3>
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
                    html += f'''<div class="file-item">
                <span>{filename} <small style="color: #999;">({size})</small></span>
                <a href="/download/{encoded_path}" class="btn">Download</a>
            </div>'''
            else:
                html += '<p style="color: #999;">Directory is empty</p>'
        except Exception as e:
            html += f'<p style="color: red;">Error: {e}</p>'
        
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
            self.wfile.write(b"<html><body><h1>Upload Successful!</h1><a href='/'>Back</a></body></html>")
            
        except Exception as e:
            self.send_error(500, str(e))
    
    def format_size(self, size):
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.2f} {unit}"
            size /= 1024
        return f"{size:.2f} TB"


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
