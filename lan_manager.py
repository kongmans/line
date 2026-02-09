#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LAN Device Manager & File Transfer Tool
Features:
1. Scan LAN devices
2. View saved WiFi passwords (Windows)
3. HTTP file server
4. Device-to-device file transfer
"""

import os
import sys
import socket
import threading
import json
import time
import re
import subprocess
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, quote
import platform
from http.server import HTTPServer, SimpleHTTPRequestHandler

# Network scanning (optional)
try:
    from scapy.all import ARP, Ether, srp
    SCAPY_AVAILABLE = True
except ImportError:
    SCAPY_AVAILABLE = False

# ANSI colors
class Colors:
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKCYAN = '\033[96m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'

def print_banner():
    """Print program banner"""
    print()
    print(Colors.OKCYAN + "=" * 60 + Colors.ENDC)
    print(Colors.BOLD + "      LAN Device Manager & File Transfer Tool v1.0" + Colors.ENDC)
    print(Colors.OKCYAN + "=" * 60 + Colors.ENDC)
    print()

def get_local_ip():
    """Get local IP address"""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

def get_network_range():
    """Get network range"""
    ip = get_local_ip()
    parts = ip.split('.')
    return f"{parts[0]}.{parts[1]}.{parts[2]}.0/24"

def scan_devices_scapy(network):
    """Scan devices using Scapy"""
    if not SCAPY_AVAILABLE:
        return []
    
    print(f"{Colors.OKBLUE}[*] Scanning network: {network}{Colors.ENDC}")
    
    try:
        arp = ARP(pdst=network)
        ether = Ether(dst="ff:ff:ff:ff:ff:ff")
        packet = ether/arp
        result = srp(packet, timeout=3, verbose=0)[0]
        
        devices = []
        for sent, received in result:
            device = {
                'ip': received.psrc,
                'mac': received.hwsrc,
                'hostname': get_hostname(received.psrc)
            }
            devices.append(device)
        
        return devices
    except Exception as e:
        print(f"{Colors.FAIL}[!] Scapy scan failed: {e}{Colors.ENDC}")
        return []

def scan_devices_ping(network_base):
    """Scan devices using ping (fallback)"""
    print(f"{Colors.OKBLUE}[*] Scanning with ping...{Colors.ENDC}")
    
    results = []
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
                hostname = get_hostname(ip)
                results.append({'ip': ip, 'hostname': hostname})
        except:
            pass
    
    for i in range(1, 255):
        ip = f"{network_base}.{i}"
        t = threading.Thread(target=ping_host, args=(ip,))
        threads.append(t)
    
    batch_size = 50
    for i in range(0, len(threads), batch_size):
        batch = threads[i:i+batch_size]
        for t in batch:
            t.start()
        for t in batch:
            t.join()
    
    return results

def get_hostname(ip):
    """Get hostname from IP"""
    try:
        return socket.gethostbyaddr(ip)[0]
    except:
        return "Unknown"

def display_devices(devices):
    """Display device list"""
    if not devices:
        print(f"{Colors.WARNING}[!] No devices found{Colors.ENDC}")
        return
    
    print(f"\n{Colors.OKGREEN}[+] Found {len(devices)} devices:{Colors.ENDC}\n")
    print(f"{'No.':<6}{'IP Address':<18}{'MAC Address':<20}{'Hostname':<30}")
    print("-" * 74)
    
    for idx, device in enumerate(devices, 1):
        mac = device.get('mac', 'N/A')
        print(f"{idx:<6}{device['ip']:<18}{mac:<20}{device['hostname']:<30}")
    print()

def scan_network():
    """Scan network devices"""
    network = get_network_range()
    
    if SCAPY_AVAILABLE:
        devices = scan_devices_scapy(network)
    else:
        ip_parts = get_local_ip().split('.')
        network_base = '.'.join(ip_parts[:3])
        devices = scan_devices_ping(network_base)
    
    display_devices(devices)
    
    save = input(f"{Colors.OKBLUE}Save results? (y/n): {Colors.ENDC}").lower()
    if save == 'y':
        filename = f"scan_result_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(devices, f, ensure_ascii=False, indent=2)
        print(f"{Colors.OKGREEN}[+] Results saved to: {filename}{Colors.ENDC}\n")
    
    return devices

def get_wifi_passwords():
    """Get saved WiFi passwords (Windows only)"""
    if platform.system() != 'Windows':
        print(f"{Colors.WARNING}[!] This feature is Windows only{Colors.ENDC}")
        return
    
    print(f"{Colors.OKCYAN}[*] Getting saved WiFi passwords...{Colors.ENDC}\n")
    
    try:
        # Get all WiFi profiles
        command = "netsh wlan show profiles"
        result = subprocess.run(command, capture_output=True, text=True, shell=True)
        
        # Extract WiFi names
        profiles = re.findall(r"All User Profile\s*:\s(.*)", result.stdout)
        if not profiles:
            profiles = re.findall(r"所有用户配置文件\s*:\s(.*)", result.stdout)
        
        wifi_names = [p.strip() for p in profiles]
        
        if not wifi_names:
            print(f"{Colors.WARNING}[!] No saved WiFi profiles found{Colors.ENDC}")
            return
        
        print(f"{Colors.OKGREEN}[+] Found {len(wifi_names)} WiFi profiles{Colors.ENDC}\n")
        print(f"{'No.':<6}{'WiFi Name':<30}{'Password':<30}")
        print("-" * 66)
        
        wifi_data = []
        
        for idx, wifi_name in enumerate(wifi_names, 1):
            # Get profile details with password
            command = f'netsh wlan show profile name="{wifi_name}" key=clear'
            result = subprocess.run(command, capture_output=True, text=True, shell=True, encoding='utf-8', errors='ignore')
            
            # Extract password
            password_match = re.search(r"Key Content\s*:\s(.*)", result.stdout)
            if not password_match:
                password_match = re.search(r"关键内容\s*:\s(.*)", result.stdout)
            
            if password_match:
                password = password_match.group(1).strip()
            else:
                password = "(Open/No password)"
            
            # Mask password for display
            if len(password) > 4 and password != "(Open/No password)":
                display_password = password[:2] + "*" * (len(password) - 3) + password[-1:]
            else:
                display_password = password
            
            print(f"{idx:<6}{wifi_name:<30}{display_password:<30}")
            
            wifi_data.append({
                'name': wifi_name,
                'password': password
            })
        
        print()
        
        save = input(f"{Colors.OKBLUE}Export all WiFi passwords to file? (y/n): {Colors.ENDC}").lower()
        if save == 'y':
            filename = f"wifi_passwords_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(wifi_data, f, ensure_ascii=False, indent=2)
            print(f"{Colors.OKGREEN}[+] WiFi passwords saved to: {filename}{Colors.ENDC}")
            print(f"{Colors.WARNING}[!] Keep this file secure - it contains sensitive data!{Colors.ENDC}\n")
        
    except Exception as e:
        print(f"{Colors.FAIL}[!] Failed to get WiFi passwords: {e}{Colors.ENDC}\n")

def format_size(size):
    """Format file size"""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size < 1024:
            return f"{size:.2f} {unit}"
        size /= 1024
    return f"{size:.2f} TB"

class FileServerHandler(SimpleHTTPRequestHandler):
    """Custom HTTP handler"""
    
    def log_message(self, format, *args):
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        print(f"{Colors.OKCYAN}[{timestamp}] {self.client_address[0]} - {format % args}{Colors.ENDC}")
    
    def do_GET(self):
        if self.path.startswith('/download/'):
            filepath = unquote(self.path[10:])
            if os.path.exists(filepath) and os.path.isfile(filepath):
                self.send_file(filepath)
                return
        
        if self.path == '/' or self.path == '/list':
            self.send_file_list()
            return
        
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
                    size_str = format_size(size)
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
            
            uploaded_files = []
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
                    
                    uploaded_files.append(filename)
            
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            
            files_list = ''.join([f'<li>{f}</li>' for f in uploaded_files])
            success_html = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>Upload Success</title>
<style>
body {{ font-family: Arial, sans-serif; margin: 40px; background: #f5f5f5; text-align: center; }}
.container {{ max-width: 600px; margin: 0 auto; background: white; padding: 40px; border-radius: 8px; }}
.success {{ color: #4CAF50; font-size: 48px; margin: 20px; }}
.btn {{ background: #4CAF50; color: white; padding: 12px 24px; text-decoration: none; border-radius: 4px; display: inline-block; margin: 20px; }}
</style></head>
<body>
<div class="container">
<div class="success">&#10003;</div>
<h2>Upload Successful!</h2>
<p>Uploaded {len(uploaded_files)} files:</p>
<ul style="text-align: left; display: inline-block;">{files_list}</ul>
<br><a href="/" class="btn">Back to File List</a>
</div></body></html>"""
            
            self.wfile.write(success_html.encode('utf-8'))
            print(f"{Colors.OKGREEN}[+] Files uploaded: {', '.join(uploaded_files)}{Colors.ENDC}")
            
        except Exception as e:
            self.send_error(500, str(e))

class CustomHTTPServer(HTTPServer):
    def __init__(self, server_address, RequestHandlerClass, shared_directory='.'):
        super().__init__(server_address, RequestHandlerClass)
        self.shared_directory = shared_directory

def start_file_server():
    print(f"\n{Colors.OKCYAN}[*] Starting File Server{Colors.ENDC}")
    
    default_dir = os.path.join(os.path.expanduser("~"), "Desktop")
    shared_dir = input(f"{Colors.OKBLUE}Share directory [{default_dir}]: {Colors.ENDC}").strip()
    
    if not shared_dir:
        shared_dir = default_dir
    
    if not os.path.exists(shared_dir):
        try:
            os.makedirs(shared_dir)
            print(f"{Colors.OKGREEN}[+] Created: {shared_dir}{Colors.ENDC}")
        except Exception as e:
            print(f"{Colors.FAIL}[!] Failed: {e}{Colors.ENDC}")
            shared_dir = "."
    
    port_input = input(f"{Colors.OKBLUE}Port [8080]: {Colors.ENDC}").strip()
    port = int(port_input) if port_input.isdigit() else 8080
    
    local_ip = get_local_ip()
    server = CustomHTTPServer(('0.0.0.0', port), FileServerHandler, shared_dir)
    
    print(f"\n{Colors.OKGREEN}[+] File Server Started!{Colors.ENDC}")
    print(f"{Colors.OKCYAN}{'='*50}{Colors.ENDC}")
    print(f"  URL: http://{local_ip}:{port}")
    print(f"  Dir: {os.path.abspath(shared_dir)}")
    print(f"{Colors.OKCYAN}{'='*50}{Colors.ENDC}")
    print(f"\n{Colors.WARNING}Press Ctrl+C to stop{Colors.ENDC}\n")
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print(f"\n{Colors.WARNING}[!] Server stopped{Colors.ENDC}")
        server.shutdown()

def send_file_tcp(file_path, target_ip, target_port):
    try:
        filename = os.path.basename(file_path)
        filesize = os.path.getsize(file_path)
        
        print(f"{Colors.OKBLUE}[*] Sending {filename} ({format_size(filesize)})...{Colors.ENDC}")
        
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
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
                print(f"\r{Colors.OKCYAN}Progress: {progress:.1f}%{Colors.ENDC}", end='', flush=True)
        
        print(f"\n{Colors.OKGREEN}[+] File sent successfully!{Colors.ENDC}")
        sock.close()
        
    except Exception as e:
        print(f"{Colors.FAIL}[!] Send failed: {e}{Colors.ENDC}")

def send_file_to_device():
    print(f"\n{Colors.OKCYAN}[*] Send File to Device{Colors.ENDC}\n")
    
    print("First scanning network devices...")
    devices = scan_network()
    
    if not devices:
        print(f"{Colors.FAIL}[!] No devices found{Colors.ENDC}")
        return
    
    try:
        choice = int(input(f"{Colors.OKBLUE}Select target device (1-{len(devices)}): {Colors.ENDC}"))
        if choice < 1 or choice > len(devices):
            print(f"{Colors.FAIL}[!] Invalid selection{Colors.ENDC}")
            return
        
        target_device = devices[choice - 1]
        target_ip = target_device['ip']
        
        print(f"{Colors.OKGREEN}[+] Selected: {target_device['hostname']} ({target_ip}){Colors.ENDC}")
        
        file_path = input(f"{Colors.OKBLUE}File path: {Colors.ENDC}").strip()
        
        if not os.path.exists(file_path):
            print(f"{Colors.FAIL}[!] File not found{Colors.ENDC}")
            return
        
        target_port = 9000
        print(f"{Colors.OKBLUE}[*] Connecting to {target_ip}:{target_port}...{Colors.ENDC}")
        
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            result = sock.connect_ex((target_ip, target_port))
            sock.close()
            
            if result != 0:
                print(f"{Colors.FAIL}[!] Target device not running receiver{Colors.ENDC}")
                print(f"{Colors.WARNING}[!] Please run 'Receive File' on target device first{Colors.ENDC}")
                return
            
            send_file_tcp(file_path, target_ip, target_port)
            
        except Exception as e:
            print(f"{Colors.FAIL}[!] Connection failed: {e}{Colors.ENDC}")
            
    except ValueError:
        print(f"{Colors.FAIL}[!] Please enter a valid number{Colors.ENDC}")

def handle_incoming_file(client_socket, save_dir):
    try:
        info_len = int.from_bytes(client_socket.recv(4), 'big')
        file_info = client_socket.recv(info_len).decode('utf-8')
        filename, filesize = file_info.split('|')
        filesize = int(filesize)
        
        filename = os.path.basename(filename)
        filepath = os.path.join(save_dir, filename)
        
        print(f"{Colors.OKBLUE}[*] Receiving: {filename} ({format_size(filesize)}){Colors.ENDC}")
        
        received = 0
        with open(filepath, 'wb') as f:
            while received < filesize:
                chunk = client_socket.recv(8192)
                if not chunk:
                    break
                f.write(chunk)
                received += len(chunk)
                progress = (received / filesize) * 100
                print(f"\r{Colors.OKCYAN}Progress: {progress:.1f}%{Colors.ENDC}", end='', flush=True)
        
        print(f"\n{Colors.OKGREEN}[+] File received: {filepath}{Colors.ENDC}\n")
        
    except Exception as e:
        print(f"{Colors.FAIL}[!] Receive failed: {e}{Colors.ENDC}")
    finally:
        client_socket.close()

def receive_files():
    print(f"\n{Colors.OKCYAN}[*] Starting File Receiver{Colors.ENDC}")
    
    save_dir = input(f"{Colors.OKBLUE}Save directory [.]: {Colors.ENDC}").strip()
    if not save_dir:
        save_dir = "."
    
    if not os.path.exists(save_dir):
        os.makedirs(save_dir)
    
    port = 9000
    local_ip = get_local_ip()
    
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(('0.0.0.0', port))
    server.listen(5)
    
    print(f"\n{Colors.OKGREEN}[+] Receiver started!{Colors.ENDC}")
    print(f"{Colors.OKCYAN}{'='*50}{Colors.ENDC}")
    print(f"  Address: {local_ip}:{port}")
    print(f"  Save to: {os.path.abspath(save_dir)}")
    print(f"{Colors.OKCYAN}{'='*50}{Colors.ENDC}")
    print(f"\n{Colors.WARNING}Waiting for files... (Ctrl+C to stop){Colors.ENDC}\n")
    
    try:
        while True:
            client, addr = server.accept()
            print(f"{Colors.OKBLUE}[*] Connection from: {addr[0]}{Colors.ENDC}")
            
            threading.Thread(
                target=handle_incoming_file,
                args=(client, save_dir),
                daemon=True
            ).start()
            
    except KeyboardInterrupt:
        print(f"\n{Colors.WARNING}[!] Receiver stopped{Colors.ENDC}")
        server.close()

def main():
    print_banner()
    
    while True:
        print(f"{Colors.BOLD}Menu:{Colors.ENDC}")
        print(f"  {Colors.OKCYAN}1.{Colors.ENDC} Scan LAN Devices")
        print(f"  {Colors.OKCYAN}2.{Colors.ENDC} View Saved WiFi Passwords (Windows)")
        print(f"  {Colors.OKCYAN}3.{Colors.ENDC} Start File Server (HTTP)")
        print(f"  {Colors.OKCYAN}4.{Colors.ENDC} Send File to Device")
        print(f"  {Colors.OKCYAN}5.{Colors.ENDC} Receive File")
        print(f"  {Colors.OKCYAN}0.{Colors.ENDC} Exit")
        print()
        
        choice = input(f"{Colors.OKBLUE}Select (0-5): {Colors.ENDC}").strip()
        
        if choice == '1':
            scan_network()
        elif choice == '2':
            get_wifi_passwords()
        elif choice == '3':
            start_file_server()
        elif choice == '4':
            send_file_to_device()
        elif choice == '5':
            receive_files()
        elif choice == '0':
            print(f"\n{Colors.OKGREEN}Goodbye!{Colors.ENDC}")
            break
        else:
            print(f"{Colors.FAIL}[!] Invalid selection{Colors.ENDC}\n")
        
        print()

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n\n{Colors.WARNING}[!] Interrupted{Colors.ENDC}")
        sys.exit(0)
    except Exception as e:
        print(f"\n{Colors.FAIL}[!] Error: {e}{Colors.ENDC}")
        sys.exit(1)
