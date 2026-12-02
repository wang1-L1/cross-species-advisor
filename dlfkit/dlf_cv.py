#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DLF 建模验证：留一任务(LOTO) + 按任务分组 CV
用法: python3 dlf_cv.py <features.csv> [目标列，默认 y_bal]
"""
import sys
import warnings
import numpy as np
import pandas as pd
from sklearn.linear_model import RidgeCV, ElasticNetCV
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import LeaveOneGroupOut, GroupKFold
from sklearn.metrics import r2_score, mean_absolute_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer

FEATS = ['A1_ARI_batch', 'A2_ASW_batch', 'A3_iLISI', 'A4_NMI_batch',
         'A6_PCR_batch', 'A7_graph_conn', 'B1_ARI_celltype', 'B2_ASW_celltype',
         'B3_cLISI', 'B4_NMI_celltype', 'C1_N2N_fidelity']
META = ['mya', 'dim', 'n_missing']


def models():
    return {
        'Ridge': Pipeline([('imp', SimpleImputer(strategy='median')),
                           ('sc', StandardScaler()),
                           ('m', RidgeCV(alphas=np.logspace(-3, 3, 13)))]),
        'ElasticNet': Pipeline([('imp', SimpleImputer(strategy='median')),
                                ('sc', StandardScaler()),
                                ('m', ElasticNetCV(l1_ratio=[.1, .5, .9], cv=3, max_iter=5000))]),
        'RF': Pipeline([('imp', SimpleImputer(strategy='median')),
                        ('m', RandomForestRegressor(n_estimators=300, min_samples_leaf=2,
                                                    random_state=0, n_jobs=-1))]),
    }


def cv_eval(X, y, groups, splitter, name):
    out = []
    for mname, model in models().items():
        preds = np.full(len(y), np.nan)
        for tr, te in splitter.split(X, y, groups):
            if len(tr) < 3:
                continue
            m = model.fit(X[tr], y[tr])
            preds[te] = m.predict(X[te])
        ok = ~np.isnan(preds) & ~np.isnan(y)
        if ok.sum() < 3:
            continue
        out.append({'split': name, 'model': mname, 'n': int(ok.sum()),
                    'R2': round(float(r2_score(y[ok], preds[ok])), 3),
                    'MAE': round(float(mean_absolute_error(y[ok], preds[ok])), 3)})
    return out


def main(path, target):
    df = pd.read_csv(path)
    df = df[(df['tool'] != 'UNKNOWN') & (df['task'] != 'UNKNOWN')].copy()
    feat_cols = [c for c in FEATS + META if c in df.columns]
    miss = [c for c in feat_cols if c not in df.columns]
    if miss:
        print(f'[提示] 缺列不参与建模: {miss}')
    df = df[df[target].notna()].reset_index(drop=True)
    print(f'样本 {len(df)} 行，特征 {len(feat_cols)} 个，目标 {target}')
    if len(df) < 8:
        raise SystemExit('样本太少，至少 8 行才能做 LOTO')

    X = df[feat_cols].astype(float).values
    y = df[target].astype(float).values
    groups = df['task'].values

    res = []
    res += cv_eval(X, y, groups, LeaveOneGroupOut(), 'LOTO(按任务)')
    res += cv_eval(X, y, groups, GroupKFold(n_splits=min(3, len(set(groups)))), 'GroupKFold3(按任务)')
    r = pd.DataFrame(res).sort_values(['split', 'R2'], ascending=[True, False])
    print('\n' + r.to_string(index=False))
    out = path.replace('.csv', f'_cv_{target}.csv')
    r.to_csv(out, index=False)
    print(f'\n写出 {out}')

    best = Pipeline([('imp', SimpleImputer(strategy='median')),
                     ('sc', StandardScaler()),
                     ('m', RidgeCV(alphas=np.logspace(-3, 3, 13)))])
    best.fit(X, y)
    coef = pd.Series(best.named_steps['m'].coef_, index=feat_cols).sort_values(key=abs, ascending=False)
    print('\n全量拟合的标准化系数（绝对值排序）:')
    print(coef.round(3).to_string())


if __name__ == '__main__':
    warnings.filterwarnings('ignore')
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else 'y_bal')
