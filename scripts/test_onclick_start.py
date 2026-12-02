#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""实测一键启动脚本：模拟组员解压后双击的场景。"""
import os
import signal
import subprocess
import sys
import time
import urllib.request

DST = '/tmp/teststart'
PORT = 8501

# 先确认端口空闲
import socket
s = socket.socket()
try:
    s.bind(('127.0.0.1', PORT))
    print(f'端口 {PORT} 空闲')
finally:
    s.close()

print('启动命令: bash start_mac_linux.command')
proc = subprocess.Popen(
    ['bash', 'start_mac_linux.command'],
    cwd=DST, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    preexec_fn=os.setsid,
)

ok = False
try:
    for i in range(30):
        time.sleep(2)
        try:
            with urllib.request.urlopen(f'http://localhost:{PORT}/', timeout=5) as r:
                if r.status == 200:
                    print(f'[{i*2}s] 首页 HTTP 200')
                    ok = True
                    break
        except Exception:
            pass
        if proc.poll() is not None:
            print('脚本提前退出')
            break

    if ok:
        for path, label in [('/_stcore/health', '健康检查'),
                            ('/app/static/x.txt', '静态资源')]:
            try:
                with urllib.request.urlopen(f'http://localhost:{PORT}{path}', timeout=5) as r:
                    print(f'{label}: HTTP {r.status}')
            except Exception as e:
                print(f'{label}: {getattr(e, "code", type(e).__name__)}')
finally:
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        proc.wait(timeout=15)
    except Exception:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            pass

    out = ''
    try:
        out = (proc.stdout.read() or '')
    except Exception:
        pass
    print('\n--- 脚本输出（前 1500 字）---')
    print(out[:1500])

print('\nRESULT:', '一键脚本可用' if ok else '失败')
sys.exit(0 if ok else 1)
