#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
局域网文件传输工具 - LocalSend风格
完全汉化版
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

# 常量
DISCOVERY_PORT = 50000      # 设备发现端口
TRANSFER_PORT = 50001       # 文件传输端口
BROADCAST_INTERVAL = 2      # 广播间隔（秒）
DEVICE_TIMEOUT = 10         # 设备超时时间（秒）

class TransferRequest:
    """传输请求类"""
    def __init__(self, sender_ip, sender_name, files, total_size, request_id):
        self.sender_ip = sender_ip
        self.sender_name = sender_name
        self.files = files  # [{name, size}]
        self.total_size = total_size
        self.request_id = request_id
        self.timestamp = time.time()

class LocalSendGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("局域网文件传输 - LocalSend风格")
        self.root.geometry("1100x800")
        self.root.minsize(1000, 700)
        
        # 设置窗口图标和样式
        self.setup_styles()
        
        # 变量
        self.my_ip = self.get_local_ip()
        self.my_name = socket.gethostname()
        self.devices = {}  # {ip: {name, last_seen}}
        self.pending_requests = {}  # {request_id: TransferRequest}
        self.transfer_history = []
        self.receive_dir = os.path.join(os.path.expanduser("~"), "Downloads", "LocalSend接收")
        
        # 创建接收目录
        if not os.path.exists(self.receive_dir):
            os.makedirs(self.receive_dir)
        
        # Socket
        self.discovery_socket = None
        self.transfer_socket = None
        self.running = False
        
        # 创建UI
        self.create_menu()
        self.create_main_frame()
        self.create_status_bar()
        
        # 启动服务
        self.start_services()
        
        # 关闭协议
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
    
    def setup_styles(self):
        """设置样式"""
        style = ttk.Style()
        style.configure('Accent.TButton', font=('Microsoft YaHei', 10, 'bold'))
        style.configure('Card.TFrame', background='white', relief='raised')
    
    def create_menu(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="文件", menu=file_menu)
        file_menu.add_command(label="发送文件", command=self.open_send_dialog)
        file_menu.add_command(label="发送文本", command=self.open_text_dialog)
        file_menu.add_separator()
        file_menu.add_command(label="打开接收文件夹", command=self.open_receive_folder)
        file_menu.add_separator()
        file_menu.add_command(label="退出", command=self.on_closing)
        
        view_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="查看", menu=view_menu)
        view_menu.add_command(label="传输历史", command=self.show_history)
        
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="帮助", menu=help_menu)
        help_menu.add_command(label="使用说明", command=self.show_help)
        help_menu.add_command(label="关于", command=self.show_about)
    
    def create_main_frame(self):
        # 主容器
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky="nsew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(1, weight=1)
        
        # 顶部信息栏
        header = ttk.Frame(main_frame)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        
        ttk.Label(header, text="局域网文件传输", 
                 font=('Microsoft YaHei', 18, 'bold')).pack(side="left")
        
        info_frame = ttk.Frame(header)
        info_frame.pack(side="right")
        
        ttk.Label(info_frame, text=f"本机: {self.my_name}", 
                 font=('Microsoft YaHei', 9)).pack(anchor="e")
        ttk.Label(info_frame, text=f"IP: {self.my_ip}", 
                 foreground="gray", font=('Microsoft YaHei', 9)).pack(anchor="e")
        
        # 创建笔记本
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.grid(row=1, column=0, sticky="nsew")
        
        # 传输页面
        self.create_transfer_page()
        
        # 设备页面
        self.create_devices_page()
        
        # 设置页面
        self.create_settings_page()
    
    def create_transfer_page(self):
        """创建传输页面 - 主要界面"""
        page = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(page, text="📤 传输")
        page.columnconfigure(0, weight=1)
        page.rowconfigure(1, weight=1)
        
        # 快速操作按钮
        btn_frame = ttk.Frame(page)
        btn_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        
        ttk.Button(btn_frame, text="📁 发送文件", 
                  command=self.open_send_dialog,
                  style='Accent.TButton').pack(side="left", padx=5)
        ttk.Button(btn_frame, text="📂 发送文件夹", 
                  command=self.send_folder).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="📝 发送文本", 
                  command=self.open_text_dialog).pack(side="left", padx=5)
        
        # 分割面板
        paned = ttk.PanedWindow(page, orient="horizontal")
        paned.grid(row=1, column=0, sticky="nsew")
        
        # 左侧 - 在线设备
        left_frame = ttk.LabelFrame(paned, text="在线设备", padding="5")
        paned.add(left_frame, weight=1)
        left_frame.columnconfigure(0, weight=1)
        left_frame.rowconfigure(0, weight=1)
        
        # 设备列表
        self.device_tree = ttk.Treeview(left_frame, columns=('name', 'ip'), 
                                       show='headings', height=15)
        self.device_tree.heading('name', text='设备名称')
        self.device_tree.heading('ip', text='IP地址')
        self.device_tree.column('name', width=150)
        self.device_tree.column('ip', width=120)
        self.device_tree.grid(row=0, column=0, sticky="nsew")
        
        scrollbar = ttk.Scrollbar(left_frame, orient="vertical", 
                                 command=self.device_tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.device_tree.config(yscrollcommand=scrollbar.set)
        
        # 设备列表按钮
        btn_container = ttk.Frame(left_frame)
        btn_container.grid(row=1, column=0, columnspan=2, pady=5)
        
        ttk.Button(btn_container, text="刷新", 
                  command=self.refresh_devices).pack(side="left", padx=2)
        ttk.Button(btn_container, text="发送给选中", 
                  command=self.send_to_selected).pack(side="left", padx=2)
        
        # 右侧 - 传输状态
        right_frame = ttk.LabelFrame(paned, text="传输状态", padding="5")
        paned.add(right_frame, weight=2)
        right_frame.columnconfigure(0, weight=1)
        right_frame.rowconfigure(0, weight=1)
        
        # 传输列表
        self.transfer_tree = ttk.Treeview(right_frame, 
                                         columns=('type', 'name', 'status', 'progress'),
                                         show='headings', height=10)
        self.transfer_tree.heading('type', text='类型')
        self.transfer_tree.heading('name', text='文件名')
        self.transfer_tree.heading('status', text='状态')
        self.transfer_tree.heading('progress', text='进度')
        self.transfer_tree.column('type', width=60)
        self.transfer_tree.column('name', width=200)
        self.transfer_tree.column('status', width=100)
        self.transfer_tree.column('progress', width=100)
        self.transfer_tree.grid(row=0, column=0, sticky="nsew")
        
        scrollbar2 = ttk.Scrollbar(right_frame, orient="vertical",
                                  command=self.transfer_tree.yview)
        scrollbar2.grid(row=0, column=1, sticky="ns")
        self.transfer_tree.config(yscrollcommand=scrollbar2.set)
        
        # 日志区域
        log_frame = ttk.LabelFrame(page, text="日志", padding="5")
        log_frame.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        log_frame.columnconfigure(0, weight=1)
        
        self.log_text = scrolledtext.ScrolledText(log_frame, height=6, 
                                                  wrap=tk.WORD, font=('Consolas', 9))
        self.log_text.grid(row=0, column=0, sticky="ew")
    
    def create_devices_page(self):
        """创建设备页面"""
        page = ttk.Frame(self.notebook, padding="10")
        self.notebook.add(page, text="📱 设备")
        page.columnconfigure(0, weight=1)
        page.rowconfigure(0, weight=1)
        
        # 设备扫描按钮
        btn_frame = ttk.Frame(page)
        btn_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        
        ttk.Button(btn_frame, text="🔍 扫描网络设备", 
                  command=self.scan_network).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="💾 保存结果", 
                  command=self.save_scan_results).pack(side="left", padx=5)
        
        # 扫描结果
        self.scan_tree = ttk.Treeview(page, 
                                     columns=('ip', 'mac', 'hostname'),
                                     show='headings')
        self.scan_tree.heading('ip', text='IP地址')
        self.scan_tree.heading('mac', text='MAC地址')
        self.scan_tree.heading('hostname', text='主机名')
        self.scan_tree.column('ip', width=150)
        self.scan_tree.column('mac', width=150)
        self.scan_tree.column('hostname', width=200)
        self.scan_tree.grid(row=1, column=0, sticky="nsew")
        
        scrollbar = ttk.Scrollbar(page, orient="vertical",
                                 command=self.scan_tree.yview)
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.scan_tree.config(yscrollcommand=scrollbar.set)
        
        # 扫描日志
        self.scan_log = scrolledtext.ScrolledText(page, height=8, wrap=tk.WORD)
        self.scan_log.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
    
    def create_settings_page(self):
        """创建设置页面"""
        page = ttk.Frame(self.notebook, padding="20")
        self.notebook.add(page, text="⚙️ 设置")
        
        # 接收设置
        recv_frame = ttk.LabelFrame(page, text="接收设置", padding="10")
        recv_frame.pack(fill="x", pady=10)
        
        ttk.Label(recv_frame, text="接收文件夹:").grid(row=0, column=0, sticky="w")
        self.recv_dir_var = tk.StringVar(value=self.receive_dir)
        ttk.Entry(recv_frame, textvariable=self.recv_dir_var, 
                 width=50).grid(row=0, column=1, padx=5)
        ttk.Button(recv_frame, text="浏览", 
                  command=self.change_receive_dir).grid(row=0, column=2)
        ttk.Button(recv_frame, text="打开", 
                  command=self.open_receive_folder).grid(row=0, column=3, padx=5)
        
        # 设备名称
        ttk.Label(recv_frame, text="设备名称:").grid(row=1, column=0, sticky="w", pady=10)
        self.device_name_var = tk.StringVar(value=self.my_name)
        ttk.Entry(recv_frame, textvariable=self.device_name_var, 
                 width=30).grid(row=1, column=1, sticky="w", padx=5)
        
        # 自动接收
        self.auto_accept_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(recv_frame, text="自动接收文件（无需确认）", 
                       variable=self.auto_accept_var).grid(row=2, column=0, 
                       columnspan=4, sticky="w", pady=5)
        
        # HTTP文件服务器
        server_frame = ttk.LabelFrame(page, text="HTTP文件服务器", padding="10")
        server_frame.pack(fill="x", pady=10)
        
        ttk.Label(server_frame, text="共享目录:").grid(row=0, column=0, sticky="w")
        self.share_dir_var = tk.StringVar(value=os.path.expanduser("~"))
        ttk.Entry(server_frame, textvariable=self.share_dir_var, 
                 width=50).grid(row=0, column=1, padx=5)
        ttk.Button(server_frame, text="浏览", 
                  command=self.select_share_dir).grid(row=0, column=2)
        
        ttk.Label(server_frame, text="端口:").grid(row=1, column=0, sticky="w", pady=10)
        self.server_port_var = tk.StringVar(value="8080")
        ttk.Entry(server_frame, textvariable=self.server_port_var, 
                 width=10).grid(row=1, column=1, sticky="w", padx=5)
        
        self.server_btn = ttk.Button(server_frame, text="启动服务器", 
                                    command=self.toggle_server)
        self.server_btn.grid(row=2, column=0, columnspan=3, pady=5)
        
        self.server_status = ttk.Label(server_frame, text="服务器已停止", 
                                      foreground="red")
        self.server_status.grid(row=3, column=0, columnspan=3)
    
    def create_status_bar(self):
        self.status_var = tk.StringVar(value=f"就绪 - 本机IP: {self.my_ip}")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, 
                              relief="sunken", anchor="w")
        status_bar.grid(row=1, column=0, sticky="ew")
    
    def log(self, message):
        """添加日志"""
        timestamp = datetime.now().strftime('%H:%M:%S')
        self.log_text.insert("end", f"[{timestamp}] {message}\n")
        self.log_text.see("end")
        self.root.update_idletasks()
    
    # ==================== 服务启动 ====================
    
    def start_services(self):
        """启动所有服务"""
        self.running = True
        
        # 启动发现服务
        threading.Thread(target=self.discovery_broadcast, daemon=True).start()
        threading.Thread(target=self.discovery_listener, daemon=True).start()
        threading.Thread(target=self.device_cleanup, daemon=True).start()
        
        # 启动传输服务
        threading.Thread(target=self.transfer_listener, daemon=True).start()
        
        self.log("服务已启动，正在监听设备...")
        self.update_status("就绪 - 等待设备连接...")
    
    def discovery_broadcast(self):
        """广播本机存在"""
        while self.running:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                
                msg = json.dumps({
                    'type': 'hello',
                    'name': self.device_name_var.get() if hasattr(self, 'device_name_var') else self.my_name,
                    'ip': self.my_ip,
                    'version': '1.0'
                })
                
                sock.sendto(msg.encode(), ('<broadcast>', DISCOVERY_PORT))
                sock.close()
                time.sleep(BROADCAST_INTERVAL)
            except:
                time.sleep(1)
    
    def discovery_listener(self):
        """监听设备广播"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(('', DISCOVERY_PORT))
            sock.settimeout(1)
            
            while self.running:
                try:
                    data, addr = sock.recvfrom(1024)
                    ip = addr[0]
                    
                    if ip == self.my_ip:
                        continue
                    
                    msg = json.loads(data.decode())
                    if msg.get('type') == 'hello':
                        name = msg.get('name', '未知设备')
                        self.devices[ip] = {
                            'name': name,
                            'last_seen': time.time()
                        }
                        self.update_device_list()
                except socket.timeout:
                    continue
                except:
                    pass
        except Exception as e:
            self.log(f"发现服务错误: {e}")
    
    def device_cleanup(self):
        """清理离线设备"""
        while self.running:
            current = time.time()
            removed = False
            for ip in list(self.devices.keys()):
                if current - self.devices[ip]['last_seen'] > DEVICE_TIMEOUT:
                    del self.devices[ip]
                    removed = True
            if removed:
                self.update_device_list()
            time.sleep(5)
    
    def update_device_list(self):
        """更新设备列表"""
        def update():
            # 清空并重新填充
            for item in self.device_tree.get_children():
                self.device_tree.delete(item)
            
            for ip, info in sorted(self.devices.items()):
                self.device_tree.insert('', 'end', values=(info['name'], ip))
        
        self.root.after(0, update)
    
    def transfer_listener(self):
        """监听传输请求"""
        try:
            self.transfer_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.transfer_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.transfer_socket.bind(('', TRANSFER_PORT))
            self.transfer_socket.listen(5)
            
            while self.running:
                try:
                    self.transfer_socket.settimeout(1)
                    client, addr = self.transfer_socket.accept()
                    threading.Thread(target=self.handle_transfer_request, 
                                   args=(client, addr), daemon=True).start()
                except socket.timeout:
                    continue
        except Exception as e:
            self.log(f"传输服务错误: {e}")
    
    def handle_transfer_request(self, client, addr):
        """处理传输请求"""
        try:
            client.settimeout(30)
            
            # 接收请求信息
            header = client.recv(4)
            if not header:
                return
            
            msg_len = int.from_bytes(header, 'big')
            data = client.recv(msg_len)
            request = json.loads(data.decode())
            
            req_type = request.get('type')
            sender = request.get('sender', '未知设备')
            request_id = request.get('id')
            
            if req_type == 'request':
                # 文件传输请求
                files = request.get('files', [])
                total_size = sum(f['size'] for f in files)
                
                # 添加到待处理
                transfer_req = TransferRequest(
                    addr[0], sender, files, total_size, request_id
                )
                self.pending_requests[request_id] = transfer_req
                
                # 显示接收确认对话框
                self.show_receive_dialog(transfer_req, client)
                
            elif req_type == 'text':
                # 文本消息
                text = request.get('text', '')
                self.root.after(0, lambda: self.show_text_message(sender, text))
                client.sendall(b'OK')
                client.close()
                
        except Exception as e:
            self.log(f"处理请求错误: {e}")
            try:
                client.close()
            except:
                pass
    
    def show_receive_dialog(self, request, client_socket):
        """显示接收确认对话框"""
        def dialog():
            files_text = "\n".join([f"  • {f['name']} ({self.format_size(f['size'])}" 
                                   for f in request.files])
            
            msg = f"设备: {request.sender_name}\n"
            msg += f"IP: {request.sender_ip}\n\n"
            msg += f"要发送 {len(request.files)} 个文件:\n{files_text}\n\n"
            msg += f"总计: {self.format_size(request.total_size)}\n\n"
            msg += "是否接收?"
            
            if self.auto_accept_var.get():
                # 自动接收
                self.accept_transfer(request, client_socket)
            else:
                # 询问用户
                result = messagebox.askyesno("接收文件", msg, 
                                            icon='question',
                                            detail="点击"是"接收文件，点击"否"拒绝")
                if result:
                    self.accept_transfer(request, client_socket)
                else:
                    try:
                        client_socket.sendall(b'REJECT')
                        client_socket.close()
                    except:
                        pass
                    self.log(f"拒绝了来自 {request.sender_name} 的传输")
        
        self.root.after(0, dialog)
    
    def accept_transfer(self, request, client_socket):
        """接受传输"""
        try:
            # 发送接受确认
            client_socket.sendall(b'ACCEPT')
            
            # 接收文件
            received_files = []
            for file_info in request.files:
                filename = file_info['name']
                filesize = file_info['size']
                
                # 检查重名
                filepath = os.path.join(self.receive_dir, filename)
                base, ext = os.path.splitext(filename)
                counter = 1
                while os.path.exists(filepath):
                    filepath = os.path.join(self.receive_dir, 
                                          f"{base}_{counter}{ext}")
                    counter += 1
                
                # 更新传输列表
                item_id = self.add_transfer_item(filename, "接收中", 0)
                
                # 接收文件内容
                received = 0
                with open(filepath, 'wb') as f:
                    while received < filesize:
                        chunk = client_socket.recv(min(8192, filesize - received))
                        if not chunk:
                            break
                        f.write(chunk)
                        received += len(chunk)
                        progress = int(received / filesize * 100)
                        self.update_transfer_progress(item_id, progress)
                
                self.update_transfer_status(item_id, "完成", 100)
                received_files.append(filepath)
                self.log(f"已接收: {os.path.basename(filepath)}")
            
            client_socket.sendall(b'DONE')
            client_socket.close()
            
            # 添加到历史
            self.transfer_history.append({
                'time': datetime.now(),
                'sender': request.sender_name,
                'files': [os.path.basename(f) for f in received_files],
                'action': '接收'
            })
            
            # 通知
            self.root.after(0, lambda: messagebox.showinfo("接收完成", 
                f"已成功接收 {len(received_files)} 个文件\n保存位置: {self.receive_dir}"))
            
        except Exception as e:
            self.log(f"接收错误: {e}")
            try:
                client_socket.close()
            except:
                pass
    
    def add_transfer_item(self, filename, status, progress):
        """添加传输项到列表"""
        item_id = self.transfer_tree.insert('', 'end', 
                                           values=('📥', filename, status, f'{progress}%'))
        return item_id
    
    def update_transfer_progress(self, item_id, progress):
        """更新传输进度"""
        def update():
            self.transfer_tree.set(item_id, 'progress', f'{progress}%')
        self.root.after(0, update)
    
    def update_transfer_status(self, item_id, status, progress):
        """更新传输状态"""
        def update():
            self.transfer_tree.set(item_id, 'status', status)
            self.transfer_tree.set(item_id, 'progress', f'{progress}%')
        self.root.after(0, update)
    
    def show_text_message(self, sender, text):
        """显示文本消息"""
        dialog = tk.Toplevel(self.root)
        dialog.title(f"来自 {sender} 的消息")
        dialog.geometry("400x300")
        dialog.transient(self.root)
        
        ttk.Label(dialog, text=f"来自: {sender}", 
                 font=('Microsoft YaHei', 10, 'bold')).pack(pady=10)
        
        text_box = tk.Text(dialog, wrap=tk.WORD, padx=10, pady=10)
        text_box.pack(fill="both", expand=True, padx=10, pady=5)
        text_box.insert('1.0', text)
        text_box.config(state='disabled')
        
        ttk.Button(dialog, text="关闭", command=dialog.destroy).pack(pady=10)
    
    # ==================== 发送功能 ====================
    
    def open_send_dialog(self):
        """打开发送文件对话框"""
        files = filedialog.askopenfilenames(title="选择要发送的文件")
        if files:
            self.selected_files = list(files)
            self.show_send_target_dialog()
    
    def send_folder(self):
        """发送文件夹"""
        folder = filedialog.askdirectory(title="选择要发送的文件夹")
        if folder:
            # 收集文件夹内所有文件
            files = []
            for root, dirs, filenames in os.walk(folder):
                for filename in filenames:
                    files.append(os.path.join(root, filename))
            self.selected_files = files
            self.show_send_target_dialog()
    
    def show_send_target_dialog(self):
        """显示发送目标选择对话框"""
        if not self.devices:
            messagebox.showwarning("提示", "未发现在线设备，请等待设备被发现或刷新设备列表")
            return
        
        dialog = tk.Toplevel(self.root)
        dialog.title("选择接收设备")
        dialog.geometry("400x300")
        dialog.transient(self.root)
        
        ttk.Label(dialog, text="选择接收设备:", 
                 font=('Microsoft YaHei', 10, 'bold')).pack(pady=10)
        
        # 设备列表
        tree = ttk.Treeview(dialog, columns=('name', 'ip'), show='headings')
        tree.heading('name', text='设备名称')
        tree.heading('ip', text='IP地址')
        tree.pack(fill="both", expand=True, padx=10, pady=5)
        
        for ip, info in self.devices.items():
            tree.insert('', 'end', values=(info['name'], ip))
        
        def do_send():
            selection = tree.selection()
            if not selection:
                messagebox.showwarning("提示", "请选择一个设备")
                return
            
            item = tree.item(selection[0])
            target_ip = item['values'][1]
            target_name = item['values'][0]
            
            dialog.destroy()
            self.send_files_to(self.selected_files, target_ip, target_name)
        
        ttk.Button(dialog, text="发送", command=do_send).pack(pady=10)
    
    def send_files_to(self, files, target_ip, target_name):
        """发送文件到指定设备"""
        threading.Thread(target=self._send_files_thread, 
                        args=(files, target_ip, target_name), 
                        daemon=True).start()
    
    def _send_files_thread(self, files, target_ip, target_name):
        """发送文件线程"""
        try:
            # 准备文件信息
            file_list = []
            total_size = 0
            for filepath in files:
                size = os.path.getsize(filepath)
                file_list.append({
                    'name': os.path.basename(filepath),
                    'size': size,
                    'path': filepath
                })
                total_size += size
            
            # 生成请求ID
            request_id = f"{self.my_ip}_{time.time()}"
            
            # 创建传输请求
            request = {
                'type': 'request',
                'id': request_id,
                'sender': self.device_name_var.get() if hasattr(self, 'device_name_var') else self.my_name,
                'files': [{'name': f['name'], 'size': f['size']} for f in file_list],
                'total_size': total_size
            }
            
            # 连接目标
            self.log(f"正在连接 {target_name}...")
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(10)
            sock.connect((target_ip, TRANSFER_PORT))
            
            # 发送请求
            data = json.dumps(request).encode()
            sock.sendall(len(data).to_bytes(4, 'big'))
            sock.sendall(data)
            
            # 等待响应
            sock.settimeout(60)
            response = sock.recv(6)
            
            if response == b'ACCEPT':
                self.log(f"{target_name} 已接受传输")
                
                # 发送文件
                for file_info in file_list:
                    item_id = self.add_transfer_item(file_info['name'], "发送中", 0)
                    
                    sent = 0
                    with open(file_info['path'], 'rb') as f:
                        while True:
                            chunk = f.read(8192)
                            if not chunk:
                                break
                            sock.sendall(chunk)
                            sent += len(chunk)
                            progress = int(sent / file_info['size'] * 100)
                            self.update_transfer_progress(item_id, progress)
                    
                    self.update_transfer_status(item_id, "完成", 100)
                    self.log(f"已发送: {file_info['name']}")
                
                # 等待完成确认
                sock.settimeout(10)
                done = sock.recv(4)
                
                if done == b'DONE':
                    self.log("传输完成")
                    self.root.after(0, lambda: messagebox.showinfo("完成", 
                        f"文件已成功发送给 {target_name}"))
                
            elif response == b'REJECT':
                self.log(f"{target_name} 拒绝了传输")
                self.root.after(0, lambda: messagebox.showinfo("被拒绝", 
                    f"{target_name} 拒绝了文件传输"))
            else:
                self.log("传输响应超时")
            
            sock.close()
            
        except Exception as e:
            self.log(f"发送错误: {e}")
            self.root.after(0, lambda: messagebox.showerror("错误", f"发送失败:\n{e}"))
    
    def open_text_dialog(self):
        """打开发送文本对话框"""
        if not self.devices:
            messagebox.showwarning("提示", "未发现在线设备")
            return
        
        dialog = tk.Toplevel(self.root)
        dialog.title("发送文本消息")
        dialog.geometry("500x400")
        dialog.transient(self.root)
        
        ttk.Label(dialog, text="选择接收设备:").pack(pady=5)
        
        # 设备列表
        tree = ttk.Treeview(dialog, columns=('name', 'ip'), show='headings', height=5)
        tree.heading('name', text='设备名称')
        tree.heading('ip', text='IP地址')
        tree.pack(fill="x", padx=10, pady=5)
        
        for ip, info in self.devices.items():
            tree.insert('', 'end', values=(info['name'], ip))
        
        ttk.Label(dialog, text="输入消息:").pack(pady=5)
        
        text_box = tk.Text(dialog, wrap=tk.WORD, height=10)
        text_box.pack(fill="both", expand=True, padx=10, pady=5)
        
        def do_send():
            selection = tree.selection()
            if not selection:
                messagebox.showwarning("提示", "请选择一个设备")
                return
            
            text = text_box.get('1.0', 'end-1c')
            if not text.strip():
                messagebox.showwarning("提示", "请输入消息内容")
                return
            
            item = tree.item(selection[0])
            target_ip = item['values'][1]
            target_name = item['values'][0]
            
            dialog.destroy()
            self.send_text(text, target_ip, target_name)
        
        ttk.Button(dialog, text="发送", command=do_send).pack(pady=10)
    
    def send_text(self, text, target_ip, target_name):
        """发送文本消息"""
        def send_thread():
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(10)
                sock.connect((target_ip, TRANSFER_PORT))
                
                msg = {
                    'type': 'text',
                    'sender': self.device_name_var.get() if hasattr(self, 'device_name_var') else self.my_name,
                    'text': text
                }
                
                data = json.dumps(msg).encode()
                sock.sendall(len(data).to_bytes(4, 'big'))
                sock.sendall(data)
                
                sock.settimeout(5)
                response = sock.recv(2)
                sock.close()
                
                if response == b'OK':
                    self.log(f"文本消息已发送给 {target_name}")
                    self.root.after(0, lambda: messagebox.showinfo("完成", "消息已发送"))
                
            except Exception as e:
                self.log(f"发送文本失败: {e}")
        
        threading.Thread(target=send_thread, daemon=True).start()
    
    # ==================== 其他功能 ====================
    
    def send_to_selected(self):
        """发送给选中的设备"""
        selection = self.device_tree.selection()
        if not selection:
            messagebox.showwarning("提示", "请先选择一个设备")
            return
        
        files = filedialog.askopenfilenames(title="选择要发送的文件")
        if files:
            item = self.device_tree.item(selection[0])
            target_ip = item['values'][1]
            target_name = item['values'][0]
            self.send_files_to(list(files), target_ip, target_name)
    
    def refresh_devices(self):
        """刷新设备列表"""
        self.devices.clear()
        self.update_device_list()
        self.log("刷新设备列表...")
    
    def scan_network(self):
        """扫描网络设备"""
        threading.Thread(target=self._scan_thread, daemon=True).start()
    
    def _scan_thread(self):
        """扫描线程"""
        self.scan_log.delete('1.0', 'end')
        self.scan_log.insert('end', "开始扫描网络...\n")
        
        for item in self.scan_tree.get_children():
            self.scan_tree.delete(item)
        
        found = []
        ip_parts = self.my_ip.split('.')
        base = '.'.join(ip_parts[:3])
        
        for i in range(1, 255):
            ip = f"{base}.{i}"
            try:
                result = subprocess.run(['ping', '-n', '1', '-w', '500', ip],
                                      capture_output=True, timeout=2)
                if result.returncode == 0:
                    try:
                        hostname = socket.gethostbyaddr(ip)[0]
                    except:
                        hostname = "未知"
                    found.append({'ip': ip, 'hostname': hostname})
                    self.scan_log.insert('end', f"发现: {ip} ({hostname})\n")
                    self.scan_log.see('end')
            except:
                pass
        
        for device in found:
            self.scan_tree.insert('', 'end', values=(device['ip'], 'N/A', device['hostname']))
        
        self.scan_log.insert('end', f"\n扫描完成，发现 {len(found)} 个设备\n")
    
    def save_scan_results(self):
        """保存扫描结果"""
        messagebox.showinfo("提示", "功能开发中...")
    
    def open_receive_folder(self):
        """打开接收文件夹"""
        if os.path.exists(self.receive_dir):
            os.startfile(self.receive_dir)
    
    def change_receive_dir(self):
        """更改接收目录"""
        folder = filedialog.askdirectory()
        if folder:
            self.receive_dir = folder
            self.recv_dir_var.set(folder)
    
    def select_share_dir(self):
        """选择共享目录"""
        folder = filedialog.askdirectory()
        if folder:
            self.share_dir_var.set(folder)
    
    def toggle_server(self):
        """切换HTTP服务器"""
        messagebox.showinfo("提示", "HTTP服务器功能开发中...")
    
    def show_history(self):
        """显示传输历史"""
        dialog = tk.Toplevel(self.root)
        dialog.title("传输历史")
        dialog.geometry("600x400")
        dialog.transient(self.root)
        
        tree = ttk.Treeview(dialog, columns=('time', 'device', 'files', 'action'), show='headings')
        tree.heading('time', text='时间')
        tree.heading('device', text='设备')
        tree.heading('files', text='文件')
        tree.heading('action', text='操作')
        tree.pack(fill="both", expand=True, padx=10, pady=10)
        
        for record in self.transfer_history:
            tree.insert('', 'end', values=(
                record['time'].strftime('%H:%M:%S'),
                record['sender'],
                ', '.join(record['files'][:3]) + ('...' if len(record['files']) > 3 else ''),
                record['action']
            ))
        
        ttk.Button(dialog, text="关闭", command=dialog.destroy).pack(pady=10)
    
    def show_help(self):
        """显示帮助"""
        help_text = """使用说明:

1. 设备发现
   - 启动后自动发现局域网内其他运行此工具的设备
   - 设备会自动显示在"在线设备"列表中

2. 发送文件
   - 点击"发送文件"按钮选择文件
   - 选择目标设备后点击发送
   - 等待对方接受后开始传输

3. 接收文件
   - 收到传输请求时会弹出确认对话框
   - 点击"是"接受文件，点击"否"拒绝
   - 接收的文件保存在设置的文件夹中

4. 发送文本
   - 点击"发送文本"可以发送文字消息
   - 接收方会弹出消息窗口

5. HTTP文件服务器
   - 可以在设置中开启HTTP服务器
   - 其他设备可以通过浏览器访问
"""
        messagebox.showinfo("使用说明", help_text)
    
    def show_about(self):
        """显示关于"""
        messagebox.showinfo("关于", 
            "局域网文件传输工具 v2.0\n\n"
            "类似LocalSend的局域网文件传输工具\n"
            "支持设备自动发现、文件传输、文本消息\n\n"
            "功能:\n"
            "- 自动发现局域网设备\n"
            "- 发送文件和文件夹\n"
            "- 发送文本消息\n"
            "- 传输进度显示\n"
            "- 接收确认机制\n"
            "- HTTP文件服务器")
    
    def format_size(self, size):
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"
    
    def get_local_ip(self):
        """获取本地IP"""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            return "127.0.0.1"
    
    def update_status(self, message):
        """更新状态栏"""
        self.status_var.set(message)
        self.root.update_idletasks()
    
    def on_closing(self):
        """关闭程序"""
        self.running = False
        if self.transfer_socket:
            self.transfer_socket.close()
        self.root.destroy()


def main():
    root = tk.Tk()
    app = LocalSendGUI(root)
    root.mainloop()


if __name__ == '__main__':
    main()
