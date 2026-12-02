#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""L5 约束选型：在时间预算内挑预测分数最高的整合工具

用法:
  python3 select_budget.py --task pair05 --budget 2
  python3 select_budget.py --task pair11 --budget 0.5
  python3 select_budget.py --task pair05               # 不给预算，只看排名+耗时对照
  python3 select_budget.py --task pair05 --budget 2 --cells 60000

逻辑:
  1) DLF 评分模型给每个工具预测 y_bal 与 80% 区间
  2) 成本模型给每个工具预估耗时；成本没模型的工具标 D 级（不参与硬过滤，只标注）
  3) 按预算过滤，剩余按预测分降序，给推荐

注意: 预算过滤只对成本等级 A/B/C 的工具生效；D 级（CCA/RPCA 目前单点）标
      估算不可靠，默认保留但打星号，可用 --strict 把它们也剔掉。
"""
import os
import sys
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
from dlf_predict import load, predict_one, residual_halfwidths, FEAT_TABLE, LOW_CONF
from cost_estimate import est

CELLS = {'pair01': 90471, 'pair02': 51572, 'pair03': 39438, 'pair04': 50678,
         'pair05': 80000, 'pair06': 79145, 'pair07': 49158, 'pair08': 72462,
         'pair09': 40291, 'pair10': 39995, 'pair11': 109616}
# scANVI 与 scVI 共用同一条训练流程，成本按 scVI 的模型算
COST_ALIAS = {'scANVI': 'scVI'}


def cells_of(task, override=None):
    if override:
        return override
    t = task.lower()
    if t.startswith('t') and t[1:].isdigit():
        t = f'pair{int(t[1:]):02d}'
    return CELLS.get(t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--task', required=True, help='任务名，T01 或 pair01')
    ap.add_argument('--budget', type=float, help='时间预算（小时）')
    ap.add_argument('--cells', type=float, help='覆盖细胞数')
    ap.add_argument('--strict', action='store_true', help='把成本 D 级工具也剔出候选')
    ap.add_argument('--pareto', action='store_true', help='输出 Pareto 前沿（耗时 vs 预测分），不给硬阈值')
    ap.add_argument('--high-only', action='store_true', help='排除低置信度工具（scANVI/SAMap/SATURN）')
    args = ap.parse_args()

    t = args.task
    if t.lower().startswith('pair'):
        t = f'T{int(t[4:]):02d}'
    else:
        t = t.upper()

    df = pd.read_csv(FEAT_TABLE)
    sub = df[df['task'] == t]
    if len(sub) == 0:
        print(f'未找到任务 {args.task}')
        sys.exit(1)

    cells = cells_of(args.task, args.cells)
    model, feats, _ = load()
    q80, q95, nres = residual_halfwidths()

    rows = []
    for _, r in sub.iterrows():
        p = predict_one(r.to_dict(), model, feats, q80, q95)
        tool = r['tool']
        c = est(COST_ALIAS.get(tool, tool), cells) if cells else {}
        wall = c.get('wall_min')
        grade = c.get('grade', '?')
        clip = lambda v: round(min(1.0, max(0.0, v)), 4)
        rows.append({'工具': tool,
                     '预测分': clip(p['pred']),
                     '80%区间': f"{clip(p['lo80'])}–{clip(p['hi80'])}",
                     '耗时(min)': wall if wall is not None else None,
                     '成本等级': grade,
                     '低置信': '是' if tool in LOW_CONF else ''})

    out = pd.DataFrame(rows)

    if args.budget is None and not args.pareto:
        print(f'任务 {t}（{int(cells):,} 细胞）排名与耗时对照' if cells else f'任务 {t} 排名')
        print(out.sort_values('预测分', ascending=False).to_string(index=False))
        print('\n加 --budget <小时> 看预算内的推荐；加 --pareto 看耗时-分数权衡')
        return

    if args.pareto:
        pts = []
        for _, r in out.iterrows():
            if pd.isna(r['耗时(min)']):
                continue
            if args.high_only and r['低置信'] == '是':
                continue
            pts.append({'工具': r['工具'], '耗时': float(r['耗时(min)']),
                        '预测分': r['预测分'], '区间': r['80%区间'],
                        '等级': r['成本等级'], '低置信': r['低置信']})
        front = []
        for a in pts:
            dominated = False
            for b in pts:
                if b is a:
                    continue
                bs, as_ = b['预测分'], a['预测分']
                if b['耗时'] <= a['耗时'] and bs >= as_ and (b['耗时'] < a['耗时'] or bs > as_):
                    dominated = True
                    break
            if not dominated:
                front.append(a)
        front.sort(key=lambda r: r['耗时'])

        print(f'任务 {t}｜{int(cells):,} 细胞｜Pareto 前沿（越往左上越好）')
        print(f"{'方案':<6}{'工具':<12}{'耗时(min)':>10}{'预测分':>10}{'80%区间':>20}{'等级':>6}{'低置信':>8}")
        n = len(front)
        for i, r in enumerate(front):
            if n == 1:
                tag = '唯一'
            elif i == 0:
                tag = '最快'
            elif i == n - 1:
                tag = '最优'
            else:
                tag = f'折中{i}'
            print(f"{tag:<6}{r['工具']:<12}{r['耗时']:>10.1f}{r['预测分']:>10.4f}"
                  f"{r['区间']:>20}{r['等级']:>6}{r['低置信'] or '':>8}")

        if n > 1:
            fast, best = front[0], front[-1]
            dm = best['耗时'] - fast['耗时']
            ds = best['预测分'] - fast['预测分']
            print(f"\n从「{fast['工具']}」换到「{best['工具']}」：多花 {dm:.1f} min 换 {ds:+.4f} 分")
            if dm > 0:
                print(f"边际：每多 10 min 约 +{ds / dm * 10:.4f} 分")
        else:
            print('\n只有一个可行工具（其余成本不可估）')
        return

    budget_min = args.budget * 60
    ok, over, unknown = [], [], []
    for _, r in out.iterrows():
        w, g = r['耗时(min)'], r['成本等级']
        if pd.isna(w):
            unknown.append(r)
        elif g == 'D' and args.strict:
            unknown.append(r)
        elif w <= budget_min:
            ok.append(r)
        else:
            over.append(r)

    def show(title, items, star=''):
        if not items:
            return
        print(f'\n{title}')
        d = pd.DataFrame(items).sort_values('预测分', ascending=False)
        print(d.to_string(index=False))

    print(f'任务 {t}｜预算 {args.budget} 小时（{budget_min:.0f} 分钟）｜细胞数 '
          f'{int(cells):,}' if cells else f'任务 {t}｜预算 {args.budget} 小时')
    show('✅ 预算内候选（按预测分降序）', ok)
    show('⏱ 超预算', over)
    show('❓ 成本不可估（D 级或无成本模型）', unknown)

    if ok:
        high = [r for r in ok if r['低置信'] != '是']
        pool = high if high else ok
        best = max(pool, key=lambda r: r['预测分'])
        print(f"\n→ 推荐：{best['工具']}，预测 {best['预测分']}（区间 {best['80%区间']}），"
              f"约 {best['耗时(min)']} min，成本等级 {best['成本等级']}")
        skipped = [r for r in ok if r['低置信'] == '是' and r['预测分'] > best['预测分']]
        if skipped:
            names = '、'.join(f"{r['工具']}({r['预测分']})" for r in skipped)
            print(f'  注：{names} 预测更高但属低置信度工具，未纳入首选')
    else:
        print('\n→ 预算内没有可估成本的工具。放宽预算或去掉 --strict。')


if __name__ == '__main__':
    main()
