#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨物种单细胞整合 · 工具选型智能体（DLF L5）Web 入口 · 美化版

四个页签：任务评估 / 跑后精评 / 数据进度 / 框架说明
数据未补全处一律标注「待补」，不填假值。
"""
import json
import os
import sys

import pandas as pd
import streamlit as st

ROOT = '/work/user25208-2508'
DEPLOY = f'{ROOT}/agent_deploy_20261201'
FE = f'{ROOT}/final_eval'
sys.path.insert(0, f'{DEPLOY}/scripts')
sys.path.insert(0, f'{ROOT}/dlfkit')

import advisor as A          # noqa: E402
import dlf_predict as dp     # noqa: E402
import feasibility as feas   # noqa: E402

st.set_page_config(page_title='跨物种整合选型智能体', page_icon='🧬', layout='wide')

MV = A.MODEL_VERSION
ALL_TOOLS = ['Harmony', 'Seurat_CCA', 'Seurat_RPCA', 'scVI', 'scANVI', 'SAMap', 'SATURN']

st.markdown("""
<style>
html, body, [class*="css"] {
  font-family: "Noto Sans CJK SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif;
}
.stApp { background: linear-gradient(180deg,#FEFAFB 0%,#F8FBFE 55%,#F4F9FD 100%); }
.block-container { padding-top: 1.5rem; padding-bottom: 3rem; max-width: 1400px; }
#MainMenu, footer, header { visibility: hidden; }

.hero {
  background: linear-gradient(120deg,#FFE1EA 0%,#F3E7F8 46%,#D9EAFB 100%);
  border-radius: 20px; padding: 28px 32px 24px;
  border: 1px solid #F4E4EE;
  box-shadow: 0 10px 30px rgba(190,170,200,.16);
}
.hero h1 { margin: 0 0 8px; font-size: 28px; font-weight: 800;
           letter-spacing: .4px; color: #3C4A5E; }
.hero p  { margin: 0; font-size: 14.5px; line-height: 1.62; color: #5C6B7F; }
.pill {
  display: inline-block; margin: 14px 8px 0 0; padding: 5px 14px;
  border-radius: 999px; background: rgba(255,255,255,.74);
  border: 1px solid #EBE0F1; font-size: 12.5px; color: #4C5A6E;
  font-weight: 600; letter-spacing: .2px;
}
.sec {
  font-size: 12.5px; font-weight: 800; color: #4A5A70;
  letter-spacing: 1.4px; margin: 0 0 8px; text-transform: uppercase;
}
.hint { font-size: 12.4px; color: #7B879A; line-height: 1.6; }

.badge {
  display: inline-block; padding: 5px 14px; border-radius: 999px;
  font-size: 13px; font-weight: 700; letter-spacing: .2px;
}
.b-ok   { background:#DCF3EC; color:#2A7E6E; border:1px solid #BFE7DB; }
.b-warn { background:#FFF1CD; color:#8E6A17; border:1px solid #F5E1AF; }
.b-bad  { background:#FFDDE6; color:#AE4463; border:1px solid #F7C9D6; }
.b-info { background:#D9EBFA; color:#2E6C99; border:1px solid #BFDCF2; }

div[data-testid="stMetric"] {
  background: #FFFFFF; border: 1px solid #EEE7F4; border-radius: 16px;
  padding: 14px 16px; box-shadow: 0 3px 10px rgba(180,170,200,.10);
}
div[data-testid="stMetricLabel"] p { font-size: 12.5px; color: #7B879A; font-weight: 600; }
div[data-testid="stMetricValue"] { font-size: 22px; color: #3C4A5E; }

div[data-testid="stVerticalBlockBorderWrapper"] {
  border-radius: 18px !important; border: 1px solid #EEE7F4 !important;
  background: #FFFFFF; box-shadow: 0 3px 12px rgba(180,170,200,.10);
}
.stTabs [data-baseweb="tab-list"] { gap: 6px; border-bottom: 1px solid #F0EAF5; }
.stTabs [data-baseweb="tab"] {
  height: 42px; padding: 0 20px; border-radius: 12px 12px 0 0;
  font-weight: 700; color: #7B879A;
}
.stTabs [aria-selected="true"] { background: #FDF1F5; color: #AE4463; }

div.stButton > button {
  border-radius: 12px; border: 1px solid #E5DEF1; font-weight: 700;
  padding: .55rem .6rem; background: #FFFFFF; color: #5A6780; transition: all .15s;
}
div.stButton > button:hover {
  border-color: #E7A9C3; color: #AE4463; background: #FFF6F9;
}
div.stDownloadButton > button { border-radius: 12px; }
</style>
""", unsafe_allow_html=True)


@st.cache_data
def load_features():
    return pd.read_csv(f'{FE}/dlf_features.csv')


@st.cache_resource
def load_model():
    m, f, a = dp.load()
    q80, q95, n = dp.residual_halfwidths()
    return m, f, q80, q95, n


df_all = load_features()
done_cells = len(df_all)
n_rec_file = f'{DEPLOY}/flywheel/records.jsonl'
N_REC = sum(1 for _ in open(n_rec_file)) if os.path.exists(n_rec_file) else 0

SCEN_NAME = {'A': '同物种同器官', 'B': '同物种跨器官', 'C': '跨物种（映射充足）', 'D': '映射不足'}
SCEN_CLS = {'A': 'b-ok', 'B': 'b-bad', 'C': 'b-info', 'D': 'b-warn'}

# ---------------------------- 主视觉 ----------------------------
st.markdown(f"""
<div class="hero">
  <h1>跨物种单细胞整合 · 工具选型智能体</h1>
  <p>输入五个条件，输出「用哪个工具、为什么、要跑多久、结论可不可信」。<br>
     每个结论都能追溯到具体的指标值，不是黑箱打分。</p>
  <div>
    <span class="pill">模型 {MV['version']}</span>
    <span class="pill">训练 {MV['n_train']} 条 / {MV['n_tasks']} 任务</span>
    <span class="pill">主矩阵 {done_cells}/77 格</span>
    <span class="pill">外部排序 ρ = 0.3038</span>
  </div>
</div>
""", unsafe_allow_html=True)

st.write('')

tab_eval, tab_post, tab_data, tab_arch = st.tabs(
    ['任务评估', '跑后精评', '数据进度', '框架说明'])

# ============================ 页签 1 ============================
with tab_eval:
    if 'preset' not in st.session_state:
        st.session_state.preset = None

    st.markdown('<div class="sec">快捷场景</div>', unsafe_allow_html=True)
    st.markdown('<div class="hint">点一下自动填好参数，适合演示时快速切换。</div>',
                unsafe_allow_html=True)
    b1, b2, b3, b4 = st.columns(4, gap='small')
    for col, key, label in [(b1, 'A', 'A · 同物种同器官'), (b2, 'B', 'B · 同物种跨器官'),
                            (b3, 'C', 'C · 跨物种 + 预算'), (b4, 'D', 'D · 映射不足')]:
        if col.button(label, key=f'btn_{key}', width='stretch'):
            st.session_state.preset = key
            st.rerun()

    preset = st.session_state.preset
    if preset:
        st.markdown(f'<div style="margin-top:10px"><span class="badge {SCEN_CLS[preset]}">'
                    f'已套用 {preset} · {SCEN_NAME[preset]}</span></div>', unsafe_allow_html=True)

    st.write('')
    left, right = st.columns([1, 1.12], gap='large')

    # ---- 输入 ----
    with left:
        with st.container(border=True):
            st.markdown('<div class="sec">输入条件</div>', unsafe_allow_html=True)
            mode = st.radio('输入方式', ['库内任务（11 个已跑物种对）', '自定义物种对（未入库）'],
                            horizontal=True, key='mode', label_visibility='collapsed')

            pair, mya, n_map, cells = None, None, None, None
            if mode.startswith('库内'):
                options = list(feas.PAIR_SPECIES.keys())
                idx = 5 if preset in (None, 'C') else 0
                pair = st.selectbox('任务', options, index=idx,
                                    format_func=lambda p: f"{p} · {feas.PAIR_SPECIES[p][3]}")
                sp = feas.PAIR_SPECIES[pair]
                mya, n_map, cells = sp[2], feas.mapping_count(pair), A.CELLS.get(pair)
                st.markdown(f'<div class="hint">{sp[0]} vs {sp[1]}　|　{mya} MYA　|　'
                            f'同源 {n_map:,} 对　|　{cells:,} 细胞</div>',
                            unsafe_allow_html=True)
            else:
                mya = st.number_input('进化距离 MYA', 1.0, 1500.0,
                                     float(800.0 if preset == 'D' else 400.0), 10.0)
                n_map = st.number_input('同源 1:1 基因对数', 0, 40000,
                                       int(1500 if preset == 'D' else 8000), 100)
                cells = st.number_input('细胞数', 1000, 2_000_000, 80000, 1000)

            same_species = st.checkbox('两个样本是同一物种', value=preset in ('A', 'B'))
            c1, c2 = st.columns(2)
            with c1:
                organ_ref = st.text_input('参考侧器官', 'gill' if preset == 'B' else 'heart')
            with c2:
                organ_query = st.text_input('查询侧器官', 'body' if preset == 'B' else 'heart')

            cc1, cc2 = st.columns(2)
            with cc1:
                budget = st.number_input('预算（分钟，0=不限）', 0, 600,
                                         30 if preset == 'C' else 0, 5)
            with cc2:
                mem = st.number_input('内存上限 GB（0=不限）', 0, 512, 0, 4)
            has_labels = st.checkbox('目标侧已有细胞标签', value=False)

    organ_ok = organ_ref.strip().lower() == organ_query.strip().lower()
    n_map_v = int(n_map) if n_map else None
    mem_v = int(mem) if mem else None
    budget_v = float(budget) if budget else None

    try:
        excluded, warnings, notes = A.pre_rules(
            same_species, organ_ok, n_map_v, mem_v, has_labels, organ_ref, organ_query)
        scen = A.pick_scenario(n_map_v, same_species, organ_ok, budget_v)
        ranks = A.pre_rank(float(mya or 0), same_species, organ_ok)
        alive = [r for r in ranks if r['tool'] not in excluded]

        cost_rows = []
        for r in alive:
            if r['tool'] == '无需整合':
                cost_rows.append({'工具': '无需整合', '预计耗时(min)': None,
                                  '80% 区间': '—', '内存(GB)': None, '成本等级': '—'})
                continue
            cc = A.est('scVI' if r['tool'] == 'scANVI' else r['tool'], int(cells)) if cells else {}
            lo, hi = cc.get('wall_lo80'), cc.get('wall_hi80')
            cost_rows.append({'工具': r['tool'],
                              '预计耗时(min)': cc.get('wall_min'),
                              '80% 区间': f'{lo}–{hi}' if lo else '—',
                              '内存(GB)': cc.get('rss_gb'),
                              '成本等级': cc.get('grade', '—')})
        cmap = {x['工具']: x for x in cost_rows}
        err = None
    except Exception as e:
        err = str(e)
        excluded, warnings, notes, ranks, alive = [], [], [], [], []
        cost_rows, cmap, scen = [], {}, None

    # ---- 判定 ----
    with right:
        with st.container(border=True):
            st.markdown('<div class="sec">判定与推荐</div>', unsafe_allow_html=True)
            if err:
                st.error(f'计算失败：{err}')
            elif scen:
                tips = {'A': ('b-ok', '同物种同器官 — 走最省算力路径，无需跨样本整合'),
                        'B': ('b-bad', '同物种跨器官 — 指标会虚高，真实迁移会崩塌'),
                        'C': ('b-info', '跨物种、映射充足 — 可正常推荐'),
                        'D': ('b-warn', '映射不足 — 不报分，只给路线')}
                cls, txt = tips[scen]
                st.markdown(f'<span class="badge {cls}">{scen} · {SCEN_NAME[scen]}</span>',
                            unsafe_allow_html=True)
                st.markdown(f'<div class="hint" style="margin-top:8px">{txt}</div>',
                            unsafe_allow_html=True)

                for w in warnings:
                    if w['level'] == 'red':
                        st.error(w['text'])
                    else:
                        st.warning(w['text'])
                for n in notes:
                    st.markdown(f'<div class="hint">· {n}</div>', unsafe_allow_html=True)

                st.write('')
                pool = [r for r in alive if r['pred'] is not None and r['tool'] != '无需整合']
                if budget_v is not None:
                    pool = [r for r in pool
                            if (cmap.get(r['tool'], {}).get('预计耗时(min)') or 0) <= budget_v]
                pool_hi = [r for r in pool if not r['low_confidence']] or pool

                if scen == 'D':
                    st.markdown('<div class="hint"><b>路线建议</b>：先补同源映射（两物种蛋白组 → '
                                'OrthoFinder 或双向 BLAST + RBH，约 2–6 小时），'
                                '映射到 ≥2000 基因后再进入预测通道。</div>', unsafe_allow_html=True)
                elif scen == 'A':
                    st.markdown('<div class="hint">同物种同器官无需整合，直接做 QC / 聚类即可。</div>',
                                unsafe_allow_html=True)
                elif pool_hi:
                    best = max(pool_hi, key=lambda r: r['pred'])
                    bw = cmap.get(best['tool'], {}).get('预计耗时(min)')
                    m1, m2, m3 = st.columns(3)
                    m1.metric('推荐工具', best['tool'])
                    m2.metric('预测 y_bal', f"{best['pred']:.3f}")
                    m3.metric('预计耗时', f'{bw} min' if bw else '—')
                    low = [r for r in pool if r['low_confidence'] and r['pred'] > best['pred']]
                    if low:
                        st.markdown('<div class="hint">更高分但低置信、未纳入首选：'
                                    + '、'.join(f"{r['tool']}（{r['pred']:.3f}）" for r in low)
                                    + '</div>', unsafe_allow_html=True)
                else:
                    st.warning('预算内没有可估成本的工具，请放宽预算或去掉资源限制。')

    if scen:
        st.write('')
        c1, c2 = st.columns([1.15, 1], gap='large')

        with c1:
            with st.container(border=True):
                st.markdown('<div class="sec">工具粗排 · 跑前通道</div>', unsafe_allow_html=True)
                rank_df = pd.DataFrame([{
                    '排名': i + 1, '工具': r['tool'],
                    '预测 y_bal': ('—' if r['pred'] is None else round(r['pred'], 4)),
                    '可靠度': r['confidence'],
                    '状态': ('规则排除' if r['tool'] in excluded else
                             ('低置信' if r['low_confidence'] else '可选')),
                } for i, r in enumerate(ranks)])
                st.dataframe(rank_df, hide_index=True, width='stretch')
                st.markdown('<div class="hint">预测为外推值，非实测；差距 &lt;0.16 不构成排序证据。'
                            '近缘任务（MYA&lt;200）请优先查主矩阵实测，线性通道会低估 SATURN。</div>',
                            unsafe_allow_html=True)

        with c2:
            with st.container(border=True):
                st.markdown('<div class="sec">成本预估</div>', unsafe_allow_html=True)
                st.dataframe(pd.DataFrame(cost_rows), hide_index=True, width='stretch')
                st.markdown('<div class="hint">A=有回归可给区间；C=仅量级；'
                            'D=数据不足只给单点。</div>', unsafe_allow_html=True)

        st.markdown(f'<div class="hint" style="margin-top:14px">模型 {MV["version"]}　|　'
                    f'{MV["n_train"]} 条训练数据　|　LOTO R² = {MV["loto_r2"]}　|　'
                    f'外部 T12 排序 ρ = 0.3038（现场预测）</div>', unsafe_allow_html=True)

# ============================ 页签 2 ============================
with tab_post:
    st.markdown('<div class="sec">跑后精评</div>', unsafe_allow_html=True)
    st.markdown('<div class="hint">跑完整合、拿到 11 项指标后，在这里做精评：'
                '预测下游迁移、拆解特征贡献、逐项诊断。</div>', unsafe_allow_html=True)
    st.write('')

    p_mode = st.radio('数据来源', ['库内已有结果', '粘贴我自己的指标'],
                      horizontal=True, key='pmode', label_visibility='collapsed')

    row, true_y = None, None
    if p_mode == '库内已有结果':
        with st.container(border=True):
            c1, c2 = st.columns(2)
            tasks = sorted(df_all['task'].unique())
            with c1:
                task = st.selectbox('任务', tasks)
            tools_here = sorted(df_all[df_all['task'] == task]['tool'].unique())
            with c2:
                tool = st.selectbox('工具', tools_here)
            sub = df_all[(df_all['task'] == task) & (df_all['tool'] == tool)]
            row = sub.iloc[0].to_dict()
            true_y = float(row['y_bal'])
    else:
        txt = st.text_area('指标 JSON', height=150, placeholder=
                           '{"A1_ARI_batch":0.92,"A2_ASW_batch":0.69,"A3_iLISI":0.02,'
                           '"A4_NMI_batch":0.69,"A6_PCR_batch":0.97,"A7_graph_conn":0.21,'
                           '"B1_ARI_celltype":0.27,"B2_ASW_celltype":0.65,"B3_cLISI":0.003,'
                           '"B4_NMI_celltype":0.65,"C1_N2N_fidelity":0.17,"mya":83.5,"dim":30}')
        if txt.strip():
            try:
                row = json.loads(txt)
                row.setdefault('tool', '自定义')
            except Exception as e:
                st.error(f'JSON 解析失败：{e}')

    if row:
        try:
            model, feats, q80, q95, nres = load_model()
            miss = [f for f in feats if f not in row or row[f] is None]
            if miss:
                st.error('缺少特征：' + '、'.join(miss))
            else:
                p, contrib, diag = A.post_eval(row, model, feats, q80, q95)
                st.write('')
                m1, m2, m3, m4 = st.columns(4)
                m1.metric('预测 y_bal', f"{p['pred']:.4f}")
                m2.metric('80% 区间', f"{max(0,p['lo80']):.2f} – {min(1,p['hi80']):.2f}")
                m3.metric('95% 区间', f"{max(0,p['lo95']):.2f} – {min(1,p['hi95']):.2f}")
                m4.metric('工具', str(row.get('tool')))

                st.write('')
                cL, cR = st.columns([1, 1.35], gap='large')
                with cL:
                    with st.container(border=True):
                        st.markdown('<div class="sec">特征贡献 · 标准化系数</div>',
                                    unsafe_allow_html=True)
                        st.dataframe(pd.DataFrame([{
                            '特征': c['feature'], '系数': c['coef'], '方向': c['direction']}
                            for c in contrib]), hide_index=True, width='stretch')
                        st.markdown('<div class="hint">系数随模型版本变化，引用时必须同版本。</div>',
                                    unsafe_allow_html=True)
                with cR:
                    with st.container(border=True):
                        st.markdown('<div class="sec">分指标诊断 · 参照库内中位数</div>',
                                    unsafe_allow_html=True)
                        rows = []
                        for g, items in diag.items():
                            gname = {'batch': '批次消除', 'bio': '生物保守',
                                     'fidelity': '局部保真'}[g]
                            for it in items:
                                rows.append({'组': gname, '指标': it['m'], '值': it['v'],
                                             '库内中位': it['ref_median'],
                                             '判定': '达标' if it['ok'] else '偏低'})
                        st.dataframe(pd.DataFrame(rows), hide_index=True, width='stretch')

                if true_y is not None:
                    d = true_y - p['pred']
                    flag = '正常' if abs(d) <= q80 else ('关注' if abs(d) <= q95 else '异常')
                    st.info(f'偏差复核：预测 {p["pred"]:.4f} vs 实测 {true_y:.4f}，'
                            f'偏差 {d:+.4f} → {flag}')
        except Exception as e:
            st.error(f'精评失败：{e}')

# ============================ 页签 3 ============================
with tab_data:
    st.markdown('<div class="sec">数据进度</div>', unsafe_allow_html=True)
    st.markdown('<div class="hint">已经做到哪、还差什么。缺的格子明确标「待补」，'
                '不留空值、不填假数。</div>', unsafe_allow_html=True)
    st.write('')

    have = {(r['task'], r['tool']): r['y_bal'] for _, r in df_all.iterrows()}
    tasks = [f'T{i:02d}' for i in range(1, 12)]
    done = sum(1 for t in tasks for tl in ALL_TOOLS if (t, tl) in have)
    total = len(tasks) * len(ALL_TOOLS)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric('主矩阵完成度', f'{done}/{total}', f'{done/total*100:.0f}%')
    k2.metric('已入库任务', str(len(df_all['task'].unique())))
    k3.metric('训练样本', str(MV['n_train']))
    k4.metric('飞轮记录', f'{N_REC} 条', '满 20 触发重训')

    st.write('')
    with st.container(border=True):
        st.markdown('<div class="sec">主矩阵 · 11 任务 × 7 工具</div>', unsafe_allow_html=True)
        rows = []
        for t in tasks:
            one = {'任务': t}
            for tl in ALL_TOOLS:
                one[tl] = ('%.3f' % have[(t, tl)]) if (t, tl) in have else '待补'
            rows.append(one)
        st.dataframe(pd.DataFrame(rows), hide_index=True, width='stretch')

    st.write('')
    c1, c2 = st.columns([1, 1], gap='large')
    with c1:
        with st.container(border=True):
            st.markdown('<div class="sec">外部验证集 T12</div>', unsafe_allow_html=True)
            t12_path = f'{FE}/t12_147.csv'
            if os.path.exists(t12_path):
                t12 = pd.read_csv(t12_path)
                m1, m2, m3 = st.columns(3)
                m1.metric('行数', str(len(t12)))
                m2.metric('物种数档位', str(t12['task'].nunique()))
                m3.metric('工具', str(t12['tool'].nunique()))
                st.dataframe(t12.groupby('task').agg(
                    行数=('tool', 'size'), 工具数=('tool', 'nunique')).reset_index(),
                    hide_index=True, width='stretch')
                st.markdown('<div class="hint">与训练集零重叠，用于排序 ρ 门槛。</div>',
                            unsafe_allow_html=True)
            else:
                st.warning('T12 外部集未找到：待补')

    with c2:
        with st.container(border=True):
            st.markdown('<div class="sec">待补清单</div>', unsafe_allow_html=True)
            todo = []
            if done < total:
                miss = [(t, tl) for t in tasks for tl in ALL_TOOLS if (t, tl) not in have]
                todo.append(f'主矩阵缺 {len(miss)} 格：'
                            + '、'.join(f'{t}-{tl}' for t, tl in miss[:6])
                            + ('…' if len(miss) > 6 else ''))
            if N_REC < 20:
                todo.append(f'飞轮记录 {N_REC}/20 条：需要真实使用数据回流')
            todo.append('模型版本口径待消歧：LOTO R² 文档记 0.713，项目说明记 0.462')
            for t in todo:
                st.markdown(f'<div class="hint" style="margin-bottom:8px">· {t}</div>',
                            unsafe_allow_html=True)

    st.write('')
    with st.container(border=True):
        st.markdown('<div class="sec">飞轮状态</div>', unsafe_allow_html=True)
        cur = f'{DEPLOY}/flywheel/versions/current.json'
        if os.path.exists(cur):
            m = json.load(open(cur))
            f1, f2, f3 = st.columns(3)
            f1.metric('当前版本', m['version'])
            f2.metric('训练样本', str(m.get('n_samples')))
            f3.metric('外部 ρ', str(m.get('external', {}).get('t12_rho_mean')))
        st.markdown('<div class="hint">7 条质量闸门 → 合格数据进训练集（不合格只存不训）→ '
                    '满 20 条增量重训 → 三条上线门槛（内部 top-1 / 内部 R² / 外部 ρ）。</div>',
                    unsafe_allow_html=True)

# ============================ 页签 4 ============================
with tab_arch:
    st.markdown('<div class="sec">六层架构</div>', unsafe_allow_html=True)
    with st.container(border=True):
        st.dataframe(pd.DataFrame([
            {'层': 'L1 数据与口径', '职责': '统一输入：细胞数 / 基因空间 / HVG / 标签 / 聚类', '状态': '已实现'},
            {'层': 'L2 评估', '职责': '11 项指标 + 注释质量 bal', '状态': '已实现'},
            {'层': 'L3 特征', '职责': 'X = 指标 + 元特征；y = 双源标签（y_sim / y_real）', '状态': '已实现'},
            {'层': 'L4 预测', '职责': 'Ridge + GroupedCV / LOTO + 特征贡献', '状态': '已实现'},
            {'层': 'L5 决策', '职责': '可行性判定 → 粗排 / 精评 → 成本 → 预算 Pareto → 可靠性', '状态': '已实现（本页）'},
            {'层': 'L6 飞轮', '职责': '数据回流 → 质量闸门 → 增量重训 → 版本门槛', '状态': '已实现，等真实流量'},
        ]), hide_index=True, width='stretch')

    st.write('')
    with st.container(border=True):
        st.markdown('<div class="sec">L3 / L4 的定案</div>', unsafe_allow_html=True)
        st.markdown('L3 是**特征层**（管「表怎么拼」，X 与 y 解耦）；L4 是**预测层**'
                    '（管「模型怎么训、怎么验」）；决策规则在 **L5**。')
        st.markdown('<div class="hint">容易串位的原因：课件里「L1 模拟真值 / L2 真实下游」'
                    '是 L3 内部的 y 双轨，不是六层的前两层。</div>', unsafe_allow_html=True)

    st.write('')
    c1, c2 = st.columns([1.1, 1], gap='large')
    with c1:
        with st.container(border=True):
            st.markdown('<div class="sec">四条硬边界</div>', unsafe_allow_html=True)
            for t in ['只承诺**排序**，不承诺绝对分（T12 外部 R² 为负，绝对分不可外推）',
                      '一律给**区间**，不给单点',
                      '映射不足（O2O &lt; 2000）**不报分**',
                      '同物种跨器官**不给绿灯**：13 指标会虚高，真实迁移崩塌（0.566 vs 0.258–0.265）']:
                st.markdown(f'<div class="hint" style="margin-bottom:7px">· {t}</div>',
                            unsafe_allow_html=True)
    with c2:
        with st.container(border=True):
            st.markdown('<div class="sec">飞轮闭环</div>', unsafe_allow_html=True)
            st.code('''跑一次任务 → 落决策记录 → 7 条质量闸门
合格数据进训练集（不合格只存不训）
累计 ≥20 条 → 增量重训（新+旧一起训）
三条门槛：内部 top-1 / 内部 R² / 外部 ρ
通过则新版本上线，否则保留旧版''', language='text')

    st.markdown(f'<div class="hint" style="margin-top:16px">模型 {MV["version"]}　|　'
                f'训练 {MV["n_train"]} 条 / {MV["n_tasks"]} 任务　|　'
                f'外部验证集 t12_147.csv（147 行，与训练零重叠）</div>',
                unsafe_allow_html=True)
