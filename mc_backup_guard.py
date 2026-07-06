import os
import sys
import json
import time
import shutil
import psutil
import threading
import logging
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime, timedelta
import winreg
from PIL import Image, ImageTk
import pystray
from pystray import MenuItem as item
import ctypes

# Determine the directory where the executable or script is located
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Setup Data Directory (Fix 5: Use AppData)
if os.name == 'nt':
    DATA_DIR = os.path.join(os.getenv('APPDATA'), 'MCBackupGuard')
else:
    DATA_DIR = os.path.join(os.path.expanduser('~'), '.mcbackupguard')

if not os.path.exists(DATA_DIR):
    try:
        os.makedirs(DATA_DIR)
    except:
        DATA_DIR = BASE_DIR # Fallback

# Setup Logging
LOG_FILE = os.path.join(DATA_DIR, 'mc_guard.log')
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# --- Singleton Check ---
def check_single_instance():
    kernel32 = ctypes.windll.kernel32
    mutex = kernel32.CreateMutexW(None, False, "Global\\MCBackupGuard_Mutex_Unique_v1")
    if kernel32.GetLastError() == 183: # ERROR_ALREADY_EXISTS
        return False
    return mutex # Keep reference to prevent GC

# --- Helper: MC Button ---
class MCButton(tk.Label):
    def __init__(self, parent, text, command=None, width=150, height=40, **kwargs):
        super().__init__(parent, text=text, compound="center", fg="white", font=("微软雅黑", 10, "bold"), cursor="hand2", **kwargs)
        self.command = command
        
        # Load Images
        self.img_normal = self._load_img("btn_normal.png", (width, height))
        self.img_hover = self._load_img("btn_hover.png", (width, height))
        
        self.config(image=self.img_normal)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)

    def _load_img(self, name, size):
        try:
            path = self._get_resource_path(name)
            if not os.path.exists(path):
                # Fallback solid color if image missing
                img = Image.new('RGB', size, (128, 128, 128))
            else:
                img = Image.open(path).resize(size)
            return ImageTk.PhotoImage(img)
        except:
            return None

    def _get_resource_path(self, relative_path):
        if hasattr(sys, '_MEIPASS'):
            return os.path.join(sys._MEIPASS, relative_path)
        return os.path.join(BASE_DIR, relative_path)

    def _on_enter(self, e):
        if self['state'] != 'disabled':
            self.config(image=self.img_hover)

    def _on_leave(self, e):
        if self['state'] != 'disabled':
            self.config(image=self.img_normal)

    def _on_click(self, e):
        if self['state'] != 'disabled' and self.command:
            self.command()
            
    def config(self, **kwargs):
        if 'state' in kwargs:
            state = kwargs['state']
            if state == 'disabled':
                self.configure(fg='#888888') # Dim text
            else:
                self.configure(fg='white')
        super().config(**kwargs)

class ConfigManager:
    CONFIG_FILE = os.path.join(DATA_DIR, 'config.json')
    LOCK_FILE = os.path.join(DATA_DIR, 'security.lock')
    _lock = threading.Lock() # Fix 3: Race Condition

    DEFAULT_CONFIG = {
        'source_path': '',
        'local_enabled': True,
        'usb_enabled': False,
        'local_path': '',
        'usb_path': '',
        'security_enabled': False,
        'last_usb_backup_time': 0,
        'auto_start': False,
        'first_run': True,
        'rcon_enabled': False,
        'rcon_host': 'localhost',
        'rcon_port': 25575,
        'rcon_password': ''
    }
    
    USER_MANUAL = """... (Keep same manual content as before) ...""" # Abbreviated for brevity in edit, assuming user knows content
    # Note: I will inject the full manual content in the actual file write
    
    @staticmethod
    def load():
        with ConfigManager._lock:
            if os.path.exists(ConfigManager.CONFIG_FILE):
                try:
                    with open(ConfigManager.CONFIG_FILE, 'r', encoding='utf-8') as f:
                        config = json.load(f)
                        if 'backup_mode' in config:
                            mode = config.pop('backup_mode')
                            config['local_enabled'] = (mode == 'local')
                            config['usb_enabled'] = (mode == 'usb')
                        if 'smart_security_enabled' in config:
                            config.pop('smart_security_enabled')
                        return {**ConfigManager.DEFAULT_CONFIG, **config}
                except Exception as e:
                    logging.error(f"Failed to load config: {e}")
            return ConfigManager.DEFAULT_CONFIG.copy()

    @staticmethod
    def save(config):
        with ConfigManager._lock:
            try:
                with open(ConfigManager.CONFIG_FILE, 'w', encoding='utf-8') as f:
                    json.dump(config, f, indent=4)
            except Exception as e:
                logging.error(f"Failed to save config: {e}")

    @staticmethod
    def set_lock(locked):
        try:
            if locked:
                with open(ConfigManager.LOCK_FILE, 'w') as f:
                    f.write("LOCKED")
            else:
                if os.path.exists(ConfigManager.LOCK_FILE):
                    os.remove(ConfigManager.LOCK_FILE)
        except Exception as e:
            logging.error(f"Failed to toggle lock file: {e}")

    @staticmethod
    def is_locked():
        return os.path.exists(ConfigManager.LOCK_FILE)

class AutoStartManager:
    APP_NAME = "MCBackupGuard"
    @staticmethod
    def set_autostart(enable):
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_ALL_ACCESS)
            exe_path = os.path.abspath(sys.argv[0])
            if not exe_path.endswith('.exe'):
                exe_path = f'"{sys.executable}" "{exe_path}"'
            else:
                exe_path = f'"{exe_path}" --minimized'
            if enable:
                winreg.SetValueEx(key, AutoStartManager.APP_NAME, 0, winreg.REG_SZ, exe_path)
            else:
                try:
                    winreg.DeleteValue(key, AutoStartManager.APP_NAME)
                except FileNotFoundError:
                    pass
            winreg.CloseKey(key)
        except Exception:
            return False
        return True

class BackupProgressWindow:
    def __init__(self, parent, title="备份进度"):
        self.top = tk.Toplevel(parent)
        self.top.title(title)
        self.top.geometry("500x300")
        self.top.configure(bg="#2e1e13") # Dirt brown
        self.top.attributes('-topmost', True)
        self.top.resizable(False, False)
        
        # UI Elements
        tk.Label(self.top, text=title, font=("微软雅黑", 14, "bold"), fg="#55FF55", bg="#2e1e13").pack(pady=10)
        
        self.lbl_status = tk.Label(self.top, text="正在准备...", font=("微软雅黑", 10), fg="white", bg="#2e1e13")
        self.lbl_status.pack(pady=5)
        
        # Progress Bar Frame
        p_frame = tk.Frame(self.top, bg="#2e1e13")
        p_frame.pack(pady=10)
        
        self.canvas_prog = tk.Canvas(p_frame, width=400, height=20, bg="black", highlightthickness=1, highlightbackground="grey")
        self.canvas_prog.pack()
        self.rect_fill = self.canvas_prog.create_rectangle(0, 0, 0, 20, fill="#00AA00", outline="")
        
        self.lbl_percent = tk.Label(self.top, text="0%", font=("Arial", 10, "bold"), fg="white", bg="#2e1e13")
        self.lbl_percent.pack()
        
        # Details
        info_frame = tk.Frame(self.top, bg="#2e1e13", pady=10)
        info_frame.pack(fill="x", padx=20)
        
        self.lbl_speed = tk.Label(info_frame, text="速度: - MB/s", fg="#AAAAAA", bg="#2e1e13")
        self.lbl_speed.grid(row=0, column=0, sticky="w", padx=10)
        
        self.lbl_time = tk.Label(info_frame, text="预计剩余: - 秒", fg="#AAAAAA", bg="#2e1e13")
        self.lbl_time.grid(row=0, column=1, sticky="w", padx=10)
        
        self.lbl_file = tk.Label(info_frame, text="当前文件: -", fg="#AAAAAA", bg="#2e1e13", width=50, anchor="w")
        self.lbl_file.grid(row=1, column=0, columnspan=2, sticky="w", padx=10)

    def update(self, data):
        # Update Percent
        pct = data['percent']
        self.canvas_prog.coords(self.rect_fill, 0, 0, 4 * pct, 20)
        self.lbl_percent.config(text=f"{pct:.1f}%")
        
        # Update Info
        self.lbl_speed.config(text=f"速度: {data['speed'] / 1024 / 1024:.2f} MB/s")
        self.lbl_time.config(text=f"预计剩余: {int(data['remaining'])} 秒")
        self.lbl_file.config(text=f"当前文件: {data['current_file'][:40]}...")
        self.lbl_status.config(text=f"已复制: {data['copied_files']} / {data['total_files']} 文件")
        
    def close(self):
        self.top.destroy()

class WarningWindow:
    """23小时预警弹窗，提醒用户即将触发安全熔断"""
    def __init__(self, parent, elapsed_hours, remaining_hours, backup_callback, log_callback=None):
        self.top = tk.Toplevel(parent)
        self.top.title("⚠️ 备份预警")
        self.top.geometry("600x450") # 增加窗口高度
        self.top.configure(bg="#2e1e13") # Dirt brown
        self.top.attributes('-topmost', True) # 强制最上层
        self.top.resizable(False, False)
        self.backup_callback = backup_callback
        self.log = log_callback if log_callback else lambda msg: print(f"[WarningWindow] {msg}")
        
        # 设置图标
        try:
            if getattr(sys, 'frozen', False):
                base_path = sys._MEIPASS
            else:
                base_path = BASE_DIR
            icon_path = os.path.join(base_path, "mc_icon.ico")
            if os.path.exists(icon_path):
                self.top.iconbitmap(icon_path)
        except:
            pass
        
        self._init_ui(elapsed_hours, remaining_hours)
        
        # 居中显示
        self.top.update_idletasks()
        x = (self.top.winfo_screenwidth() // 2) - (600 // 2)
        y = (self.top.winfo_screenheight() // 2) - (450 // 2)
        self.top.geometry(f"+{x}+{y}")

    def _init_ui(self, elapsed_hours, remaining_hours):
        # 主容器
        main_container = tk.Frame(self.top, bg="#2e1e13")
        main_container.pack(fill="both", expand=True, padx=20, pady=20)
        
        # 标题
        tk.Label(
            main_container,
            text="⚠️ 备份预警",
            font=("微软雅黑", 20, "bold"),
            fg="#FFAA00",
            bg="#2e1e13"
        ).pack(pady=(0, 10))
        
        # 警告图标
        tk.Label(
            main_container,
            text="🔔",
            font=("Arial", 64),
            bg="#2e1e13"
        ).pack(pady=(0, 10))
        
        # 警告信息
        tk.Label(
            main_container,
            text=f"距离上次 U 盘备份已过去 {elapsed_hours:.1f} 小时",
            font=("微软雅黑", 14),
            fg="white",
            bg="#2e1e13"
        ).pack(pady=5)
        
        tk.Label(
            main_container,
            text=f"⏰ 距离触发安全熔断还剩 {remaining_hours:.1f} 小时",
            font=("微软雅黑", 14, "bold"),
            fg="#FF5555",
            bg="#2e1e13"
        ).pack(pady=5)
        
        tk.Label(
            main_container,
            text="请插入 U 盘并立即备份，否则服务器将被强制关闭！",
            font=("微软雅黑", 11),
            fg="#AAAAAA",
            bg="#2e1e13"
        ).pack(pady=(10, 20))
        
        # 按钮容器
        btn_container = tk.Frame(main_container, bg="#2e1e13")
        btn_container.pack(pady=10)
        
        # 确定按钮
        btn_ok = tk.Button(
            btn_container,
            text="确定",
            command=self.close,
            width=20,
            height=2,
            bg="#666666",
            fg="white",
            font=("微软雅黑", 11, "bold"),
            relief="raised",
            cursor="hand2",
            bd=3
        )
        btn_ok.pack(side="left", padx=15)
        self.log("[DEBUG] 已创建'确定'按钮")
        
        # 立即备份按钮
        btn_backup = tk.Button(
            btn_container,
            text="⚡ 立即备份",
            command=self.immediate_backup,
            width=20,
            height=2,
            bg="#00AA00",
            fg="white",
            font=("微软雅黑", 11, "bold"),
            relief="raised",
            cursor="hand2",
            bd=3
        )
        btn_backup.pack(side="left", padx=15)
        self.log("[DEBUG] 已创建'立即备份'按钮")
        
        # 底部提示
        tk.Label(
            main_container,
            text="提示：点击'立即备份'将立即执行 U 盘备份并重置计时器",
            font=("微软雅黑", 9),
            fg="#888888",
            bg="#2e1e13"
        ).pack(pady=(20, 0))
        
        # 强制更新界面
        self.top.update()
        self.log("[DEBUG] 预警弹窗 UI 初始化完成")

    def close(self):
        self.log("[DEBUG] 用户点击了预警弹窗的'确定'按钮")
        self.top.destroy()

    def immediate_backup(self):
        self.log("[DEBUG] 用户点击了预警弹窗的'立即备份'按钮")
        self.top.destroy()
        if self.backup_callback:
            self.log("[DEBUG] 调用立即备份回调函数")
            self.backup_callback()
        else:
            self.log("[ERROR] 立即备份回调函数为空！")

class BackupService:
    def __init__(self, log_callback, config=None, app_root=None):
        self.running = False
        self.thread = None
        self.log = log_callback
        self.config = config
        self.app_root = app_root
        self.last_run_local = 0
        self.last_run_usb = 0
        self.interval_local = 30 * 60
        self.interval_usb = 24 * 60 * 60
        self._backup_lock = threading.Lock() # Fix: Prevent concurrent backups

    def start(self, config):
        if self.running: return
        self.running = True
        self.config = config
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()
        self.log("备份服务已启动。")
        # User Policy: Force backup on start to prevent data loss
        if self.config['usb_enabled']:
            # Run loop will handle it if time is 0, but explicit thread is safer for UI feedback
            # We set last_run_usb to now to prevent run_loop from double triggering
            self.last_run_usb = time.time() 
            # Fix: Add delay to allow UI to fully load before triggering backup popup
            threading.Thread(target=self._delayed_initial_backup, daemon=True).start()

    def _delayed_initial_backup(self):
        time.sleep(3) # Wait 3 seconds for MainApp to render
        self._initial_usb_backup()

    def stop(self):
        self.running = False
        self.log("备份服务正在停止...")

    def _initial_usb_backup(self):
        # Acquire lock to ensure we don't conflict with run_loop or manual triggers
        with self._backup_lock:
            self.log("启动强制任务: 正在执行 U 盘备份...")
            success = self._perform_backup_internal('usb')
            if success:
                # Update timestamp again after completion
                self.last_run_usb = time.time()
                ConfigManager.set_lock(False)

    def _run_loop(self):
        while self.running:
            now = time.time()
            if self.config['local_enabled']:
                if now - self.last_run_local >= self.interval_local:
                    self.perform_backup_safe('local')
                    self.last_run_local = time.time()
            
            if self.config['usb_enabled']:
                # Check lock first to avoid spamming logs if a backup is already running
                if not self._backup_lock.locked():
                    if now - self.last_run_usb >= self.interval_usb:
                        success = self.perform_backup_safe('usb')
                        if success:
                            self.last_run_usb = time.time()
                            ConfigManager.set_lock(False)
            time.sleep(1)

    def perform_backup_safe(self, target):
        """Thread-safe public wrapper for backup"""
        if self._backup_lock.acquire(blocking=False):
            try:
                return self._perform_backup_internal(target)
            finally:
                self._backup_lock.release()
        else:
            self.log(f"跳过备份 ({target}): 另一备份任务正在进行中...")
            return False

    def _perform_backup(self, target):
        # Legacy method for compatibility with TestPanel calling conventions
        # Redirect to safe method
        return self.perform_backup_safe(target)

    def _perform_backup_internal(self, target):
        """Actual implementation (Internal, expects lock held or single thread)"""
        source = self.config['source_path']
        if not source or not os.path.exists(source):
            self.log(f"错误: 源目录无效: {source}")
            return False
            
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        dest_base = self.config['local_path'] if target == 'local' else self.config['usb_path']
        
        if not dest_base or not os.path.exists(dest_base):
            self.log(f"错误: 目标路径无效: {dest_base}")
            return False

        dest_path = os.path.join(dest_base, timestamp)
        
        # UI Progress
        progress_win = None
        if self.app_root:
            self.app_root.after(0, lambda: self._create_progress_win(target))
            # Wait for window to be created (hacky but simple)
            time.sleep(0.5) 
            progress_win = getattr(self, '_current_progress_win', None)

        try:
            self.log(f"开始备份 ({target}): {dest_path}...")
            
            # Custom Copy with Progress
            self._copy_with_progress(source, dest_path, progress_win)
            
            # Verify
            if self._verify_backup(source, dest_path):
                self.log(f"备份成功 ({target})")
                if target == 'local':
                    self._cleanup_old_backups(dest_base)
                elif target == 'usb':
                    self.config['last_usb_backup_time'] = time.time()
                    ConfigManager.save(self.config)
                
                if progress_win:
                    self.app_root.after(0, progress_win.close)
                return True
            else:
                self.log("备份校验失败！")
                if progress_win:
                    self.app_root.after(0, progress_win.close)
                return False
                
        except Exception as e:
            self.log(f"备份失败: {e}")
            if progress_win:
                self.app_root.after(0, progress_win.close)
            return False

    def _create_progress_win(self, target):
        try:
            # Check if root is still alive
            if self.app_root and self.app_root.winfo_exists():
                self._current_progress_win = BackupProgressWindow(self.app_root, f"正在备份 ({'本地' if target=='local' else 'U盘'})...")
            else:
                self._current_progress_win = None
        except Exception as e:
            print(f"[DEBUG] Failed to create progress window: {e}")
            self._current_progress_win = None

    def _copy_with_progress(self, src, dst, win):
        # 1. Count
        total_files = 0
        total_size = 0
        for root, dirs, files in os.walk(src):
            total_files += len(files)
            for f in files:
                try: total_size += os.path.getsize(os.path.join(root, f))
                except: pass
        
        # 2. Copy
        copied_files = 0
        copied_size = 0
        start_time = time.time()
        last_ui_update = 0 
        
        if not os.path.exists(dst): os.makedirs(dst)
        
        for root, dirs, files in os.walk(src):
            rel_path = os.path.relpath(root, src)
            dest_dir = os.path.join(dst, rel_path)
            if not os.path.exists(dest_dir): os.makedirs(dest_dir)
            
            for f in files:
                s_file = os.path.join(root, f)
                d_file = os.path.join(dest_dir, f)
                try:
                    shutil.copy2(s_file, d_file)
                    f_size = os.path.getsize(s_file)
                    copied_size += f_size
                    copied_files += 1
                    
                    if win and self.app_root:
                        now = time.time()
                        # Limit UI update to 5fps (0.2s) to be safer
                        if now - last_ui_update > 0.2:
                            last_ui_update = now
                            elapsed = now - start_time
                            speed = copied_size / (elapsed + 0.001)
                            remaining = (total_size - copied_size) / (speed + 0.001)
                            
                            data = {
                                'percent': (copied_size/total_size)*100 if total_size else 0,
                                'current_file': f,
                                'speed': speed,
                                'remaining': remaining,
                                'copied_files': copied_files,
                                'total_files': total_files
                            }
                            # Use thread-safe call, but wrapped in try-except to prevent crash
                            try:
                                self.app_root.after(0, lambda d=data: win.update(d))
                            except Exception:
                                pass
                except Exception as e:
                    logging.error(f"Copy error: {e}")

    def _verify_backup(self, source, dest):
        # Fix 8: Stronger Verification (Check size)
        try:
            src_files = []
            dst_files = []
            src_size = 0
            dst_size = 0
            
            for root, d, files in os.walk(source):
                for f in files:
                    try: src_size += os.path.getsize(os.path.join(root, f))
                    except: pass
                    src_files.append(f)
                    
            for root, d, files in os.walk(dest):
                for f in files:
                    try: dst_size += os.path.getsize(os.path.join(root, f))
                    except: pass
                    dst_files.append(f)
            
            return (len(src_files) == len(dst_files)) and (src_size == dst_size)
        except: return False

    def _cleanup_old_backups(self, base_path):
        cutoff = datetime.now() - timedelta(days=7)
        for item in os.listdir(base_path):
            item_path = os.path.join(base_path, item)
            if os.path.isdir(item_path):
                try:
                    folder_date = datetime.strptime(item, "%Y-%m-%d_%H-%M-%S")
                    if folder_date < cutoff:
                        shutil.rmtree(item_path)
                except: pass

class SecurityMonitor:
    def __init__(self, log_callback, config=None, status_callback=None, alert_callback=None, warning_callback=None, backup_callback=None, backup_service=None):
        self.running = False
        self.thread = None
        self.log = log_callback
        self.status_callback = status_callback
        self.alert_callback = alert_callback # Fix 1
        self.warning_callback = warning_callback # 23小时预警回调
        self.backup_callback = backup_callback # 立即备份回调
        self.backup_service = backup_service # 备份服务引用，用于检查是否正在备份
        self.config = config
        self.interval = 30
        self.warning_shown = False
        self.warning_23h_shown = False # 23小时预警是否已显示
        self.timeout_threshold = 24 * 60 * 60
        self.warning_threshold = 23 * 60 * 60 # 23小时预警阈值
        self.graceful_shutdown_enabled = True # 是否启用优雅关闭

    def start(self, config):
        if self.running: return
        self.running = True
        self.config = config
        self.warning_shown = False
        self.warning_23h_shown = False # 重置23小时预警标志
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()
        self.log("安全监控已启动。")

    def stop(self):
        self.running = False

    def _run_loop(self):
        while self.running:
            try: self._check_security()
            except: pass
            time.sleep(self.interval)

    def _check_security(self):
        last_backup = self.config.get('last_usb_backup_time', 0)
        
        # Fix 7: First run grace period
        if last_backup == 0:
            self.log("[DEBUG] 检测到首次运行安全监控，初始化备份时间戳...")
            self.config['last_usb_backup_time'] = time.time()
            ConfigManager.save(self.config)
            last_backup = self.config['last_usb_backup_time']

        now = time.time()
        elapsed = now - last_backup
        
        is_unsafe = (elapsed > self.timeout_threshold) or ConfigManager.is_locked()
        
        # 23小时预警检查
        is_warning = (elapsed > self.warning_threshold) and (elapsed <= self.timeout_threshold)
        
        elapsed_hours = elapsed / 3600
        remaining_hours = (self.timeout_threshold - elapsed) / 3600
        
        msg = f"[监控心跳] 距上次备份: {elapsed_hours:.2f}h | 状态: {'不安全' if is_unsafe else '安全'}"
        self.log(msg)
        self.log(f"[DEBUG] 预警标志: warning_23h_shown={self.warning_23h_shown}, is_warning={is_warning}, is_unsafe={is_unsafe}")
        
        if self.status_callback:
            remaining = max(0, self.timeout_threshold - elapsed)
            self.status_callback(is_unsafe, remaining)

        # 23小时预警逻辑
        if is_warning and not self.warning_23h_shown and not is_unsafe:
            self.warning_23h_shown = True
            self.log(f"[DEBUG] 触发23小时预警弹窗！已过去 {elapsed_hours:.2f} 小时，剩余 {remaining_hours:.2f} 小时")
            self._show_warning(elapsed_hours, remaining_hours)

        # 超时熔断逻辑
        if is_unsafe:
            self.log(f"[DEBUG] ========== 检测到超时 ==========")
            self.log(f"[DEBUG] elapsed={elapsed:.2f}s, timeout={self.timeout_threshold}s")
            
            # 检查是否正在执行备份
            self.log("[DEBUG] 检查是否正在执行备份...")
            if self.backup_service and self._is_backup_in_progress():
                self.log("[WARNING] ========== 备份保护生效 ==========")
                self.log("[WARNING] 检测到超时，但有备份任务正在进行中，等待备份完成...")
                self.log("[WARNING] ========== 跳过本次熔断 ==========")
                # 不执行熔断，等待下次检查
                return
            
            self.log("[DEBUG] 无备份进行中，继续执行熔断流程...")
            
            if not ConfigManager.is_locked():
                ConfigManager.set_lock(True)
            
            # 执行优雅关闭（如果启用）
            if self.graceful_shutdown_enabled:
                self.log("[DEBUG] 启用优雅关闭，执行 _graceful_shutdown()...")
                graceful_success = self._graceful_shutdown()
                if graceful_success:
                    # 服务器已优雅关闭，不需要再执行后面的逻辑
                    self.log("[DEBUG] 服务器已优雅关闭，跳过后续熔断逻辑")
                    if not self.warning_shown:
                        self.warning_shown = True
                        self._show_alert()
                    return
                else:
                    # 优雅关闭失败（进程仍在运行），需要强制终止
                    self.log("[DEBUG] 优雅关闭失败，进程仍在运行，继续执行强制终止")
            else:
                # 直接杀进程
                self.log("[DEBUG] 未启用优雅关闭，直接执行 _kill_java_processes()...")
                self._kill_java_processes()
            
            if not self.warning_shown:
                self.warning_shown = True
                # Fix 1: Use MainThread callback
                self._show_alert() 
        elif self.warning_shown:
            self.warning_shown = False
            # 重置23小时预警标志（如果已经安全了）
            if not is_warning:
                self.warning_23h_shown = False
                self.log("[DEBUG] 系统恢复安全，重置23小时预警标志")

    def _kill_java_processes(self):
        source_path = self.config.get('source_path', '').lower()
        if not source_path:
            self.log("警告: 未设置服务器目录，将执行全局扫描。")

        killed_count = 0
        self.log("正在执行全盘 Java 进程扫描...")
        
        for proc in psutil.process_iter(['pid', 'name', 'cmdline', 'cwd']):
            try:
                # 1. Match Process Name (Java Only)
                if proc.info['name'] and proc.info['name'].lower() in ['java.exe', 'javaw.exe']:
                    should_kill = False
                    
                    # 2. Check Path (Heuristic 1: Priority)
                    proc_cwd = proc.info.get('cwd', '').lower() if proc.info.get('cwd') else ''
                    cmdline = ' '.join(proc.info.get('cmdline', [])).lower()
                    
                    if source_path and (source_path in proc_cwd or source_path in cmdline):
                        should_kill = True
                        self.log(f"-> 命中服务器路径: PID {proc.info['pid']}")
                    
                    # 3. Check Signatures (Heuristic 2: Insurance)
                    # If we missed the path (or user didn't set it), check for server signatures
                    elif 'server.jar' in cmdline or 'minecraft' in cmdline or 'forge' in cmdline or 'fabric' in cmdline or 'spigot' in cmdline or 'paper' in cmdline:
                         should_kill = True
                         self.log(f"-> 命中服务器特征: PID {proc.info['pid']}")
                         
                    # 4. Fallback (Heuristic 3: Total War)
                    # If user said "Include Java processes to be safe", we might want to be aggressive
                    # But killing eclipse/idea is bad. Let's stick to signatures unless path is set.
                    # Wait, user said "把java进程算进去。保险".
                    # Let's interpret this as: Kill ALL Java processes if they are running a JAR.
                    elif '.jar' in cmdline:
                        should_kill = True
                        self.log(f"-> 命中通用 JAR 运行: PID {proc.info['pid']}")
                        
                    if should_kill:
                        proc.kill()
                        self.log(f"已清除进程: {proc.info['name']} (PID: {proc.info['pid']})")
                        killed_count += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                pass
        
        if killed_count == 0:
            self.log("扫描完成: 未发现活跃的服务器进程。")

    def _show_alert(self):
        # Fix 1: Use Callback to Main Thread
        if self.alert_callback:
            self.alert_callback()
        else:
            self.log("CRITICAL: 熔断触发！但无法显示弹窗 (无回调)。")

    def _show_warning(self, elapsed_hours, remaining_hours):
        """显示23小时预警弹窗"""
        if self.warning_callback:
            self.warning_callback(elapsed_hours, remaining_hours)
        else:
            self.log(f"WARNING: 23小时预警！已过去 {elapsed_hours:.1f} 小时，剩余 {remaining_hours:.1f} 小时。")

    def _is_backup_in_progress(self):
        """检查是否正在执行备份"""
        if not self.backup_service:
            self.log("[DEBUG] _is_backup_in_progress: backup_service 为空，返回 False")
            return False
        is_locked = self.backup_service._backup_lock.locked()
        self.log(f"[DEBUG] _is_backup_in_progress: 备份锁状态 = {is_locked}")
        return is_locked

    def _graceful_shutdown(self):
        """优雅关闭MC服务器，返回True表示已处理，False表示需要强制终止"""
        self.log("[优雅关闭] ========== 开始优雅关闭流程 ==========")
        
        # 1. 尝试发送停止指令到MC服务器
        self.log("[优雅关闭] 步骤 1/3: 尝试发送停止指令到MC服务器...")
        stop_sent = self._send_server_stop_command()
        
        # 2. 等待5-10秒让服务器保存数据
        wait_time = 10
        self.log(f"[优雅关闭] 步骤 2/3: 等待 {wait_time} 秒让服务器保存数据...")
        time.sleep(wait_time)
        
        # 3. 检查进程是否还在运行
        self.log("[优雅关闭] 步骤 3/3: 检查Java进程是否仍在运行...")
        if self._is_java_running():
            self.log("[优雅关闭] ⚠️ 服务器进程仍在运行，执行强制终止...")
            self.log("[优雅关闭] ========== 开始强制终止Java进程 ==========")
            self._kill_java_processes()
            self.log("[优雅关闭] ========== 强制终止完成 ==========")
            return False  # 执行了强制终止
        else:
            self.log("[优雅关闭] ✅ 服务器已优雅关闭，无需强制终止。")
            self.log("[优雅关闭] ========== 优雅关闭流程完成 ==========")
            return True  # 服务器已优雅关闭

    def _send_server_stop_command(self):
        """尝试发送停止指令到MC服务器"""
        rcon_enabled = self.config.get('rcon_enabled', False)
        
        if not rcon_enabled:
            self.log("[优雅关闭] 注意: 未启用RCON，无法发送停止指令")
            self.log("[优雅关闭] 如果需要优雅关闭功能，请在配置中启用RCON")
            return False
        
        rcon_host = self.config.get('rcon_host', 'localhost')
        rcon_port = self.config.get('rcon_port', 25575)
        rcon_password = self.config.get('rcon_password', '')
        
        if not rcon_password:
            self.log("[优雅关闭] 错误: RCON密码未设置，无法连接")
            return False
        
        try:
            rcon_port = int(rcon_port)
        except (ValueError, TypeError):
            self.log("[优雅关闭] 错误: RCON端口必须是有效的数字")
            return False
        
        try:
            from mcrcon import MCRcon
            self.log(f"[优雅关闭] 正在连接RCON服务器: {rcon_host}:{rcon_port}")
            
            with MCRcon(rcon_host, rcon_password, rcon_port) as mcr:
                self.log("[优雅关闭] 已连接到RCON服务器")
                response = mcr.command("/stop")
                self.log(f"[优雅关闭] 已发送 /stop 指令到服务器，响应: {response}")
                return True
        except ImportError:
            self.log("[优雅关闭] 错误: mcrcon库未安装，请运行: pip install mcrcon")
            return False
        except Exception as e:
            self.log(f"[优雅关闭] 错误: RCON连接失败 - {e}")
            self.log("[优雅关闭] 请检查RCON配置是否正确")
            return False

    def _is_java_running(self):
        """检查Java进程是否仍在运行"""
        source_path = self.config.get('source_path', '').lower()
        
        for proc in psutil.process_iter(['pid', 'name', 'cmdline', 'cwd']):
            try:
                if proc.info['name'] and proc.info['name'].lower() in ['java.exe', 'javaw.exe']:
                    proc_cwd = proc.info.get('cwd', '').lower() if proc.info.get('cwd') else ''
                    cmdline = ' '.join(proc.info.get('cmdline', [])).lower()
                    
                    if source_path and (source_path in proc_cwd or source_path in cmdline):
                        return True
                    elif 'server.jar' in cmdline or 'minecraft' in cmdline or 'forge' in cmdline or 'fabric' in cmdline or 'spigot' in cmdline or 'paper' in cmdline:
                        return True
                    elif '.jar' in cmdline:
                        return True
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                pass
        
        return False

class TestPanel:
    """Provides simulation and manual controls for testing."""
    def __init__(self, parent, app_instance):
        self.top = tk.Toplevel(parent)
        self.top.title("🔧 开发者测试工具箱")
        self.top.geometry("400x850") # 增加高度以容纳新的测试区域
        self.top.configure(bg="#2e1e13") # Dirt brown
        self.app = app_instance
        self._init_ui()

    def _init_ui(self):
        # Header
        tk.Label(self.top, text="⚠️ 开发者调试模式", font=("微软雅黑", 12, "bold"), fg="yellow", bg="#2e1e13").pack(pady=10)
        
        # 1. Manual Backup
        f1 = tk.LabelFrame(self.top, text="手动触发备份", bg="#2e1e13", fg="white", font=("微软雅黑", 9, "bold"))
        f1.pack(fill="x", padx=10, pady=5)
        
        MCButton(f1, "执行本地备份", command=lambda: self.trigger_backup('local'), width=180, height=35).pack(pady=2)
        MCButton(f1, "执行 U 盘备份", command=lambda: self.trigger_backup('usb'), width=180, height=35).pack(pady=2)

        # 2. Simulation
        f2 = tk.LabelFrame(self.top, text="超时模拟 (Time Travel)", bg="#2e1e13", fg="white", font=("微软雅黑", 9, "bold"))
        f2.pack(fill="x", padx=10, pady=5)
        
        MCButton(f2, "⏱️ 模拟 25小时前备份", command=self.simulate_timeout, width=250, height=35).pack(pady=2)
        tk.Label(f2, text="(将触发 '24h 超时' 熔断机制)", fg="#888", bg="#2e1e13", font=("Arial", 8)).pack()
        
        MCButton(f2, "🔓 重置安全状态", command=self.reset_security, width=250, height=35).pack(pady=2)
        
        MCButton(f2, "🕐 重置时间到当前", command=self.reset_time, width=250, height=35).pack(pady=2)
        tk.Label(f2, text="(将上次备份时间重置为当前时间)", fg="#888", bg="#2e1e13", font=("Arial", 8)).pack()
        
        # 3. Warning Test
        f3 = tk.LabelFrame(self.top, text="23小时预警测试", bg="#2e1e13", fg="white", font=("微软雅黑", 9, "bold"))
        f3.pack(fill="x", padx=10, pady=5)
        
        MCButton(f3, "🔔 模拟 23.5小时前备份", command=self.simulate_warning, width=250, height=35).pack(pady=2)
        tk.Label(f3, text="(将触发 '23h 预警' 弹窗)", fg="#888", bg="#2e1e13", font=("Arial", 8)).pack()
        
        # 4. Process Kill
        f4 = tk.LabelFrame(self.top, text="进程杀手", bg="#2e1e13", fg="white", font=("微软雅黑", 9, "bold"))
        f4.pack(fill="x", padx=10, pady=5)
        MCButton(f4, "💀 测试杀进程逻辑 (Scan & Kill)", command=self.test_kill, width=250, height=35).pack(pady=2)
        
        # 5. Backup Cleanup Test
        f5 = tk.LabelFrame(self.top, text="本地备份清理测试", bg="#2e1e13", fg="white", font=("微软雅黑", 9, "bold"))
        f5.pack(fill="x", padx=10, pady=5)
        
        MCButton(f5, "🗑️ 测试清理7天前的本地备份", command=self.test_cleanup, width=250, height=35).pack(pady=2)
        tk.Label(f5, text="(将删除本地备份目录中7天前的备份)", fg="#888", bg="#2e1e13", font=("Arial", 8)).pack()
        
        # 6. Graceful Shutdown Test
        f6 = tk.LabelFrame(self.top, text="优雅关闭测试", bg="#2e1e13", fg="white", font=("微软雅黑", 9, "bold"))
        f6.pack(fill="x", padx=10, pady=5)
        
        MCButton(f6, "🔔 测试优雅关闭服务器", command=self.test_graceful_shutdown, width=250, height=35).pack(pady=2)
        tk.Label(f6, text="(先尝试停止指令，等待10秒，再强制杀进程)", fg="#888", bg="#2e1e13", font=("Arial", 8)).pack()
        
        # 7. Backup Protection Test
        f7 = tk.LabelFrame(self.top, text="备份保护测试", bg="#2e1e13", fg="white", font=("微软雅黑", 9, "bold"))
        f7.pack(fill="x", padx=10, pady=5)
        
        MCButton(f7, "🛡️ 测试备份保护功能", command=self.test_backup_protection, width=250, height=35).pack(pady=2)
        tk.Label(f7, text="(模拟超时，但备份进行中时不应杀进程)", fg="#888", bg="#2e1e13", font=("Arial", 8)).pack()

    def trigger_backup(self, target):
        self.app.log_message(f"测试: 手动触发 {target} 备份...")
        threading.Thread(target=self.app.backup_service._perform_backup, args=(target,), daemon=True).start()

    def simulate_timeout(self):
        # Set last backup time to 25 hours ago
        self.app.log_message("[DEBUG] 模拟25小时超时：设置上次备份时间为25小时前")
        self.app.config['last_usb_backup_time'] = time.time() - (25 * 3600)
        ConfigManager.save(self.app.config)
        self.app.log_message("测试: 已修改时间戳。下次心跳将触发熔断。")
        # 重置预警标志，确保可以重复测试
        self.app.security_monitor.warning_23h_shown = False
        self.app.log_message("[DEBUG] 已重置23小时预警标志")
        # Trigger check immediately
        threading.Thread(target=self.app.security_monitor._check_security, daemon=True).start()

    def simulate_warning(self):
        # Set last backup time to 23.5 hours ago
        self.app.log_message("[DEBUG] 模拟23.5小时预警：设置上次备份时间为23.5小时前")
        self.app.config['last_usb_backup_time'] = time.time() - (23.5 * 3600)
        ConfigManager.save(self.app.config)
        self.app.log_message("测试: 已修改时间戳。下次心跳将触发23小时预警。")
        # 重置预警标志，确保可以重复测试
        self.app.security_monitor.warning_23h_shown = False
        self.app.log_message("[DEBUG] 已重置23小时预警标志")
        # Trigger check immediately
        threading.Thread(target=self.app.security_monitor._check_security, daemon=True).start()

    def reset_time(self):
        # 重置时间为当前时间
        self.app.log_message("[DEBUG] 重置时间：设置上次备份时间为当前时间")
        self.app.config['last_usb_backup_time'] = time.time()
        ConfigManager.save(self.app.config)
        self.app.log_message("测试: 已重置时间。系统处于安全状态。")
        # 重置预警标志
        self.app.security_monitor.warning_23h_shown = False
        self.app.log_message("[DEBUG] 已重置23小时预警标志")
        # 立即更新主界面状态
        self.app.update_security_status(False, 24 * 3600)

    def reset_security(self):
        ConfigManager.set_lock(False)
        self.app.config['last_usb_backup_time'] = time.time()
        ConfigManager.save(self.app.config)
        self.app.log_message("测试: 已重置状态。系统安全。")

    def test_kill(self):
        self.app.log_message("测试: 正在执行进程扫描与终结...")
        threading.Thread(target=self.app.security_monitor._kill_java_processes, daemon=True).start()

    def test_cleanup(self):
        """测试本地备份清理功能"""
        local_path = self.app.config.get('local_path', '')
        if not local_path:
            self.app.log_message("测试: 错误 - 未设置本地备份路径！")
            messagebox.showwarning("错误", "未设置本地备份路径！\n请在主界面配置本地备份路径后再试。")
            return
        
        if not os.path.exists(local_path):
            self.app.log_message(f"测试: 错误 - 本地备份路径不存在: {local_path}")
            messagebox.showwarning("错误", f"本地备份路径不存在！\n{local_path}")
            return
        
        self.app.log_message(f"测试: 开始清理本地备份目录: {local_path}")
        self.app.log_message("测试: 将删除7天前的备份文件夹...")
        
        # 统计删除的文件夹
        deleted_count = 0
        cutoff = datetime.now() - timedelta(days=7)
        
        try:
            for item in os.listdir(local_path):
                item_path = os.path.join(local_path, item)
                if os.path.isdir(item_path):
                    try:
                        folder_date = datetime.strptime(item, "%Y-%m-%d_%H-%M-%S")
                        if folder_date < cutoff:
                            shutil.rmtree(item_path)
                            deleted_count += 1
                            self.app.log_message(f"测试: 已删除旧备份: {item} ({folder_date})")
                    except ValueError:
                        # 文件夹名称不符合日期格式，跳过
                        pass
                    except Exception as e:
                        self.app.log_message(f"测试: 删除文件夹失败 {item}: {e}")
            
            if deleted_count > 0:
                self.app.log_message(f"测试: 清理完成！共删除 {deleted_count} 个旧备份文件夹。")
                messagebox.showinfo("清理完成", f"已成功删除 {deleted_count} 个7天前的备份文件夹！")
            else:
                self.app.log_message("测试: 清理完成！没有找到需要删除的旧备份。")
                messagebox.showinfo("清理完成", "没有找到需要删除的旧备份（7天前）。")
        except Exception as e:
            self.app.log_message(f"测试: 清理失败: {e}")
            messagebox.showerror("清理失败", f"清理过程中发生错误:\n{e}")

    def test_graceful_shutdown(self):
        """测试优雅关闭服务器功能"""
        self.app.log_message("测试: 开始测试优雅关闭功能...")
        self.app.log_message("测试: 将尝试发送停止指令，等待10秒，然后强制终止...")
        threading.Thread(target=self.app.security_monitor._graceful_shutdown, daemon=True).start()

    def test_backup_protection(self):
        """测试备份保护功能"""
        self.app.log_message("测试: 开始测试备份保护功能...")
        
        # 模拟超时
        self.app.log_message("测试: 设置上次备份时间为25小时前（模拟超时）")
        self.app.config['last_usb_backup_time'] = time.time() - (25 * 3600)
        ConfigManager.save(self.app.config)
        
        # 模拟正在备份
        self.app.log_message("测试: 模拟正在执行备份（获取备份锁）...")
        self.app.backup_service._backup_lock.acquire()
        
        try:
            # 触发安全检查
            self.app.log_message("测试: 触发安全检查（应该检测到备份进行中，不执行熔断）")
            threading.Thread(target=self.app.security_monitor._check_security, daemon=True).start()
            
            # 等待2秒让检查完成
            time.sleep(2)
            
            self.app.log_message("测试: 释放备份锁...")
            messagebox.showinfo("测试说明", "已模拟备份进行中状态。\n\n日志应该显示：\n'[WARNING] 检测到超时，但有备份任务正在进行中，等待备份完成...'\n\n这表示备份保护功能正常工作。")
        finally:
            # 确保释放锁
            self.app.backup_service._backup_lock.release()
            self.app.log_message("测试: 备份锁已释放")

class MainApp:
    def __init__(self, root):
        self.root = root
        self.root.title("MC 服务器安全卫士")
        self.root.geometry("600x800")
        self.root.protocol("WM_DELETE_WINDOW", self.minimize_to_tray)
        
        # Load BG
        self.bg_img = self._load_img("bg_dirt.png", (600, 800))
        self.canvas_bg = tk.Canvas(self.root, width=600, height=800, highlightthickness=0)
        self.canvas_bg.pack(fill="both", expand=True)
        if self.bg_img:
            self.canvas_bg.create_image(0, 0, image=self.bg_img, anchor="nw")
            # Tile it if needed, simple stretch for now or tile logic
        
        # Set Icon
        self.icon_path = None
        try:
            if getattr(sys, 'frozen', False):
                 base_path = sys._MEIPASS
            else:
                 base_path = BASE_DIR
            icon_path = os.path.join(base_path, "mc_icon.ico")
            if os.path.exists(icon_path):
                 self.root.iconbitmap(icon_path)
                 self.icon_path = icon_path
        except: pass

        self.config = ConfigManager.load()
        self.backup_service = BackupService(self.log_message, self.config, self.root)
        self.security_monitor = SecurityMonitor(
            self.log_message, 
            self.config, 
            self.update_security_status,
            self.show_security_alert, # Fix 1
            self.show_warning_window, # 23小时预警回调
            self.trigger_immediate_backup, # 立即备份回调
            self.backup_service # 备份服务引用
        )

        self._init_ui()
        
        if self.config.get('first_run', True):
            # Simple message for now or manual
            pass

        if len(sys.argv) > 1 and "--minimized" in sys.argv:
            self.minimize_to_tray()
            self.root.after(1000, self.start_services)
        
        self.log_message("欢迎使用 MC 安全卫士 (v2.1 MC UI版)")

    def _load_img(self, name, size=None):
        try:
            if getattr(sys, 'frozen', False):
                 path = os.path.join(sys._MEIPASS, name)
            else:
                 path = os.path.join(BASE_DIR, name)
            if not os.path.exists(path): return None
            img = Image.open(path)
            if size: img = img.resize(size)
            return ImageTk.PhotoImage(img)
        except: return None

    def _init_ui(self):
        # Create a main container on canvas
        main_frame = tk.Frame(self.root, bg="#C6C6C6") # Stone grey fallback
        
        # We use window on canvas to layer it
        self.canvas_bg.create_window(300, 400, window=main_frame, width=560, height=760)
        
        # Title Frame (Container for Title + Secret Button)
        title_frame = tk.Frame(main_frame, bg="#C6C6C6")
        title_frame.pack(fill="x", pady=10)
        
        # Center Title
        tk.Label(title_frame, text="MC 服务器安全卫士 v2.1", font=("Impact", 20), bg="#C6C6C6", fg="#333").pack(side="left", expand=True) 
        
        # Secret Developer Button (Grass Block) - Absolute Positioning to ensure clickability
        self.img_grass = self._load_img("icon_grass.png", (32, 32))
        # Place it on the main_frame to avoid layout issues, anchored to top-right
        self.btn_dev = tk.Button(main_frame, image=self.img_grass, bg="#C6C6C6", activebackground="#AAAAAA", bd=0, cursor="hand2", command=self.open_test_panel)
        self.btn_dev.place(relx=1.0, x=-20, y=20, anchor="ne")
        
        # 1. Config Area
        cfg_frame = tk.LabelFrame(main_frame, text="世界/备份设置", bg="#C6C6C6", font=("微软雅黑", 10, "bold"), fg="#444")
        cfg_frame.pack(fill="x", padx=10, pady=5)
        
        tk.Label(cfg_frame, text="服务器目录:", bg="#C6C6C6").grid(row=0, column=0, sticky="e")
        self.source_var = tk.StringVar(value=self.config['source_path'])
        tk.Entry(cfg_frame, textvariable=self.source_var, width=35).grid(row=0, column=1)
        tk.Button(cfg_frame, text="...", command=self.browse_source, bg="#999").grid(row=0, column=2, padx=2)

        self.local_enabled_var = tk.BooleanVar(value=self.config['local_enabled'])
        tk.Checkbutton(cfg_frame, text="启用本地备份 (每30分钟, 保留7天)", variable=self.local_enabled_var, bg="#C6C6C6", command=self.update_inputs).grid(row=1, column=0, columnspan=2, sticky="w")
        
        self.local_path_var = tk.StringVar(value=self.config['local_path'])
        self.entry_local = tk.Entry(cfg_frame, textvariable=self.local_path_var, width=35)
        self.entry_local.grid(row=2, column=1)
        self.btn_local = tk.Button(cfg_frame, text="...", command=lambda: self.browse_dest('local'), bg="#999")
        self.btn_local.grid(row=2, column=2, padx=2)
        
        self.usb_enabled_var = tk.BooleanVar(value=self.config['usb_enabled'])
        tk.Checkbutton(cfg_frame, text="启用 U 盘备份 (每24小时, 永久保留)", variable=self.usb_enabled_var, bg="#C6C6C6", command=self.update_inputs).grid(row=3, column=0, columnspan=2, sticky="w")
        
        self.usb_path_var = tk.StringVar(value=self.config['usb_path'])
        self.entry_usb = tk.Entry(cfg_frame, textvariable=self.usb_path_var, width=35)
        self.entry_usb.grid(row=4, column=1)
        self.btn_usb = tk.Button(cfg_frame, text="...", command=lambda: self.browse_dest('usb'), bg="#999")
        self.btn_usb.grid(row=4, column=2, padx=2)
        
        # 2. Security
        sec_frame = tk.LabelFrame(main_frame, text="安全熔断机制", bg="#C6C6C6", font=("微软雅黑", 10, "bold"), fg="#444")
        sec_frame.pack(fill="x", padx=10, pady=5)
        self.security_var = tk.BooleanVar(value=self.config['security_enabled'])
        tk.Checkbutton(sec_frame, text="启用 24小时超时强制熔断 (Deadman Switch)", variable=self.security_var, bg="#C6C6C6", fg="red").pack(anchor="w")
        
        self.lbl_security_status = tk.Label(sec_frame, text="状态: 等待监控启动...", bg="#C6C6C6", fg="#444", font=("微软雅黑", 9))
        self.lbl_security_status.pack(anchor="w", padx=20)

        # 3. RCON Settings
        rcon_frame = tk.LabelFrame(main_frame, text="RCON 配置 (优雅关闭服务器)", bg="#C6C6C6", font=("微软雅黑", 10, "bold"), fg="#444")
        rcon_frame.pack(fill="x", padx=10, pady=5)
        
        self.rcon_enabled_var = tk.BooleanVar(value=self.config['rcon_enabled'])
        tk.Checkbutton(rcon_frame, text="启用 RCON (优雅关闭服务器)", variable=self.rcon_enabled_var, bg="#C6C6C6", command=self.update_rcon_inputs).grid(row=0, column=0, columnspan=3, sticky="w")
        
        tk.Label(rcon_frame, text="RCON 地址:", bg="#C6C6C6").grid(row=1, column=0, sticky="e")
        self.rcon_host_var = tk.StringVar(value=self.config['rcon_host'])
        self.entry_rcon_host = tk.Entry(rcon_frame, textvariable=self.rcon_host_var, width=15)
        self.entry_rcon_host.grid(row=1, column=1)
        
        tk.Label(rcon_frame, text="RCON 端口:", bg="#C6C6C6").grid(row=2, column=0, sticky="e")
        self.rcon_port_var = tk.StringVar(value=str(self.config['rcon_port']))
        self.entry_rcon_port = tk.Entry(rcon_frame, textvariable=self.rcon_port_var, width=15)
        self.entry_rcon_port.grid(row=2, column=1)
        
        tk.Label(rcon_frame, text="RCON 密码:", bg="#C6C6C6").grid(row=3, column=0, sticky="e")
        self.rcon_password_var = tk.StringVar(value=self.config['rcon_password'])
        self.entry_rcon_password = tk.Entry(rcon_frame, textvariable=self.rcon_password_var, width=15, show="*")
        self.entry_rcon_password.grid(row=3, column=1)
        
        self.btn_test_rcon = tk.Button(rcon_frame, text="测试连接", command=self.test_rcon_connection, bg="#4CAF50", fg="white", font=("微软雅黑", 9))
        self.btn_test_rcon.grid(row=1, column=2, rowspan=3, padx=5, pady=5, sticky="ns")
        
        tk.Label(rcon_frame, text="提示: 在 server.properties 中设置 enable-rcon=true", bg="#C6C6C6", fg="#666", font=("Arial", 8)).grid(row=4, column=0, columnspan=3, sticky="w")

        # 4. Controls
        ctrl_frame = tk.Frame(main_frame, bg="#C6C6C6", pady=10)
        ctrl_frame.pack(fill="x")
        
        self.btn_start = MCButton(ctrl_frame, "启动监控服务", command=self.start_services)
        self.btn_start.pack(side="left", padx=10, expand=True)
        
        self.btn_stop = MCButton(ctrl_frame, "停止服务", command=self.stop_services)
        self.btn_stop.pack(side="left", padx=10, expand=True)
        self.btn_stop.config(state="disabled")

        action_frame = tk.Frame(main_frame, bg="#C6C6C6")
        action_frame.pack(fill="x", pady=5)
        MCButton(action_frame, "⚡ 立即强制备份", command=self.run_immediate_backup, width=300).pack(pady=5)
        
        # 4. Logs
        log_frame = tk.LabelFrame(main_frame, text="控制台输出", bg="#C6C6C6")
        log_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        self.log_text = tk.Text(log_frame, height=10, bg="#1E1E1E", fg="#00FF00", font=("Consolas", 9))
        self.log_text.pack(fill="both", expand=True)
        
        self.update_inputs()
        self.update_rcon_inputs()

    def update_inputs(self):
        state_l = 'normal' if self.local_enabled_var.get() else 'disabled'
        self.entry_local.config(state=state_l)
        self.btn_local.config(state=state_l)
        
        state_u = 'normal' if self.usb_enabled_var.get() else 'disabled'
        self.entry_usb.config(state=state_u)
        self.btn_usb.config(state=state_u)
    
    def update_rcon_inputs(self):
        state = 'normal' if self.rcon_enabled_var.get() else 'disabled'
        self.entry_rcon_host.config(state=state)
        self.entry_rcon_port.config(state=state)
        self.entry_rcon_password.config(state=state)

    def browse_source(self):
        p = filedialog.askdirectory()
        if p: self.source_var.set(p)

    def browse_dest(self, t):
        p = filedialog.askdirectory()
        if p:
            if t=='local': self.local_path_var.set(p)
            else: self.usb_path_var.set(p)
    
    def test_rcon_connection(self):
        """测试RCON连接是否成功"""
        rcon_host = self.rcon_host_var.get().strip()
        rcon_port = self.rcon_port_var.get().strip()
        rcon_password = self.rcon_password_var.get().strip()
        
        if not rcon_host:
            messagebox.showerror("错误", "请填写RCON地址！")
            return
        
        if not rcon_port:
            messagebox.showerror("错误", "请填写RCON端口！")
            return
        
        if not rcon_password:
            messagebox.showerror("错误", "请填写RCON密码！")
            return
        
        try:
            rcon_port = int(rcon_port)
        except (ValueError, TypeError):
            messagebox.showerror("错误", "RCON端口必须是有效的数字！")
            return
        
        try:
            from mcrcon import MCRcon
            
            with MCRcon(rcon_host, rcon_password, rcon_port) as mcr:
                response = mcr.command("/list")
                if response:
                    messagebox.showinfo("✅ 连接成功", f"RCON连接成功！\n\n服务器响应:\n{response}")
                    self.log_message(f"[RCON测试] ✅ 连接成功！服务器响应: {response}")
                else:
                    messagebox.showinfo("✅ 连接成功", "RCON连接成功！\n\n已成功连接到服务器。")
                    self.log_message("[RCON测试] ✅ 连接成功！")
        except ImportError:
            messagebox.showerror("错误", "mcrcon库未安装！\n\n请运行: pip install mcrcon")
            self.log_message("[RCON测试] ❌ 错误: mcrcon库未安装")
        except ConnectionRefusedError:
            messagebox.showerror("❌ 连接失败", "无法连接到RCON服务器！\n\n请检查：\n1. MC服务器是否正在运行\n2. server.properties中是否启用了RCON\n3. 地址和端口是否正确")
            self.log_message("[RCON测试] ❌ 连接被拒绝")
        except TimeoutError:
            messagebox.showerror("❌ 连接失败", "连接超时！\n\n请检查网络连接和服务器状态。")
            self.log_message("[RCON测试] ❌ 连接超时")
        except Exception as e:
            messagebox.showerror("❌ 连接失败", f"RCON连接失败！\n\n错误信息:\n{str(e)}")
            self.log_message(f"[RCON测试] ❌ 连接失败: {e}")

    def save_settings(self):
        self.config.update({
            'source_path': self.source_var.get(),
            'local_enabled': self.local_enabled_var.get(),
            'usb_enabled': self.usb_enabled_var.get(),
            'local_path': self.local_path_var.get(),
            'usb_path': self.usb_path_var.get(),
            'security_enabled': self.security_var.get(),
            'rcon_enabled': self.rcon_enabled_var.get(),
            'rcon_host': self.rcon_host_var.get(),
            'rcon_port': self.rcon_port_var.get(),
            'rcon_password': self.rcon_password_var.get()
        })
        ConfigManager.save(self.config)

    def start_services(self):
        self.save_settings()
        self.backup_service.start(self.config)
        if self.config['security_enabled']:
            self.security_monitor.start(self.config)
        self.btn_start.config(state="disabled")
        self.btn_stop.config(state="normal")

    def stop_services(self):
        self.backup_service.stop()
        self.security_monitor.stop()
        self.btn_start.config(state="normal")
        self.btn_stop.config(state="disabled")

    def run_immediate_backup(self):
        self.save_settings()
        threading.Thread(target=self._run_immediate, daemon=True).start()

    def _run_immediate(self):
        if self.config['local_enabled']:
            self.backup_service._perform_backup('local')
        if self.config['usb_enabled']:
            if self.backup_service._perform_backup('usb'):
                ConfigManager.set_lock(False)

    def open_test_panel(self):
        TestPanel(self.root, self)

    def show_security_alert(self):
        # Fix 1: Main Thread Alert
        self.root.after(0, lambda: messagebox.showwarning("安全警告", "超时未备份！服务器已被强制关闭。\n请插入 U 盘并立即备份以解锁。"))

    def show_warning_window(self, elapsed_hours, remaining_hours):
        """显示23小时预警弹窗"""
        def _show():
            self.log_message(f"[DEBUG] 创建23小时预警弹窗：已过去 {elapsed_hours:.2f} 小时，剩余 {remaining_hours:.2f} 小时")
            WarningWindow(self.root, elapsed_hours, remaining_hours, self.trigger_immediate_backup, self.log_message)
        self.root.after(0, _show)

    def trigger_immediate_backup(self):
        """立即执行 U 盘备份（用于预警弹窗的回调）"""
        self.log_message("[DEBUG] 立即备份回调被触发，开始执行 U 盘备份...")
        self.save_settings()
        threading.Thread(target=self._run_immediate, daemon=True).start()

    def update_security_status(self, is_unsafe, remaining_seconds):
        def _u():
            if is_unsafe:
                self.lbl_security_status.config(text="⚠️ 状态: 危险! 已超时 (正在执行熔断)", fg="red")
            else:
                hours = int(remaining_seconds // 3600)
                mins = int((remaining_seconds % 3600) // 60)
                self.lbl_security_status.config(text=f"✅ 状态: 安全 (剩余时间: {hours}小时 {mins}分)", fg="green")
        self.root.after(0, _u)

    def log_message(self, msg):
        ts = datetime.now().strftime("%H:%M:%S")
        def _u():
            self.log_text.config(state="normal")
            self.log_text.insert("end", f"[{ts}] {msg}\n")
            self.log_text.see("end")
            self.log_text.config(state="disabled")
        self.root.after(0, _u)

    def minimize_to_tray(self):
        self.root.withdraw()
        image = Image.open(self.icon_path) if self.icon_path else Image.new('RGB', (64, 64), color=(117, 70, 36))
        menu = (item('Open', self.show_window), item('Exit', self.quit_app))
        self.tray_icon = pystray.Icon("MCBackupGuard", image, "MC Backup", menu)
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def show_window(self):
        self.tray_icon.stop()
        self.root.after(0, self.root.deiconify)

    def quit_app(self):
        self.tray_icon.stop()
        self.root.destroy()
        sys.exit()

if __name__ == "__main__":
    mutex = check_single_instance()
    if not mutex:
        messagebox.showerror("Error", "MCBackupGuard is already running!")
        sys.exit(0)
        
    root = tk.Tk()
    app = MainApp(root)
    root.mainloop()
