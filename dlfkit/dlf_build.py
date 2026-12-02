#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DLF 特征矩阵组装：扫描各工具的 13 指标，拼成 (工具 x 任务) 一张表
用法: python3 dlf_build.py <根目录> <输出csv>
"""
import os
import re
import sys
import glob
import json
import numpy as np
import pandas as pd

MYA = {'T01': 83.5, 'T02': 318.8, 'T03': 318.8, 'T04': 352.1, 'T05': 435.1,
       'T06': 562.8, 'T07': 601.0, 'T08': 610.4, 'T09': 692.2,
       'T10': 562.8, 'T11': 562.8}

TOOL_RULES = [
    ('Harmony',     ['harmony']),
    ('Seurat_CCA',  ['cca']),
    ('Seurat_RPCA', ['rpca']),
    ('SATURN',      ['saturn']),
    ('scVI',        ['scvi']),
    ('scANVI',      ['scanvi']),
    ('SAMap',       ['samap']),
]
TOOL_FAMILY = {'Harmony': 'linear', 'Seurat_CCA': 'linear', 'Seurat_RPCA': 'linear',
               'SATURN': 'protein', 'SAMap': 'protein',
               'scVI': 'deep', 'scANVI': 'deep'}
METRIC_COLS = ['A1_ARI_batch', 'A2_ASW_batch', 'A3_iLISI', 'A4_NMI_batch',
               'A5_kBET', 'A6_PCR_batch', 'A7_graph_conn',
               'B1_ARI_celltype', 'B2_ASW_celltype', 'B3_cLISI',
               'B4_NMI_celltype', 'B5_HVG_conserv', 'C1_N2N_fidelity']


def guess_tool(path):
    low = path.lower()
    # scanvi 必须先于 scvi 判断，否则 scvi 会误吃 scanvi
    for name, keys in [('scANVI', ['scanvi']), ('scVI', ['scvi'])] + TOOL_RULES:
        if any(k in low for k in keys):
            return name
    return 'UNKNOWN'


def guess_task(path):
    m = re.search(r'(T\d{2}(?:-\d+sp)?)', path, re.I)
    if m:
        return m.group(1).upper()
    m = re.search(r'pair(\d{2})', path, re.I)
    if m:
        return 'T' + m.group(1)
    return 'UNKNOWN'


def read_metrics(csv_path):
    df = pd.read_csv(csv_path)
    row = {}
    if df.shape[0] == 1:
        for c in METRIC_COLS:
            if c in df.columns:
                row[c] = pd.to_numeric(df[c], errors='coerce').iloc[0]
    else:
        for c in METRIC_COLS:
            sub = df[df.iloc[:, 0].astype(str) == c]
            if len(sub):
                row[c] = pd.to_numeric(sub.iloc[0, 1], errors='coerce')
    return row


def read_bal(d):
    p = os.path.join(d, 'metrics.json')
    if not os.path.exists(p):
        return np.nan
    try:
        j = json.load(open(p))
        return j.get('bal_mean', np.nan)
    except Exception:
        return np.nan


def main(root, out):
    files = glob.glob(os.path.join(root, '**', 'eval13_13metrics.csv'), recursive=True)
    print(f'找到 {len(files)} 个 13 指标文件')
    rows = []
    for f in files:
        d = os.path.dirname(f)
        tool = guess_tool(f)
        task = guess_task(f)
        r = {'tool': tool, 'task': task, 'dir': d}
        r.update(read_metrics(f))
        r['y_bal'] = read_bal(d)
        rows.append(r)
    df = pd.DataFrame(rows)
    if df.empty:
        raise SystemExit('没找到任何指标文件')

    df['mya'] = df['task'].map(MYA)
    df['family'] = df['tool'].map(TOOL_FAMILY)
    df['dim'] = df['tool'].map({'Harmony': 50, 'Seurat_CCA': 30, 'Seurat_RPCA': 30,
                                'scVI': 30, 'scANVI': 30})
    n_feat = ['A1_ARI_batch', 'A2_ASW_batch', 'A3_iLISI', 'A4_NMI_batch',
              'A6_PCR_batch', 'A7_graph_conn', 'B1_ARI_celltype', 'B2_ASW_celltype',
              'B3_cLISI', 'B4_NMI_celltype', 'C1_N2N_fidelity']
    df['n_missing'] = df[n_feat].isna().sum(axis=1)
    df.to_csv(out, index=False)
    print(f'写出 {out}，{df.shape[0]} 行 x {df.shape[1]} 列')
    print('\n工具 x 任务覆盖:')
    print(pd.crosstab(df['task'], df['tool'], dropna=False).to_string())
    print(f'\n有 y_bal 的行: {df["y_bal"].notna().sum()} / {df.shape[0]}')
    print(f'未知工具: {(df["tool"]=="UNKNOWN").sum()}  未知任务: {(df["task"]=="UNKNOWN").sum()}')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
