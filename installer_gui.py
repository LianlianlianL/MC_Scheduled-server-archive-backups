import os
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import shutil
import winreg
import ctypes
from win32com.client import Dispatch

class InstallerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("MC 服务器安全卫士 - 安装向导")
        self.root.geometry("500x400")
        self.root.resizable(False, False)
        
        # Icon
        try:
             base_path = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
             icon_path = os.path.join(base_path, "mc_icon.ico")
             if os.path.exists(icon_path):
                 self.root.iconbitmap(icon_path)
        except:
            pass

        self.default_path = os.path.join(os.environ['ProgramFiles'], "MCBackupGuard")
        self.install_path = tk.StringVar(value=self.default_path)
        
        self._init_ui()

    def _init_ui(self):
        # Header
        header = tk.Frame(self.root, bg="white", height=80)
        header.pack(fill="x")
        tk.Label(header, text="欢迎使用 MC 服务器安全卫士", font=("微软雅黑", 14, "bold"), bg="white").place(x=20, y=15)
        tk.Label(header, text="本向导将引导您完成软件的安装。", font=("微软雅黑", 9), bg="white").place(x=20, y=50)
        
        # Content
        content = tk.Frame(self.root, padx=20, pady=20)
        content.pack(fill="both", expand=True)
        
        tk.Label(content, text="请选择安装位置:", font=("微软雅黑", 9)).pack(anchor="w")
        
        path_frame = tk.Frame(content)
        path_frame.pack(fill="x", pady=10)
        
        entry = ttk.Entry(path_frame, textvariable=self.install_path)
        entry.pack(side="left", fill="x", expand=True)
        
        ttk.Button(path_frame, text="浏览...", command=self.browse_path).pack(side="right", padx=5)
        
        self.chk_desktop = tk.BooleanVar(value=True)
        ttk.Checkbutton(content, text="创建桌面快捷方式", variable=self.chk_desktop).pack(anchor="w", pady=5)
        
        self.chk_startmenu = tk.BooleanVar(value=True)
        ttk.Checkbutton(content, text="创建开始菜单快捷方式", variable=self.chk_startmenu).pack(anchor="w", pady=5)

        # Footer
        footer = tk.Frame(self.root, height=50)
        footer.pack(fill="x", side="bottom")
        ttk.Separator(footer, orient="horizontal").pack(fill="x")
        
        btn_frame = tk.Frame(footer, padx=10, pady=10)
        btn_frame.pack(fill="x")
        
        ttk.Button(btn_frame, text="安装", command=self.start_install).pack(side="right")
        ttk.Button(btn_frame, text="取消", command=self.root.quit).pack(side="right", padx=10)

    def browse_path(self):
        d = filedialog.askdirectory(initialdir=self.install_path.get())
        if d:
            self.install_path.set(os.path.join(d, "MCBackupGuard"))

    def start_install(self):
        target_dir = self.install_path.get()
        
        try:
            # 1. Create Directory
            if not os.path.exists(target_dir):
                os.makedirs(target_dir)
            
            # 2. Copy Files
            base_path = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
            src_exe = os.path.join(base_path, "MCBackupGuard.exe")
            src_icon = os.path.join(base_path, "mc_icon.ico")
            
            shutil.copy2(src_exe, os.path.join(target_dir, "MCBackupGuard.exe"))
            if os.path.exists(src_icon):
                shutil.copy2(src_icon, os.path.join(target_dir, "mc_icon.ico"))
            
            # 3. Create Uninstaller
            self.create_uninstaller(target_dir)
            
            # 4. Create Shortcuts
            exe_path = os.path.join(target_dir, "MCBackupGuard.exe")
            if self.chk_desktop.get():
                self.create_shortcut("desktop", "MC服务器安全卫士", exe_path)
            
            if self.chk_startmenu.get():
                self.create_shortcut("startmenu", "MC服务器安全卫士", exe_path)
                
            # 5. Register Uninstaller (Simple version)
            # (Optional: Advanced registry manipulation requires admin rights, skipping for simplicity/safety)
            
            messagebox.showinfo("安装完成", "安装成功！\n\n点击确定退出安装向导。")
            self.root.quit()
            
            # Optional: Launch app
            os.startfile(exe_path)
            
        except Exception as e:
            messagebox.showerror("安装失败", f"发生错误: {e}\n\n建议尝试以管理员身份运行此安装程序。")

    def create_shortcut(self, type_, name, target):
        shell = Dispatch('WScript.Shell')
        if type_ == "desktop":
            loc = shell.SpecialFolders("Desktop")
        else:
            loc = shell.SpecialFolders("StartMenu")
            
        shortcut = shell.CreateShortcut(os.path.join(loc, f"{name}.lnk"))
        shortcut.TargetPath = target
        shortcut.WorkingDirectory = os.path.dirname(target)
        shortcut.IconLocation = target
        shortcut.Save()

    def create_uninstaller(self, target_dir):
        # Create a simple batch script for uninstallation
        # It copies itself to temp, deletes the folder, then deletes itself
        content = f"""@echo off
taskkill /F /IM MCBackupGuard.exe >nul 2>&1
timeout /t 2 >nul
echo 正在卸载 MC 服务器安全卫士...
rd /s /q "{target_dir}"
echo 卸载完成。
del "%~f0"
"""
        with open(os.path.join(target_dir, "uninstall.bat"), "w", encoding="gbk") as f:
            f.write(content)
        
        # Create shortcut for uninstaller
        shell = Dispatch('WScript.Shell')
        shortcut = shell.CreateShortcut(os.path.join(target_dir, "卸载程序.lnk"))
        shortcut.TargetPath = os.path.join(target_dir, "uninstall.bat")
        shortcut.IconLocation = "shell32.dll,238" # Recycle bin icon
        shortcut.Save()

if __name__ == "__main__":
    # Check Admin
    try:
        is_admin = ctypes.windll.shell32.IsUserAnAdmin()
    except:
        is_admin = False
        
    if not is_admin:
        # Re-run as admin
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(sys.argv), None, 1)
        sys.exit()

    root = tk.Tk()
    app = InstallerApp(root)
    root.mainloop()
