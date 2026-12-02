#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""新物种/任务可行性判定
用法：
  python3 feasibility.py --pair pair01
  python3 feasibility.py --list
  python3 feasibility.py --species "Homo_sapiens,Danio_rerio"
判定输出：可跑工具集 + 是否需要先跑同源映射 + 预期耗时
"""
import json
import os
import re
import sys
import argparse
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
O2O = f'{ROOT}/o2o_maps'
FE = f'{ROOT}/model'

PAIR_SPECIES = {
    'pair01': ('Homo_sapiens', 'Mus_musculus', 83.5, '人-鼠 心脏'),
    'pair02': ('Homo_sapiens', 'Taeniopygia_guttata', 318.8, '人-斑胸草雀 心脏'),
    'pair03': ('Homo_sapiens', 'Trachemys_scripta_elegans', 318.8, '人-红耳龟 心脏'),
    'pair04': ('Homo_sapiens', 'Xenopus_laevis', 352.1, '人-爪蟾 心脏'),
    'pair05': ('Homo_sapiens', 'Danio_rerio', 435.1, '人-斑马鱼 心脏'),
    'pair06': ('Homo_sapiens', 'Lethenteron_reissneri', 562.8, '人-七鳃鳗 心脏'),
    'pair07': ('Homo_sapiens', 'Ciona_intestinalis', 601.0, '人-海鞘 心脏'),
    'pair08': ('Homo_sapiens', 'Branchiostoma_japonicum', 610.4, '人-文昌鱼 心脏'),
    'pair09': ('Homo_sapiens', 'Drosophila_melanogaster', 692.2, '人-果蝇 心脏'),
    'pair10': ('Lethenteron_reissneri', 'Mus_musculus', 562.8, '七鳃鳗-小鼠 脑'),
    'pair11': ('Lethenteron_reissneri', 'Mus_musculus', 562.8, '七鳃鳗-小鼠 心脏'),
}


# pair10/11 的映射不在 o2o_maps，而在 full_o2o 各自的目录里
ALT_O2O = {
    'pair10': f'{ROOT}/full_o2o/pair10_LampreyBrain-MouseBrain/o2o_map.tsv',
    'pair11': f'{ROOT}/full_o2o/pair11_Lethe-Mouse_heart/o2o_map.tsv',
}


N_MAP_JSON = f'{ROOT}/model/n_map_map.json'
_N_MAP_CACHE = None


def _nmap_cache():
    global _N_MAP_CACHE
    if _N_MAP_CACHE is None:
        try:
            with open(N_MAP_JSON, encoding='utf-8') as f:
                _N_MAP_CACHE = json.load(f)
        except Exception:
            _N_MAP_CACHE = {}
    return _N_MAP_CACHE


def mapping_count(pair):
    """同源 1:1 基因对数。

    部署时优先读预计算的 model/n_map_map.json（约 200 字节），
    这样不需要携带 1.7GB 的原始 o2o 文件。缺失时回退到 tsv。
    """
    cached = _nmap_cache()
    if pair in cached and cached[pair]:
        return int(cached[pair])
    for p in [f'{O2O}/{pair}_o2o.tsv', ALT_O2O.get(pair)]:
        if p and os.path.exists(p):
            with open(p) as f:
                return sum(1 for _ in f)
    return None


def decide(n_map):
    if n_map is None:
        return 'unknown', []
    if n_map >= 4000:
        return '六工具全可跑', ['Harmony', 'Seurat_CCA', 'Seurat_RPCA', 'scVI', 'scANVI', 'SAMap', 'SATURN']
    if n_map >= 2000:
        return '六工具可跑，远缘时优先 SAMap/SATURN', ['Harmony', 'Seurat_CCA', 'Seurat_RPCA', 'scVI', 'SAMap', 'SATURN']
    return '表达矩阵类锚点不足，只推序列嵌入法', ['SAMap', 'SATURN']


def show(pair):
    sp = PAIR_SPECIES.get(pair)
    n = mapping_count(pair)
    label, tools = decide(n)
    print(f'任务 {pair}' + (f'（{sp[3]}，{sp[2]} MYA，{sp[0]} vs {sp[1]}）' if sp else ''))
    print(f'  同源映射：{"未找到 o2o 文件" if n is None else f"{n:,} 对 1:1 基因"}')
    print(f'  判定：{label}')
    if tools:
        print(f'  建议工具：{", ".join(tools)}')
    # 历史真实分数
    fp = f'{FE}/dlf_features.csv'
    if sp and os.path.exists(fp):
        t = f"T{pair[-2:]}"
        d = pd.read_csv(fp)
        sub = d[d['task'] == t]
        if len(sub):
            print('  历史实测（若有）：')
            for _, r in sub.sort_values('y_bal', ascending=False).iterrows():
                print(f'    {r["tool"]:12s} {r["y_bal"]:.4f}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pair')
    ap.add_argument('--species')
    ap.add_argument('--list', action='store_true')
    a = ap.parse_args()

    if a.list:
        print('库内任务与同源映射：')
        for p, (s1, s2, mya, desc) in PAIR_SPECIES.items():
            n = mapping_count(p)
            print(f'  {p}  {desc:18s} {mya:6.1f} MYA  映射 {n if n else "—"}')
        return

    if a.species:
        parts = [x.strip() for x in a.species.split(',')]
        if len(parts) != 2:
            print('需要两个物种，逗号分隔')
            sys.exit(1)
        hit = [p for p, v in PAIR_SPECIES.items()
               if set(parts) <= {v[0], v[1]}]
        if hit:
            print(f'{parts[0]} vs {parts[1]} 已在库内：{hit[0]}')
            show(hit[0])
        else:
            print(f'{parts[0]} vs {parts[1]} 不在库内。')
            print('  无法即时报分。必须先跑同源映射：')
            print('   1) 取两物种蛋白组 FASTA（若已有 ESM 嵌入则跳过）')
            print('   2) 跑 OrthoFinder 或双向 BLAST + 互为最佳命中（RBH）')
            print('   3) 预计 2–6 小时（取决于物种大小与是否已有 BLAST 库）')
            print('   4) 得到 o2o 表后再判定可跑工具，然后进入真跑通道')
            print('  理由：六工具中四个依赖同源基因空间，没有映射就无法构造共享矩阵。')
        return

    if a.pair:
        show(a.pair)
        return

    ap.print_help()


if __name__ == '__main__':
    main()
