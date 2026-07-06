@echo off
echo ========================================
echo   Minecraft 服务器备份助手
echo   依赖安装程序
echo ========================================
echo.

echo [1/3] 检查 Python 是否已安装...
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未检测到 Python！
    echo 请先安装 Python 3.x: https://www.python.org/downloads/
    pause
    exit /b 1
)
echo [成功] Python 已安装！

echo.
echo [2/3] 安装 Python 依赖包...
pip install psutil
if errorlevel 1 (
    echo [错误] psutil 安装失败！
    pause
    exit /b 1
)
echo [成功] psutil 已安装！

pip install mcrcon
if errorlevel 1 (
    echo [错误] mcrcon 安装失败！
    pause
    exit /b 1
)
echo [成功] mcrcon 已安装！

echo.
echo [3/3] 安装完成！
echo 现在可以双击 mc_backup_guard.py 运行程序了。
echo ========================================
pause
