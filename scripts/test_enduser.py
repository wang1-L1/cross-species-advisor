#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""端到端验证：组员下载 zip → 解压 → 一键启动 → 能用。

这是最终验收：换一个完全陌生的目录，只靠 zip 里的东西跑起来。
"""
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import zipfile

ZIP = '/work/user25208-2508/agent_deploy_20261201/cross-species-advisor-v1.0.zip'
DST = '/tmp/enduser_test'
PORT = 8577

if os.path.exists(DST):
    shutil.rmtree(DST)
os.makedirs(DST)
zipfile.ZipFile(ZIP).extractall(DST)
print('① 解压完成，文件数:', len([f for _, _, fs in os.walk(DST) for f in fs]))

# 检查可执行位
cmd = os.path.join(DST, 'start_mac_linux.command')
print('② .command 可执行位:', oct(os.stat(cmd).st_mode & 0o777))

# 体检
r = subprocess.run([sys.executable, 'scripts/zenodo_preflight.py'],
                   cwd=DST, capture_output=True, text=True, timeout=300)
pre_ok = r.returncode == 0
print('③ 完整性体检:', '通过' if pre_ok else '失败')
if not pre_ok:
    print(r.stdout[-1500:])

# 一键启动（换端口避免冲突）
s = socket.socket()
try:
    s.bind(('127.0.0.1', PORT))
    free = True
finally:
    s.close()
print('④ 端口', PORT, '空闲' if free else '被占')

env = dict(os.environ)
# 用 streamlit 参数覆盖端口，模拟用户改端口的情况
proc = subprocess.Popen(
    ['bash', '-c',
     f'"{sys.executable}" -m streamlit run app.py --server.port {PORT} '
     f'--server.headless true'],
    cwd=DST, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    preexec_fn=os.setsid, env=env,
)

ok = False
try:
    for i in range(30):
        time.sleep(2)
        try:
            with urllib.request.urlopen(f'http://localhost:{PORT}/', timeout=5) as resp:
                if resp.status == 200:
                    print(f'⑤ 服务启动成功（{i*2}s），首页 HTTP 200')
                    ok = True
                    break
        except Exception:
            pass
        if proc.poll() is not None:
            print('⑤ 服务提前退出')
            break

    if ok:
        with urllib.request.urlopen(f'http://localhost:{PORT}/_stcore/health', timeout=5) as resp:
            print('⑥ 健康检查:', resp.read().decode().strip()[:20])
finally:
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        proc.wait(timeout=15)
    except Exception:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            pass

print('\n' + '=' * 56)
if pre_ok and ok:
    print('最终结论：组员拿到这个 zip，解压即可用。')
    print('=' * 56)
    sys.exit(0)
else:
    print('最终结论：还有问题，见上。')
    sys.exit(1)
