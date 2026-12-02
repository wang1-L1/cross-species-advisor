#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Agent 的工具集（8 个）

每个工具都是真实可执行的函数，返回 dict 并尽量带 summary 字段供推理链展示。
工具之间不允许互相调用，全部由 planner 编排——这样每一步都能被记录和审计。

工具清单：
  check_feasibility    可行性判定（场景 A/B/C/D + 红黄警告）
  score_tools          7 工具打分（含 95% 预测区间、成本、置信度）
  estimate_cost        单工具成本估算
  query_measured       查库内实测值（同任务优先，否则取 mya 最接近的任务）
  diagnose_metrics     13 项指标诊断（批次/生物/保真三组，找出偏低项）
  search_kb            知识库检索（指标含义、工具原理、用法）
  make_execution_plan  生成可执行方案（参数建议 + 真实代码骨架）
  record_decision      决策入库（写飞轮表，留审计）
"""

import os
import sys
import uuid
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEPLOY = ROOT
sys.path.insert(0, f'{DEPLOY}/scripts')
sys.path.insert(0, f'{ROOT}/dlfkit')      # feasibility / dlf_predict 在 dlfkit 里

import benchmark as BM       # noqa: E402
import db                    # noqa: E402
import feasibility as feas   # noqa: E402
import kb_entries as kb      # noqa: E402
import advisor as A          # noqa: E402

from core import ToolRegistry  # noqa: E402


def _clean(v):
    """把 numpy / NaN 转成可 JSON 序列化的原生类型。"""
    try:
        import math
        import numpy as np
        if isinstance(v, (np.floating, np.integer)):
            v = v.item()
        if isinstance(v, float) and math.isnan(v):
            return None
    except Exception:
        pass
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    return v


def build_registry() -> ToolRegistry:
    reg = ToolRegistry()

    # ---------------------------------------------------------- 1 可行性
    @reg.register('check_feasibility', '判定场景 A/B/C/D 并给出红黄警告',
                  {'same_species': 'bool', 'organ_ok': 'bool', 'n_map': 'int',
                   'mem_gb': 'int|null', 'has_labels': 'bool', 'budget_min': 'float|null'})
    def check_feasibility(same_species=False, organ_ok=True, n_map=None, mem_gb=None,
                          has_labels=False, organ_ref='heart', organ_query='heart',
                          budget_min=None):
        excluded, warnings, notes = A.pre_rules(
            same_species, organ_ok, n_map, mem_gb, has_labels, organ_ref, organ_query)
        scen = A.pick_scenario(n_map, same_species, organ_ok, budget_min)
        red = [w['text'] for w in warnings if w.get('level') == 'red']
        return _clean({
            'ok': True, 'scenario': scen, 'excluded': excluded,
            'warnings': warnings, 'notes': notes,
            'summary': f'场景 {scen}；红警 {len(red)} 条' + (f'：{red[0][:50]}' if red else ''),
        })

    # ---------------------------------------------------------- 2 打分
    @reg.register('score_tools', '对 7 个工具打分，含 95% 预测区间、成本、置信度',
                  {'mya': 'float', 'n_map': 'int', 'cells': 'int',
                   'budget_min': 'float|null'}, cost='fast')
    def score_tools(mya=0.0, same_species=False, organ_ok=True, n_map=None, cells=None,
                    budget_min=None, has_labels=False):
        res = BM.score_pair(float(mya or 0), same_species=same_species, organ_ok=organ_ok,
                            n_map=n_map, cells=cells, budget=budget_min,
                            has_labels=has_labels)
        rows = [_clean(r) for r in res['rows'].to_dict(orient='records')]
        rec = _clean(res['recommend'])
        top = None
        scored = [r for r in rows if r.get('预测 y_bal') is not None and not r.get('规则排除')]
        if scored:
            top = max(scored, key=lambda r: r['预测 y_bal'])
        return _clean({
            'ok': True, 'scenario': res['scenario'], 'tools': rows,
            'recommend': rec,
            'summary': (f'打分完成，{len(scored)} 个可用工具；'
                        + (f'最高 {top["工具"]} {top["预测 y_bal"]:.3f}' if top else '无可用'))
                       + (f'；推荐 {rec["tool"]}' if rec else '；按场景不给推荐'),
        })

    # ---------------------------------------------------------- 3 成本
    @reg.register('estimate_cost', '单工具成本估算（耗时/内存/等级）',
                  {'tool': 'str', 'cells': 'int'})
    def estimate_cost(tool='Harmony', cells=50000):
        key = 'scVI' if tool == 'scANVI' else tool
        cc = A.est(key, int(cells)) or {}
        return _clean({
            'ok': True, 'tool': tool, 'wall_min': cc.get('wall_min'),
            'rss_gb': cc.get('rss_gb'), 'grade': cc.get('grade'),
            'summary': f'{tool} 约 {cc.get("wall_min")} 分钟，内存 {cc.get("rss_gb")} GB，等级 {cc.get("grade")}',
        })

    # ---------------------------------------------------------- 4 查实测
    @reg.register('query_measured', '查库内实测值；同任务优先，否则取 mya 最接近的任务',
                  {'task': 'str|null', 'tool': 'str|null', 'mya': 'float|null'})
    def query_measured(task=None, tool=None, mya=None):
        df = db.get_measurements_df()
        if not len(df):
            return {'ok': True, 'found': False, 'summary': '库里还没有实测记录'}
        if task:
            hit = df[df['task'].astype(str).str.upper() == str(task).upper()]
            if tool:
                hit = hit[hit['tool'] == tool]
            if len(hit):
                best = hit.sort_values('y_bal', ascending=False).iloc[0]
                return _clean({'ok': True, 'found': True, 'match': 'same_task',
                               'task': best['task'], 'tool': best['tool'],
                               'y_bal': float(best['y_bal']),
                               'summary': f'库内有同任务实测：{best["task"]} / {best["tool"]} '
                                          f'y_bal={float(best["y_bal"]):.3f}'})
        if mya is not None:
            t = df.drop_duplicates('task')[['task', 'mya']].copy()
            t['dist'] = (t['mya'].astype(float) - float(mya)).abs()
            near = t.sort_values('dist').iloc[0]
            sub = df[df['task'] == near['task']]
            best = sub.sort_values('y_bal', ascending=False).iloc[0]
            return _clean({'ok': True, 'found': True, 'match': 'nearest_mya',
                           'task': best['task'], 'tool': best['tool'],
                           'y_bal': float(best['y_bal']), 'mya': float(near['mya']),
                           'distance': float(near['dist']),
                           'summary': f'没有同任务实测；最接近的是 {near["task"]}'
                                      f'（MYA {float(near["mya"]):.0f}，差 {float(near["dist"]):.0f}），'
                                      f'其最佳工具 {best["tool"]} 实测 {float(best["y_bal"]):.3f}'})
        return {'ok': True, 'found': False, 'summary': '没有找到可比对的实测记录'}

    # ---------------------------------------------------------- 5 指标诊断
    @reg.register('diagnose_metrics', '13 项指标诊断，分组并找出偏低项',
                  {'metrics': 'dict'})
    def diagnose_metrics(metrics=None):
        metrics = metrics or {}
        groups = {'batch': ['A1_ARI_batch', 'A2_ASW_batch', 'A3_iLISI', 'A4_NMI_batch',
                            'A6_PCR_batch', 'A7_graph_conn'],
                  'bio': ['B1_ARI_celltype', 'B2_ASW_celltype', 'B3_cLISI',
                          'B4_NMI_celltype'],
                  'fidelity': ['C1_N2N_fidelity']}
        # 参照系用库内中位数：同一个库、同一口径，比外部阈值更稳
        df = db.get_measurements_df()
        rows, weak = [], []
        for g, cols in groups.items():
            for c in cols:
                v = metrics.get(c)
                ref = float(df[c].median()) if c in df.columns and len(df) else None
                if v is None or ref is None:
                    continue
                # 越低越好的指标
                lower_better = c in ('A1_ARI_batch', 'A2_ASW_batch', 'A4_NMI_batch',
                                     'A6_PCR_batch', 'B3_cLISI')
                ok = (float(v) <= ref) if lower_better else (float(v) >= ref)
                rows.append({'group': g, 'metric': c, 'value': round(float(v), 4),
                             'ref_median': round(ref, 4), 'lower_better': lower_better,
                             'ok': bool(ok)})
                if not ok:
                    weak.append(c)
        return _clean({'ok': True, 'rows': rows, 'weak': weak,
                       'summary': (f'诊断 {len(rows)} 项，偏低 {len(weak)} 项'
                                   + (f'：{", ".join(weak[:4])}' if weak else ''))})

    # ---------------------------------------------------------- 6 知识库
    @reg.register('search_kb', '检索知识库（指标含义/工具原理/网站用法）', {'query': 'str'})
    def search_kb(query=''):
        res = kb.answer(query)
        ent = res['entries'][0] if res.get('entries') else None
        return _clean({'ok': True, 'found': res['found'],
                       'title': (ent or {}).get('title', ''),
                       'text': res['text'],
                       'summary': (f'知识库命中「{(ent or {}).get("title", "")}」'
                                   if res['found'] else '知识库未命中，给出引导')})

    # ---------------------------------------------------------- 7 执行方案
    @reg.register('make_execution_plan', '生成可执行方案：参数建议 + 真实代码骨架',
                  {'tool': 'str', 'cells': 'int', 'n_hvg': 'int'})
    def make_execution_plan(tool='Harmony', cells=50000, n_hvg=2000, batch_key='batch',
                            species_key='species'):
        dim = 30 if (cells or 0) < 100000 else 50
        snippets = {
            'Harmony': f'''# R / Seurat + Harmony
library(Seurat); library(harmony)
obj <- merge(ref, query, add.cell.ids = c("{species_key}1","{species_key}2"))
obj <- NormalizeData(obj) |> FindVariableFeatures(nfeatures = {n_hvg}) |>
       ScaleData() |> RunPCA(npcs = {dim})
obj <- RunHarmony(obj, group.by.vars = "{batch_key}", dims = 1:{dim})
obj <- RunUMAP(obj, reduction = "harmony", dims = 1:{dim})''',
            'Seurat_CCA': f'''# R / Seurat CCA
anchors <- FindIntegrationAnchors(list(ref, query), reduction = "cca",
                                  dims = 1:{dim})
obj <- IntegrateData(anchorset = anchors, dims = 1:{dim})''',
            'Seurat_RPCA': f'''# R / Seurat RPCA
anchors <- FindIntegrationAnchors(list(ref, query), reduction = "rpca",
                                  dims = 1:{dim})
obj <- IntegrateData(anchorset = anchors, dims = 1:{dim})''',
            'scVI': f'''# Python / scvi-tools
import scvi, anndata as ad
adata = ad.concat([ref, query], label="{batch_key}", keys=["ref","query"])
scvi.model.SCVI.setup_anndata(adata, batch_key="{batch_key}")
m = scvi.model.SCVI(adata, n_latent={dim})
m.train(max_epochs=400)
adata.obsm["X_scVI"] = m.get_latent_representation()''',
            'scANVI': f'''# Python / scvi-tools（需要目标侧标签）
scvi.model.SCANVI.setup_anndata(adata, batch_key="{batch_key}",
                                labels_key="cell_type",
                                unlabeled_category="Unknown")
m = scvi.model.SCANVI.from_scvi_model(scvi_model, unlabeled_category="Unknown")
m.train(max_epochs=200)''',
            'SAMap': f'''# CLI / SAMap（需要两物种同源映射）
samap --s1 ref.h5ad --s2 query.h5ad \\
      --nmappers 200 --neighs 30 --n_genes {n_hvg} \\
      -o samap_out/''',
            'SATURN': f'''# CLI / SATURN（需要 GPU + 蛋白语言模型嵌入）
saturn run --ref ref.h5ad --query query.h5ad \\
      --macrogenes 2000 --n_latent {dim} \\
      --device cuda --out saturn_out/''',
        }
        code = snippets.get(tool, f'# 未内置该工具的模板：{tool}')
        params = {'n_hvg': n_hvg, 'dim': dim, 'batch_key': batch_key,
                  'species_key': species_key}
        return _clean({'ok': True, 'tool': tool, 'params': params, 'code': code,
                       'summary': f'已生成 {tool} 执行方案：HVG {n_hvg}，dim {dim}'})

    # ---------------------------------------------------------- 8 决策入库
    @reg.register('record_decision', '把这次决策写入飞轮表，留审计',
                  {'payload': 'dict'})
    def record_decision(payload=None):
        payload = payload or {}
        rid = str(uuid.uuid4())
        rec = {
            'record_id': rid,
            'created_at': datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds'),
            'source': 'agent',
            'input': payload.get('params', {}),
            'process': {'steps': payload.get('steps', []),
                        'relax_count': payload.get('relax_count', 0)},
            'output': {'task': payload.get('task'), 'tool': payload.get('tool'),
                       'y_bal': None, 'pred_y_bal': payload.get('pred'),
                       'metrics': {}, 'y_source': 'agent_prediction'},
            'feedback': {'useful': None, 'rating_1to5': None, 'comment': ''},
            'qc': {'status': 'pending', 'reasons': [],
                   'checked_by': 'agent (需人工确认后过 qc_gate)'},
        }
        try:
            db.add_flywheel_record(rec)
            return _clean({'ok': True, 'record_id': rid,
                           'summary': f'决策已入库 {rid[:8]}（状态 pending，需人工确认）'})
        except Exception as e:
            return {'ok': False, 'error': str(e)}

    return reg


if __name__ == '__main__':
    reg = build_registry()
    print('已注册工具:', reg.names())
    for t in reg.catalog():
        print(f"  {t['name']:22s} {t['desc']}")
    print()
    r = reg.call('check_feasibility', same_species=False, organ_ok=True, n_map=7000)
    print('可行性:', r['summary'])
    r = reg.call('score_tools', mya=435.1, n_map=7000, cells=50000)
    print('打分:', r['summary'])
    r = reg.call('query_measured', mya=435.1)
    print('实测:', r['summary'])
    r = reg.call('make_execution_plan', tool='Harmony', cells=50000)
    print('方案:', r['summary'])
