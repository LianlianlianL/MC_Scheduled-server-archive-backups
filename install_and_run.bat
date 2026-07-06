@echo off
chcp 65001 >nul
echo ========================================================
echo      Minecraft 服务器安全备份助手 - 一键安装脚本
echo ========================================================
echo.
echo [1/3] 正在检查 Python 环境...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo.
    echo [错误] 未检测到 Python！
    echo 请先安装 Python: https://www.python.org/downloads/
    echo 安装时请务必勾选 "Add Python to PATH" (添加到环境变量)
    echo.
    pause
    exit
)
echo Python 已就绪。

echo.
echo [2/3] 正在安装依赖库 (psutil)...
pip install psutil -i https://pypi.tuna.tsinghua.edu.cn/simple
if %errorlevel% neq 0 (
    echo.
    echo [警告] 安装可能失败了，请检查网络连接。
    pause
    exit
)
echo 依赖库安装完成。

echo.
echo [3/3] 准备启动程序...
echo.
echo ========================================================
echo      安装成功！正在为您启动软件...
echo ========================================================
start python mc_backup_guard.py
timeout /t 3 >nul
exit
