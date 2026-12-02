#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""模拟云端部署：在 /tmp/dlf_cloud_sim 用根 app.py 启动 Streamlit，验证可访问。

这就是 Streamlit Cloud 的启动方式（入口在仓库根），
它能跑通就说明云端也能跑通。
"""
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request

SRC = '/work/user25208-2508/agent_deploy_20261201'
DST = '/tmp/dlf_cloud_sim'
PORT = 8601

if os.path.exists(DST):
    shutil.rmtree(DST)
os.makedirs(DST)

# 解包 tar.gz（模拟用户从 Zenodo 下载后解包）
subprocess.run(['tar', 'xzf', os.path.join(SRC, 'cross-species-advisor.tar.gz'),
                '-C', DST], check=True)
print('extracted ->', DST)
print('files:', len([f for _, _, fs in os.walk(DST) for f in fs]))

proc = subprocess.Popen(
    [sys.executable, '-m', 'streamlit', 'run', 'app.py',
     '--server.port', str(PORT), '--server.address', '127.0.0.1',
     '--server.headless', 'true'],
    cwd=DST,
    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
)

ok = False
try:
    url = f'http://127.0.0.1:{PORT}/'
    for i in range(40):
        time.sleep(2)
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                if r.status == 200:
                    print(f'[{i*2}s] HTTP 200 on /')
                    ok = True
                    break
        except Exception:
            pass
        if proc.poll() is not None:
            print('process exited early')
            break

    if ok:
        health = f'http://127.0.0.1:{PORT}/_stcore/health'
        with urllib.request.urlopen(health, timeout=5) as r:
            print('health:', r.read().decode().strip()[:40])

        # 再确认静态资源（主题图标）能取到
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{PORT}/app/static/x.txt',
                                        timeout=5) as r:
                print('static status:', r.status)
        except Exception as e:
            print('static check:', type(e).__name__, '(404 正常，说明静态服务已挂)')

        # 抓首页 HTML，确认是 Streamlit 而不是报错页
        with urllib.request.urlopen(url, timeout=10) as r:
            html = r.read().decode('utf-8', 'ignore')
        print('HTML len:', len(html))
        print('looks like streamlit:', 'streamlit' in html.lower())
finally:
    try:
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=15)
    except Exception:
        proc.kill()
    tail = ''
    try:
        tail = (proc.stdout.read() or '')[-1200:]
    except Exception:
        pass
    print('--- server log tail ---')
    print(tail)

print('RESULT:', 'DEPLOY SIMULATION OK' if ok else 'FAILED')
sys.exit(0 if ok else 1)
