#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
局域网设备管理工具 - 图形界面版
支持 LocalSend 风格的文件传输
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

# 常量
DISCOVERY_PORT = 50000  # 设备发现端口
FILE_TRANSFER_PORT = 50001  # 文件传输端口
BROADCAST_INTERVAL = 5  # 广播间隔（秒）

class LanToolGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("局域网设备管理工具 v2.0")
        self.root.geometry("1000x750")
        self.root.minsize(900, 650)
        
        # 变量
        self.server_running = False
        self.http_server = None
        self.discovery_running = False
        self.transfer_running = False
        self.discovered_devices = {}  # {ip: {name, last_seen}}
        self.scanned_devices = []
        self.receive_dir = os.path.join(os.path.expanduser("~"), "Downloads", "LAN_接收文件")
        
        # 创建接收目录
        if not os.path.exists(self.receive_dir):
            os.makedirs(self.receive_dir)
        
        self.discovery_socket = None
        self.transfer_socket = None
        
        # 先获取本地信息（界面创建需要用到）
        self.local_ip = self.get_local_ip()
        self.hostname = socket.gethostname()
        
        # 创建界面
        self.create_menu()
        self.create_main_frame()
        self.create_status_bar()
        
        self.update_status("就绪 - 本机IP: " + self.local_ip)
        
        # 自动启动服务
        self.start_discovery_service()
        self.start_transfer_service()
        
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
        title_frame = ttk.Frame(main_frame)
        title_frame.grid(row=0, column=0, pady=5, sticky="ew")
        
        title_label = ttk.Label(
            title_frame, 
            text="局域网设备管理工具",
            font=("Microsoft YaHei", 16, "bold")
        )
        title_label.pack(side="left")
        
        self.my_ip_label = ttk.Label(
            title_frame,
            text="本机IP: " + self.local_ip,
            foreground="gray"
        )
        self.my_ip_label.pack(side="right")
        
        # 创建标签页
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.grid(row=1, column=0, sticky="nsew", pady=5)
        
        # 标签页1: 快速传输
        self.create_transfer_tab()
        
        # 标签页2: 设备扫描
        self.create_scanner_tab()
        
        # 标签页3: WiFi密码
        self.create_wifi_tab()
        
        # 标签页4: 文件共享
        self.create_file_server_tab()
    
    def create_transfer_tab(self):
        transfer_frame = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(transfer_frame, text="快速传输")
        
        transfer_frame.columnconfigure(0, weight=1)
        transfer_frame.columnconfigure(1, weight=2)
        transfer_frame.rowconfigure(1, weight=1)
        
        # 文件选择区域
        top_frame = ttk.Frame(transfer_frame)
        top_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=5)
        top_frame.columnconfigure(0, weight=1)
        
        file_frame = ttk.LabelFrame(top_frame, text="选择要发送的文件", padding="10")
        file_frame.grid(row=0, column=0, sticky="ew", padx=5)
        file_frame.columnconfigure(0, weight=1)
        
        self.selected_file_var = tk.StringVar()
        file_entry = ttk.Entry(file_frame, textvariable=self.selected_file_var, state="readonly")
        file_entry.grid(row=0, column=0, sticky="ew", padx=5)
        
        ttk.Button(
            file_frame,
            text="浏览...",
            command=self.select_transfer_file
        ).grid(row=0, column=1, padx=5)
        
        # 设备列表（左侧）
        device_frame = ttk.LabelFrame(transfer_frame, text="在线设备（自动发现）", padding="5")
        device_frame.grid(row=1, column=0, sticky="nsew", padx=5, pady=5)
        device_frame.columnconfigure(0, weight=1)
        device_frame.rowconfigure(0, weight=1)
        
        list_frame = ttk.Frame(device_frame)
        list_frame.grid(row=0, column=0, sticky="nsew")
        list_frame.columnconfigure(0, weight=1)
        list_frame.rowconfigure(0, weight=1)
        
        self.device_listbox = tk.Listbox(
            list_frame,
            font=("Microsoft YaHei", 10),
            selectmode="single"
        )
        self.device_listbox.grid(row=0, column=0, sticky="nsew")
        
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.device_listbox.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.device_listbox.config(yscrollcommand=scrollbar.set)
        
        self.device_listbox.bind("<Double-Button-1>", lambda e: self.send_to_selected_device())
        
        # 按钮
        btn_frame = ttk.Frame(device_frame)
        btn_frame.grid(row=1, column=0, pady=5)
        
        ttk.Button(
            btn_frame,
            text="发送到选中设备",
            command=self.send_to_selected_device
        ).pack(side="left", padx=5)
        
        ttk.Button(
            btn_frame,
            text="刷新列表",
            command=self.refresh_devices
        ).pack(side="left", padx=5)
        
        # 传输日志（右侧）
        log_frame = ttk.LabelFrame(transfer_frame, text="传输记录", padding="5")
        log_frame.grid(row=1, column=1, sticky="nsew", padx=5, pady=5)
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        
        self.transfer_log = scrolledtext.ScrolledText(
            log_frame,
            wrap=tk.WORD,
            font=("Consolas", 9)
        )
        self.transfer_log.grid(row=0, column=0, sticky="nsew")
        
        # 接收目录设置
        recv_frame = ttk.LabelFrame(transfer_frame, text="接收设置", padding="5")
        recv_frame.grid(row=2, column=0, columnspan=2, sticky="ew", pady=5)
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
        log_frame = ttk.LabelFrame(scanner_frame, text="日志", padding="5")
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
    
    def log_scan(self, message):
        self.scan_log.insert("end", "[" + datetime.now().strftime('%H:%M:%S') + "] " + message + "\n")
        self.scan_log.see("end")
        self.root.update_idletasks()
    
    def log_transfer(self, message):
        self.transfer_log.insert("end", "[" + datetime.now().strftime('%H:%M:%S') + "] " + message + "\n")
        self.transfer_log.see("end")
        self.root.update_idletasks()
    
    # ==================== 设备发现服务（LocalSend风格） ====================
    
    def start_discovery_service(self):
        """启动设备发现服务"""
        self.discovery_running = True
        
        broadcast_thread = threading.Thread(target=self._broadcast_presence, daemon=True)
        broadcast_thread.start()
        
        listener_thread = threading.Thread(target=self._listen_for_devices, daemon=True)
        listener_thread.start()
        
        cleanup_thread = threading.Thread(target=self._cleanup_devices, daemon=True)
        cleanup_thread.start()
        
        self.log_transfer("设备发现服务已启动")
    
    def _broadcast_presence(self):
        """广播本机存在"""
        while self.discovery_running:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                
                message = json.dumps({
                    "type": "discovery",
                    "hostname": self.hostname,
                    "ip": self.local_ip,
                    "version": "2.0"
                })
                
                sock.sendto(message.encode(), ('<broadcast>', DISCOVERY_PORT))
                sock.close()
                
                time.sleep(BROADCAST_INTERVAL)
            except Exception as e:
                if self.discovery_running:
                    time.sleep(1)
    
    def _listen_for_devices(self):
        """监听其他设备的广播"""
        try:
            self.discovery_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.discovery_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.discovery_socket.bind(('', DISCOVERY_PORT))
            self.discovery_socket.settimeout(1)
            
            while self.discovery_running:
                try:
                    data, addr = self.discovery_socket.recvfrom(1024)
                    ip = addr[0]
                    
                    if ip == self.local_ip:
                        continue
                    
                    try:
                        message = json.loads(data.decode())
                        if message.get("type") == "discovery":
                            hostname = message.get("hostname", "未知设备")
                            self.discovered_devices[ip] = {
                                "hostname": hostname,
                                "last_seen": time.time()
                            }
                            self.update_device_list()
                    except:
                        pass
                except socket.timeout:
                    continue
                except Exception as e:
                    if self.discovery_running:
                        break
        except Exception as e:
            self.log_transfer("发现服务错误: " + str(e))
    
    def _cleanup_devices(self):
        """清理离线设备"""
        while self.discovery_running:
            current_time = time.time()
            removed = False
            
            offline_threshold = 15
            for ip in list(self.discovered_devices.keys()):
                if current_time - self.discovered_devices[ip]["last_seen"] > offline_threshold:
                    del self.discovered_devices[ip]
                    removed = True
            
            if removed:
                self.update_device_list()
            
            time.sleep(5)
    
    def update_device_list(self):
        """更新设备列表显示"""
        self.root.after(0, self._update_device_list_ui)
    
    def _update_device_list_ui(self):
        """在UI线程更新设备列表"""
        self.device_listbox.delete(0, tk.END)
        
        for ip, info in sorted(self.discovered_devices.items()):
            hostname = info["hostname"]
            display_text = hostname + " (" + ip + ")"
            self.device_listbox.insert(tk.END, display_text)
        
        if not self.discovered_devices:
            self.device_listbox.insert(tk.END, "未发现其他设备...")
    
    def refresh_devices(self):
        """手动刷新设备列表"""
        self.discovered_devices.clear()
        self.update_device_list()
        self.log_transfer("刷新设备列表...")
    
    # ==================== 文件传输服务 ====================
    
    def start_transfer_service(self):
        """启动文件接收服务"""
        self.transfer_running = True
        
        thread = threading.Thread(target=self._transfer_listener, daemon=True)
        thread.start()
        
        self.log_transfer("文件接收服务已启动 (端口 " + str(FILE_TRANSFER_PORT) + ")")
        self.update_status("就绪 - 接收目录: " + self.receive_dir)
    
    def _transfer_listener(self):
        """监听文件传输请求"""
        try:
            self.transfer_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.transfer_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.transfer_socket.bind(('0.0.0.0', FILE_TRANSFER_PORT))
            self.transfer_socket.listen(5)
            
            while self.transfer_running:
                try:
                    self.transfer_socket.settimeout(1)
                    client, addr = self.transfer_socket.accept()
                    
                    thread = threading.Thread(
                        target=self._handle_receive,
                        args=(client, addr),
                        daemon=True
                    )
                    thread.start()
                except socket.timeout:
                    continue
                except Exception as e:
                    if self.transfer_running:
                        break
        except Exception as e:
            self.log_transfer("传输服务错误: " + str(e))
    
    def _handle_receive(self, client_socket, addr):
        """处理接收到的文件"""
        try:
            client_socket.settimeout(30)
            info_len = int.from_bytes(client_socket.recv(4), 'big')
            file_info = json.loads(client_socket.recv(info_len).decode())
            
            filename = file_info["filename"]
            filesize = file_info["filesize"]
            sender = file_info.get("sender", "未知设备")
            
            filename = os.path.basename(filename)
            filepath = os.path.join(self.receive_dir, filename)
            
            # 检查重名文件
            base, ext = os.path.splitext(filename)
            counter = 1
            while os.path.exists(filepath):
                filepath = os.path.join(self.receive_dir, base + "_" + str(counter) + ext)
                counter += 1
            
            self.log_transfer("接收来自 " + sender + " 的文件: " + filename + " (" + self.format_size(filesize) + ")")
            self.update_status("接收中: " + filename)
            
            received = 0
            with open(filepath, 'wb') as f:
                while received < filesize:
                    chunk_size = min(8192, filesize - received)
                    chunk = client_socket.recv(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    received += len(chunk)
            
            client_socket.sendall(b"OK")
            
            self.log_transfer("✓ 文件已保存: " + filepath)
            self.update_status("已接收: " + filename)
            
            # 显示通知
            self.root.after(0, lambda: messagebox.showinfo(
                "文件接收成功",
                "来自: " + sender + "\n文件: " + filename + "\n保存位置: " + filepath
            ))
            
        except Exception as e:
            self.log_transfer("接收失败: " + str(e))
        finally:
            client_socket.close()
    
    def select_transfer_file(self):
        """选择要发送的文件"""
        filename = filedialog.askopenfilename()
        if filename:
            self.selected_file_var.set(filename)
            self.log_transfer("已选择: " + os.path.basename(filename))
    
    def send_to_selected_device(self):
        """发送文件到选中的设备"""
        selection = self.device_listbox.curselection()
        if not selection:
            messagebox.showwarning("提示", "请先选择一个设备")
            return
        
        file_path = self.selected_file_var.get()
        if not file_path or not os.path.exists(file_path):
            messagebox.showwarning("提示", "请先选择要发送的文件")
            return
        
        idx = selection[0]
        if idx >= len(self.discovered_devices):
            messagebox.showwarning("提示", "无效的设备选择")
            return
        
        target_ip = list(self.discovered_devices.keys())[idx]
        target_info = self.discovered_devices[target_ip]
        
        thread = threading.Thread(
            target=self._send_file,
            args=(file_path, target_ip, target_info["hostname"]),
            daemon=True
        )
        thread.start()
    
    def _send_file(self, file_path, target_ip, target_name):
        """发送文件"""
        try:
            filename = os.path.basename(file_path)
            filesize = os.path.getsize(file_path)
            
            self.log_transfer("发送 " + filename + " 到 " + target_name + " (" + target_ip + ")...")
            self.update_status("发送中: " + filename + " -> " + target_name)
            
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(30)
            sock.connect((target_ip, FILE_TRANSFER_PORT))
            
            file_info = json.dumps({
                "filename": filename,
                "filesize": filesize,
                "sender": self.hostname
            })
            
            info_bytes = file_info.encode()
            sock.sendall(len(info_bytes).to_bytes(4, 'big'))
            sock.sendall(info_bytes)
            
            sent = 0
            with open(file_path, 'rb') as f:
                while True:
                    chunk = f.read(8192)
                    if not chunk:
                        break
                    sock.sendall(chunk)
                    sent += len(chunk)
                    progress = (sent / filesize) * 100
                    self.update_status("发送进度: " + str(round(progress, 1)) + "%")
            
            sock.settimeout(10)
            ack = sock.recv(2)
            sock.close()
            
            if ack == b"OK":
                self.log_transfer("✓ 发送成功: " + filename)
                self.update_status("发送完成: " + filename)
                self.root.after(0, lambda: messagebox.showinfo("成功", "文件发送成功:\n" + filename))
            else:
                raise Exception("未收到确认")
            
        except Exception as e:
            self.log_transfer("✗ 发送失败: " + str(e))
            self.update_status("发送失败")
            self.root.after(0, lambda: messagebox.showerror("错误", "发送失败:\n" + str(e)))
    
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
    
    # ==================== 工具函数 ====================
    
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
            return "未知"
    
    def format_size(self, size):
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return str(round(size, 2)) + " " + unit
            size /= 1024
        return str(round(size, 2)) + " TB"
    
    # ==================== 扫描器功能 ====================
    
    def start_scan(self):
        thread = threading.Thread(target=self.scan_network, daemon=True)
        thread.start()
    
    def scan_network(self):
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
                
                result = subprocess.run(
                    ['ping', param, '1', timeout_param, '1', ip],
                    capture_output=True,
                    text=True,
                    timeout=5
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
    
    # ==================== WiFi功能 ====================
    
    def get_wifi_passwords(self):
        if platform.system() != 'Windows':
            messagebox.showerror("错误", "此功能仅在Windows系统上可用")
            return
        
        thread = threading.Thread(target=self._get_wifi_passwords_thread, daemon=True)
        thread.start()
    
    def _get_wifi_passwords_thread(self):
        self.update_status("正在获取WiFi密码...")
        
        for item in self.wifi_tree.get_children():
            self.wifi_tree.delete(item)
        self.wifi_data = []
        
        try:
            command = "netsh wlan show profiles"
            result = subprocess.run(command, capture_output=True, shell=True)
            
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
                    result = subprocess.run(command, capture_output=True, shell=True)
                    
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
        self.discovery_running = False
        self.transfer_running = False
        
        if self.discovery_socket:
            self.discovery_socket.close()
        if self.transfer_socket:
            self.transfer_socket.close()
        if self.http_server:
            self.http_server.shutdown()
        
        self.root.destroy()
    
    def show_about(self):
        messagebox.showinfo(
            "关于",
            "局域网设备管理工具 v2.0\n\n"
            "功能:\n"
            "- 自动发现局域网设备 (LocalSend风格)\n"
            "- 快速文件传输\n"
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
