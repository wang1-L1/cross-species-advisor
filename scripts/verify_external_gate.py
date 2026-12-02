#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""外部验证门槛专项测试

验证四件事：
  1. external_eval 的数值与独立手算一致（ρ=0.3038）
  2. 正常候选（全量 77 行 + 1 条新记录）→ 门槛通过，且 external 段完整
  3. 退化候选（只用 T01/T02 训练）→ 外部 ρ 明显更低 → 门槛拒绝
  4. 外部集/模型缺失时安全降级，不抛异常
"""
import json
import os
import subprocess
import sys

import pandas as pd

FLY = '/work/user25208-2508/agent_deploy_20261201/flywheel'
FE = '/work/user25208-2508/final_eval'
sys.path.insert(0, FLY)

import retrain as R  # noqa: E402

results = []


def check(name, cond, detail=''):
    results.append((name, bool(cond), detail))
    print('%s %s%s' % ('✅' if cond else '❌', name, ('  — ' + detail) if detail else ''))


def run(cmd):
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=FLY)
    return p.returncode, p.stdout, p.stderr


def parse_gate(out):
    """从 retrain 输出里取最后一段完整 JSON。"""
    i = out.find('{\n  "baseline_same_evaluate"')
    if i < 0:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(out[i:])
        return obj
    except Exception:
        return None


print('=' * 72)
print('1) external_eval 数值正确性')
print('=' * 72)
model, feats, _ = R.load_production_model()
ext = R.external_eval(model, feats)
check('外部集可读', ext is not None)
check('行数=147 / 任务数=6', ext['n_rows'] == 147 and ext['n_tasks'] == 6,
      'rows=%s tasks=%s' % (ext['n_rows'], ext['n_tasks']))
check('ρ 均值 = 0.3038（与独立手算一致）', abs(ext['rho_mean'] - 0.3038) < 0.005,
      str(ext['rho_mean']))
check('top-1 = 3/6', ext['top1'] == '3/6', ext['top1'])
check('绝对分 R² 为负（不可外推，符合预期）', ext['r2_abs'] < 0,
      str(ext['r2_abs']))

print()
print('=' * 72)
print('2) 正常候选 → 门槛通过')
print('=' * 72)
rc, out, err = run('python3 retrain.py --force --dry-run')
gate = parse_gate(out)
check('retrain 可执行', rc == 0, err.strip()[:80])
check('输出含 external 段', gate is not None and 'external' in gate)
if gate:
    check('门槛通过', gate['gate']['passed'] is True, str(gate['gate']['reasons']))
    e = gate['external']
    check('记录基线 ρ 与候选 ρ',
          e['baseline']['rho_mean'] is not None and e['candidate']['rho_mean'] is not None,
          '%.4f → %.4f' % (e['baseline']['rho_mean'], e['candidate']['rho_mean']))

print()
print('=' * 72)
print('3) 退化候选（只用 T01/T02 训练）→ 外部 ρ 更低、门槛拒绝')
print('=' * 72)
base = pd.read_csv(os.path.join(FE, 'dlf_features.csv'))
small = base[base['task'].isin(['T01', 'T02'])]
small_path = '/tmp/small_base.csv'
small.to_csv(small_path, index=False)
print('退化训练集：%d 行 / %d 任务' % (len(small), small['task'].nunique()))

from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
sm = make_pipeline(StandardScaler(), Ridge(alpha=R.ALPHA))
sm.fit(small[R.FEATS].values.astype(float), small['y_bal'].values.astype(float))
ext_small = R.external_eval(sm, R.FEATS)
check('退化模型可评估', ext_small is not None)
check('退化候选外部 ρ 低于基线（门槛有判别力）',
      ext_small['rho_mean'] < ext['rho_mean'],
      '%.4f < %.4f' % (ext_small['rho_mean'], ext['rho_mean']))

rc, out, err = run('python3 retrain.py --base %s --force --dry-run' % small_path)
g2 = parse_gate(out)
check('退化候选被拒绝', g2 is not None and g2['gate']['passed'] is False,
      str(g2['gate']['reasons'] if g2 else 'no gate'))
check('拒绝理由可读（含具体指标）',
      g2 is not None and len(g2['gate']['reasons']) > 0,
      '; '.join(g2['gate']['reasons']) if g2 else '')

print()
print('=' * 72)
print('4) 缺失场景安全降级')
print('=' * 72)
check('模型为 None 时返回 None，不抛异常', R.external_eval(None, R.FEATS) is None)
check('外部集不存在时返回 None，不抛异常',
      R.external_eval(model, R.FEATS, path='/tmp/not_exist_t12.csv') is None)

print()
print('=' * 72)
n = sum(1 for _, ok, _ in results if ok)
print('结果：%d/%d 项通过' % (n, len(results)))
print('=' * 72)

# 写报告
OUT = '/work/user25208-2508/agent_deploy_20261201/outputs'
lines = ['# 外部验证门槛专项测试报告', '',
         '日期：2026-12-01　｜　外部集：final_eval/t12_147.csv（147 行 / 6 任务 / 7 工具）', '',
         '| 检查项 | 结果 | 详情 |', '|---|---|---|']
for name, ok, detail in results:
    lines.append('| %s | %s | %s |' % (name, 'PASS' if ok else 'FAIL', detail))
lines += ['', '**合计：%d/%d 通过**' % (n, len(results))]
open(os.path.join(OUT, 'verify_external_gate.md'), 'w').write('\n'.join(lines) + '\n')
print('报告：%s/verify_external_gate.md' % OUT)

sys.exit(0 if n == len(results) else 1)
