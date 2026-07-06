# Minecraft 服务器备份与安全卫士 (MCBackupGuard)

## 项目结构

```
mc_java/
├── mc_backup_guard.py    # 主程序
├── config.json           # 配置文件
├── security.lock         # 安全锁文件
├── mc_guard.log          # 运行日志
└── requirements.txt      # Python 依赖
```

## 核心功能

### 1. 双模备份系统

**本地备份模式**
- 频率：每30分钟自动执行
- 策略：滚动备份，保留最近7天
- 清理：自动删除超过7天的旧备份

**U盘备份模式**
- 频率：每24小时自动执行
- 策略：永久保留，不删除
- 用途：防止勒索病毒、硬盘损坏

### 2. 强制安全熔断机制

**24小时超时封锁**
- 监控上次U盘备份时间戳
- 超过24小时进入不安全状态

**强制进程终结**
- 每30秒扫描全系统
- 发现 java.exe 或 javaw.exe 进程立即强制结束
- 包含补刀逻辑：进程未响应时二次清理

**永久锁定 (Security Lock)**
- 触发违规后生成 security.lock 文件
- 重启软件后立即恢复封锁状态
- 解锁唯一方法：插入U盘并成功执行备份

**启动强制检查**
- 软件启动时立即尝试执行U盘备份
- 失败则无法重置安全计时器

### 3. 23小时预警机制

**预警触发**
- 距离上次U盘备份超过23小时
- 弹出预警弹窗提醒用户

**预警弹窗功能**
- 显示已过去时间和剩余时间
- "确定"按钮：关闭弹窗
- "⚡ 立即备份"按钮：立即执行U盘备份并重置计时器

### 4. 优雅关闭服务器

**功能说明**
- 24小时超时触发杀进程前，先尝试让MC服务器优雅关闭
- 通过RCON发送 `/stop` 指令到MC服务器
- 等待10秒让服务器保存数据
- 检查进程是否还在运行
- 如果还在运行，执行强制终止
- 如果已关闭，跳过强制终止

**RCON配置**
- 配置项：
  - `rcon_enabled`: 是否启用RCON
  - `rcon_host`: RCON服务器地址（默认localhost）
  - `rcon_port`: RCON端口（默认25575）
  - `rcon_password`: RCON密码
- 在MC服务器的 `server.properties` 文件中配置：
  ```properties
  enable-rcon=true
  rcon.port=25575
  rcon.password=你的密码
  ```

**实现位置**
- 类：`SecurityMonitor`
- 方法：`_graceful_shutdown()`, `_send_server_stop_command()`
- 返回值：True表示已优雅关闭，False表示需要强制终止

**代码流程**
```python
def _graceful_shutdown(self):
    # 1. 尝试发送停止指令到MC服务器
    self._send_server_stop_command()
    
    # 2. 等待10秒让服务器保存数据
    time.sleep(10)
    
    # 3. 检查进程是否还在运行
    if self._is_java_running():
        # 进程仍在运行，执行强制终止
        self._kill_java_processes()
        return False
    else:
        # 服务器已优雅关闭
        return True
```

**RCON发送指令**
```python
def _send_server_stop_command(self):
    from mcrcon import MCRcon
    with MCRcon(host, port, password) as mcr:
        response = mcr.command("/stop")
```

**熔断逻辑**
```python
if self.graceful_shutdown_enabled:
    graceful_success = self._graceful_shutdown()
    if graceful_success:
        # 服务器已优雅关闭，跳过后续熔断逻辑
        return
    else:
        # 优雅关闭失败，继续执行强制终止
        pass
```

### 5. 备份保护功能

**功能说明**
- 如果正在执行备份（特别是U盘备份），即使时间到了24小时
- 也要等待备份完成后再执行熔断

**实现位置**
- 类：`SecurityMonitor`
- 方法：`_is_backup_in_progress()`
- 检查方式：检查 `BackupService._backup_lock` 是否锁定

**代码实现**
```python
def _is_backup_in_progress(self):
    if not self.backup_service:
        return False
    return self.backup_service._backup_lock.locked()
```

**熔断逻辑**
```python
if is_unsafe:
    # 检查是否正在执行备份
    if self.backup_service and self._is_backup_in_progress():
        self.log("[WARNING] 检测到超时，但有备份任务正在进行中，等待备份完成...")
        return  # 跳过本次熔断
    
    # 继续执行熔断流程...
```

### 6. 其他功能

**即刻备份**
- 主界面提供按钮，一键手动触发所有启用的备份任务
- 刷新安全计时器

**开机自启**
- 集成Windows注册表管理
- 一键设置开机自动运行

**实时日志**
- 界面下方提供详细运行日志
- 包括心跳检测、文件校验结果、进程清理记录

**开发者工具箱**
- 内置调试面板
- 可模拟"24小时超时"、"模拟杀进程"等场景
- 方便测试验证功能

## 类结构

### MainApp
主应用程序类，负责：
- GUI界面初始化
- 配置管理
- 备份服务启动/停止
- 安全监控启动/停止
- 日志显示

### BackupService
备份服务类，负责：
- 本地备份（每30分钟）
- U盘备份（每24小时）
- 备份进度显示
- 备份校验（文件数量和大小）
- 本地备份清理（7天）

**关键方法**
- `start()` - 启动备份服务
- `stop()` - 停止备份服务
- `_perform_backup_internal()` - 执行备份
- `_verify_backup()` - 校验备份
- `_cleanup_old_backups()` - 清理旧备份

### SecurityMonitor
安全监控类，负责：
- 24小时超时检测
- Java进程扫描与终结
- 23小时预警
- 优雅关闭服务器
- 备份保护

**关键方法**
- `start()` - 启动安全监控
- `stop()` - 停止安全监控
- `_check_security()` - 检查安全状态
- `_kill_java_processes()` - 终止Java进程
- `_graceful_shutdown()` - 优雅关闭服务器
- `_is_backup_in_progress()` - 检查备份状态

### WarningWindow
23小时预警弹窗类，负责：
- 显示预警信息
- 提供按钮让用户选择

**关键方法**
- `__init__()` - 初始化弹窗
- `_init_ui()` - 创建界面
- `close()` - 关闭弹窗
- `immediate_backup()` - 立即执行备份

### TestPanel
开发者测试工具箱，负责：
- 手动触发备份
- 模拟超时场景
- 测试杀进程逻辑
- 测试优雅关闭
- 测试备份保护
- 测试本地备份清理

**关键方法**
- `trigger_backup()` - 手动触发备份
- `simulate_timeout()` - 模拟25小时超时
- `simulate_warning()` - 模拟23.5小时预警
- `reset_time()` - 重置时间到当前
- `test_graceful_shutdown()` - 测试优雅关闭
- `test_backup_protection()` - 测试备份保护
- `test_cleanup()` - 测试备份清理

### ConfigManager
配置管理类，负责：
- 加载配置文件
- 保存配置文件
- 安全锁管理

**关键方法**
- `load()` - 加载配置
- `save()` - 保存配置
- `is_locked()` - 检查是否锁定
- `set_lock()` - 设置锁定状态

## 环境要求

- Windows 操作系统
- Python 3.x

## 安装依赖

```bash
pip install -r requirements.txt
```

主要依赖：
- `psutil` - 进程管理
- `tkinter` - GUI界面（Python内置）

## 运行

```bash
python mc_backup_guard.py
```

## 注意事项

**杀进程风险**
- 开启安全保护后，请务必保证每天至少有一次U盘备份成功
- 否则服务器会被强制关闭，可能导致未保存的地图数据丢失

**U盘连接**
- 请确保U盘路径盘符固定
- 以免备份失败触发封锁

**优雅关闭**
- 当前版本未配置RCON，无法发送真正的停止指令到MC服务器
- 优雅关闭功能会等待10秒后检查进程状态
- 如需真正的优雅关闭，需要配置RCON连接信息
