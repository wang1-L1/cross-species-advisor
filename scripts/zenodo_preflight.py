#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zenodo 上传前体检。

数据收口之后跑这一遍，全部 PASS 才能打包上传。
检查：必需文件是否齐、有没有误含他人原始数据、有没有超大文件、
      硬编码路径有没有残留、模型能否加载、推理能否复现预期输出。

用法：
    python3 scripts/zenodo_preflight.py
退出码 0 = 可以打包上传；非 0 = 有问题，看输出。
"""
import json
import os
import sys

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJ)
sys.path.insert(0, os.path.join(PROJ, 'dlfkit'))
sys.path.insert(0, os.path.join(PROJ, 'scripts'))
sys.path.insert(0, os.path.join(PROJ, 'agent'))

FAIL = []
WARN = []
PASS = []


def ok(msg):
    PASS.append(msg)


def fail(msg):
    FAIL.append(msg)


def warn(msg):
    WARN.append(msg)


# ---------- 1. 必需文件 ----------
REQUIRED = {
    'README.md': '复现说明',
    'LICENSE': '开源许可',
    'requirements-lock.txt': '锁定依赖',
    'paths.py': '路径解析',
    'data/dlf.db': '数据快照（指标矩阵）',
    'model/dlf_model_final.pkl': '预训练模型',
    'model/dlf_model_final.json': '模型元数据',
    'model/dlf_features.csv': '特征表',
    'model/cost_model_v3.json': '成本模型',
    'model/n_map_map.json': '同源计数表',
    'app.py': '入口',
    'webapp/app_v4.py': '主应用',
}
for rel, desc in REQUIRED.items():
    p = os.path.join(PROJ, rel)
    if os.path.exists(p) and os.path.getsize(p) > 0:
        ok(f'{desc} 存在（{rel}）')
    else:
        fail(f'缺少 {desc}：{rel}')

# ---------- 2. 不能有的东西 ----------
# 他人原始测序数据：绝对不能打包
RAW_EXT = {'.h5ad', '.h5', '.hdf5', '.bam', '.sam', '.fa', '.fasta', '.fastq',
           '.fq', '.gz', '.bz2', '.tar', '.zip', '.loom', '.rds', '.rdata'}
found_raw = []
for root, dirs, files in os.walk(PROJ):
    dirs[:] = [d for d in dirs if d not in ('.git', '__pycache__', 'benchmark_pack')]
    for fn in files:
        ext = os.path.splitext(fn)[1].lower()
        if ext in RAW_EXT:
            p = os.path.join(root, fn)
            found_raw.append((os.path.relpath(p, PROJ), os.path.getsize(p)))
if found_raw:
    for rel, sz in found_raw:
        warn(f'疑似原始/压缩数据，确认是否该排除：{rel} ({sz/1024:.0f} KB)')
else:
    ok('未发现 h5ad/bam/fasta 等他人原始数据')

# ---------- 3. 超大文件 ----------
big = []
for root, dirs, files in os.walk(PROJ):
    dirs[:] = [d for d in dirs if d not in ('.git', '__pycache__')]
    for fn in files:
        p = os.path.join(root, fn)
        try:
            sz = os.path.getsize(p)
        except OSError:
            continue
        if sz > 50 * 1024 * 1024:
            big.append((os.path.relpath(p, PROJ), sz))
if big:
    for rel, sz in big:
        fail(f'超大文件 {sz/1e6:.1f} MB：{rel}（Zenodo 单文件上限 50GB，但会拖慢下载）')
else:
    ok('无超过 50MB 的文件')

# ---------- 4. 硬编码路径 ----------
CORE = ['app.py', 'paths.py', 'webapp/app_v4.py', 'agent/', 'scripts/advisor.py',
        'scripts/db.py', 'scripts/benchmark.py', 'dlfkit/']
hard = []
for rel in CORE:
    p = os.path.join(PROJ, rel)
    targets = []
    if os.path.isdir(p):
        for r, d, fs in os.walk(p):
            d[:] = [x for x in d if x != '__pycache__']
            targets += [os.path.join(r, f) for f in fs if f.endswith('.py')]
    elif os.path.exists(p):
        targets = [p]
    for t in targets:
        try:
            s = open(t, encoding='utf-8').read()
        except Exception:
            continue
        for i, line in enumerate(s.split('\n'), 1):
            if '/work/user25208-2508' in line:
                hard.append(f'{os.path.relpath(t, PROJ)}:{i}')
if hard:
    for h in hard:
        fail(f'核心代码仍有硬编码绝对路径：{h}')
else:
    ok('核心代码无硬编码绝对路径')

# ---------- 5. 模型能加载 ----------
try:
    import joblib
    pkl = os.path.join(PROJ, 'model', 'dlf_model_final.pkl')
    m = joblib.load(pkl)
    ok(f'模型可加载（{type(m).__name__}）')
except Exception as e:
    fail(f'模型加载失败：{type(e).__name__}: {e}')

# ---------- 6. 推理能复现 ----------
try:
    import benchmark as BM
    r = BM.score_pair(mya=563.0, n_map=7000, cells=90000, budget=30)
    rows = r['rows']
    rec = r['recommend']
    n_tools = len(rows)
    if n_tools == 7 and rec:
        ok(f'推理可跑：7 工具打分，推荐 {rec["tool"]} {rec["pred"]:.4f}')
        # 与论文预期值比对（若论文数字变了，这里会提醒）
        EXPECT = {'tool': 'scVI', 'pred_lo': 0.60, 'pred_hi': 0.70}
        if rec['tool'] != EXPECT['tool']:
            warn(f"推荐工具与预期不同：{rec['tool']} vs {EXPECT['tool']}")
        elif not (EXPECT['pred_lo'] <= rec['pred'] <= EXPECT['pred_hi']):
            warn(f"预测分 {rec['pred']:.4f} 超出预期区间 "
                 f"{EXPECT['pred_lo']}–{EXPECT['pred_hi']}")
        else:
            ok('推理结果与论文预期一致')
    else:
        fail(f'推理返回异常：工具数={n_tools}, recommend={rec}')
except Exception as e:
    fail(f'推理失败：{type(e).__name__}: {e}')

# ---------- 7. 智能体可用 ----------
try:
    import intent as AI
    import tools_dlf as AT
    from planner import Planner
    from core import Loop
    p, notes = AI.parse('人 和 七鳃鳗 心脏整合，9万细胞，预算30分钟')
    st = Loop(AT.build_registry(), Planner(), max_steps=12).run(
        goal='preflight', params={**p, 'question': 'preflight'})
    d = st.as_dict()
    if d['steps'] and d['conclusion']:
        ok(f"智能体可跑：{len(d['steps'])} 步，结论非空")
    else:
        fail('智能体跑完但没产出结论')
except Exception as e:
    fail(f'智能体失败：{type(e).__name__}: {e}')

# ---------- 8. 数据规模 ----------
try:
    import sqlite3
    con = sqlite3.connect(os.path.join(PROJ, 'data', 'dlf.db'))
    n_meas = con.execute('select count(*) from measurements where deleted=0').fetchone()[0]
    n_task = con.execute('select count(*) from tasks').fetchone()[0]
    con.close()
    ok(f'数据快照：{n_meas} 条实测 / {n_task} 个任务')
    if n_meas < 100:
        warn(f'实测只有 {n_meas} 条，若数据已收口可忽略；若还在补请等补完再传')
except Exception as e:
    fail(f'数据库读取失败：{e}')

# ---------- 输出 ----------
print('=' * 62)
print('Zenodo 上传前体检')
print('=' * 62)
if PASS:
    print('\n[PASS]')
    for x in PASS:
        print('  ✓', x)
if WARN:
    print('\n[WARN]')
    for x in WARN:
        print('  !', x)
if FAIL:
    print('\n[FAIL]')
    for x in FAIL:
        print('  ✗', x)

print('\n' + '-' * 62)
if FAIL:
    print(f'结论：{len(FAIL)} 项不通过，先修好再打包上传。')
    sys.exit(1)
elif WARN:
    print(f'结论：可以打包，但有 {len(WARN)} 条提醒，逐条确认后上传。')
    sys.exit(0)
else:
    print('结论：全部通过，可以打包上传 Zenodo。')
    sys.exit(0)
