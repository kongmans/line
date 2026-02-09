#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
局域网文件传输工具 - HTTP服务器模式
发送方运行程序，接收方用浏览器访问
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
import qrcode
from PIL import Image, ImageTk
import io

# 常量
DEFAULT_PORT = 8080

class FileShareHandler(SimpleHTTPRequestHandler):
    """自定义HTTP处理器"""
    
    def log_message(self, format, *args):
        pass  # 禁用默认日志
    
    def do_GET(self):
        if self.path == '/' or self.path == '/index':
            self.send_file_list()
        elif self.path.startswith('/download/'):
            filepath = unquote(self.path[10:])
            if os.path.exists(filepath) and os.path.isfile(filepath):
                self.send_file(filepath)
            else:
                self.send_error(404, "文件不存在")
        else:
            super().do_GET()
    
    def do_POST(self):
        if self.path == '/upload':
            self.handle_upload()
        else:
            self.send_error(404)
    
    def send_file_list(self):
        """发送文件列表页面"""
        server = self.server
        shared_dir = getattr(server, 'shared_dir', '.')
        
        html = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>文件共享 - """ + socket.gethostname() + """</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { 
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Microsoft YaHei', sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container {
            max-width: 800px;
            margin: 0 auto;
            background: white;
            border-radius: 20px;
            box-shadow: 0 20px 60px rgba(0,0,0,0.3);
            overflow: hidden;
        }
        .header {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px;
            text-align: center;
        }
        .header h1 { font-size: 28px; margin-bottom: 10px; }
        .header p { opacity: 0.9; font-size: 14px; }
        .content { padding: 30px; }
        .upload-area {
            border: 3px dashed #ddd;
            border-radius: 15px;
            padding: 40px;
            text-align: center;
            margin-bottom: 30px;
            transition: all 0.3s;
            background: #f9f9f9;
        }
        .upload-area:hover {
            border-color: #667eea;
            background: #f0f0ff;
        }
        .upload-area h3 {
            color: #666;
            margin-bottom: 15px;
            font-size: 18px;
        }
        .file-input-wrapper {
            position: relative;
            display: inline-block;
        }
        .file-input-wrapper input[type=file] {
            position: absolute;
            left: 0;
            top: 0;
            opacity: 0;
            width: 100%;
            height: 100%;
            cursor: pointer;
        }
        .btn {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 12px 30px;
            border: none;
            border-radius: 25px;
            font-size: 16px;
            cursor: pointer;
            transition: transform 0.2s, box-shadow 0.2s;
            display: inline-block;
            text-decoration: none;
        }
        .btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 5px 20px rgba(102, 126, 234, 0.4);
        }
        .file-list { margin-top: 20px; }
        .file-list h2 {
            color: #333;
            margin-bottom: 20px;
            font-size: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid #eee;
        }
        .file-item {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 15px;
            margin-bottom: 10px;
            background: #f8f9fa;
            border-radius: 10px;
            transition: all 0.3s;
        }
        .file-item:hover {
            background: #e9ecef;
            transform: translateX(5px);
        }
        .file-info { flex: 1; }
        .file-name {
            font-weight: 600;
            color: #333;
            margin-bottom: 5px;
            word-break: break-all;
        }
        .file-size {
            color: #888;
            font-size: 13px;
        }
        .download-btn {
            background: #28a745;
            color: white;
            padding: 8px 20px;
            border-radius: 20px;
            text-decoration: none;
            font-size: 14px;
            transition: all 0.3s;
        }
        .download-btn:hover {
            background: #218838;
            transform: scale(1.05);
        }
        .empty-state {
            text-align: center;
            padding: 60px 20px;
            color: #999;
        }
        .empty-state svg {
            width: 80px;
            height: 80px;
            margin-bottom: 20px;
            opacity: 0.3;
        }
        .footer {
            text-align: center;
            padding: 20px;
            background: #f8f9fa;
            color: #666;
            font-size: 12px;
        }
        @media (max-width: 600px) {
            body { padding: 10px; }
            .content { padding: 20px; }
            .upload-area { padding: 30px 20px; }
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📁 文件共享</h1>
            <p>来自: """ + socket.gethostname() + """ | IP: """ + self.get_server_ip() + """:""" + str(self.server.server_port) + """</p>
        </div>
        <div class="content">
            <div class="upload-area">
                <h3>📤 上传文件到服务器</h3>
                <form action="/upload" method="post" enctype="multipart/form-data">
                    <div class="file-input-wrapper">
                        <input type="file" name="files" multiple onchange="this.form.submit()">
                        <button type="button" class="btn">选择文件上传</button>
                    </div>
                </form>
                <p style="margin-top: 15px; color: #888; font-size: 13px;">支持拖拽上传，可同时选择多个文件</p>
            </div>
            
            <div class="file-list">
                <h2>📂 共享文件列表</h2>
"""
        
        # 列出文件
        try:
            files = []
            for item in sorted(os.listdir(shared_dir)):
                item_path = os.path.join(shared_dir, item)
                if os.path.isfile(item_path):
                    size = os.path.getsize(item_path)
                    size_str = self.format_size(size)
                    files.append((item, size_str, item_path))
            
            if files:
                for filename, size, filepath in files:
                    encoded_path = quote(filepath)
                    html += f'''
                <div class="file-item">
                    <div class="file-info">
                        <div class="file-name">{filename}</div>
                        <div class="file-size">{size}</div>
                    </div>
                    <a href="/download/{encoded_path}" class="download-btn" download>⬇ 下载</a>
                </div>'''
            else:
                html += '''
                <div class="empty-state">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"></path>
                        <polyline points="13 2 13 9 20 9"></polyline>
                    </svg>
                    <p>暂无共享文件</p>
                    <p style="font-size: 13px; margin-top: 10px;">点击上方按钮上传文件</p>
                </div>'''
        except Exception as e:
            html += f'<p style="color: red;">读取目录失败: {e}</p>'
        
        html += """
            </div>
        </div>
        <div class="footer">
            使用局域网文件传输工具共享 | 支持手机和电脑访问
        </div>
    </div>
</body>
</html>"""
        
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(html.encode('utf-8'))
    
    def get_server_ip(self):
        """获取服务器IP"""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            return "127.0.0.1"
    
    def send_file(self, filepath):
        """发送文件"""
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
    
    def handle_upload(self):
        """处理文件上传"""
        server = self.server
        shared_dir = getattr(server, 'shared_dir', '.')
        
        try:
            content_type = self.headers.get('Content-Type', '')
            if not content_type.startswith('multipart/form-data'):
                self.send_error(400, "Invalid content type")
                return
            
            boundary = content_type.split('boundary=')[1].encode()
            content_length = int(self.headers.get('Content-Length', 0))
            
            if content_length > 100 * 1024 * 1024:  # 100MB限制
                self.send_error(413, "File too large")
                return
            
            post_data = self.rfile.read(content_length)
            parts = post_data.split(b'--' + boundary)
            
            uploaded_count = 0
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
                    # 安全检查：移除路径中的非法字符
                    filename = re.sub(r'[<>:"/\\|?*]', '', filename)
                    
                    content_start = header_end + 4
                    content_end = part.rfind(b'\r\n')
                    if content_end == -1:
                        content_end = len(part)
                    
                    file_content = part[content_start:content_end]
                    
                    if file_content:
                        filepath = os.path.join(shared_dir, filename)
                        # 处理重名
                        base, ext = os.path.splitext(filename)
                        counter = 1
                        while os.path.exists(filepath):
                            filepath = os.path.join(shared_dir, f"{base}_{counter}{ext}")
                            counter += 1
                        
                        with open(filepath, 'wb') as f:
                            f.write(file_content)
                        uploaded_count += 1
                        
                        # 通知服务器更新列表
                        if hasattr(server, 'gui'):
                            server.gui.root.after(0, lambda: server.gui.log(f"上传: {filename}"))
            
            # 返回成功页面
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            
            success_html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>上传成功</title>
    <style>
        body {{ 
            font-family: 'Microsoft YaHei', sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            margin: 0;
        }}
        .success-box {{
            background: white;
            padding: 50px;
            border-radius: 20px;
            text-align: center;
            box-shadow: 0 20px 60px rgba(0,0,0,0.3);
        }}
        .success-icon {{
            font-size: 80px;
            margin-bottom: 20px;
        }}
        h1 {{ color: #28a745; margin-bottom: 20px; }}
        p {{ color: #666; margin-bottom: 30px; }}
        .btn {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 12px 30px;
            border: none;
            border-radius: 25px;
            font-size: 16px;
            cursor: pointer;
            text-decoration: none;
            display: inline-block;
        }}
    </style>
</head>
<body>
    <div class="success-box">
        <div class="success-icon">✓</div>
        <h1>上传成功!</h1>
        <p>已成功上传 {uploaded_count} 个文件</p>
        <a href="/" class="btn">返回文件列表</a>
    </div>
</body>
</html>"""
            self.wfile.write(success_html.encode('utf-8'))
            
        except Exception as e:
            self.send_error(500, str(e))
    
    def format_size(self, size):
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"


class ShareHTTPServer(HTTPServer):
    """自定义HTTP服务器"""
    def __init__(self, server_address, handler_class, shared_dir, gui=None):
        super().__init__(server_address, handler_class)
        self.shared_dir = shared_dir
        self.gui = gui
        self.server_port = server_address[1]


class LocalSendApp:
    def __init__(self, root):
        self.root = root
        self.root.title("局域网文件传输工具 - HTTP服务器模式")
        self.root.geometry("900x700")
        self.root.minsize(800, 600)
        
        # 变量
        self.server = None
        self.server_running = False
        self.my_ip = self.get_local_ip()
        self.shared_dir = os.path.join(os.path.expanduser("~"), "Desktop")
        self.port = DEFAULT_PORT
        
        # 确保共享目录存在
        if not os.path.exists(self.shared_dir):
            os.makedirs(self.shared_dir)
        
        # 创建UI
        self.create_ui()
        
        # 自动启动服务器
        self.start_server()
    
    def create_ui(self):
        """创建用户界面"""
        # 主容器
        main_frame = ttk.Frame(self.root, padding="20")
        main_frame.grid(row=0, column=0, sticky="nsew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(2, weight=1)
        
        # 标题
        header = ttk.Frame(main_frame)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 20))
        
        ttk.Label(header, text="📁 局域网文件传输", 
                 font=('Microsoft YaHei', 20, 'bold')).pack(side="left")
        
        # 连接信息卡片
        info_card = ttk.LabelFrame(main_frame, text="连接信息", padding="15")
        info_card.grid(row=1, column=0, sticky="ew", pady=(0, 20))
        info_card.columnconfigure(1, weight=1)
        
        # IP地址
        ttk.Label(info_card, text="访问地址:", 
                 font=('Microsoft YaHei', 10)).grid(row=0, column=0, sticky="w", pady=5)
        self.url_var = tk.StringVar(value=f"http://{self.my_ip}:{self.port}")
        url_entry = ttk.Entry(info_card, textvariable=self.url_var, 
                             font=('Consolas', 12), state="readonly")
        url_entry.grid(row=0, column=1, sticky="ew", padx=10)
        
        ttk.Button(info_card, text="复制链接", 
                  command=self.copy_url).grid(row=0, column=2, padx=5)
        ttk.Button(info_card, text="在浏览器中打开", 
                  command=self.open_browser).grid(row=0, column=3)
        
        # 二维码
        ttk.Label(info_card, text="手机扫码访问:").grid(row=1, column=0, sticky="w", pady=10)
        self.qr_label = ttk.Label(info_card)
        self.qr_label.grid(row=1, column=1, columnspan=3, pady=10)
        self.generate_qr()
        
        # 文件管理区域
        file_frame = ttk.LabelFrame(main_frame, text="共享文件管理", padding="10")
        file_frame.grid(row=2, column=0, sticky="nsew")
        file_frame.columnconfigure(0, weight=1)
        file_frame.rowconfigure(1, weight=1)
        
        # 工具栏
        toolbar = ttk.Frame(file_frame)
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        
        ttk.Button(toolbar, text="➕ 添加文件", 
                  command=self.add_files).pack(side="left", padx=5)
        ttk.Button(toolbar, text="📂 添加文件夹", 
                  command=self.add_folder).pack(side="left", padx=5)
        ttk.Button(toolbar, text="🗑 清空全部", 
                  command=self.clear_files).pack(side="left", padx=5)
        ttk.Button(toolbar, text="📂 打开文件夹", 
                  command=self.open_shared_folder).pack(side="right", padx=5)
        
        # 文件列表
        columns = ('name', 'size', 'time')
        self.file_tree = ttk.Treeview(file_frame, columns=columns, show='headings')
        self.file_tree.heading('name', text='文件名')
        self.file_tree.heading('size', text='大小')
        self.file_tree.heading('time', text='修改时间')
        self.file_tree.column('name', width=300)
        self.file_tree.column('size', width=100)
        self.file_tree.column('time', width=150)
        self.file_tree.grid(row=1, column=0, sticky="nsew")
        
        scrollbar = ttk.Scrollbar(file_frame, orient="vertical", 
                                 command=self.file_tree.yview)
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.file_tree.config(yscrollcommand=scrollbar.set)
        
        # 右键菜单
        self.file_tree.bind("<Button-3>", self.show_context_menu)
        
        # 底部信息
        bottom = ttk.Frame(main_frame)
        bottom.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        
        self.status_var = tk.StringVar(value="服务器运行中...")
        ttk.Label(bottom, textvariable=self.status_var, 
                 foreground="green").pack(side="left")
        
        ttk.Label(bottom, text="提示: 接收方只需在手机或电脑浏览器中输入上方地址即可下载文件", 
                 foreground="gray", font=('Microsoft YaHei', 9)).pack(side="right")
        
        # 刷新文件列表
        self.refresh_file_list()
    
    def generate_qr(self):
        """生成二维码"""
        try:
            url = f"http://{self.my_ip}:{self.port}"
            qr = qrcode.QRCode(version=1, box_size=10, border=2)
            qr.add_data(url)
            qr.make(fit=True)
            
            img = qr.make_image(fill_color="black", back_color="white")
            img = img.resize((200, 200), Image.Resampling.LANCZOS)
            
            photo = ImageTk.PhotoImage(img)
            self.qr_label.config(image=photo)
            self.qr_label.image = photo
        except:
            self.qr_label.config(text="二维码生成失败")
    
    def start_server(self):
        """启动HTTP服务器"""
        try:
            self.server = ShareHTTPServer(
                ('0.0.0.0', self.port), 
                FileShareHandler, 
                self.shared_dir,
                self
            )
            
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
            self.server_running = True
            self.log("HTTP服务器已启动")
            
        except Exception as e:
            messagebox.showerror("错误", f"启动服务器失败: {e}")
    
    def refresh_file_list(self):
        """刷新文件列表"""
        for item in self.file_tree.get_children():
            self.file_tree.delete(item)
        
        try:
            for filename in sorted(os.listdir(self.shared_dir)):
                filepath = os.path.join(self.shared_dir, filename)
                if os.path.isfile(filepath):
                    size = os.path.getsize(filepath)
                    mtime = os.path.getmtime(filepath)
                    size_str = self.format_size(size)
                    time_str = datetime.fromtimestamp(mtime).strftime('%Y-%m-%d %H:%M')
                    
                    self.file_tree.insert('', 'end', values=(filename, size_str, time_str))
        except:
            pass
    
    def add_files(self):
        """添加文件"""
        files = filedialog.askopenfilenames(title="选择要共享的文件")
        if files:
            for src in files:
                dst = os.path.join(self.shared_dir, os.path.basename(src))
                # 处理重名
                base, ext = os.path.splitext(os.path.basename(src))
                counter = 1
                while os.path.exists(dst):
                    dst = os.path.join(self.shared_dir, f"{base}_{counter}{ext}")
                    counter += 1
                
                import shutil
                shutil.copy2(src, dst)
                self.log(f"添加文件: {os.path.basename(src)}")
            
            self.refresh_file_list()
            messagebox.showinfo("完成", f"已成功添加 {len(files)} 个文件")
    
    def add_folder(self):
        """添加文件夹"""
        folder = filedialog.askdirectory(title="选择要共享的文件夹")
        if folder:
            import shutil
            folder_name = os.path.basename(folder)
            dst = os.path.join(self.shared_dir, folder_name)
            
            if os.path.exists(dst):
                messagebox.showwarning("警告", "文件夹已存在")
                return
            
            shutil.copytree(folder, dst)
            self.log(f"添加文件夹: {folder_name}")
            self.refresh_file_list()
            messagebox.showinfo("完成", f"已成功添加文件夹: {folder_name}")
    
    def clear_files(self):
        """清空所有文件"""
        if messagebox.askyesno("确认", "确定要删除所有共享文件吗?"):
            try:
                for item in os.listdir(self.shared_dir):
                    item_path = os.path.join(self.shared_dir, item)
                    if os.path.isfile(item_path):
                        os.remove(item_path)
                    else:
                        import shutil
                        shutil.rmtree(item_path)
                
                self.refresh_file_list()
                self.log("已清空所有文件")
            except Exception as e:
                messagebox.showerror("错误", f"清空失败: {e}")
    
    def show_context_menu(self, event):
        """显示右键菜单"""
        item = self.file_tree.identify_row(event.y)
        if item:
            self.file_tree.selection_set(item)
            menu = tk.Menu(self.root, tearoff=0)
            menu.add_command(label="删除", command=lambda: self.delete_file(item))
            menu.post(event.x_root, event.y_root)
    
    def delete_file(self, item):
        """删除文件"""
        filename = self.file_tree.item(item)['values'][0]
        filepath = os.path.join(self.shared_dir, filename)
        
        if messagebox.askyesno("确认", f"确定要删除 {filename} 吗?"):
            try:
                if os.path.isfile(filepath):
                    os.remove(filepath)
                else:
                    import shutil
                    shutil.rmtree(filepath)
                
                self.refresh_file_list()
                self.log(f"删除: {filename}")
            except Exception as e:
                messagebox.showerror("错误", f"删除失败: {e}")
    
    def open_shared_folder(self):
        """打开共享文件夹"""
        if os.path.exists(self.shared_dir):
            os.startfile(self.shared_dir)
    
    def copy_url(self):
        """复制URL到剪贴板"""
        self.root.clipboard_clear()
        self.root.clipboard_append(self.url_var.get())
        messagebox.showinfo("提示", "链接已复制到剪贴板")
    
    def open_browser(self):
        """在浏览器中打开"""
        webbrowser.open(self.url_var.get())
    
    def log(self, message):
        """添加日志"""
        timestamp = datetime.now().strftime('%H:%M:%S')
        self.status_var.set(f"[{timestamp}] {message}")
    
    def format_size(self, size):
        """格式化大小"""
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


def main():
    # 检查必要的库
    try:
        import qrcode
        from PIL import Image, ImageTk
    except ImportError:
        print("正在安装必要的库...")
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "qrcode", "pillow"], 
                      check=True)
        print("安装完成，请重新运行程序")
        input("按回车键退出...")
        return
    
    root = tk.Tk()
    app = LocalSendApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
