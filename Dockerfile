# 不装 Python 也能用：Docker 方式
# 用法：
#   docker build -t advisor .
#   docker run -p 8501:8501 advisor
# 然后浏览器打开 http://localhost:8501

FROM python:3.12-slim

WORKDIR /app

# 先装依赖，利用 Docker 层缓存：代码改动不会触发重装
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# 再拷代码
COPY . .

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')" || exit 1

ENTRYPOINT ["streamlit", "run", "app.py", \
            "--server.port=8501", \
            "--server.address=0.0.0.0", \
            "--server.headless=true"]
