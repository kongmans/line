#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LocalSend - 局域网文件传输工具
双方运行程序，自动发现，直接传输
"""

import os
import sys
import socket
import threading
import json
import time
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, scrolledtext

# 配置
DISCOVERY_PORT = 53317  # 发现端口
TRANSFER_PORT = 53318   # 传输端口
BROADCAST_INTERVAL = 2  # 广播间隔
DEVICE_TIMEOUT = 8      # 设备超时时间

class TransferSession:
    """传输会话"""
    def __init__(self, session_id, sender_ip, sender_name, files):
        self.session_id = session_id
        self.sender_ip = sender_ip
        self.sender_name = sender_name
        self.files = files  # [{name, size, path}]
        self.total_size = sum(f.get('size', 0) for f in files)
        self.timestamp = time.time()
        self.status = "pending"  # pending, accepted, rejected, completed, error

class LocalSendApp:
    def __init__(self, root):
        self.root = root
        self.root.title("LocalSend - 局域网文件传输")
        self.root.geometry("900x700")
        self.root.minsize(800, 600)
        
        # 信息
        self.my_ip = self.get_local_ip()
        self.my_name = socket.gethostname()
        self.alias = self.my_name  # 别名
        
        # 数据
        self.devices = {}  # {ip: {name, alias, last_seen}}
        self.sessions = {}  # {session_id: TransferSession}
        self.running = True
        self.receive_dir = os.path.join(os.path.expanduser("~"), "Downloads", "LocalSend")
        
        # 创建接收目录
        os.makedirs(self.receive_dir, exist_ok=True)
        
        # Socket
        self.discovery_sock = None
        self.transfer_sock = None
        
        # 创建UI
        self.create_ui()
        
        # 启动服务
        self.start_services()
        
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
        main.rowconfigure(2, weight=1)
        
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
        ttk.Entry(right, textvariable=tk.StringVar(value=self.alias),
                 width=20).pack()
        ttk.Label(right, text="设备名称", font=('Microsoft YaHei', 8),
                 foreground="gray").pack()
        
        # 快速操作按钮
        btn_frame = ttk.Frame(main)
        btn_frame.grid(row=1, column=0, sticky="ew", pady=10)
        
        ttk.Button(btn_frame, text="📁 发送文件", 
                  command=self.send_files).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="📂 发送文件夹", 
                  command=self.send_folder).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="📝 发送文本", 
                  command=self.send_text).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="🔄 刷新设备", 
                  command=self.refresh_devices).pack(side="right", padx=5)
        
        # 内容区
        content = ttk.PanedWindow(main, orient="horizontal")
        content.grid(row=2, column=0, sticky="nsew")
        
        # 左侧 - 在线设备
        left_panel = ttk.LabelFrame(content, text="在线设备", padding="5")
        content.add(left_panel, weight=1)
        left_panel.columnconfigure(0, weight=1)
        left_panel.rowconfigure(0, weight=1)
        
        self.device_list = ttk.Treeview(left_panel, columns=('name', 'ip'), 
                                        show='headings', height=15)
        self.device_list.heading('name', text='设备名称')
        self.device_list.heading('ip', text='IP地址')
        self.device_list.column('name', width=140)
        self.device_list.column('ip', width=100)
        self.device_list.grid(row=0, column=0, sticky="nsew")
        
        vsb = ttk.Scrollbar(left_panel, orient="vertical", 
                           command=self.device_list.yview)
        vsb.grid(row=0, column=1, sticky="ns")
        self.device_list.config(yscrollcommand=vsb.set)
        
        # 设备操作按钮
        dev_btn = ttk.Frame(left_panel)
        dev_btn.grid(row=1, column=0, columnspan=2, pady=5)
        ttk.Button(dev_btn, text="发送给选中设备", 
                  command=self.send_to_selected).pack(side="left", padx=2)
        
        # 绑定双击
        self.device_list.bind("<Double-1>", lambda e: self.send_to_selected())
        
        # 右侧 - 传输记录
        right_panel = ttk.LabelFrame(content, text="传输记录", padding="5")
        content.add(right_panel, weight=2)
        right_panel.columnconfigure(0, weight=1)
        right_panel.rowconfigure(0, weight=1)
        
        self.transfer_list = ttk.Treeview(right_panel, 
                                          columns=('device', 'files', 'status', 'size'),
                                          show='headings')
        self.transfer_list.heading('device', text='设备')
        self.transfer_list.heading('files', text='文件')
        self.transfer_list.heading('status', text='状态')
        self.transfer_list.heading('size', text='大小')
        self.transfer_list.column('device', width=100)
        self.transfer_list.column('files', width=200)
        self.transfer_list.column('status', width=80)
        self.transfer_list.column('size', width=80)
        self.transfer_list.grid(row=0, column=0, sticky="nsew")
        
        vsb2 = ttk.Scrollbar(right_panel, orient="vertical",
                            command=self.transfer_list.yview)
        vsb2.grid(row=0, column=1, sticky="ns")
        self.transfer_list.config(yscrollcommand=vsb2.set)
        
        # 日志区
        log_frame = ttk.LabelFrame(main, text="日志", padding="5")
        log_frame.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        log_frame.columnconfigure(0, weight=1)
        
        self.log_box = scrolledtext.ScrolledText(log_frame, height=5, 
                                                 wrap=tk.WORD, font=('Consolas', 9))
        self.log_box.grid(row=0, column=0, sticky="ew")
        
        # 状态栏
        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(main, textvariable=self.status_var, 
                 relief="sunken", anchor="w").grid(row=4, column=0, sticky="ew", pady=(5, 0))
        
        self.log("程序已启动，正在监听局域网...")
    
    def log(self, msg):
        """添加日志"""
        t = datetime.now().strftime('%H:%M:%S')
        self.log_box.insert('end', f"[{t}] {msg}\n")
        self.log_box.see('end')
    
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
    
    # ==================== 网络服务 ====================
    
    def start_services(self):
        """启动服务"""
        # 发现服务
        threading.Thread(target=self.discovery_sender, daemon=True).start()
        threading.Thread(target=self.discovery_receiver, daemon=True).start()
        threading.Thread(target=self.cleanup_devices, daemon=True).start()
        
        # 传输服务
        threading.Thread(target=self.transfer_listener, daemon=True).start()
        
        self.log("服务已启动")
    
    def discovery_sender(self):
        """发送发现广播"""
        while self.running:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                
                msg = json.dumps({
                    'type': 'discover',
                    'name': self.my_name,
                    'alias': self.alias,
                    'ip': self.my_ip
                })
                
                sock.sendto(msg.encode(), ('<broadcast>', DISCOVERY_PORT))
                sock.close()
                time.sleep(BROADCAST_INTERVAL)
            except:
                time.sleep(1)
    
    def discovery_receiver(self):
        """接收发现广播"""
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
            self.log(f"发现服务错误: {e}")
    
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
                    threading.Thread(target=self.handle_connection,
                                   args=(conn, addr), daemon=True).start()
                except socket.timeout:
                    continue
        except Exception as e:
            self.log(f"传输服务错误: {e}")
    
    def handle_connection(self, conn, addr):
        """处理连接"""
        try:
            conn.settimeout(30)
            
            # 读取消息头
            header = conn.recv(4)
            if not header:
                conn.close()
                return
            
            msg_len = int.from_bytes(header, 'big')
            data = conn.recv(msg_len)
            msg = json.loads(data.decode())
            
            msg_type = msg.get('type')
            
            if msg_type == 'prepare':
                # 文件传输准备请求
                self.handle_prepare(conn, addr, msg)
            elif msg_type == 'text':
                # 文本消息
                self.handle_text_msg(conn, addr, msg)
            else:
                conn.close()
                
        except Exception as e:
            self.log(f"连接处理错误: {e}")
            try:
                conn.close()
            except:
                pass
    
    def handle_prepare(self, conn, addr, msg):
        """处理传输准备请求"""
        session_id = msg.get('session_id')
        sender_name = msg.get('sender_name', '未知设备')
        files = msg.get('files', [])
        
        self.log(f"收到来自 {sender_name} 的传输请求: {len(files)} 个文件")
        
        # 创建会话
        session = TransferSession(session_id, addr[0], sender_name, files)
        self.sessions[session_id] = session
        
        # 显示确认对话框
        def ask():
            file_list = "\n".join([f"  • {f.get('name')} ({self.format_size(f.get('size', 0))})" 
                                  for f in files[:5]])
            if len(files) > 5:
                file_list += f"\n  ... 还有 {len(files)-5} 个文件"
            
            total_size = sum(f.get('size', 0) for f in files)
            
            result = messagebox.askyesno(
                "接收文件",
                f"设备: {sender_name}\n\n"
                f"要发送 {len(files)} 个文件 (共 {self.format_size(total_size)}):\n"
                f"{file_list}\n\n"
                f"是否接收?",
                icon='question'
            )
            
            if result:
                # 接受
                session.status = "accepted"
                conn.sendall(b'OK')
                self.receive_files(conn, session)
            else:
                # 拒绝
                session.status = "rejected"
                conn.sendall(b'NO')
                conn.close()
                self.log(f"已拒绝来自 {sender_name} 的传输")
        
        self.root.after(0, ask)
    
    def receive_files(self, conn, session):
        """接收文件"""
        try:
            received_files = []
            
            for file_info in session.files:
                filename = file_info.get('name', 'unnamed')
                filesize = file_info.get('size', 0)
                
                # 准备保存路径
                filepath = os.path.join(self.receive_dir, filename)
                base, ext = os.path.splitext(filename)
                counter = 1
                while os.path.exists(filepath):
                    filepath = os.path.join(self.receive_dir, f"{base}_{counter}{ext}")
                    counter += 1
                
                # 更新UI
                self.add_transfer_record(session.sender_name, filename, "接收中", 
                                       self.format_size(filesize))
                
                # 接收文件内容
                received = 0
                with open(filepath, 'wb') as f:
                    while received < filesize:
                        chunk_size = min(8192, filesize - received)
                        chunk = conn.recv(chunk_size)
                        if not chunk:
                            break
                        f.write(chunk)
                        received += len(chunk)
                
                received_files.append(filepath)
                self.log(f"已接收: {os.path.basename(filepath)}")
                self.add_transfer_record(session.sender_name, filename, "完成", 
                                       self.format_size(filesize))
            
            # 发送完成确认
            conn.sendall(b'DONE')
            conn.close()
            
            session.status = "completed"
            
            # 通知
            self.root.after(0, lambda: messagebox.showinfo(
                "接收完成",
                f"已成功接收 {len(received_files)} 个文件\n"
                f"保存位置: {self.receive_dir}"
            ))
            
        except Exception as e:
            self.log(f"接收错误: {e}")
            session.status = "error"
            try:
                conn.close()
            except:
                pass
    
    def handle_text_msg(self, conn, addr, msg):
        """处理文本消息"""
        sender = msg.get('sender_name', '未知设备')
        text = msg.get('text', '')
        
        conn.sendall(b'OK')
        conn.close()
        
        # 显示消息
        def show():
            dialog = tk.Toplevel(self.root)
            dialog.title(f"来自 {sender} 的消息")
            dialog.geometry("400x300")
            dialog.transient(self.root)
            
            ttk.Label(dialog, text=f"来自: {sender}", 
                     font=('Microsoft YaHei', 10, 'bold')).pack(pady=10)
            
            text_widget = tk.Text(dialog, wrap=tk.WORD, padx=10, pady=10)
            text_widget.pack(fill="both", expand=True, padx=10, pady=5)
            text_widget.insert('1.0', text)
            text_widget.config(state='disabled')
            
            ttk.Button(dialog, text="关闭", command=dialog.destroy).pack(pady=10)
        
        self.root.after(0, show)
        self.log(f"收到来自 {sender} 的文本消息")
    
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
            messagebox.showwarning("提示", "未发现设备，请等待或刷新")
            return
        
        dialog = tk.Toplevel(self.root)
        dialog.title("选择接收设备")
        dialog.geometry("400x300")
        dialog.transient(self.root)
        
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
            threading.Thread(target=self.send_to_device,
                           args=(self.selected_files, target_ip, target_name),
                           daemon=True).start()
        
        ttk.Button(dialog, text="发送", command=do_send).pack(pady=10)
    
    def send_to_device(self, files, target_ip, target_name):
        """发送文件到设备"""
        try:
            # 准备文件信息
            file_list = []
            for filepath in files:
                file_list.append({
                    'name': os.path.basename(filepath),
                    'size': os.path.getsize(filepath),
                    'path': filepath
                })
            
            # 生成会话ID
            session_id = f"{self.my_ip}_{int(time.time()*1000)}"
            
            # 连接目标
            self.log(f"正在连接 {target_name}...")
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(10)
            sock.connect((target_ip, TRANSFER_PORT))
            
            # 发送准备消息
            prepare_msg = {
                'type': 'prepare',
                'session_id': session_id,
                'sender_name': self.alias,
                'files': [{'name': f['name'], 'size': f['size']} for f in file_list]
            }
            
            data = json.dumps(prepare_msg).encode()
            sock.sendall(len(data).to_bytes(4, 'big'))
            sock.sendall(data)
            
            # 等待响应
            sock.settimeout(60)
            response = sock.recv(2)
            
            if response == b'OK':
                self.log(f"{target_name} 已接受，开始传输...")
                
                # 发送文件
                for file_info in file_list:
                    self.add_transfer_record(target_name, file_info['name'], 
                                           "发送中", self.format_size(file_info['size']))
                    
                    sent = 0
                    with open(file_info['path'], 'rb') as f:
                        while True:
                            chunk = f.read(8192)
                            if not chunk:
                                break
                            sock.sendall(chunk)
                            sent += len(chunk)
                    
                    self.add_transfer_record(target_name, file_info['name'],
                                           "完成", self.format_size(file_info['size']))
                    self.log(f"已发送: {file_info['name']}")
                
                # 等待完成确认
                sock.settimeout(10)
                done = sock.recv(4)
                
                if done == b'DONE':
                    self.log("传输完成")
                    messagebox.showinfo("完成", f"文件已成功发送给 {target_name}")
                
            elif response == b'NO':
                self.log(f"{target_name} 拒绝了传输")
                messagebox.showinfo("被拒绝", f"{target_name} 拒绝了传输请求")
            
            sock.close()
            
        except Exception as e:
            self.log(f"发送失败: {e}")
            messagebox.showerror("错误", f"发送失败:\n{e}")
    
    def send_text(self):
        """发送文本"""
        if not self.devices:
            messagebox.showwarning("提示", "未发现设备")
            return
        
        dialog = tk.Toplevel(self.root)
        dialog.title("发送文本消息")
        dialog.geometry("400x350")
        dialog.transient(self.root)
        
        ttk.Label(dialog, text="选择设备:").pack(pady=5)
        
        tree = ttk.Treeview(dialog, columns=('name', 'ip'), show='headings', height=5)
        tree.heading('name', text='设备名称')
        tree.heading('ip', text='IP地址')
        tree.pack(fill="x", padx=10, pady=5)
        
        for ip, info in self.devices.items():
            name = info.get('alias', info.get('name', '未知'))
            tree.insert('', 'end', values=(name, ip))
        
        ttk.Label(dialog, text="消息内容:").pack(pady=5)
        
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
            self.do_send_text(target_ip, target_name, text)
        
        ttk.Button(dialog, text="发送", command=do_send).pack(pady=10)
    
    def do_send_text(self, target_ip, target_name, text):
        """执行发送文本"""
        def send():
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(10)
                sock.connect((target_ip, TRANSFER_PORT))
                
                msg = {
                    'type': 'text',
                    'sender_name': self.alias,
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
                    messagebox.showinfo("完成", "消息已发送")
                
            except Exception as e:
                self.log(f"发送文本失败: {e}")
        
        threading.Thread(target=send, daemon=True).start()
    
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
            threading.Thread(target=self.send_to_device,
                           args=(list(files), target_ip, target_name),
                           daemon=True).start()
    
    def refresh_devices(self):
        """刷新设备"""
        self.devices.clear()
        self.update_device_list()
        self.log("刷新设备列表...")
    
    def add_transfer_record(self, device, filename, status, size):
        """添加传输记录"""
        t = datetime.now().strftime('%H:%M:%S')
        self.transfer_list.insert('', 0, values=(device, filename, status, size))
    
    def format_size(self, size):
        """格式化大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"
    
    def on_closing(self):
        """关闭程序"""
        self.running = False
        if self.transfer_sock:
            self.transfer_sock.close()
        self.root.destroy()


def main():
    root = tk.Tk()
    app = LocalSendApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
