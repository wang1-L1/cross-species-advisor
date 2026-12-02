#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨物种整合工具评测智能体 · 统一入口（L5 决策层产品化壳）

它不重写算法，只把已经跑通的四个模块编排成「一次调用给完整决策」：
  跑前：规则通道(l5_recommend 的参数) + 模型通道(工具×MYA) + 成本分级 + 预算 Pareto
  跑后：13/11 指标 → DLF Ridge → 预测区间 + 特征贡献 + 偏差复核 + 可靠性标签

用法：
  # 跑前（库内任务，自动读 o2o 与细胞数）
  python3 advisor.py pre --pair pair06 --budget 30
  # 跑前（库里没有的物种对，手动给参数）
  python3 advisor.py pre --mya 800 --o2o 1500 --query "Some_sp" --budget 120
  # 跑前（同物种跨器官，场景 B）
  python3 advisor.py pre --same-species --organ-ref gill --organ-query body
  # 跑后（库内已有指标）
  python3 advisor.py post --task T01 --tool Harmony
  # 跑后（用户自己的 11 指标）
  python3 advisor.py post --json '{"A1_ARI_batch":0.9,...,"mya":83.5,"dim":30}' --tool Harmony

输出：--json 给结构化 JSON（对接用），默认给人读文本。
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FE = f'{ROOT}/model'
sys.path.insert(0, f'{ROOT}/dlfkit')

from cost_estimate import est                      # 成本回归 + A/B/C/D 分级
import dlf_predict as dp                            # L4 跑后模型
import feasibility as feas                          # o2o 计数与库内任务

# ---------------- 跑前通道参数（来自 final_eval/l5_tool_params.json 的线性拟合） ----------------
TOOL_PARAMS = {
    'Seurat_CCA':  {'intercept': 1.0141, 'slope': -0.001070, 'fit_r2': 0.899, 'family': '线性'},
    'Seurat_RPCA': {'intercept': 0.9731, 'slope': -0.001056, 'fit_r2': 0.729, 'family': '线性'},
    'Harmony':     {'intercept': 0.9380, 'slope': -0.001061, 'fit_r2': 0.947, 'family': '线性'},
    'scVI':        {'intercept': 0.9792, 'slope': -0.000581, 'fit_r2': 0.356, 'family': '深度生成'},
    'scANVI':      {'intercept': 0.9329, 'slope':  0.000001, 'fit_r2': 0.000, 'family': '半监督'},
    'SAMap':       {'intercept': 0.8240, 'slope': -0.000217, 'fit_r2': 0.091, 'family': '序列嵌入'},
    'SATURN':      {'intercept': 0.5203, 'slope': -0.000049, 'fit_r2': 0.046, 'family': '序列嵌入'},
}
MATRIX_TOOLS = ['Seurat_CCA', 'Seurat_RPCA', 'Harmony', 'scVI', 'scANVI']
FIT_RANGE = (83.5, 692.2)
LOW_CONF = dp.LOW_CONF

# 库内各任务实测细胞数（来自 select_budget.py，用于成本回归的横轴）
CELLS = {'pair01': 90471, 'pair02': 51572, 'pair03': 39438, 'pair04': 50678,
         'pair05': 80000, 'pair06': 79145, 'pair07': 49158, 'pair08': 72462,
         'pair09': 40291, 'pair10': 39995, 'pair11': 109616}

# 同物种跨器官的实测参考（章鱼鳃心 ↔ 体心），不是推测
CHAP_CROSS_ORGAN = {
    'Seurat_CCA': 0.2686, 'Seurat_RPCA': 0.3138, 'Harmony': 0.2580,
    'scVI': 0.2650, 'scANVI': 0.9065, 'SAMap': 0.26, 'SATURN': 0.26,
}

MODEL_META = json.load(open(f'{FE}/dlf_model_final.json'))
MODEL_VERSION = {
    'version': 'v1.0-final',
    'file': 'final_eval/dlf_model_final.pkl',
    'n_train': MODEL_META['n_train'],
    'n_tasks': MODEL_META['n_tasks'],
    'loto_r2': [c for c in MODEL_META['cv'] if c['model'] == 'Ridge'][0]['R2_LOTO'],
    'groupkfold_r2': [c for c in MODEL_META['cv'] if c['model'] == 'Ridge'][0]['R2_group3'],
}


# ============================ 跑前 ============================
def pre_rank(mya, same_species, organ_ok):
    """模型通道：跨物种用工具×MYA 线性衰减；同物种跨器官用章鱼实测值。"""
    out = []
    if same_species and organ_ok:
        return [{'tool': '无需整合', 'family': '—', 'pred': None,
                 'confidence': '同物种同器官：直接用原始数据做 QC / 聚类，无需跨样本整合',
                 'low_confidence': False}]
    if same_species and not organ_ok:
        for tool, v in CHAP_CROSS_ORGAN.items():
            out.append({'tool': tool, 'family': TOOL_PARAMS[tool]['family'],
                        'pred': round(v, 4),
                        'confidence': '同物种跨器官实测（章鱼鳃心↔体心）',
                        'low_confidence': tool in LOW_CONF})
        return sorted(out, key=lambda x: -x['pred'])
    for tool, p in TOOL_PARAMS.items():
        v = max(0.0, min(1.0, p['intercept'] + p['slope'] * mya))
        extrap = not (FIT_RANGE[0] <= mya <= FIT_RANGE[1])
        if extrap:
            conf = '低（超出训练范围 %.0f–%.0f MYA）' % FIT_RANGE
        elif p['fit_r2'] >= 0.7:
            conf = '中高（该工具衰减线性拟合 R²=%.2f）' % p['fit_r2']
        elif p['fit_r2'] >= 0.3:
            conf = '中（R²=%.2f）' % p['fit_r2']
        else:
            conf = '低（表现与距离基本无关，R²=%.2f，预测≈该工具均值）' % p['fit_r2']
        out.append({'tool': tool, 'family': p['family'], 'pred': round(v, 4),
                    'confidence': conf, 'low_confidence': tool in LOW_CONF})
    return sorted(out, key=lambda x: -x['pred'])


def pre_rules(same_species, organ_ok, n_map, mem_limit, has_labels,
              organ_ref='heart', organ_query='heart'):
    """规则通道：返回 excluded / warnings / notes。"""
    excluded, warnings, notes = [], [], []
    if same_species:
        notes.append('同物种：O2O 命中率天然≈100%，该指标不参与判断，关键看器官一致性。')
    elif n_map is not None and n_map < 2000:
        excluded += MATRIX_TOOLS
        notes.append('O2O 同源基因 %d < 2000：表达矩阵类方法锚点不足，仅保留序列嵌入法。' % n_map)
    if not organ_ok:
        warnings.append({
            'code': 'ORGAN_MISMATCH', 'level': 'red',
            'text': ('器官不一致（%s → %s）：这不是「标签迁移虚高」，而是'
                     '「13 指标正常甚至更高、真实迁移崩塌」。章鱼鳃心↔体心实测：'
                     'Harmony 0.841→0.258、scVI 0.812→0.265、scANVI 0.919→0.907。'
                     '无监督方法不可用，只能用半监督（需目标侧标签）。' % (organ_ref, organ_query))})
        if not has_labels:
            warnings.append({'code': 'NO_TARGET_LABEL', 'level': 'red',
                             'text': '且无目标侧标签，scANVI 也不可用 → 当前组合没有可靠选项。'})
    if not has_labels:
        excluded.append('scANVI')
        notes.append('scANVI 依赖目标物种标签，未提供时不可用。')
    if mem_limit is not None:
        import l5_recommend as l5
        for tool, r in l5.RESOURCE.items():
            if tool in excluded:
                continue
            if r['mem_gb'] > mem_limit:
                excluded.append(tool)
                warnings.append({'code': 'MEM_EXCEEDED', 'level': 'amber',
                                 'text': '%s 需约 %d GB（%s），超上限 %d GB，已排除。'
                                         % (tool, r['mem_gb'], r['mem_status'], mem_limit)})
    return excluded, warnings, notes


def pick_scenario(n_map, same_species, organ_ok, budget):
    if not same_species and n_map is not None and n_map < 2000:
        return 'D'
    if same_species and not organ_ok:
        return 'B'
    if same_species and organ_ok:
        return 'A'
    return 'C'


# ============================ 跑后 ============================
def post_eval(row, model, feats, q80, q95):
    p = dp.predict_one(row, model, feats, q80, q95)
    # 标准化系数（Ridge 在 StandardScaler 之后，系数即标准化系数）
    coef = model.named_steps['ridge'].coef_
    contrib = sorted(
        [{'feature': f, 'coef': round(float(c), 4), 'direction': '+' if c >= 0 else '-'}
         for f, c in zip(feats, coef)],
        key=lambda x: -abs(x['coef']))[:5]

    # 分指标诊断：以库内同指标中位数为参照（客观，不自定阈值）
    df_all = pd.read_csv(dp.FEAT_TABLE)
    diag = {'batch': [], 'bio': [], 'fidelity': []}
    groups = {'batch': [m for m in dp.METRICS if m.startswith('A')],
              'bio': [m for m in dp.METRICS if m.startswith('B')],
              'fidelity': [m for m in dp.METRICS if m.startswith('C')]}
    for g, ms in groups.items():
        for m in ms:
            if m not in row:
                continue
            v = float(row[m])
            med = float(df_all[m].median()) if m in df_all else None
            diag[g].append({'m': m, 'v': round(v, 4),
                            'ref_median': round(med, 4) if med is not None else None,
                            'ok': (v >= med) if med is not None else None})
    return p, contrib, diag


def main():
    ap = argparse.ArgumentParser(description='跨物种整合工具评测智能体（L5）')
    sub = ap.add_subparsers(dest='cmd', required=True)

    p1 = sub.add_parser('pre', help='跑前：条件判定 + 粗排 + 成本 + 预算推荐')
    p1.add_argument('--pair', help='库内任务，如 pair06')
    p1.add_argument('--mya', type=float, help='分化时间（MYA）')
    p1.add_argument('--query', default='unknown')
    p1.add_argument('--ref', default='human')
    p1.add_argument('--same-species', action='store_true')
    p1.add_argument('--organ-ref', default='heart')
    p1.add_argument('--organ-query', default='heart')
    p1.add_argument('--o2o', type=int, help='1:1 同源基因对数')
    p1.add_argument('--cells', type=float, help='细胞数（覆盖库内实测）')
    p1.add_argument('--budget', type=float, help='时间预算（分钟）')
    p1.add_argument('--mem', type=int, help='内存上限 GB')
    p1.add_argument('--has-labels', action='store_true', help='目标物种已有细胞类型标签')
    p1.add_argument('--json', action='store_true')

    p2 = sub.add_parser('post', help='跑后：11 指标精评 + 贡献 + 偏差 + 可靠性')
    p2.add_argument('--task', help='库内任务，如 T01')
    p2.add_argument('--tool', help='工具名，如 Harmony')
    p2.add_argument('--json-in', dest='json_in', help='11 指标 JSON 字符串')
    p2.add_argument('--json', action='store_true')

    a = ap.parse_args()

    # ---------------- pre ----------------
    if a.cmd == 'pre':
        n_map, mya, cells = a.o2o, a.mya, a.cells
        if a.pair:
            sp = feas.PAIR_SPECIES.get(a.pair)
            if not sp:
                print(json.dumps({'error': 'UNKNOWN_PAIR', 'pair': a.pair}, ensure_ascii=False))
                sys.exit(1)
            mya = sp[2] if mya is None else mya
            n_map = feas.mapping_count(a.pair) if n_map is None else n_map
            cells = CELLS.get(a.pair) or cells
        organ_ok = a.organ_ref.strip().lower() == a.organ_query.strip().lower()
        excluded, warnings, notes = pre_rules(a.same_species, organ_ok, n_map, a.mem,
                                              a.has_labels, a.organ_ref, a.organ_query)
        scen = pick_scenario(n_map, a.same_species, organ_ok, a.budget)
        ranks = pre_rank(mya or 0, a.same_species, organ_ok)
        alive = [r for r in ranks if r['tool'] not in excluded]

        # 成本
        cost = []
        for r in alive:
            if r['tool'] == '无需整合':
                cost.append({'tool': '无需整合', 'wall_min': None, 'grade': '-'})
                continue
            c = est('scVI' if r['tool'] == 'scANVI' else r['tool'], cells) if cells else {}
            cost.append({'tool': r['tool'], 'wall_min': c.get('wall_min'),
                         'wall_lo80': c.get('wall_lo80'), 'wall_hi80': c.get('wall_hi80'),
                         'rss_gb': c.get('rss_gb'), 'grade': c.get('grade', '-')})
        cmap = {c['tool']: c for c in cost}

        # 预算内 Pareto 首选
        rec, alts = None, []
        pool = [r for r in alive if r['pred'] is not None and r['tool'] != '无需整合']
        if a.budget is not None:
            pool = [r for r in pool if (cmap.get(r['tool'], {}).get('wall_min') or 0) <= a.budget]
        pool_hi = [r for r in pool if not r['low_confidence']] or pool
        if pool_hi:
            best = max(pool_hi, key=lambda r: r['pred'])
            bw = cmap.get(best['tool'], {}).get('wall_min')
            rec = {'tool': best['tool'], 'pred': best['pred'],
                   'reason': '预算内预测分最高（%.3f）%s' % (
                       best['pred'], '，约 %.1f min' % bw if bw else '')}
            skipped = [r for r in pool if r not in pool_hi]
            if skipped:
                rec['note'] = '更高预测分但低置信未纳入首选：' + '、'.join(
                    '%s(%.3f)' % (r['tool'], r['pred']) for r in skipped)
            others = [r for r in pool_hi if r['tool'] != best['tool']]
            for r in others[:2]:
                ow = cmap.get(r['tool'], {}).get('wall_min')
                alts.append({'tool': r['tool'],
                             'why': '低 %.3f 分%s' % (best['pred'] - r['pred'],
                                                      '，省 %.1f min' % (bw - ow) if (bw and ow) else '')})

        if scen == 'C':
            warnings.append({'code': 'EXTRAPOLATION', 'level': 'amber',
                             'text': '预测为外推值，非实测；差距 <0.16 不构成排序证据，'
                                     '绝对分不可外推到新物种（T12 外部验证 R² 为负）'})

        result = {
            'input': {'pair': a.pair, 'ref': a.ref, 'query': a.query, 'mya': mya,
                      'organ_ref': a.organ_ref, 'organ_query': a.organ_query,
                      'o2o_genes': n_map, 'n_cells': cells,
                      'budget_min': a.budget, 'same_species': a.same_species},
            'feasibility': {'status': ('not_recommended' if scen == 'D' else
                                       'doubtful' if scen == 'B' else 'ok'),
                            'scenario': scen, 'o2o_genes': n_map,
                            'message': {'A': '同物种同器官，走最省算力路径',
                                        'B': '同物种跨器官：指标会虚高、迁移会崩塌',
                                        'C': '跨物种，映射足够，可正常推荐',
                                        'D': '映射不足，不能报分'}[scen]},
            'warnings': warnings, 'notes': notes,
            'excluded': excluded,
            'pre_run_ranking': [{'tool': r['tool'], 'pred': r['pred'],
                                 'confidence': r['confidence'],
                                 'low_confidence': r['low_confidence']} for r in ranks],
            'cost': cost,
            'recommendation': rec or {'tool': None, 'reason': '预算内无可用工具，放宽预算或去掉资源限制'},
            'alternatives': alts,
            'route_advice': ('先补同源映射：取两物种蛋白组 → OrthoFinder 或双向 BLAST + RBH，'
                             '预计 2–6 小时；映射到 ≥2000 基因再进入预测通道。'
                             if scen == 'D' else None),
            'model_version': MODEL_VERSION,
        }
        if a.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return
        print('=' * 76)
        print('跑前判定｜场景 %s｜%s' % (scen, result['feasibility']['message']))
        print('=' * 76)
        if n_map is not None:
            print('同源映射：%s 对 1:1 基因' % format(n_map, ','))
        if mya:
            print('进化距离：%.1f MYA' % mya)
        if cells:
            print('细胞数：%s' % format(int(cells), ','))
        print('\n【规则通道】')
        print('  排除：' + ('、'.join(sorted(set(excluded))) if excluded else '无'))
        for w in warnings:
            print('  [%s] %s' % (w['level'].upper(), w['text']))
        for n in notes:
            print('  · ' + n)
        print('\n【模型通道】跑前粗排（工具 × 进化距离）')
        for i, r in enumerate(ranks, 1):
            ex = '  ← 规则排除' if r['tool'] in excluded else ''
            pv = '%.4f' % r['pred'] if r['pred'] is not None else '   —'
            print('  %d. %-12s %s  %s%s' % (i, r['tool'], pv, r['confidence'], ex))
        print('\n【成本】')
        for c in cost:
            if c['wall_min'] is None:
                print('  %-12s     —            %s' % (c['tool'], c['grade']))
            else:
                print('  %-12s %6.1f min  %s-%s  ~%s GB  %s' % (
                    c['tool'], c['wall_min'], c.get('wall_lo80'), c.get('wall_hi80'),
                    c.get('rss_gb'), c['grade']))
        print('\n【推荐】')
        if rec and rec.get('tool'):
            print('  → %s：%s' % (rec['tool'], rec['reason']))
            for al in alts:
                print('    备选 %s：%s' % (al['tool'], al['why']))
            if rec.get('note'):
                print('    注：' + rec['note'])
        else:
            print('  → ' + (rec['reason'] if rec else '无'))
        if result['route_advice']:
            print('\n【路线】' + result['route_advice'])
        print('\n【必须随结果说明】绝对分不可外推（T12 R² 为负），只承诺排序；'
              '跑前模型外部排序 ρ=0.893。跑完后请用 11 指标做跑后精评。')
        print('模型版本 %s｜%d 条训练数据｜LOTO R²=%.3f' % (
            MODEL_VERSION['version'], MODEL_VERSION['n_train'], MODEL_VERSION['loto_r2']))
        return

    # ---------------- post ----------------
    model, feats, alpha = dp.load()
    q80, q95, nres = dp.residual_halfwidths()
    if a.json_in:
        row = json.loads(a.json_in)
        row.setdefault('tool', a.tool or 'unknown')
        true_y = None
    else:
        if not (a.task and a.tool):
            print(json.dumps({'error': 'NEED_TASK_AND_TOOL'}, ensure_ascii=False))
            sys.exit(1)
        df = pd.read_csv(dp.FEAT_TABLE)
        t = a.task
        if t.lower().startswith('pair'):
            t = 'T%02d' % int(t[4:])
        sub = df[(df['task'] == t) & (df['tool'] == a.tool)]
        if len(sub) == 0:
            print(json.dumps({'error': 'NOT_FOUND', 'task': t, 'tool': a.tool}, ensure_ascii=False))
            sys.exit(1)
        row = sub.iloc[0].to_dict()
        true_y = float(row['y_bal'])

    p, contrib, diag = post_eval(row, model, feats, q80, q95)
    dev = None
    if true_y is not None:
        d = true_y - p['pred']
        flag = 'normal' if abs(d) <= q80 else ('watch' if abs(d) <= q95 else 'alert')
        dev = {'pred': p['pred'], 'actual': round(true_y, 4),
               'delta': round(d, 4), 'flag': flag}
    result = {'post_run': {'tool': row.get('tool'),
                           'pred_y_bal': p['pred'],
                           'interval': {'lo80': round(p['lo80'], 4), 'hi80': round(p['hi80'], 4),
                                        'lo95': round(p['lo95'], 4), 'hi95': round(p['hi95'], 4)},
                           'feature_contrib': contrib,
                           'contrib_source': 'Ridge 标准化系数（模型 %s）；系数值随模型版本变化，引用时必须同版本' % MODEL_VERSION['version'],
                           'metric_diagnosis': diag,
                           'deviation': dev},
              'reliability': 'reliable' if (dev is None or dev['flag'] != 'alert') else 'doubtful',
              'model_version': MODEL_VERSION}
    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    print('=' * 76)
    print('跑后精评｜工具 %s｜模型 %s' % (row.get('tool'), MODEL_VERSION['version']))
    print('=' * 76)
    print('DLF 预测 y_bal：%.4f（80%% 区间 %.4f–%.4f）' % (
        p['pred'], p['lo80'], p['hi80']))
    print('\n【特征贡献】标准化系数 top5')
    for c in contrib:
        print('  %-20s %+0.4f' % (c['feature'], c['coef']))
    print('\n【分指标诊断】参照 = 库内该指标中位数')
    for g, items in diag.items():
        if not items:
            continue
        print('  %s：' % {'batch': '批次消除', 'bio': '生物保守', 'fidelity': '局部保真'}[g])
        for it in items:
            mark = '✓' if it['ok'] else '△'
            print('    %-18s %.4f  (中位 %s) %s' % (
                it['m'], it['v'], it['ref_median'], mark))
    if dev:
        print('\n【偏差复核】预测 %.4f vs 实测 %.4f，偏差 %+0.4f → %s' % (
            dev['pred'], dev['actual'], dev['delta'], dev['flag']))
    print('\n结论：%s' % result['reliability'])


if __name__ == '__main__':
    main()
