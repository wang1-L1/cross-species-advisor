#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成打分 benchmark 产物包：单对表 / 11x7 矩阵 / 预测vs实测明细。全用真实模型输出。"""
import os
import sys
import json
import csv

ROOT = '/work/user25208-2508'
DEPLOY = f'{ROOT}/agent_deploy_20261201'
OUT = f'{DEPLOY}/benchmark_pack'
sys.path.insert(0, f'{DEPLOY}/scripts')
sys.path.insert(0, f'{ROOT}/dlfkit')
os.makedirs(OUT, exist_ok=True)

import benchmark as BM
import feasibility as FEAS

TOOLS = ['Harmony', 'Seurat_CCA', 'Seurat_RPCA', 'scVI', 'scANVI', 'SATURN', 'SAMap']


def rows_of(mya, n_map, cells, budget=None):
    out = BM.score_pair(mya=mya, n_map=n_map, cells=cells, budget=budget)
    return out['rows'].to_dict('records')


def pick_task():
    for pair, v in FEAS.PAIR_SPECIES.items():
        if '心脏' in str(v[3]):
            return pair, v
    k = list(FEAS.PAIR_SPECIES)[-1]
    return k, FEAS.PAIR_SPECIES[k]


task, spec = pick_task()
cells, n_map, budget = 90000, 7000, 30
rows = rows_of(spec[2], n_map, cells, budget)

L = []
L.append('# 打分 Benchmark · 单任务完整输出\n')
L.append(f"**任务**：{spec[3]}　|　**MYA**：{spec[2]} 百万年　|　**细胞**：{cells:,}　|　**同源对**：{n_map:,}　|　**预算**：{budget} min\n")
L.append('**参考分母假设**：映射覆盖率以人约 20,000 个蛋白编码基因为参考上限（可解释近似，非实测）\n')
L.append('| 排名 | 工具 | 预测 y_bal | 95% 区间 | 区间宽度 | 预计耗时 | 成本等级 | 映射覆盖 | 低置信 | 规则排除 |')
L.append('|---|---|---|---|---|---|---|---|---|---|')
for i, r in enumerate(sorted(rows, key=lambda x: -x['预测 y_bal']), 1):
    L.append(
        "| {} | {} | {:.4f} | {:.4f} – {:.4f} | {:.4f} | {:.1f} min | {} | {:.1f}% | {} | {} |".format(
            i, r['tool'], r['预测 y_bal'], r['下界95'], r['上界95'], r['区间宽度'],
            r['预计耗时_min'], r['成本等级'], r.get('映射覆盖率', 0),
            '是' if r['低置信'] else '否', '是' if r['规则排除'] else '否'))

L.append('\n## 预算内推荐\n')
cands = [r for r in rows if not r['规则排除'] and not r['低置信']]
inb = sorted([r for r in cands if r['预计耗时_min'] <= budget], key=lambda x: -x['预测 y_bal'])
if inb:
    b = inb[0]
    L.append("**{}**　预测 {:.4f}　区间 {:.4f}–{:.4f}　耗时 {:.1f} min（{} 级）\n".format(
        b['tool'], b['预测 y_bal'], b['下界95'], b['上界95'], b['预计耗时_min'], b['成本等级']))
    L.append('### 性价比对照（贵多少倍 vs 高多少分）\n')
    L.append('| 对照工具 | 耗时倍数 | 分数差 | 每多花1分钟收益 | 结论 |')
    L.append('|---|---|---|---|---|')
    for r in sorted(cands, key=lambda x: -x['预测 y_bal']):
        if r['tool'] == b['tool']:
            continue
        mult = r['预计耗时_min'] / max(b['预计耗时_min'], 0.1)
        ds = r['预测 y_bal'] - b['预测 y_bal']
        per = ds / max(r['预计耗时_min'] - b['预计耗时_min'], 0.1)
        verdict = '值得' if (ds > 0.05 and not r['低置信']) else ('不划算' if ds <= 0 else '需谨慎')
        L.append("| {} | {:.1f}× | {:+.4f} | {:+.5f} | {} |".format(r['tool'], mult, ds, per, verdict))
else:
    L.append('预算内无满足置信要求的工具。\n')

L.append('\n## 低置信工具（不可当真实排序依据）\n')
low = [r for r in rows if r['低置信']]
if low:
    L.append('| 工具 | 预测值 | R² | 说明 |')
    L.append('|---|---|---|---|')
    for r in low:
        L.append("| {} | {:.4f} | {:.2f} | 预测接近该工具均值，属规则外推 |".format(
            r['tool'], r['预测 y_bal'], r.get('R2', 0) or 0))
else:
    L.append('无。\n')
p1 = f'{OUT}/01_单对完整打分.md'
open(p1, 'w', encoding='utf-8').write('\n'.join(L))

# 02 矩阵
mat = []
for pair, v in FEAS.PAIR_SPECIES.items():
    r = rows_of(v[2], n_map, cells, None)
    d = {'任务': pair, '物种对': v[3], 'MYA': v[2]}
    for t in TOOLS:
        m = [x for x in r if x['tool'] == t]
        d[t] = round(m[0]['预测 y_bal'], 4) if m else ''
    d['低置信工具数'] = sum(1 for x in r if x['低置信'])
    mat.append(d)
p2 = f'{OUT}/02_矩阵_11对7工具.csv'
with open(p2, 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(mat[0].keys()))
    w.writeheader()
    w.writerows(mat)

# 03 明细 预测vs实测
import sqlite3
con = sqlite3.connect(f'{DEPLOY}/dlf.db')
con.row_factory = sqlite3.Row
detail = []
cur = con.execute("SELECT task_id, my, n_map, cells FROM tasks")
for t in cur.fetchall():
    try:
        pr = BM.score_pair(mya=t['my'], n_map=t['n_map'], cells=t['cells'])['rows']
    except Exception:
        continue
    rr = con.execute("SELECT tool, y_bal FROM runs WHERE task_id=?", (t['task_id'],)).fetchall()
    for row in rr:
        m = pr[pr['tool'] == row['tool']]
        if len(m):
            pred = float(m.iloc[0]['预测 y_bal'])
            detail.append({
                'task_id': t['task_id'], 'tool': row['tool'],
                '实测_y_bal': round(row['y_bal'], 4),
                '预测_y_bal': round(pred, 4),
                '偏差': round(pred - row['y_bal'], 4),
                '低置信': bool(m.iloc[0]['低置信']),
            })
con.close()
p3 = f'{OUT}/03_明细_预测vs实测.csv'
with open(p3, 'w', encoding='utf-8-sig', newline='') as f:
    if detail:
        w = csv.DictWriter(f, fieldnames=list(detail[0].keys()))
        w.writeheader()
        w.writerows(detail)

mae = sum(abs(d['偏差']) for d in detail) / len(detail) if detail else float('nan')
bias = sum(d['偏差'] for d in detail) / len(detail) if detail else float('nan')
print('p1', p1)
print('p2', p2, len(mat))
print('p3', p3, len(detail))
print('MAE %.4f bias %+.4f' % (mae, bias))
print('low conf in single pair: %d / %d' % (len(low), len(rows)))
json.dump({'mae': mae, 'bias': bias, 'n_detail': len(detail),
           'n_low': len(low), 'n_tools': len(rows)},
          open(f'{OUT}/_stats.json', 'w'), ensure_ascii=False, indent=2)
