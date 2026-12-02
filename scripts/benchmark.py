#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Benchmark 引擎：给定物种对，7 个工具的打分 + 区间 + 成本

对外两个入口：
  score_pair(...)      单个物种对 → 结构化结果（含推荐与警告）
  benchmark_tasks(...) 批量 → 长表 + 透视矩阵（任务 × 工具）

区间来源：残差半宽 q95（来自 dlf_predict.residual_halfwidths），
         pred ± q95 截断到 [0,1]。这是「预测区间」，不是置信区间，措辞要准。
"""
import io

import pandas as pd

import advisor as A
import dlf_predict as dp
import feasibility as feas

TOOLS_ALL = ['Harmony', 'Seurat_CCA', 'Seurat_RPCA', 'scVI', 'scANVI', 'SAMap', 'SATURN']

# 映射覆盖率的参考分母：人约 2 万蛋白编码基因。
# 这是可解释的近似，不是测出来的——论文里必须写明这个假设。
MAP_REF_GENES = 20000


def coverage_pct(n_map):
    """同源 1:1 基因对 → 相对覆盖率（%）。无值时返回 None。"""
    if not n_map:
        return None
    return round(min(1.0, float(n_map) / MAP_REF_GENES) * 100, 1)


def _halfwidth():
    try:
        _, q95, _ = dp.residual_halfwidths()
        return float(q95)
    except Exception:
        return 0.10


def score_pair(mya, same_species=False, organ_ok=True, n_map=None, cells=None,
               budget=None, has_labels=False, mem_gb=None,
               organ_ref='heart', organ_query='heart', task=None):
    """单个物种对的完整打分。

    返回 dict：
      scenario / warnings / notes / rows(DataFrame) / recommend(dict|None)
    """
    excluded, warnings, notes = A.pre_rules(
        same_species, organ_ok, n_map, mem_gb, has_labels, organ_ref, organ_query)
    scen = A.pick_scenario(n_map, same_species, organ_ok, budget)
    ranks = A.pre_rank(float(mya or 0), same_species, organ_ok)
    q95 = _halfwidth()

    rows = []
    for r in ranks:
        tool = r['tool']
        pred = r['pred']
        is_ex = tool in excluded
        # 成本：scANVI 复用 scVI 的成本模型
        cost = {}
        if cells and tool != '无需整合':
            key = 'scVI' if tool == 'scANVI' else tool
            try:
                cost = A.est(key, int(cells)) or {}
            except Exception:
                cost = {}
        lo = max(0.0, pred - q95) if pred is not None else None
        hi = min(1.0, pred + q95) if pred is not None else None
        rows.append({
            '工具': tool,
            '预测 y_bal': None if pred is None else round(pred, 4),
            '下限95': None if lo is None else round(lo, 4),
            '上限95': None if hi is None else round(hi, 4),
            '预计耗时(min)': cost.get('wall_min'),
            '内存(GB)': cost.get('rss_gb'),
            '成本等级': cost.get('grade', '—'),
            '可靠度': r['confidence'],
            '低置信': bool(r['low_confidence']),
            '规则排除': is_ex,
            '排除原因': '规则排除（见上方警告）' if is_ex else '',
        })
    df = pd.DataFrame(rows)

    # 推荐：先剔排除项，再剔无预测，再按预算筛成本，最后优先非低置信
    pool = df[(~df['规则排除']) & df['预测 y_bal'].notna()].copy()
    if budget:
        pool = pool[(pool['预计耗时(min)'].fillna(10 ** 9)) <= float(budget)]
    recommend = None
    # B 场景（同物种跨器官）不给绿灯：指标虚高、真实迁移崩塌，按清单只警告不推荐
    # D 场景（映射不足）不报分
    if len(pool) and scen not in ('D', 'B'):
        hi_pool = pool[~pool['低置信']]
        cand = hi_pool if len(hi_pool) else pool
        best = cand.sort_values('预测 y_bal', ascending=False).iloc[0]
        recommend = {
            'tool': best['工具'],
            'pred': float(best['预测 y_bal']),
            'lo95': float(best['下限95']),
            'hi95': float(best['上限95']),
            'wall_min': best['预计耗时(min)'],
            'grade': best['成本等级'],
            'low_confidence': bool(best['低置信']),
        }

    return {'task': task, 'scenario': scen, 'warnings': warnings, 'notes': notes,
            'rows': df, 'recommend': recommend, 'q95': q95}


def pair_from_task(task, budget=None):
    """从库内任务直接跑：自动补 mya / 映射数 / 细胞数。"""
    sp = feas.PAIR_SPECIES.get(task)
    if not sp:
        return None
    mya = sp[2]
    n_map = feas.mapping_count(task)
    cells = A.CELLS.get(task)
    return score_pair(mya=mya, same_species=False, organ_ok=True, n_map=n_map,
                      cells=cells, budget=budget, task=task)


def benchmark_tasks(tasks=None, budget=None, include_excluded=False):
    """批量：返回 (长表, 透视矩阵)。

    矩阵固定 7 列（含被规则排除的工具，值留空），方便横向对比；
    长表默认剔掉被排除的行。
    """
    tasks = tasks or list(feas.PAIR_SPECIES.keys())
    all_rows = []
    for t in tasks:
        res = pair_from_task(t, budget=budget)
        if not res:
            continue
        d = res['rows'].copy()
        d.insert(0, '任务', t)
        d['场景'] = res['scenario']
        all_rows.append(d)
    if not all_rows:
        return pd.DataFrame(), pd.DataFrame()

    long_all = pd.concat(all_rows, ignore_index=True)
    piv = long_all.pivot_table(index='任务', columns='工具', values='预测 y_bal',
                              aggfunc='first')
    order = [t for t in TOOLS_ALL if t in piv.columns]
    piv = piv[order] if order else piv

    long_df = long_all if include_excluded else long_all[~long_all['规则排除']]
    return long_df.reset_index(drop=True), piv


def _norm_task(t):
    """pair06 / P06 / T06 统一成 T06，便于和数据库里的任务名对齐。"""
    s = str(t or '').strip().upper()
    if s.startswith('PAIR'):
        try:
            return 'T%02d' % int(s[4:])
        except ValueError:
            return s
    return s


def compare_with_actual(long_df, actual_df=None):
    """把预测与库内实测并排，用于 benchmark 表里的「预测 vs 实测」。

    库里任务名是 T01..T11，页面用的是 pair01..pair11，统一归一化后再 join。
    """
    if actual_df is None:
        try:
            import db
            actual_df = db.get_measurements_df()[['task', 'tool', 'y_bal']]
        except Exception:
            return long_df
    act = actual_df.rename(columns={'y_bal': '实测 y_bal'}).copy()
    act['_k'] = act['task'].map(_norm_task)
    act = act[['_k', 'tool', '实测 y_bal']].rename(columns={'tool': '工具'})

    m = long_df.copy()
    m['_k'] = m['任务'].map(_norm_task)
    m = m.merge(act, on=['_k', '工具'], how='left').drop(columns=['_k'])
    m['偏差'] = (m['预测 y_bal'] - m['实测 y_bal']).round(4)
    return m


def to_csv_bytes(df):
    return df.to_csv(index=False).encode('utf-8-sig')


def to_markdown_table(long_df, digits=3):
    """给报告/论文用的 markdown 表。"""
    d = long_df.copy()
    for c in ['预测 y_bal', '实测 y_bal', '偏差', '下限95', '上限95']:
        if c in d.columns:
            d[c] = d[c].apply(lambda v: '—' if pd.isna(v) else f'{v:.{digits}f}')
    cols = [c for c in ['任务', '工具', '预测 y_bal', '下限95', '上限95',
                        '实测 y_bal', '偏差', '成本等级'] if c in d.columns]
    lines = ['| ' + ' | '.join(cols) + ' |',
             '|' + '|'.join(['---'] * len(cols)) + '|']
    for _, r in d[cols].iterrows():
        lines.append('| ' + ' | '.join(str(r[c]) for c in cols) + ' |')
    return '\n'.join(lines)


if __name__ == '__main__':
    res = pair_from_task('pair06')
    print('场景:', res['scenario'], '| q95:', round(res['q95'], 4))
    print(res['rows'][['工具', '预测 y_bal', '下限95', '上限95', '预计耗时(min)', '成本等级']]
          .to_string(index=False))
    print('推荐:', res['recommend'])
    print()
    long_df, piv = benchmark_tasks()
    print('批量: 长表', long_df.shape, '| 矩阵', piv.shape)
    print(piv.round(3).head(6).to_string())
