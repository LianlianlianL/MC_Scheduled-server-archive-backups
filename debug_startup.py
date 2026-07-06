import tkinter as tk
import threading
import time
import os
import shutil
from mc_backup_guard import MainApp, ConfigManager, BackupService

# --- MOCK SETUP ---
# Create a dummy source folder with some files to simulate backup workload
if not os.path.exists("debug_src"):
    os.makedirs("debug_src")
    for i in range(100):
        with open(f"debug_src/file_{i}.txt", "w") as f:
            f.write("test" * 1000)

if not os.path.exists("debug_usb"):
    os.makedirs("debug_usb")

# Override Config to use our dummy folders
ConfigManager.DEFAULT_CONFIG['source_path'] = os.path.abspath("debug_src")
ConfigManager.DEFAULT_CONFIG['usb_path'] = os.path.abspath("debug_usb")
ConfigManager.DEFAULT_CONFIG['usb_enabled'] = True # Force enable to trigger startup backup

def debug_run():
    print("[DEBUG_SCRIPT] Starting Tkinter Root...")
    root = tk.Tk()
    
    print("[DEBUG_SCRIPT] Initializing MainApp...")
    app = MainApp(root)
    
    # Simulate Auto-Start logic (as if started from exe)
    print("[DEBUG_SCRIPT] Simulating Startup Services...")
    app.start_services()
    
    # Check if UI is responsive
    def check_alive():
        print("[DEBUG_SCRIPT] UI Heartbeat: Alive")
        root.after(1000, check_alive)
        
    root.after(1000, check_alive)
    
    print("[DEBUG_SCRIPT] Entering Mainloop...")
    root.mainloop()

if __name__ == "__main__":
    debug_run()
