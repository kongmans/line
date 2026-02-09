#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LocalSend 优化版 - 简洁日志 + LocalSend风格链接分享
"""

import os
import sys
import socket
import threading
import json
import time
import struct
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext
import webbrowser

# 配置
DISCOVERY_PORT = 53317
TRANSFER_PORT = 53318
LINK_SHARE_PORT = 53320  # 链接分享专用端口
BROADCAST_INTERVAL = 2
DEVICE_TIMEOUT = 10
MULTICAST_GROUP = '239.255.255.250'

class LocalSendApp:
    def __init__(self, root):
        self.root = root
        self.root.title("LocalSend - 局域网文件传输")
        self.root.geometry("1000x800")
        self.root.minsize(900, 700)
        
        # 信息
        self.my_ip = self.get_local_ip()
        self.my_name = socket.gethostname()
        self.alias = self.my_name
        
        # 数据
        self.devices = {}  # {ip: {name, alias, last_seen, first_seen}}
        self.running = True
        self.receive_dir = os.path.join(os.path.expanduser("~"), "Downloads", "LocalSend")
        os.makedirs(self.receive_dir, exist_ok=True)
        
        # Socket
        self.discovery_sock = None
        self.transfer_sock = None
        self.link_share_sock = None
        
        # 链接分享数据
        self.share_code = None  # 分享码
        self.share_files_data = []  # 分享的文件信息
        
        # 创建UI
        self.create_ui()
        
        # 启动服务
        self.root.after(1000, self.start_services)
        
        # 关闭处理
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
    
    def create_ui(self):
        """创建界面"""
        main = ttk.Frame(self.root, padding="10")
        main.grid(row=0, column=0, sticky="nsew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main.columnconfigure(0, weight=1)
        main.rowconfigure(1, weight=1)
        
        # 标题栏
        header = ttk.Frame(main)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        
        left = ttk.Frame(header)
        left.pack(side="left")
        ttk.Label(left, text="📡 LocalSend", 
                 font=('Microsoft YaHei', 18, 'bold')).pack(anchor="w")
        ttk.Label(left, text=f"本机: {self.alias} | IP: {self.my_ip}", 
                 foreground="gray").pack(anchor="w")
        
        right = ttk.Frame(header)
        right.pack(side="right")
        self.alias_var = tk.StringVar(value=self.alias)
        ttk.Entry(right, textvariable=self.alias_var, width=20).pack()
        ttk.Label(right, text="设备名称", font=('Microsoft YaHei', 8),
                 foreground="gray").pack()
        
        # 标签页
        notebook = ttk.Notebook(main)
        notebook.grid(row=1, column=0, sticky="nsew")
        
        # 标签页1: 快速传输
        self.create_quick_transfer_tab(notebook)
        
        # 标签页2: 链接分享(LocalSend风格)
        self.create_link_share_tab(notebook)
    
    def create_quick_transfer_tab(self, notebook):
        """快速传输标签页"""
        tab = ttk.Frame(notebook, padding="10")
        notebook.add(tab, text="⚡ 快速传输")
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
        self.device_list.heading('status', text='状态')
        self.device_list.column('name', width=120)
        self.device_list.column('ip', width=100)
        self.device_list.column('status', width=60)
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
        right = ttk.LabelFrame(paned, text="日志", padding="5")
        paned.add(right, weight=2)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)
        
        self.log_text = scrolledtext.ScrolledText(right, wrap=tk.WORD, 
                                                 font=('Consolas', 9))
        self.log_text.grid(row=0, column=0, sticky="nsew")
    
    def create_link_share_tab(self, notebook):
        """链接分享标签页（改进版：在已知设备中搜索，支持单文件下载）"""
        tab = ttk.Frame(notebook, padding="10")
        notebook.add(tab, text="🔗 链接分享")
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
        
        # 右侧 - 接收方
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
        
        # 下载按钮区域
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
    
    def log(self, msg):
        """添加日志"""
        t = datetime.now().strftime('%H:%M:%S')
        self.log_text.insert('end', f"[{t}] {msg}\n")
        self.log_text.see('end')
        print(f"[{t}] {msg}")
    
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
    
    # ==================== 网络服务 ====================
    
    def start_services(self):
        """启动服务"""
        self.log("正在启动服务...")
        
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
        
        self.log(f"服务已启动 | IP: {self.my_ip}")
    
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
                            
                            # 简化日志：新设备显示发现，已有设备只刷新列表
                            if is_new:
                                self.log(f"+ {msg.get('alias', msg.get('name'))} ({ip})")
                            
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
                            
                            # 简化日志
                            if is_new:
                                self.log(f"+ {msg.get('alias', msg.get('name'))} ({ip})")
                            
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
                    self.log(f"+ 设备({ip})")
                    messagebox.showinfo("成功", f"已连接到: {ip}")
                
            except Exception as e:
                self.log(f"! 连接失败: {ip}")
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
                    self.log(f"- 设备离线 ({ip})")
                self.update_device_list()
            
            time.sleep(3)
    
    def update_device_list(self):
        """更新设备列表"""
        def update():
            for item in self.device_list.get_children():
                self.device_list.delete(item)
            
            for ip, info in sorted(self.devices.items()):
                name = info.get('alias', info.get('name', '未知'))
                # 计算在线时间
                elapsed = int(time.time() - info.get('first_seen', time.time()))
                if elapsed < 60:
                    status = f"{elapsed}s"
                else:
                    status = f"{elapsed//60}m"
                self.device_list.insert('', 'end', values=(name, ip, status))
            
            if not self.devices:
                self.device_list.insert('', 'end', values=("未发现设备", "-", "-"))
        
        self.root.after(0, update)
    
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
                
                self.log(f"✓ {os.path.basename(filepath)}")
            
            conn.sendall(b'DONE')
            conn.close()
            
            messagebox.showinfo("完成", f"文件已保存到:\n{self.receive_dir}")
            
        except Exception as e:
            self.log(f"! 接收错误: {e}")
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
            self.log(f"📤 发送文件 {filename} 给 {addr[0]}")
        except Exception as e:
            self.log(f"! 发送文件失败: {e}")
            try:
                conn.close()
            except:
                pass
    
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
                    # 发送分享信息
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
        import random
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
        
        self.log(f"分享码: {self.share_code} ({len(files)}个文件)")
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
            import random
            self.share_code = ''.join([str(random.randint(0, 9)) for _ in range(6)])
            
            self.share_files_data = [{
                'type': 'text',
                'content': text,
                'sender': self.alias_var.get()
            }]
            
            dialog.destroy()
            
            self.share_code_var.set(self.share_code)
            self.share_code_frame.grid()
            
            self.log(f"文本分享码: {self.share_code}")
            messagebox.showinfo("分享码已生成", f"分享码: {self.share_code}")
        
        ttk.Button(dialog, text="生成分享码", command=do_share).pack(pady=10)
    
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
            
            self.log("分享已取消")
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
        self.log(f"正在在已发现设备中查找分享码: {code}...")
        
        found = False
        share_info = None
        sender_ip = None
        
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
                
                sock.close()
            except:
                pass
        
        # 在主线程中更新UI显示结果
        self.root.after(0, lambda: self._show_recv_result(found, share_info, sender_ip, code))
    
    def get_network_ips(self):
        """获取网段内所有IP"""
        ip_parts = self.my_ip.split('.')
        ips = []
        for i in range(1, 255):
            ips.append(f"{ip_parts[0]}.{ip_parts[1]}.{ip_parts[2]}.{i}")
        return ips

    def _show_share_files_summary(self):
        """显示分享文件的简化列表"""
        if not self.share_files_data:
            return
        
        # 显示文件列表框架
        self.share_files_list_frame.grid()
        
        # 构建文件列表文本
        total_size = sum(f.get('size', 0) for f in self.share_files_data)
        file_count = len(self.share_files_data)
        
        text = f"共 {file_count} 个文件，总大小: {self._format_size(total_size)}\n"
        for i, file_info in enumerate(self.share_files_data[:5], 1):  # 最多显示5个
            name = file_info.get('name', '未知')
            size = self._format_size(file_info.get('size', 0))
            text += f"  {i}. {name} ({size})\n"
        
        if file_count > 5:
            text += f"  ... 还有 {file_count - 5} 个文件"
        
        self.share_files_list_label.config(text=text)
    
    def _update_progress(self, progress, current_ip=None):
        """更新进度条（旧版兼容）"""
        if hasattr(self, 'recv_progress_var') and self.recv_progress_var:
            self.recv_progress_var.set(progress)
            if hasattr(self, 'recv_progress_label') and self.recv_progress_label:
                self.recv_progress_label.config(text=f"{int(progress)}%")
            if hasattr(self, 'recv_progress_status') and self.recv_progress_status and current_ip:
                self.recv_progress_status.config(text=f"正在扫描: {current_ip}")
    
    def _close_progress(self):
        """关闭进度条（旧版兼容）"""
        if hasattr(self, 'recv_progress_frame') and self.recv_progress_frame:
            try:
                self.recv_progress_frame.grid_remove()
            except:
                pass
    
    def _update_recv_progress(self, progress, device_name=None):
        """更新接收进度条（界面内显示）"""
        self.recv_progress_var.set(progress)
        self.recv_progress_label.config(text=f"{int(progress)}%")
        if device_name:
            self.recv_progress_status.config(text=f"正在搜索: {device_name}")
    
    def _show_recv_result(self, found, share_info, sender_ip, code):
        """在界面内显示搜索结果"""
        # 隐藏搜索进度条
        self.recv_progress_frame.grid_remove()
        
        if not found or not share_info:
            messagebox.showerror("未找到",
                f"未找到分享码: {code}\n\n"
                f"请确保:\n"
                f"1. 分享码输入正确\n"
                f"2. 对方程序正在运行\n"
                f"3. 双方在同一网络\n"
                f"4. 设备已在快速传输页面被发现")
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
        
        self.log(f"✓ 找到分享: {sender_name} ({len(files)}个文件)")
    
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
        
        self.log(f"✓ 接收文本来自 {sender}")
    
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
                    self.log(f"✓ {filename}")
                    
                except Exception as e:
                    self.log(f"! 下载失败: {e}")
            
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
                            
                            # 更新进度
                            current_total = downloaded_size + received
                            progress = (current_total / total_size) * 100 if total_size > 0 else 0
                            self.root.after(0, lambda p=progress: self._update_download_progress(p))
                    
                    sock.close()
                    downloaded_count += 1
                    downloaded_size += filesize
                    self.log(f"✓ {filename}")
                    
                except Exception as e:
                    self.log(f"! 下载失败: {e}")
            
            # 下载完成
            self.root.after(0, lambda: self._download_complete(downloaded_count, total_files, save_dir))
        
        threading.Thread(target=download, daemon=True).start()
    
    def _update_download_progress(self, progress):
        """更新下载进度"""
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
                        
                        # 更新进度
                        progress = (received / filesize) * 100 if filesize > 0 else 0
                        self.root.after(0, lambda p=progress: self._update_download_progress(p))
                
                sock.close()
                
                # 更新文件列表状态
                self.root.after(0, lambda: [
                    self.recv_files_tree.set(str(idx), 'status', '✓完成'),
                    self.download_status_label.config(text=f"下载完成: {filename}")
                ])
                
                self.log(f"✓ {filename}")
                
                self.root.after(0, lambda: messagebox.showinfo("完成", 
                    f"文件已下载\n保存到: {save_path}"))
                
            except Exception as e:
                self.log(f"! 下载失败: {e}")
                self.root.after(0, lambda: [
                    self.recv_files_tree.set(str(idx), 'status', '✗失败'),
                    self.download_status_label.config(text=f"下载失败: {e}")
                ])
                messagebox.showerror("错误", f"下载失败:\n{e}")
        
        threading.Thread(target=download, daemon=True).start()
    
    # ==================== 发送功能 ====================
    
    def send_files(self):
        files = filedialog.askopenfilenames(title="选择要发送的文件")
        if files:
            self.selected_files = list(files)
            self.show_send_dialog()
    
    def send_folder(self):
        folder = filedialog.askdirectory(title="选择要发送的文件夹")
        if folder:
            files = []
            for root_dir, dirs, filenames in os.walk(folder):
                for filename in filenames:
                    files.append(os.path.join(root_dir, filename))
            self.selected_files = files
            self.show_send_dialog()
    
    def show_send_dialog(self):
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
        try:
            file_list = []
            for filepath in files:
                file_list.append({
                    'name': os.path.basename(filepath),
                    'size': os.path.getsize(filepath),
                    'path': filepath
                })
            
            self.log(f"→ {target_name}...")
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
                    self.log(f"✓ {file_info['name']}")
                
                sock.settimeout(10)
                sock.recv(4)
                messagebox.showinfo("完成", f"已发送给 {target_name}")
            elif response == b'NO':
                messagebox.showinfo("被拒绝", f"{target_name} 拒绝了传输")
            
            sock.close()
            
        except Exception as e:
            self.log(f"! 发送失败: {e}")
            messagebox.showerror("错误", f"发送失败:\n{e}")
    
    def send_text(self):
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
    
    def refresh_devices(self):
        self.devices.clear()
        self.update_device_list()
        self.log("刷新设备列表...")
    
    def on_closing(self):
        self.running = False
        if self.transfer_sock:
            self.transfer_sock.close()
        if self.link_share_sock:
            self.link_share_sock.close()
        self.root.destroy()


def main():
    root = tk.Tk()
    app = LocalSendApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
