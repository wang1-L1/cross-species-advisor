#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打分 benchmark 产物包 —— 按 data/dlf.db 与 benchmark.score_pair 的真实列名生成。"""
import os
import sys
import json
import csv
import sqlite3

ROOT = '/work/user25208-2508'
DEPLOY = f'{ROOT}/agent_deploy_20261201'
OUT = f'{DEPLOY}/benchmark_pack'
DB = f'{DEPLOY}/data/dlf.db'
sys.path.insert(0, f'{DEPLOY}/scripts')
sys.path.insert(0, f'{ROOT}/dlfkit')
os.makedirs(OUT, exist_ok=True)

import benchmark as BM
import feasibility as FEAS

TOOLS = ['Harmony', 'Seurat_CCA', 'Seurat_RPCA', 'scVI', 'scANVI', 'SATURN', 'SAMap']


def run_score(mya, n_map, cells, budget=None):
    o = BM.score_pair(mya=mya, n_map=n_map, cells=cells, budget=budget)
    df = o['rows'].copy()
    df['区间宽度'] = df['上限95'] - df['下限95']
    return df, o


def pick():
    for pair, v in FEAS.PAIR_SPECIES.items():
        if '七鳃鳗' in str(v[3]):
            return pair, v
    k = list(FEAS.PAIR_SPECIES)[-1]
    return k, FEAS.PAIR_SPECIES[k]


task, spec = pick()
CELLS, NMAP, BUDGET = 90000, 7000, 30
df, out = run_score(spec[2], NMAP, CELLS, BUDGET)

L = ['# 打分 Benchmark · 单任务完整输出\n']
L.append(f"**任务**：{spec[3]}　|　**MYA**：{spec[2]} 百万年　|　**细胞**：{CELLS:,}　"
         f"|　**同源基因对**：{NMAP:,}　|　**预算**：{BUDGET} min\n")
L.append(f"**映射覆盖率**：{BM.coverage_pct(NMAP):.1f}%（以人约 {BM.MAP_REF_GENES:,} 个蛋白编码基因为参考上限，"
         "这是可解释近似、不是实测值，论文中须写明）\n")
L.append('## 1. 七工具完整排序\n')
L.append('| 排名 | 工具 | 预测 y_bal | 95% 区间 | 区间宽度 | 预计耗时 | 内存 | 成本等级 | 低置信 | 规则排除 |')
L.append('|---|---|---|---|---|---|---|---|---|---|')
for i, (_, r) in enumerate(df.sort_values('预测 y_bal', ascending=False).iterrows(), 1):
    L.append("| {} | {} | {:.4f} | {:.4f} – {:.4f} | {:.4f} | {:.1f} min | {:.2f} GB | {} | {} | {} |".format(
        i, r['工具'], r['预测 y_bal'], r['下限95'], r['上限95'], r['区间宽度'],
        r['预计耗时(min)'], r['内存(GB)'], r['成本等级'],
        '是' if r['低置信'] else '否', '是' if r['规则排除'] else '否'))

rec = out['recommend']
L.append('\n## 2. 预算内推荐\n')
if rec:
    L.append("**{}**　预测 {:.4f}　95% 区间 {:.4f}–{:.4f}　预计 {:.1f} min（{} 级）\n".format(
        rec['tool'], rec['pred'], rec['lo95'], rec['hi95'], float(rec['wall_min']), rec['grade']))
    base = df[df['工具'] == rec['tool']].iloc[0]
    L.append('### 帕累托前沿：多花的时间，换回多少分\n')
    L.append('| 工具 | 预计耗时 | 预测 y_bal | 相对最快工具多花 | 多得分数 | 每分钟边际收益 | 帕累托最优 |')
    L.append('|---|---|---|---|---|---|---|')
    pool = df[~df['规则排除']].copy()
    base_t = float(pool['预计耗时(min)'].min())
    base_s = float(pool.loc[pool['预计耗时(min)'].idxmin(), '预测 y_bal'])
    for _, r in pool.sort_values('预计耗时(min)').iterrows():
        t = float(r['预计耗时(min)'])
        sc_ = float(r['预测 y_bal'])
        dt = t - base_t
        ds = sc_ - base_s
        per = ds / dt if dt > 0.05 else float('nan')
        # 帕累托：不存在另一工具分数不低于它且耗时不多于它（至少一项严格更优）
        dominated = False
        for _, o in pool.iterrows():
            if o['工具'] == r['工具']:
                continue
            if (float(o['预测 y_bal']) >= sc_ - 1e-9) and (float(o['预计耗时(min)']) <= t + 1e-9) \
               and (float(o['预测 y_bal']) > sc_ + 1e-9 or float(o['预计耗时(min)']) < t - 1e-9):
                dominated = True
                break
        per_s = '—' if per != per else '%+.5f' % per
        nm = r['工具'] + (' ⚠低置信' if r['低置信'] else '')
        L.append("| {} | {:.1f} min | {:.4f} | {:+.1f} min | {:+.4f} | {} | {} |".format(
            nm, t, sc_, dt, ds, per_s, '否' if dominated else '是'))
    L.append('')
    L.append('读法：从最快工具出发沿帕累托前沿走，每多花一分钟买到的分数就是边际收益。'
             '边际收益骤降的那一点，就是性价比拐点。')
else:
    L.append('预算内无满足置信要求的工具。\n')

L.append('\n## 3. 低置信工具：不能当真实排序依据\n')
low = df[df['低置信']]
if len(low):
    L.append('| 工具 | 预测值 | 区间 | 可靠度原文 |')
    L.append('|---|---|---|---|')
    for _, r in low.iterrows():
        L.append("| {} | {:.4f} | {:.4f}–{:.4f} | {} |".format(
            r['工具'], r['预测 y_bal'], r['下限95'], r['上限95'], r['可靠度']))
    L.append('')
    L.append('原因：这几列的模型 R² 很低，预测值接近该工具的训练均值，属于规则外推而非真实区分。'
             '界面上必须保留这个标记，否则会让人误以为模型能精确排序七个工具。')
else:
    L.append('无。\n')

L.append('\n## 4. 区间为什么这么宽\n')
L.append(f"本任务 95% 区间半宽 q95 = {out['q95']:.4f}，明显宽于理想值（约 0.06）。"
         "原因是训练集只有 77 条实测、11 个任务，残差标准差大。"
         "这不是 bug，是样本量的直接后果；论文里应把它作为「诚实的不确定性估计」来写，而不是隐藏。")
p1 = f'{OUT}/01_单对完整打分.md'
open(p1, 'w', encoding='utf-8').write('\n'.join(L))

# 02 矩阵
mat = []
for pair, v in FEAS.PAIR_SPECIES.items():
    d, _o = run_score(v[2], NMAP, CELLS, None)
    row = {'任务': pair, '物种对': v[3], 'MYA': v[2]}
    for t in TOOLS:
        m = d[d['工具'] == t]
        row[t] = round(float(m.iloc[0]['预测 y_bal']), 4) if len(m) else ''
    row['低置信工具数'] = int(d['低置信'].sum())
    row['推荐'] = (_o['recommend'] or {}).get('tool', '')
    mat.append(row)
p2 = f'{OUT}/02_矩阵_11对7工具.csv'
with open(p2, 'w', encoding='utf-8-sig', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(mat[0].keys()))
    w.writeheader()
    w.writerows(mat)

# 03 明细
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
tasks = {r['task']: r for r in con.execute('SELECT * FROM tasks')}
meas = list(con.execute('SELECT task, tool, y_bal, mya, cells FROM measurements WHERE deleted=0'))
con.close()

detail = []
for m in meas:
    t = tasks.get(m['task'])
    if not t:
        continue
    try:
        d, _o = run_score(m['mya'] if m['mya'] is not None else t['mya'],
                          None, m['cells'], None)
    except Exception:
        continue
    hit = d[d['工具'] == m['tool']]
    if not len(hit):
        continue
    pred = float(hit.iloc[0]['预测 y_bal'])
    detail.append({
        '任务': m['task'], '工具': m['tool'],
        '实测_y_bal': round(float(m['y_bal']), 4),
        '预测_y_bal': round(pred, 4),
        '偏差': round(pred - float(m['y_bal']), 4),
        '低置信': bool(hit.iloc[0]['低置信']),
    })
p3 = f'{OUT}/03_明细_预测vs实测.csv'
with open(p3, 'w', encoding='utf-8-sig', newline='') as f:
    if detail:
        w = csv.DictWriter(f, fieldnames=list(detail[0].keys()))
        w.writeheader()
        w.writerows(detail)

mae = sum(abs(d['偏差']) for d in detail) / len(detail) if detail else float('nan')
bias = sum(d['偏差'] for d in detail) / len(detail) if detail else float('nan')
hi = [d for d in detail if not d['低置信']]
mae_hi = sum(abs(d['偏差']) for d in hi) / len(hi) if hi else float('nan')

print('p1', p1)
print('p2', p2, len(mat), 'rows')
print('p3', p3, len(detail), 'rows')
print('MAE_all %.4f | bias %+.4f | MAE_highconf %.4f (n=%d)' % (mae, bias, mae_hi, len(hi)))
print('low conf in single pair: %d / %d' % (len(low), len(df)))
json.dump({'mae_all': mae, 'bias': bias, 'mae_highconf': mae_hi,
           'n_detail': len(detail), 'n_highconf': len(hi),
           'n_low_single': int(len(low)), 'n_tools': int(len(df)),
           'q95': out['q95']},
          open(f'{OUT}/_stats.json', 'w'), ensure_ascii=False, indent=2)
print('stats ->', f'{OUT}/_stats.json')
