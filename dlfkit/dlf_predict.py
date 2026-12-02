#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DLF 可调用预测器
用法：
  # 1) 给任务名，输出该任务七工具的预测排名
  python3 dlf_predict.py --task pair01
  # 2) 给指标 JSON，输出单工具预测
  python3 dlf_predict.py --json '{"A1_ARI_batch":0.92,...,"mya":83.5,"dim":30}'
  # 3) 列出可用任务
  python3 dlf_predict.py --list
区间：用 LOTO 残差的经验分位数给出 80% / 95% 半宽，非 in-sample bootstrap。
"""
import os
import re
import sys
import json
import argparse
import numpy as np
import pandas as pd
import joblib

FE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'model')
MODEL_PKL = f'{FE}/dlf_model_final.pkl'
FEAT_TABLE = f'{FE}/dlf_features.csv'
METRICS = ['A1_ARI_batch', 'A2_ASW_batch', 'A3_iLISI', 'A4_NMI_batch',
           'A6_PCR_batch', 'A7_graph_conn',
           'B1_ARI_celltype', 'B2_ASW_celltype', 'B3_cLISI', 'B4_NMI_celltype',
           'C1_N2N_fidelity']

# 工具置信度分级：训练样本量与验证表现决定
LOW_CONF = {'scANVI': '仅 11 格且依赖目标物种标签，真实场景常不可用',
            'SATURN': '序列嵌入族拟合最差，外推 R² 为负',
            'SAMap': '序列嵌入族，外推 R² 约 0'}


def load():
    d = joblib.load(MODEL_PKL)
    return d['model'], d['features'], d.get('alpha')


def residual_halfwidths():
    """用 LOTO 残差算经验区间半宽"""
    df = pd.read_csv(FEAT_TABLE)
    model, feats, _ = load()
    X, y, g = df[feats].values, df['y_bal'].values, df['task'].values
    res = []
    for t in np.unique(g):
        tr = g != t
        te = g == t
        if tr.sum() < 10:
            continue
        from sklearn.linear_model import Ridge
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        m = make_pipeline(StandardScaler(), Ridge(alpha=model.named_steps['ridge'].alpha))
        m.fit(X[tr], y[tr])
        res.extend(y[te] - m.predict(X[te]))
    res = np.abs(np.array(res))
    return float(np.percentile(res, 80)), float(np.percentile(res, 95)), len(res)


def predict_one(row, model, feats, q80, q95):
    x = np.array([[row.get(f, np.nan) for f in feats]], dtype=float)
    if np.isnan(x).any():
        miss = [f for f, v in zip(feats, x[0]) if np.isnan(v)]
        raise ValueError(f'缺少特征: {miss}')
    p = float(np.clip(model.predict(x)[0], 0.0, 1.0))
    return {'pred': round(p, 4),
            'lo80': round(p - q80, 4), 'hi80': round(p + q80, 4),
            'lo95': round(p - q95, 4), 'hi95': round(p + q95, 4)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--task', help='任务名，如 pair01 或 T01')
    ap.add_argument('--json', help='单条指标 JSON 字符串')
    ap.add_argument('--list', action='store_true', help='列出可选任务')
    args = ap.parse_args()

    model, feats, alpha = load()
    q80, q95, nres = residual_halfwidths()

    if args.list:
        df = pd.read_csv(FEAT_TABLE)
        print('可用任务：')
        for t in sorted(df['task'].unique()):
            tools = df[df['task'] == t]['tool'].tolist()
            print(f'  {t}: {len(tools)} 个工具 ({", ".join(tools)})')
        return

    if args.json:
        row = json.loads(args.json)
        r = predict_one(row, model, feats, q80, q95)
        print(json.dumps({'tool': row.get('tool', 'unknown'), **r,
                          'q80_half': round(q80, 4), 'q95_half': round(q95, 4)},
                         ensure_ascii=False, indent=2))
        return

    if args.task:
        df = pd.read_csv(FEAT_TABLE)
        t = args.task
        m = re.match(r'^pair(\d{2})$', t)
        if m:
            t = f'T{m.group(1)}'
        sub = df[df['task'] == t]
        if len(sub) == 0:
            print(f'未找到任务 {args.task}，可用任务用 --list 查看')
            sys.exit(1)
        rows = []
        for _, r in sub.iterrows():
            p = predict_one(r.to_dict(), model, feats, q80, q95)
            rows.append({'tool': r['tool'], 'y_true': round(float(r['y_bal']), 4), **p})
        out = pd.DataFrame(rows).sort_values('pred', ascending=False)
        print(f'任务 {t} 预测排名（模型 alpha={alpha}，区间半宽 80%={q80:.3f} 95%={q95:.3f}，基于 {nres} 个 LOTO 残差）')
        print(out.to_string(index=False))
        low = [r['tool'] for _, r in out.iterrows() if r['tool'] in LOW_CONF]
        if low:
            print('\n低置信度工具：')
            for tl in low:
                print(f'  {tl}: {LOW_CONF[tl]}')
        return

    ap.print_help()


if __name__ == '__main__':
    main()
