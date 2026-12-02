#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 5 个主文件 + 4 个 dlfkit 模块里的绝对路径改成基于文件位置的动态定位。"""
import io
import os
import re

PROJ = '/work/user25208-2508/agent_deploy_20261201'

# (文件, [(旧, 新), ...])
PLAN = [
    ('agent/intent.py', [
        ("ROOT = '/work/user25208-2508'\nDEPLOY = f'{ROOT}/agent_deploy_20261201'",
         "ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\nDEPLOY = ROOT"),
    ]),
    ('agent/tools_dlf.py', [
        ("ROOT = '/work/user25208-2508'\nDEPLOY = f'{ROOT}/agent_deploy_20261201'",
         "ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\nDEPLOY = ROOT"),
    ]),
    ('scripts/advisor.py', [
        ("ROOT = '/work/user25208-2508'\nFE = f'{ROOT}/final_eval'",
         "ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\nFE = f'{ROOT}/model'"),
    ]),
    ('scripts/db.py', [
        ("BASE = '/work/user25208-2508/agent_deploy_20261201'",
         "BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))"),
    ]),
    ('webapp/app_v4.py', [
        ("ROOT = '/work/user25208-2508'\nDEPLOY = f'{ROOT}/agent_deploy_20261201'\nFE = f'{ROOT}/final_eval'",
         "ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\nDEPLOY = ROOT\nFE = f'{ROOT}/model'"),
    ]),
    ('dlfkit/cost_estimate.py', [
        ("FE = '/work/user25208-2508/final_eval'",
         "FE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'model')"),
    ]),
    ('dlfkit/dlf_predict.py', [
        ("FE = '/work/user25208-2508/final_eval'",
         "FE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'model')"),
    ]),
    ('dlfkit/feasibility.py', [
        ("ROOT = '/work/user25208-2508'",
         "ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))"),
        ("FE = f'{ROOT}/final_eval'", "FE = f'{ROOT}/model'"),
    ]),
    ('dlfkit/select_budget.py', [
        ("sys.path.insert(0, '/work/user25208-2508/dlfkit')",
         "sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))"),
    ]),
]


def has_os_import(src):
    return re.search(r'^\s*import\s+os\b', src, re.M) or re.search(r'^\s*from\s+os\s+import', src, re.M)


def add_os_import(src):
    if has_os_import(src):
        return src
    lines = src.split('\n')
    # 插到第一个顶层 import 之前
    for i, ln in enumerate(lines):
        if re.match(r'^(import|from)\s', ln):
            lines.insert(i, 'import os')
            return '\n'.join(lines)
    # 没有 import，插到 shebang/编码声明之后
    for i, ln in enumerate(lines):
        if not (ln.startswith('#!') or 'coding' in ln or ln.strip() == ''):
            lines.insert(i, 'import os')
            return '\n'.join(lines)
    return 'import os\n' + src


changed, skipped = [], []
for rel, pairs in PLAN:
    path = os.path.join(PROJ, rel)
    if not os.path.exists(path):
        skipped.append((rel, 'no file'))
        continue
    src = open(path, encoding='utf-8').read()
    orig = src
    hit = 0
    for old, new in pairs:
        if old in src:
            src = src.replace(old, new)
            hit += 1
    if hit == 0:
        skipped.append((rel, 'pattern not found'))
        continue
    src = add_os_import(src)
    if src != orig:
        open(path, 'w', encoding='utf-8').write(src)
        changed.append((rel, hit))
    else:
        skipped.append((rel, 'no change'))

print('=== changed ===')
for r, n in changed:
    print(f'  {r}  ({n} pattern)')
print('=== skipped ===')
for r, why in skipped:
    print(f'  {r}  ({why})')

# 复查残留
print('\n=== 残留 /work 绝对路径 ===')
left = 0
for root, dirs, files in os.walk(PROJ):
    dirs[:] = [d for d in dirs if d not in ('__pycache__', '.git')]
    for fn in files:
        if not fn.endswith('.py'):
            continue
        p = os.path.join(root, fn)
        try:
            s = open(p, encoding='utf-8').read()
        except Exception:
            continue
        for i, ln in enumerate(s.split('\n'), 1):
            if '/work/user25208-2508' in ln:
                print(f'  {os.path.relpath(p, PROJ)}:{i}: {ln.strip()[:90]}')
                left += 1
print('残留总数:', left)
