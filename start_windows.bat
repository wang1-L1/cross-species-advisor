@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ==================================================
echo   Cross-Species Integration Tool Advisor
echo   跨物种单细胞整合 工具选型
echo ==================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 没有找到 Python。
  echo.
  echo 请先安装 Python 3.10 或更新版本：
  echo   https://www.python.org/downloads/
  echo.
  echo 安装时务必勾选最下面的 "Add Python to PATH"
  echo.
  pause
  exit /b 1
)

echo [1/2] 检查依赖...
python -c "import streamlit" >nul 2>nul
if errorlevel 1 (
  echo 首次运行，正在安装依赖，大约需要 1-3 分钟，请耐心等待...
  echo.
  python -m pip install -r requirements.txt
  if errorlevel 1 (
    echo.
    echo [错误] 依赖安装失败，可能是网络问题。
    echo 请尝试国内镜像：
    echo   python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
    echo.
    pause
    exit /b 1
  )
  echo.
  echo 依赖安装完成。
  echo.
)

echo [2/2] 启动应用中...
echo.
echo 浏览器会自动打开。如果没有，请手动访问：
echo   http://localhost:8501
echo.
echo 注意：这个窗口不能关闭，关闭后应用就停了。
echo 要停止请按 Ctrl+C
echo ==================================================
echo.

python -m streamlit run app.py

echo.
echo 应用已停止。
pause
