#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LocalSend - 局域网文件传输工具
修复版 - 改进设备发现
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
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import unquote, quote
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext
import webbrowser

# 配置
DISCOVERY_PORT = 53317
TRANSFER_PORT = 53318
HTTP_PORT = 53319
BROADCAST_INTERVAL = 2
DEVICE_TIMEOUT = 10
MULTICAST_GROUP = '239.255.255.250'  # 使用多播地址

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
        
        print(f"本机IP: {self.my_ip}")  # 调试输出
        
        # 数据
        self.devices = {}
        self.running = True
        self.receive_dir = os.path.join(os.path.expanduser("~"), "Downloads", "LocalSend")
        os.makedirs(self.receive_dir, exist_ok=True)
        
        # Socket
        self.discovery_sock = None
        self.transfer_sock = None
        self.http_server = None
        
        # HTTP分享
        self.share_files = []
        self.share_token = None
        
        # 创建UI
        self.create_ui()
        
        # 启动服务
        self.root.after(1000, self.start_services)  # 延迟启动，确保UI已创建
        
        # 关闭处理
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
    
    def create_ui(self):
        """创建界面"""
        # 主框架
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
        
        # 标签页2: 链接分享
        self.create_link_share_tab(notebook)
    
    def create_quick_transfer_tab(self, notebook):
        """快速传输标签页"""
        tab = ttk.Frame(notebook, padding="10")
        notebook.add(tab, text="⚡ 快速传输")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(2, weight=1)
        
        # 说明和调试信息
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
        
        self.device_list = ttk.Treeview(left, columns=('name', 'ip'), 
                                        show='headings')
        self.device_list.heading('name', text='设备名称')
        self.device_list.heading('ip', text='IP地址')
        self.device_list.column('name', width=140)
        self.device_list.column('ip', width=120)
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
        
        # 绑定双击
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
        """链接分享标签页"""
        tab = ttk.Frame(notebook, padding="10")
        notebook.add(tab, text="🔗 链接分享")
        tab.columnconfigure(0, weight=1)
        
        # 说明
        ttk.Label(tab, text="生成分享链接，对方用浏览器访问即可下载，无需安装程序", 
                 foreground="gray").grid(row=0, column=0, sticky="w", pady=(0,10))
        
        # 文件选择
        file_frame = ttk.LabelFrame(tab, text="选择要分享的文件", padding="10")
        file_frame.grid(row=1, column=0, sticky="ew", pady=10)
        file_frame.columnconfigure(0, weight=1)
        
        self.share_path_var = tk.StringVar(value="未选择文件")
        ttk.Entry(file_frame, textvariable=self.share_path_var, state="readonly").grid(row=0, column=0, sticky="ew", padx=5)
        ttk.Button(file_frame, text="浏览...", command=self.select_share_files).grid(row=0, column=1)
        
        # 分享按钮
        ttk.Button(tab, text="🔗 生成分享链接", command=self.start_share_server).grid(row=2, column=0, pady=10)
        
        # 分享信息
        self.share_info_frame = ttk.LabelFrame(tab, text="分享信息", padding="10")
        self.share_info_frame.grid(row=3, column=0, sticky="ew", pady=10)
        self.share_info_frame.grid_remove()
        
        ttk.Label(self.share_info_frame, text="分享链接:").grid(row=0, column=0, sticky="w")
        self.share_url_var = tk.StringVar()
        entry = ttk.Entry(self.share_info_frame, textvariable=self.share_url_var, state="readonly")
        entry.grid(row=0, column=1, sticky="ew", padx=5)
        ttk.Button(self.share_info_frame, text="复制", command=self.copy_share_link).grid(row=0, column=2)
        ttk.Button(self.share_info_frame, text="打开", command=self.open_share_link).grid(row=0, column=3, padx=5)
        
        ttk.Label(self.share_info_frame, text="提示: 将此链接发送给对方，对方用浏览器打开即可下载").grid(row=1, column=0, columnspan=4, pady=(10,0))
    
    def log(self, msg):
        """添加日志"""
        t = datetime.now().strftime('%H:%M:%S')
        self.log_text.insert('end', f"[{t}] {msg}\n")
        self.log_text.see('end')
        print(f"[{t}] {msg}")  # 同时输出到控制台
    
    def get_local_ip(self):
        """获取本地IP"""
        try:
            # 方法1：通过UDP连接获取
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            try:
                # 方法2：获取主机名
                return socket.gethostbyname(socket.gethostname())
            except:
                return "127.0.0.1"
    
    # ==================== 网络服务 ====================
    
    def start_services(self):
        """启动服务"""
        self.log("正在启动服务...")
        
        # 发现服务 - 使用多播
        threading.Thread(target=self.discovery_multicast_sender, daemon=True).start()
        threading.Thread(target=self.discovery_multicast_receiver, daemon=True).start()
        threading.Thread(target=self.discovery_udp_sender, daemon=True).start()
        threading.Thread(target=self.discovery_udp_receiver, daemon=True).start()
        threading.Thread(target=self.cleanup_devices, daemon=True).start()
        
        # 传输服务
        threading.Thread(target=self.transfer_listener, daemon=True).start()
        
        self.log(f"服务已启动")
        self.log(f"本机IP: {self.my_ip}")
        self.log(f"发现端口: {DISCOVERY_PORT}")
        self.log(f"传输端口: {TRANSFER_PORT}")
        self.log("正在监听设备...")
        
        # 添加自己到设备列表（测试）
        # self.devices[self.my_ip] = {'name': self.my_name, 'alias': self.alias, 'last_seen': time.time()}
        # self.update_device_list()
    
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
                
                # 发送多播
                sock.sendto(msg.encode(), (MULTICAST_GROUP, DISCOVERY_PORT))
                sock.close()
                
                time.sleep(BROADCAST_INTERVAL)
            except Exception as e:
                print(f"多播发送错误: {e}")
                time.sleep(2)
    
    def discovery_multicast_receiver(self):
        """多播接收器"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(('', DISCOVERY_PORT))
            
            # 加入多播组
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
                            self.devices[ip] = {
                                'name': msg.get('name', '未知'),
                                'alias': msg.get('alias', msg.get('name', '未知')),
                                'last_seen': time.time()
                            }
                            self.log(f"发现设备: {msg.get('alias', msg.get('name'))} ({ip})")
                            self.update_device_list()
                    except:
                        pass
                except socket.timeout:
                    continue
                except Exception as e:
                    print(f"多播接收错误: {e}")
                    
        except Exception as e:
            print(f"多播接收器启动失败: {e}")
    
    def discovery_udp_sender(self):
        """UDP广播发送器（备用）"""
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
                
                # 发送到广播地址
                sock.sendto(msg.encode(), ('<broadcast>', DISCOVERY_PORT))
                
                # 发送到子网广播
                ip_parts = self.my_ip.split('.')
                for i in range(1, 255):
                    try:
                        broadcast_ip = f"{ip_parts[0]}.{ip_parts[1]}.{ip_parts[2]}.{i}"
                        sock.sendto(msg.encode(), (broadcast_ip, DISCOVERY_PORT))
                    except:
                        pass
                
                sock.close()
                time.sleep(BROADCAST_INTERVAL)
            except Exception as e:
                print(f"UDP广播错误: {e}")
                time.sleep(2)
    
    def discovery_udp_receiver(self):
        """UDP接收器（备用）"""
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
                            if ip not in self.devices:
                                self.devices[ip] = {
                                    'name': msg.get('name', '未知'),
                                    'alias': msg.get('alias', msg.get('name', '未知')),
                                    'last_seen': time.time()
                                }
                                self.log(f"发现设备: {msg.get('alias', msg.get('name'))} ({ip})")
                                self.update_device_list()
                            else:
                                self.devices[ip]['last_seen'] = time.time()
                    except:
                        pass
                except socket.timeout:
                    continue
                except Exception as e:
                    print(f"UDP接收错误: {e}")
                    
        except Exception as e:
            print(f"UDP接收器启动失败: {e}")
    
    def manual_connect(self):
        """手动连接"""
        ip = self.manual_ip_var.get().strip()
        if not ip:
            messagebox.showwarning("提示", "请输入IP地址")
            return
        
        # 尝试连接
        def try_connect():
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(3)
                sock.connect((ip, TRANSFER_PORT))
                
                # 发送握手
                msg = json.dumps({'type': 'ping'})
                data = msg.encode()
                sock.sendall(len(data).to_bytes(4, 'big'))
                sock.sendall(data)
                
                sock.settimeout(5)
                response = sock.recv(1024)
                sock.close()
                
                if response:
                    # 添加设备
                    self.devices[ip] = {
                        'name': f'设备({ip})',
                        'alias': f'设备({ip})',
                        'last_seen': time.time()
                    }
                    self.update_device_list()
                    self.log(f"手动连接成功: {ip}")
                    messagebox.showinfo("成功", f"已连接到设备: {ip}")
                
            except Exception as e:
                self.log(f"手动连接失败: {ip} - {e}")
                messagebox.showerror("失败", f"无法连接到 {ip}\n请确保对方程序正在运行")
        
        threading.Thread(target=try_connect, daemon=True).start()
    
    def cleanup_devices(self):
        """清理离线设备"""
        while self.running:
            now = time.time()
            changed = False
            for ip in list(self.devices.keys()):
                if now - self.devices[ip]['last_seen'] > DEVICE_TIMEOUT:
                    del self.devices[ip]
                    changed = True
            if changed:
                self.update_device_list()
            time.sleep(3)
    
    def update_device_list(self):
        """更新设备列表"""
        def update():
            # 清空
            for item in self.device_list.get_children():
                self.device_list.delete(item)
            
            # 添加设备
            for ip, info in sorted(self.devices.items()):
                name = info.get('alias', info.get('name', '未知'))
                self.device_list.insert('', 'end', values=(name, ip))
            
            # 如果没有设备，显示提示
            if not self.devices:
                self.device_list.insert('', 'end', values=("未发现设备", "点击刷新或手动输入IP"))
        
        self.root.after(0, update)
    
    def transfer_listener(self):
        """监听传输请求"""
        try:
            self.transfer_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.transfer_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.transfer_sock.bind(('', TRANSFER_PORT))
            self.transfer_sock.listen(5)
            
            self.log(f"传输服务已启动，端口: {TRANSFER_PORT}")
            
            while self.running:
                try:
                    self.transfer_sock.settimeout(1)
                    conn, addr = self.transfer_sock.accept()
                    threading.Thread(target=self.handle_transfer, args=(conn, addr), daemon=True).start()
                except socket.timeout:
                    continue
                except Exception as e:
                    print(f"传输监听错误: {e}")
        except Exception as e:
            self.log(f"传输服务启动失败: {e}")
    
    def handle_transfer(self, conn, addr):
        """处理传输"""
        try:
            conn.settimeout(30)
            
            # 读取消息长度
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
                # 响应ping
                conn.sendall(b'pong')
                conn.close()
            else:
                conn.close()
        except Exception as e:
            print(f"处理传输错误: {e}")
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
            
            file_list = "\n".join([f"  • {f.get('name')} ({self.format_size(f.get('size', 0))})" for f in files[:5]])
            if len(files) > 5:
                file_list += f"\n  ... 还有 {len(files)-5} 个文件"
            
            total_size = sum(f.get('size', 0) for f in files)
            
            result = messagebox.askyesno(
                "接收文件",
                f"设备: {sender}\n\n要发送 {len(files)} 个文件 (共 {self.format_size(total_size)}):\n{file_list}\n\n是否接收?"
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
                
                self.log(f"已接收: {os.path.basename(filepath)}")
            
            conn.sendall(b'DONE')
            conn.close()
            
            messagebox.showinfo("接收完成", f"文件已保存到:\n{self.receive_dir}")
            
        except Exception as e:
            self.log(f"接收错误: {e}")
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
            messagebox.showwarning("提示", "未发现设备\n\n请确保:\n1. 双方在同一WiFi网络\n2. 对方程序已运行\n3. 点击刷新按钮\n\n或尝试使用'手动连接'功能")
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
            
            self.log(f"正在连接 {target_name} ({target_ip})...")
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
                self.log(f"{target_name} 已接受，开始传输...")
                
                for file_info in file_list:
                    with open(file_info['path'], 'rb') as f:
                        while True:
                            chunk = f.read(8192)
                            if not chunk:
                                break
                            sock.sendall(chunk)
                    self.log(f"已发送: {file_info['name']}")
                
                sock.settimeout(10)
                sock.recv(4)
                messagebox.showinfo("完成", f"文件已成功发送给 {target_name}")
            elif response == b'NO':
                messagebox.showinfo("被拒绝", f"{target_name} 拒绝了传输")
            
            sock.close()
            
        except Exception as e:
            self.log(f"发送失败: {e}")
            messagebox.showerror("错误", f"发送失败:\n{e}\n\n请检查:\n1. 对方IP地址是否正确\n2. 双方是否在同一网络\n3. 防火墙是否阻止连接")
    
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
    
    # ==================== 链接分享 ====================
    
    def select_share_files(self):
        files = filedialog.askopenfilenames(title="选择要分享的文件")
        if files:
            self.share_files = list(files)
            self.share_path_var.set(f"已选择 {len(files)} 个文件")
    
    def start_share_server(self):
        if not self.share_files:
            messagebox.showwarning("提示", "请先选择要分享的文件")
            return
        
        # 关闭之前的HTTP服务器
        if self.http_server:
            try:
                self.http_server.shutdown()
                self.http_server = None
            except:
                pass
        
        # 寻找可用端口
        port = HTTP_PORT
        max_attempts = 10
        server_started = False
        
        for attempt in range(max_attempts):
            try:
                handler = lambda *args, **kwargs: ShareHandler(*args, files=self.share_files, **kwargs)
                self.http_server = HTTPServer(('', port), handler)
                server_started = True
                self.log(f"HTTP服务器启动成功，端口: {port}")
                break
            except OSError as e:
                if "地址已被使用" in str(e) or "already in use" in str(e).lower():
                    port += 1
                    self.log(f"端口 {port-1} 被占用，尝试端口 {port}")
                    continue
                else:
                    raise e
        
        if not server_started:
            messagebox.showerror("错误", f"无法启动分享服务\n端口范围 {HTTP_PORT}-{port-1} 都被占用")
            return
        
        try:
            # 启动服务器线程
            def run_server():
                try:
                    if self.http_server:
                        self.http_server.serve_forever()
                except Exception as e:
                    print(f"HTTP服务器错误: {e}")
            
            threading.Thread(target=run_server, daemon=True).start()
            
            # 等待一小段时间确保服务器启动
            time.sleep(0.5)
            
            # 验证服务器是否真的在运行
            try:
                test_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                test_sock.settimeout(2)
                result = test_sock.connect_ex(('127.0.0.1', port))
                test_sock.close()
                
                if result != 0:
                    raise Exception("服务器未正常启动")
                
                url = f"http://{self.my_ip}:{port}"
                self.share_url_var.set(url)
                self.share_info_frame.grid()
                
                self.log(f"分享链接: {url}")
                messagebox.showinfo("分享链接已生成", 
                    f"链接: {url}\n\n"
                    f"请将此链接发送给对方\n"
                    f"对方可以用手机或电脑浏览器直接访问下载")
                
            except Exception as e:
                messagebox.showerror("错误", f"服务器启动验证失败: {e}")
                
        except Exception as e:
            messagebox.showerror("错误", f"启动分享服务失败: {e}")
    
    def copy_share_link(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.share_url_var.get())
        messagebox.showinfo("提示", "链接已复制")
    
    def open_share_link(self):
        webbrowser.open(self.share_url_var.get())
    
    def format_size(self, size):
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"
    
    def on_closing(self):
        self.running = False
        if self.transfer_sock:
            self.transfer_sock.close()
        if self.http_server:
            self.http_server.shutdown()
        self.root.destroy()


class ShareHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, files=None, **kwargs):
        self.share_files = files or []
        super().__init__(*args, **kwargs)
    
    def do_GET(self):
        if self.path == '/':
            self.send_file_list()
        elif self.path.startswith('/download/'):
            idx = int(self.path.split('/')[-1])
            if 0 <= idx < len(self.share_files):
                self.send_file(self.share_files[idx])
            else:
                self.send_error(404)
        else:
            self.send_error(404)
    
    def send_file_list(self):
        html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>文件分享</title>
    <style>
        body {{ font-family: 'Microsoft YaHei', sans-serif; max-width: 800px; margin: 50px auto; padding: 20px; background: #f5f5f5; }}
        .container {{ background: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }}
        h1 {{ color: #333; border-bottom: 2px solid #4CAF50; padding-bottom: 10px; }}
        .file-list {{ margin-top: 20px; }}
        .file-item {{ display: flex; justify-content: space-between; align-items: center; padding: 15px; margin: 10px 0; background: #f9f9f9; border-radius: 5px; }}
        .btn {{ background: #4CAF50; color: white; padding: 8px 20px; text-decoration: none; border-radius: 4px; }}
        .btn:hover {{ background: #45a049; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>📁 文件分享</h1>
        <p>共 {len(self.share_files)} 个文件</p>
        <div class="file-list">
"""
        for i, filepath in enumerate(self.share_files):
            name = os.path.basename(filepath)
            size = os.path.getsize(filepath)
            size_str = self.format_size(size)
            html += f'<div class="file-item"><span>{name} ({size_str})</span><a href="/download/{i}" class="btn">下载</a></div>'
        
        html += """
        </div>
    </div>
</body>
</html>"""
        
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(html.encode())
    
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
        except:
            self.send_error(404)
    
    def format_size(self, size):
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"
    
    def log_message(self, format, *args):
        pass


def main():
    root = tk.Tk()
    app = LocalSendApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
