#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""成本预估：给工具 + 细胞数，输出耗时与内存预估及 80% 区间
用法：
  python3 cost_estimate.py --tool scVI --cells 90000
  python3 cost_estimate.py --all --cells 90000
分级：A 可给区间；C 仅量级；D 数据不足只给历史范围
"""
import os
import json
import argparse
import numpy as np

FE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'model')
M = json.load(open(f'{FE}/cost_model_v3.json'))
WALL = M['models']
RSS = M.get('rss', {})
TABLE = {r['tool']: r for r in M['table']}

# v2 里没有回归的工具（实测点不足），退回历史单点
HIST = {'Seurat_CCA': ('单点实测 19.32 min @ 39,995 细胞（pair10，/usr/bin/time -v）；无回归', 19.32),
        'Seurat_RPCA': ('单点实测 2.69 min @ 39,995 细胞（pair10，仅整合）；批量十对 214.65 min', 2.69)}

HIST_RATE = {}


def est(tool, cells):
    out = {'tool': tool, 'cells': int(cells)}
    if tool in WALL:
        m = WALL[tool]
        lg = m['intercept'] + m['slope'] * np.log10(cells)
        p = 10 ** lg
        q = m['q80_half_log']
        out.update({'wall_min': round(p, 1),
                    'wall_lo80': round(10 ** (lg - q), 1),
                    'wall_hi80': round(10 ** (lg + q), 1),
                    'r2_log': round(m['r2'], 3),
                    'grade': TABLE[tool]['grade']})
    elif tool in HIST_RATE:
        rate, note = HIST_RATE[tool]
        out.update({'wall_min': round(rate * cells, 1), 'note': note, 'grade': 'D'})
    elif tool in HIST:
        note, v = HIST[tool]
        out.update({'wall_min': v, 'note': note, 'grade': 'D'})
    else:
        out.update({'wall_min': None, 'note': '无该工具的历史计时', 'grade': 'D'})

    if tool in RSS:
        r = RSS[tool]
        lg = r['intercept'] + r['slope'] * np.log10(cells)
        out.update({'rss_gb': round(10 ** lg, 2), 'rss_r2_log': round(r.get('r2', 0), 3)})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tool')
    ap.add_argument('--cells', type=float)
    ap.add_argument('--all', action='store_true')
    a = ap.parse_args()
    if not a.cells:
        ap.error('需要 --cells')

    if a.all:
        rows = [est(t, a.cells) for t in ['Harmony', 'Seurat_CCA', 'Seurat_RPCA',
                                          'SAMap', 'SATURN', 'scVI']]
        print(f"细胞数 {int(a.cells):,} 的六工具成本预估")
        print(f"{'工具':<12}{'耗时(min)':>12}{'80%区间':>22}{'内存(GB)':>10}{'等级':>6}")
        for r in rows:
            w = r.get('wall_min')
            lo, hi = r.get('wall_lo80'), r.get('wall_hi80')
            rng = f'{lo}–{hi}' if lo else '—'
            print(f"{r['tool']:<12}{w if w else '—':>12}{rng:>22}{r.get('rss_gb', '—'):>10}{r['grade']:>6}")
        print('\n等级说明：A 有回归可给区间；C 拟合差仅量级；D 数据不足只给历史单点')
        return

    r = est(a.tool, a.cells)
    print(json.dumps(r, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
