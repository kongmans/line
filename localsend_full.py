#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LocalSend 完整版 - 局域网文件传输
包含：快速传输（双方运行程序）+ 链接分享（浏览器访问）
"""

import os
import sys
import socket
import threading
import json
import time
import uuid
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
DEVICE_TIMEOUT = 8

class LocalSendApp:
    def __init__(self, root):
        self.root = root
        self.root.title("LocalSend - 局域网文件传输")
        self.root.geometry("1000x750")
        
        # 信息
        self.my_ip = self.get_local_ip()
        self.my_name = socket.gethostname()
        self.alias = self.my_name
        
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
        self.share_files = []  # 要分享的文件列表
        self.share_token = None
        
        # 创建UI
        self.create_ui()
        
        # 启动服务
        self.start_services()
        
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
        
        ttk.Label(header, text="📡 LocalSend", 
                 font=('Microsoft YaHei', 18, 'bold')).pack(side="left")
        
        info = ttk.Frame(header)
        info.pack(side="right")
        ttk.Label(info, text=f"本机: {self.alias}").pack(anchor="e")
        ttk.Label(info, text=f"IP: {self.my_ip}", foreground="gray").pack(anchor="e")
        
        # 标签页
        notebook = ttk.Notebook(main)
        notebook.grid(row=1, column=0, sticky="nsew")
        
        # 标签页1: 快速传输
        self.create_quick_transfer_tab(notebook)
        
        # 标签页2: 链接分享
        self.create_link_share_tab(notebook)
        
        # 标签页3: 传输记录
        self.create_history_tab(notebook)
        
        # 状态栏
        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(main, textvariable=self.status_var, 
                 relief="sunken", anchor="w").grid(row=2, column=0, sticky="ew", pady=(5,0))
    
    def create_quick_transfer_tab(self, notebook):
        """快速传输标签页"""
        tab = ttk.Frame(notebook, padding="10")
        notebook.add(tab, text="⚡ 快速传输")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(2, weight=1)
        
        # 说明
        ttk.Label(tab, text="双方运行此程序，自动发现设备，直接传输文件", 
                 foreground="gray").grid(row=0, column=0, sticky="w", pady=(0,10))
        
        # 按钮
        btn_frame = ttk.Frame(tab)
        btn_frame.grid(row=1, column=0, sticky="ew", pady=10)
        
        ttk.Button(btn_frame, text="📁 发送文件", 
                  command=self.send_files).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="📂 发送文件夹", 
                  command=self.send_folder).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="📝 发送文本", 
                  command=self.send_text).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="🔄 刷新", 
                  command=self.refresh_devices).pack(side="right", padx=5)
        
        # 分割面板
        paned = ttk.PanedWindow(tab, orient="horizontal")
        paned.grid(row=2, column=0, sticky="nsew")
        
        # 左侧设备列表
        left = ttk.LabelFrame(paned, text="在线设备", padding="5")
        paned.add(left, weight=1)
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)
        
        self.device_list = ttk.Treeview(left, columns=('name', 'ip'), show='headings')
        self.device_list.heading('name', text='设备名称')
        self.device_list.heading('ip', text='IP地址')
        self.device_list.column('name', width=140)
        self.device_list.column('ip', width=100)
        self.device_list.grid(row=0, column=0, sticky="nsew")
        
        ttk.Scrollbar(left, orient="vertical", 
                     command=self.device_list.yview).grid(row=0, column=1, sticky="ns")
        
        ttk.Button(left, text="发送给选中设备", 
                  command=self.send_to_selected).grid(row=1, column=0, columnspan=2, pady=5)
        
        self.device_list.bind("<Double-1>", lambda e: self.send_to_selected())
        
        # 右侧传输记录
        right = ttk.LabelFrame(paned, text="传输记录", padding="5")
        paned.add(right, weight=2)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)
        
        self.transfer_list = ttk.Treeview(right, 
            columns=('device', 'files', 'status', 'size'), show='headings')
        self.transfer_list.heading('device', text='设备')
        self.transfer_list.heading('files', text='文件')
        self.transfer_list.heading('status', text='状态')
        self.transfer_list.heading('size', text='大小')
        self.transfer_list.grid(row=0, column=0, sticky="nsew")
        
        ttk.Scrollbar(right, orient="vertical",
                     command=self.transfer_list.yview).grid(row=0, column=1, sticky="ns")
    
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
        
        self.share_path_var = tk.StringVar()
        ttk.Entry(file_frame, textvariable=self.share_path_var, state="readonly").grid(row=0, column=0, sticky="ew", padx=5)
        ttk.Button(file_frame, text="浏览...", command=self.select_share_files).grid(row=0, column=1)
        
        # 分享按钮
        ttk.Button(tab, text="🔗 生成分享链接", command=self.start_share_server).grid(row=2, column=0, pady=10)
        
        # 分享信息
        self.share_info_frame = ttk.LabelFrame(tab, text="分享信息", padding="10")
        self.share_info_frame.grid(row=3, column=0, sticky="ew", pady=10)
        self.share_info_frame.grid_remove()  # 初始隐藏
        
        ttk.Label(self.share_info_frame, text="分享链接:").grid(row=0, column=0, sticky="w")
        self.share_url_var = tk.StringVar()
        ttk.Entry(self.share_info_frame, textvariable=self.share_url_var, state="readonly").grid(row=0, column=1, sticky="ew", padx=5)
        ttk.Button(self.share_info_frame, text="复制", command=self.copy_share_link).grid(row=0, column=2)
        ttk.Button(self.share_info_frame, text="打开", command=self.open_share_link).grid(row=0, column=3, padx=5)
        
        ttk.Label(self.share_info_frame, text="提示: 将此链接发送给对方，对方用浏览器打开即可下载").grid(row=1, column=0, columnspan=4, pady=(10,0))
    
    def create_history_tab(self, notebook):
        """传输记录标签页"""
        tab = ttk.Frame(notebook, padding="10")
        notebook.add(tab, text="📋 记录")
        
        self.history_text = scrolledtext.ScrolledText(tab, wrap=tk.WORD)
        self.history_text.pack(fill="both", expand=True)
        self.history_text.insert('1.0', "传输记录将显示在这里...")
    
    # ==================== 服务 ====================
    
    def start_services(self):
        """启动所有服务"""
        # 发现服务
        threading.Thread(target=self.discovery_sender, daemon=True).start()
        threading.Thread(target=self.discovery_receiver, daemon=True).start()
        threading.Thread(target=self.cleanup_devices, daemon=True).start()
        
        # 传输服务
        threading.Thread(target=self.transfer_listener, daemon=True).start()
    
    def discovery_sender(self):
        """发送发现广播"""
        while self.running:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                msg = json.dumps({'type': 'discover', 'name': self.my_name, 'alias': self.alias, 'ip': self.my_ip})
                sock.sendto(msg.encode(), ('<broadcast>', DISCOVERY_PORT))
                sock.close()
                time.sleep(BROADCAST_INTERVAL)
            except:
                time.sleep(1)
    
    def discovery_receiver(self):
        """接收发现"""
        try:
            self.discovery_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.discovery_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.discovery_sock.bind(('', DISCOVERY_PORT))
            self.discovery_sock.settimeout(1)
            
            while self.running:
                try:
                    data, addr = self.discovery_sock.recvfrom(1024)
                    ip = addr[0]
                    if ip == self.my_ip:
                        continue
                    msg = json.loads(data.decode())
                    if msg.get('type') == 'discover':
                        self.devices[ip] = {
                            'name': msg.get('name', '未知'),
                            'alias': msg.get('alias', msg.get('name', '未知')),
                            'last_seen': time.time()
                        }
                        self.update_device_list()
                except socket.timeout:
                    continue
                except:
                    pass
        except Exception as e:
            print(f"发现服务错误: {e}")
    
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
            for item in self.device_list.get_children():
                self.device_list.delete(item)
            for ip, info in sorted(self.devices.items()):
                name = info.get('alias', info.get('name', '未知'))
                self.device_list.insert('', 'end', values=(name, ip))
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
            
            if msg.get('type') == 'prepare':
                self.handle_file_transfer(conn, addr, msg)
            elif msg.get('type') == 'text':
                self.handle_text(conn, addr, msg)
            else:
                conn.close()
        except Exception as e:
            print(f"处理错误: {e}")
            try:
                conn.close()
            except:
                pass
    
    def handle_file_transfer(self, conn, addr, msg):
        """处理文件传输"""
        sender = msg.get('sender_name', '未知设备')
        files = msg.get('files', [])
        
        def ask():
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
                
                self.add_transfer_record(sender, filename, "完成", self.format_size(filesize))
            
            conn.sendall(b'DONE')
            conn.close()
            
            messagebox.showinfo("接收完成", f"已成功接收文件\n保存位置: {self.receive_dir}")
            
        except Exception as e:
            print(f"接收错误: {e}")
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
            messagebox.showwarning("提示", "未发现设备，请等待或刷新")
            return
        
        dialog = tk.Toplevel(self.root)
        dialog.title("选择接收设备")
        dialog.geometry("400x300")
        
        ttk.Label(dialog, text="选择接收设备:").pack(pady=10)
        
        tree = ttk.Treeview(dialog, columns=('name', 'ip'), show='headings')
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
            
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(10)
            sock.connect((target_ip, TRANSFER_PORT))
            
            prepare_msg = {
                'type': 'prepare',
                'sender_name': self.alias,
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
                    
                    self.add_transfer_record(target_name, file_info['name'], "完成", self.format_size(file_info['size']))
                
                sock.settimeout(10)
                sock.recv(4)
                messagebox.showinfo("完成", f"文件已成功发送给 {target_name}")
            elif response == b'NO':
                messagebox.showinfo("被拒绝", f"{target_name} 拒绝了传输")
            
            sock.close()
            
        except Exception as e:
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
                    
                    msg = {'type': 'text', 'sender_name': self.alias, 'text': text}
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
    
    def add_transfer_record(self, device, filename, status, size):
        self.transfer_list.insert('', 0, values=(device, filename, status, size))
    
    def format_size(self, size):
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"
    
    # ==================== 链接分享 ====================
    
    def select_share_files(self):
        files = filedialog.askopenfilenames(title="选择要分享的文件")
        if files:
            self.share_files = list(files)
            self.share_path_var.set(f"已选择 {len(files)} 个文件")
    
    def start_share_server(self):
        """启动分享服务器"""
        if not self.share_files:
            messagebox.showwarning("提示", "请先选择要分享的文件")
            return
        
        try:
            # 生成随机token
            self.share_token = str(uuid.uuid4())[:8]
            
            # 启动HTTP服务器
            if self.http_server:
                self.http_server.shutdown()
            
            handler = lambda *args, **kwargs: ShareHandler(*args, files=self.share_files, **kwargs)
            self.http_server = HTTPServer(('', HTTP_PORT), handler)
            
            threading.Thread(target=self.http_server.serve_forever, daemon=True).start()
            
            # 显示链接
            url = f"http://{self.my_ip}:{HTTP_PORT}"
            self.share_url_var.set(url)
            self.share_info_frame.grid()
            
            messagebox.showinfo("分享链接已生成", f"链接: {url}\n\n请将此链接发送给对方，对方用浏览器打开即可下载")
            
        except Exception as e:
            messagebox.showerror("错误", f"启动分享服务失败: {e}")
    
    def copy_share_link(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.share_url_var.get())
        messagebox.showinfo("提示", "链接已复制")
    
    def open_share_link(self):
        webbrowser.open(self.share_url_var.get())
    
    def get_local_ip(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            return "127.0.0.1"
    
    def on_closing(self):
        self.running = False
        if self.transfer_sock:
            self.transfer_sock.close()
        if self.http_server:
            self.http_server.shutdown()
        self.root.destroy()


class ShareHandler(SimpleHTTPRequestHandler):
    """分享处理器"""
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
        html = """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>文件分享</title>
    <style>
        body { font-family: 'Microsoft YaHei', sans-serif; max-width: 800px; margin: 50px auto; padding: 20px; background: #f5f5f5; }
        .container { background: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1); }
        h1 { color: #333; border-bottom: 2px solid #4CAF50; padding-bottom: 10px; }
        .file-list { margin-top: 20px; }
        .file-item { display: flex; justify-content: space-between; align-items: center; padding: 15px; margin: 10px 0; background: #f9f9f9; border-radius: 5px; }
        .file-name { font-weight: bold; color: #333; }
        .btn { background: #4CAF50; color: white; padding: 8px 20px; text-decoration: none; border-radius: 4px; }
        .btn:hover { background: #45a049; }
    </style>
</head>
<body>
    <div class="container">
        <h1>📁 文件分享</h1>
        <p>共 """ + str(len(self.share_files)) + """ 个文件</p>
        <div class="file-list">
"""
        for i, filepath in enumerate(self.share_files):
            name = os.path.basename(filepath)
            size = os.path.getsize(filepath)
            size_str = self.format_size(size)
            html += f'<div class="file-item"><span class="file-name">{name} ({size_str})</span><a href="/download/{i}" class="btn">下载</a></div>'
        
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
