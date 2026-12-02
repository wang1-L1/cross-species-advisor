#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""独立性验证：把项目复制到 /tmp/dlf_deploy，在完全不同的路径下跑三个页面。"""
import os
import shutil
import subprocess
import sys

SRC = '/work/user25208-2508/agent_deploy_20261201'
DST = '/tmp/dlf_deploy'

# 1. 复制（排除版本库、缓存、旧版页面备份）
if os.path.exists(DST):
    shutil.rmtree(DST)
shutil.copytree(
    SRC, DST,
    ignore=shutil.ignore_patterns('.git', '__pycache__', '_git_history_backup',
                                  '*.tar.gz', 'benchmark_pack', '*.log')
)
print('copied ->', DST)

# 2. 断掉一切回到原目录的可能：把 sys.path 里跟原路径相关的都清掉，
#    并在子进程里用 cwd=/tmp 运行，确保不是靠 cwd 或残留路径活着
TEST = r'''
import os, sys
os.chdir("/tmp")
APP = "/tmp/dlf_deploy/webapp/app_v4.py"
# 主动清理可能残留的原项目路径
sys.path = [p for p in sys.path if "agent_deploy" not in p and "/dlfkit" not in p]
print("sys.path clean of project paths:", not any("agent_deploy" in p for p in sys.path))

from streamlit.testing.v1 import AppTest

results = {}
for page in ["home", "agent", "pre"]:
    os.environ["DLF_TEST_PAGE"] = page
    at = AppTest.from_file(APP, default_timeout=180)
    if page == "agent":
        at.session_state["agent_text"] = "人 和 七鳃鳗 心脏整合，9万细胞，预算30分钟"
        at.session_state["agent_autorun"] = True
    at.run()
    if at.exception:
        results[page] = ("FAIL", str(at.exception)[:400])
    else:
        results[page] = ("OK", f"df={len(at.dataframe)} metric={len(at.metric)}")

for k, (st, info) in results.items():
    print(f"[{st}] {k}: {info}")

bad = [k for k, (st, _) in results.items() if st == "FAIL"]
print("SUMMARY:", "ALL OK" if not bad else f"FAILED {bad}")
sys.exit(0 if not bad else 1)
'''
open('/tmp/_independent_test.py', 'w').write(TEST)
print('running independent test...')
p = subprocess.run([sys.executable, '/tmp/_independent_test.py'], cwd='/tmp',
                   capture_output=True, text=True, timeout=900)
print('--- stdout ---')
print(p.stdout[-4000:])
if p.stderr.strip():
    print('--- stderr (tail) ---')
    print(p.stderr[-2000:])
print('exit:', p.returncode)
sys.exit(p.returncode)
