#!/bin/bash
# Mac / Linux 一键启动
cd "$(dirname "$0")" || exit 1

echo "=================================================="
echo "  Cross-Species Integration Tool Advisor"
echo "  跨物种单细胞整合 工具选型"
echo "=================================================="
echo ""

# 找一个可用的 python
PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1; then
    if "$c" -c "import sys; sys.exit(0 if sys.version_info>=(3,10) else 1)" 2>/dev/null; then
      PY="$c"
      break
    fi
  fi
done

if [ -z "$PY" ]; then
  echo "[错误] 没有找到 Python 3.10 或更新版本。"
  echo ""
  echo "请先安装："
  echo "  Mac:   https://www.python.org/downloads/"
  echo "  或执行: brew install python"
  echo "  Linux: sudo apt install python3 python3-pip"
  echo ""
  read -r -p "按回车键退出..." _
  exit 1
fi

echo "使用 Python: $($PY --version 2>&1)"
echo ""

echo "[1/2] 检查依赖..."
if ! "$PY" -c "import streamlit" >/dev/null 2>&1; then
  echo "首次运行，正在安装依赖，大约需要 1-3 分钟..."
  echo ""
  if ! "$PY" -m pip install -r requirements.txt; then
    echo ""
    echo "[提示] 安装失败，尝试国内镜像重试..."
    if ! "$PY" -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple; then
      echo ""
      echo "[错误] 依赖安装失败，请检查网络。"
      read -r -p "按回车键退出..." _
      exit 1
    fi
  fi
  echo ""
  echo "依赖安装完成。"
  echo ""
fi

echo "[2/2] 启动应用中..."
echo ""
echo "浏览器会自动打开。如果没有，请手动访问："
echo "  http://localhost:8501"
echo ""
echo "注意：这个窗口不能关闭，关闭后应用就停了。"
echo "要停止请按 Ctrl+C"
echo "=================================================="
echo ""

"$PY" -m streamlit run app.py
