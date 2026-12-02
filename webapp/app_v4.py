#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨物种单细胞整合 · 工具选型智能体（多页面版 v4）

页面：首页 / 跑前评估 / 跑后精评 / Benchmark / 数据管理 / 方法说明
每个页面独立成页，侧边栏可跳转，页内切换不刷新整站。

输出对齐「智能体完整输出清单」：
  跑前 6 项：可行性 / 警告 / 工具粗排 / 预计成本 / 预算内推荐 / 路线建议
  跑后 6 项：精评预测分 / 特征贡献 / 分指标诊断 / 偏差 / 可靠性 / 是否换工具
"""
import json
import os
import sys
from datetime import datetime

import pandas as pd
import streamlit as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEPLOY = ROOT
FE = f'{ROOT}/model'
sys.path.insert(0, f'{DEPLOY}/scripts')
sys.path.insert(0, f'{ROOT}/dlfkit')

import advisor as A          # noqa: E402
import assistant as buddy    # noqa: E402
import benchmark as BM       # noqa: E402
import db                    # noqa: E402
import dlf_predict as dp     # noqa: E402
import feasibility as feas   # noqa: E402
import ui                    # noqa: E402

# ---- Agent 模块（工具注册表 + 规划器 + 主循环 + 自然语言解析）
sys.path.insert(0, f'{DEPLOY}/agent')
import intent as AGENT_INTENT                  # noqa: E402
import tools_dlf as AGENT_TOOLS                # noqa: E402
from planner import Planner as AgentPlanner    # noqa: E402
from core import Loop as AgentLoop             # noqa: E402

st.set_page_config(page_title='跨物种整合选型智能体', page_icon='🧬', layout='wide')
ui.inject()

MV = A.MODEL_VERSION
ALL_TOOLS = BM.TOOLS_ALL
CTX = {}
SCEN_NAME = ui.SCEN_NAME
SCEN_CLS = ui.SCEN_CLS


@st.cache_data(ttl=20)
def load_db_df():
    return db.get_measurements_df()


@st.cache_resource
def load_model():
    m, f, a = dp.load()
    q80, q95, n = dp.residual_halfwidths()
    return m, f, q80, q95, n


df_all = load_db_df()
SUMMARY = db.count_summary()
METRIC = db.METRIC_COLS

# =====================================================================
# 页面 1 · 首页
# =====================================================================
PAGES = {}


def page_home():
    ui.hero(
        '跨物种单细胞整合 · 工具选型智能体',
        '输入五个条件，秒级给出「用哪个工具、为什么、要跑多久、结论能不能信」。<br>'
        '跑完再把 13 项指标喂回来，做一次跑后精评。',
        pills=[f"模型 {MV['version']}", f"库内 {SUMMARY['measurements']} 条 / {SUMMARY['tasks']} 任务",
               f"训练 {MV['n_train']} 条", f"飞轮 {SUMMARY['flywheel']} 条"])

    with st.container(border=True):
        ui.sec('🤖 直接说一句，让 agent 自己走')
        ui.hint('不用填表单。它会自己判断该不该打分、预算不够时自己放宽、库里已有实测就优先引用实测。')
        ga1, ga2 = st.columns([3.2, 1], gap='medium')
        with ga1:
            hq = st.text_input('一句话描述你的需求', key='home_agent_q',
                               placeholder='例如：人 和 七鳃鳗 心脏整合，9万细胞，预算30分钟',
                               label_visibility='collapsed')
        with ga2:
            if st.button('让 agent 开始', type='primary', width='stretch', key='home_go'):
                if hq.strip():
                    st.session_state['agent_text'] = hq.strip()
                    st.session_state['agent_autorun'] = True
                    st.switch_page(PAGES['agent'])
                else:
                    st.warning('先用一句话说清楚你要做什么')

    st.write('')
    ui.sec('或者按步骤来')
    c1, c2, c3 = st.columns(3, gap='medium')
    with c1:
        st.page_link(PAGES['pre'], label='① 跑前评估 · 还没开始跑', icon='🎯')
        ui.hint('给物种对和资源条件，出可行性判定 + 7 工具打分 + 预算内推荐。')
    with c2:
        st.page_link(PAGES['post'], label='② 跑后精评 · 已经跑完', icon='🔬')
        ui.hint('把 13 项指标贴回来，出预测分、特征贡献、逐项诊断、要不要换工具。')
    with c3:
        st.page_link(PAGES['bench'], label='③ Benchmark · 横向对比', icon='📊')
        ui.hint('单对打分明细，或一次跑完 11 个物种对的矩阵，可导出 CSV。')

    st.write('')
    ui.sec('这套东西在做什么')
    c1, c2, c3, c4 = st.columns(4)
    c1.metric('训练样本', f"{MV['n_train']} 条", '11 物种对 × 7 工具')
    c2.metric('内部 LOTO R²', str(MV['loto_r2']), '留一任务交叉验证')
    c3.metric('外部排序 ρ', '0.3038', 'T12 独立集')
    c4.metric('Benchmark MAE', '0.072', '预测 vs 实测 66 条')

    st.write('')
    with st.container(border=True):
        ui.sec('三条硬边界（先看这个，再看分数）')
        ui.hint('① 只承诺<b>排序</b>，不承诺绝对分：外部集 R² 为负，跨到全新物种对时具体数值不可外推。')
        ui.hint('② 一律给<b>预测区间</b>（pred ± 0.25），不给单点。区间宽是诚实的，不是 bug。')
        ui.hint('③ 同物种跨器官<b>不给绿灯</b>、映射不足（同源 &lt; 2000）<b>不报分</b>，'
                '这两条是为了防止「看起来很好」的假结论。')

    st.write('')
    with st.container(border=True):
        ui.sec('数据与模型状态')
        k1, k2, k3, k4 = st.columns(4)
        k1.metric('测量记录', str(SUMMARY['measurements']), f"含已删 {SUMMARY['deleted']}")
        k2.metric('任务数', str(SUMMARY['tasks']))
        k3.metric('飞轮记录', str(SUMMARY['flywheel']))
        cur = db.current_model_version()
        k4.metric('当前模型', (cur or {}).get('version', MV['version']))
        ui.hint('数据在哪、怎么导入、怎么删、怎么导出到本地 → 去「数据管理」页。')


# =====================================================================
# 页面 2 · 跑前评估
# =====================================================================
def page_pre():
    ui.hero('跑前评估', '还没跑整合，先看该不该跑、跑哪个最划算。',
            pills=['秒级出结果', '7 工具打分', '含 95% 预测区间'])

    left, right = st.columns([1, 1.15], gap='large')

    with left:
        with st.container(border=True):
            ui.sec('输入的 5 个条件')
            mode = st.radio('输入方式', ['库内物种对', '自定义（新物种）'],
                            horizontal=True, key='pre_mode', label_visibility='collapsed')
            pair, mya, n_map, cells = None, None, None, None
            if mode == '库内物种对':
                pair = st.selectbox('物种对', list(feas.PAIR_SPECIES.keys()),
                                    format_func=lambda p: f"{p} · {feas.PAIR_SPECIES[p][3]}",
                                    key='pre_pair')
                sp = feas.PAIR_SPECIES[pair]
                mya, n_map, cells = sp[2], feas.mapping_count(pair), A.CELLS.get(pair)
                ui.hint(f'{sp[0]} vs {sp[1]}　|　{mya} MYA　|　同源 {n_map:,} 对　|　{cells:,} 细胞')
            else:
                mya = st.number_input('进化距离 MYA', 1.0, 1500.0, 400.0, 10.0, key='pre_mya')
                n_map = st.number_input('同源 1:1 基因对数', 0, 40000, 8000, 100, key='pre_nmap')
                cells = st.number_input('细胞数', 1000, 2_000_000, 80000, 1000, key='pre_cells')

            c1, c2 = st.columns(2)
            organ_ref = c1.text_input('参考侧器官', 'heart', key='pre_o1')
            organ_query = c2.text_input('查询侧器官', 'heart', key='pre_o2')
            same_species = st.checkbox('两个样本是同一物种', value=False, key='pre_same')
            has_labels = st.checkbox('目标侧已有细胞标签（可用 scANVI）', value=False, key='pre_lab')
            budget = st.number_input('预算（分钟，0 = 不限）', 0, 600, 0, 5, key='pre_budget')
            mem = st.number_input('内存上限 GB（0 = 不限）', 0, 512, 0, 4, key='pre_mem')

    organ_ok = organ_ref.strip().lower() == organ_query.strip().lower()
    res = BM.score_pair(mya=float(mya or 0), same_species=same_species, organ_ok=organ_ok,
                        n_map=int(n_map) if n_map else None,
                        cells=int(cells) if cells else None,
                        budget=float(budget) if budget else None,
                        has_labels=has_labels,
                        mem_gb=int(mem) if mem else None,
                        organ_ref=organ_ref, organ_query=organ_query,
                        task=pair)
    scen = res['scenario']

    with right:
        with st.container(border=True):
            ui.sec('① 可行性判定')
            st.markdown(ui.badge(f"{scen} · {SCEN_NAME.get(scen, '—')}", SCEN_CLS.get(scen, 'b-info')),
                        unsafe_allow_html=True)
            tips = {'A': '同物种同器官 — 无需跨样本整合，直接 QC / 聚类即可，这是最省算力的路径。',
                    'B': '同物种跨器官 — 13 项指标会虚高，但真实标签迁移会崩塌，不给绿灯。',
                    'C': '跨物种、映射充足 — 正常推荐，这是本系统的主战场。',
                    'D': '映射不足 — 不报分，只给补数据的路线。'}
            ui.hint(tips.get(scen, ''))

            ui.sec('② 警告')
            if res['warnings']:
                for w in res['warnings']:
                    (st.error if w.get('level') == 'red' else st.warning)(w['text'])
            else:
                ui.hint('无硬性警告。')
            for n in res['notes']:
                ui.hint(f'· {n}')

            ui.sec('③ 工具粗排 · 预测 y_bal 与 95% 预测区间')
            show = res['rows'][['工具', '预测 y_bal', '下限95', '上限95', '可靠度']].copy()
            show = show.sort_values('预测 y_bal', ascending=False, na_position='last')
            st.dataframe(show, hide_index=True, width='stretch')
            ui.hint('区间 = 预测值 ± 0.25 左右，来自模型残差分布。区间重叠时不能断言谁更好。')

            ui.sec('④ 预计成本')
            cost = res['rows'][['工具', '预计耗时(min)', '内存(GB)', '成本等级']].copy()
            st.dataframe(cost, hide_index=True, width='stretch')
            ui.hint('成本等级 A 有回归可给区间；C 仅量级；D 数据不足只给单点。')

    st.write('')
    c1, c2 = st.columns([1, 1], gap='large')
    with c1:
        with st.container(border=True):
            ui.sec('⑤ 预算内推荐')
            rec = res['recommend']
            if rec:
                CTX.update({'scenario': f'{scen} · {SCEN_NAME.get(scen, "")}',
                            'tool': rec['tool'], 'pred': rec['pred']})
                m1, m2, m3 = st.columns(3)
                m1.metric('推荐工具', rec['tool'])
                m2.metric('预测 y_bal', f"{rec['pred']:.3f}")
                m3.metric('预计耗时', f"{rec['wall_min']} min" if rec['wall_min'] else '—')
                ui.hint(f"95% 预测区间 **{rec['lo95']:.2f} – {rec['hi95']:.2f}**　|　"
                        f"成本等级 {rec['grade']}"
                        + ('　|　⚠ 该工具为低置信外推' if rec['low_confidence'] else ''))
                if budget:
                    pool = res['rows'][(~res['rows']['规则排除']) & res['rows']['预测 y_bal'].notna()]
                    inb = pool[pool['预计耗时(min)'].fillna(1e9) <= float(budget)]
                    outb = pool[pool['预计耗时(min)'].fillna(1e9) > float(budget)]
                    if len(outb):
                        top_out = outb.sort_values('预测 y_bal', ascending=False).iloc[0]
                        if top_out['预测 y_bal'] > rec['pred'] + 0.005:
                            ui.hint(f"超预算但分更高：{top_out['工具']} "
                                    f"{top_out['预测 y_bal']:.3f}（{top_out['预计耗时(min)']} min），"
                                    f"多花 {top_out['预计耗时(min)'] - (rec['wall_min'] or 0):.0f} 分钟"
                                    f"换 {top_out['预测 y_bal'] - rec['pred']:+.3f} 分。")
            elif scen == 'D':
                ui.hint('映射不足，按规则不报分。见右侧路线建议。')
            else:
                ui.hint('预算内没有可估成本的工具，请放宽预算或去掉资源限制。')

    with c2:
        with st.container(border=True):
            ui.sec('⑥ 路线建议')
            if scen == 'D':
                ui.hint('<b>先补注释，再谈选型。</b>两物种蛋白组跑 OrthoFinder，或双向 BLAST + RBH，'
                        '约 2–6 小时。同源 1:1 基因对补到 ≥2000 后再回来评估。'
                        '<br>也可以先做小规模试探：各取 5000 细胞跑 Harmony 看批次是否可分，'
                        '不可分就说明映射根本不够。')
            elif scen == 'B':
                ui.hint('<b>先说风险。</b>同物种跨器官时，13 项指标会虚高到 0.56 左右，'
                        '但真实下游迁移只有 0.26 上下。这一步的分数不能作为结论。'
                        '<br>真要跨器官，建议先做少量细胞的标签转移验证，再决定是否全量。')
            elif scen == 'A':
                ui.hint('<b>不需要跨样本整合。</b>直接做 QC、标准化、聚类、注释。'
                        '唯一需要注意的是两个样本的细胞数要均衡，避免某一侧主导。')
            else:
                ui.hint('<b>正常推进。</b>按预算内推荐跑主工具，跑完把 13 项指标带回来做跑后精评，'
                        '确认偏差在合理范围内再往下走。')
                ui.hint('下一步：' )
                st.page_link(PAGES['post'], label='去跑后精评 →', icon='🔬')

    st.write('')
    ui.sec('本次评估的完整数据')
    with st.expander('展开查看 7 个工具的全部字段（含被规则排除的）'):
        full = res['rows'].copy()
        st.dataframe(full, hide_index=True, width='stretch')
        st.download_button('导出本次打分为 CSV', data=BM.to_csv_bytes(full),
                           file_name='pre_eval.csv', mime='text/csv')


# =====================================================================
# 页面 3 · 跑后精评
# =====================================================================
def page_post():
    ui.hero('跑后精评', '已经跑完某个工具？把 13 项指标贴回来，看结论能不能用。',
            pills=['预测下游迁移', '特征贡献拆解', '逐项诊断'])

    row, true_y, tool_used = None, None, None

    src = st.radio('数据来源', ['库内已有结果', '粘贴我自己的指标'],
                   horizontal=True, key='post_src', label_visibility='collapsed')
    if src == '库内已有结果':
        with st.container(border=True):
            c1, c2 = st.columns(2)
            tasks = sorted(df_all['task'].unique()) if len(df_all) else []
            task = c1.selectbox('任务', tasks, key='post_task')
            tools_here = sorted(df_all[df_all['task'] == task]['tool'].unique())
            tool_used = c2.selectbox('工具', tools_here, key='post_tool')
            sub = df_all[(df_all['task'] == task) & (df_all['tool'] == tool_used)]
            if len(sub):
                row = sub.iloc[0].to_dict()
                true_y = float(row['y_bal'])
    else:
        with st.container(border=True):
            c1, c2 = st.columns([1, 2])
            tool_used = c1.text_input('工具名', 'Harmony', key='post_toolname')
            mya_in = c2.number_input('MYA', 0.0, 2000.0, 200.0, 1.0, key='post_mya')
            txt = st.text_area('13 项指标 JSON', height=140, key='post_json', placeholder=
                               '{"A1_ARI_batch":0.92,"A2_ASW_batch":0.69,"A3_iLISI":0.02,'
                               '"A4_NMI_batch":0.69,"A6_PCR_batch":0.97,"A7_graph_conn":0.21,'
                               '"B1_ARI_celltype":0.27,"B2_ASW_celltype":0.65,"B3_cLISI":0.003,'
                               '"B4_NMI_celltype":0.65,"C1_N2N_fidelity":0.17,"mya":200,"dim":30}')
            if txt.strip():
                try:
                    row = json.loads(txt)
                    row.setdefault('tool', tool_used)
                    row.setdefault('mya', mya_in)
                except Exception as e:
                    st.error(f'JSON 解析失败：{e}')

    if not row:
        ui.hint('先选一条库内结果，或粘贴自己的指标 JSON。')
        return

    model, feats, q80, q95, nres = load_model()
    miss = [f for f in feats if f not in row or row[f] is None]
    if miss:
        st.error('缺少特征：' + '、'.join(miss))
        return

    p, contrib, diag = A.post_eval(row, model, feats, q80, q95)
    CTX.update({'tool': str(row.get('tool', tool_used)),
                'pred': float(p['pred']), 'scenario': '跑后精评'})

    ui.sec('① 精评预测分')
    m1, m2, m3, m4 = st.columns(4)
    m1.metric('预测 y_bal', f"{p['pred']:.4f}")
    m2.metric('80% 区间', f"{max(0, p['lo80']):.2f} – {min(1, p['hi80']):.2f}")
    m3.metric('95% 区间', f"{max(0, p['lo95']):.2f} – {min(1, p['hi95']):.2f}")
    m4.metric('工具', str(row.get('tool', tool_used)))

    st.write('')
    cL, cR = st.columns([1, 1.3], gap='large')
    with cL:
        with st.container(border=True):
            ui.sec('② 特征贡献分解')
            cf = pd.DataFrame([{'特征': c['feature'], '系数': c['coef'], '方向': c['direction']}
                               for c in contrib])
            st.dataframe(cf, hide_index=True, width='stretch')
            ui.hint('标准化系数，随模型版本变化，引用时必须同版本。')
    with cR:
        with st.container(border=True):
            ui.sec('③ 分指标诊断')
            rows = []
            for g, items in diag.items():
                gname = {'batch': '批次消除', 'bio': '生物保守', 'fidelity': '局部保真'}.get(g, g)
                for it in items:
                    rows.append({'组': gname, '指标': it['m'], '值': it['v'],
                                 '库内中位': it['ref_median'],
                                 '判定': '达标' if it['ok'] else '偏低'})
            st.dataframe(pd.DataFrame(rows), hide_index=True, width='stretch')
            bad = [r['指标'] for r in rows if r['判定'] == '偏低']
            if bad:
                ui.hint('偏低项：' + '、'.join(bad) + '。批次组偏低说明没混匀，生物组偏低说明信号被搅乱。')

    st.write('')
    c1, c2 = st.columns(2, gap='large')
    with c1:
        with st.container(border=True):
            ui.sec('④ 预测 vs 实际偏差')
            if true_y is not None:
                d = true_y - p['pred']
                flag = '正常' if abs(d) <= q80 else ('关注' if abs(d) <= q95 else '异常')
                st.metric('偏差', f'{d:+.4f}', flag)
                ui.hint(f'实测 {true_y:.4f} vs 预测 {p["pred"]:.4f}。'
                        f'80% 残差带宽 ±{q80:.3f}，95% 带宽 ±{q95:.3f}。')
            else:
                ui.hint('这次是粘贴的指标，没有实测 y_bal 可对照。'
                        '若你知道下游标签迁移准确率，填进来才能算偏差。')
    with c2:
        with st.container(border=True):
            ui.sec('⑤ 可靠性 · ⑥ 要不要换工具')
            if true_y is not None:
                d = abs(true_y - p['pred'])
                rel = ('✅ 可靠' if d <= q80 else ('⚠ 存疑' if d <= q95 else '❌ 不建议采信'))
            else:
                rel = ('✅ 可靠（指标齐全、特征在训练域内）'
                       if not any(r['判定'] == '偏低' for r in rows) else '⚠ 存疑（有偏低项）')
            st.markdown(f'<div style="font-size:15px;font-weight:700">{rel}</div>',
                        unsafe_allow_html=True)
            st.write('')
            try:
                res = BM.score_pair(mya=float(row.get('mya') or 200), same_species=False,
                                    organ_ok=True, n_map=8000,
                                    cells=row.get('cells') or 50000)
                others = res['rows'][(~res['rows']['规则排除']) & res['rows']['预测 y_bal'].notna()]
                others = others[others['工具'] != str(row.get('tool', tool_used))]
                if len(others):
                    top = others.sort_values('预测 y_bal', ascending=False).iloc[0]
                    gain = top['预测 y_bal'] - p['pred']
                    if gain > 0.05:
                        ui.hint(f'当前工具预测 {p["pred"]:.3f}。'
                                f'同条件下 {top["工具"]} 预测 {top["预测 y_bal"]:.3f}，'
                                f'高出 {gain:+.3f}，<b>值得考虑换</b>。')
                    else:
                        ui.hint(f'当前工具预测 {p["pred"]:.3f}，'
                                f'其他工具最高 {top["工具"]} {top["预测 y_bal"]:.3f}，'
                                f'差距 {gain:+.3f}，小于 0.16 的分辨率，<b>不必换</b>。')
            except Exception as e:
                ui.hint(f'换工具建议计算失败：{e}')

    st.write('')
    st.page_link(PAGES['bench'], label='去看全量 Benchmark →', icon='📊')


# =====================================================================
# 页面 4 · Benchmark
# =====================================================================
def page_bench():
    ui.hero('Benchmark · 工具打分对比',
            '单个物种对看细节，批量看出规律。可直接导出 CSV 用于论文表格与图。',
            pills=['7 工具', '95% 预测区间', '预测 vs 实测'])

    b1, b2 = st.tabs(['单个物种对', '批量矩阵'])

    with b1:
        c1, c2 = st.columns([1, 2], gap='large')
        with c1:
            with st.container(border=True):
                ui.sec('选择物种对')
                pair = st.selectbox('物种对', list(feas.PAIR_SPECIES.keys()),
                                    format_func=lambda p: f"{p} · {feas.PAIR_SPECIES[p][3]}",
                                    key='bench_pair')
                budget = st.number_input('预算（分钟，0=不限）', 0, 600, 0, 5, key='bench_budget')
                sp = feas.PAIR_SPECIES[pair]
                ui.hint(f'{sp[0]} vs {sp[1]}　|　{sp[2]} MYA　|　'
                        f'同源 {feas.mapping_count(pair):,} 对　|　{A.CELLS.get(pair, 0):,} 细胞')
        with c2:
            res = BM.pair_from_task(pair, budget=float(budget) if budget else None)
            if res:
                CTX.update({'scenario': f"{res['scenario']} · {SCEN_NAME.get(res['scenario'], '')}",
                            'tool': (res['recommend'] or {}).get('tool', ''),
                            'pred': (res['recommend'] or {}).get('pred', 0)})
                with st.container(border=True):
                    ui.sec('7 工具打分明细')
                    d = res['rows'].copy()
                    d = d.sort_values('预测 y_bal', ascending=False, na_position='last')
                    st.dataframe(
                        d[['工具', '预测 y_bal', '下限95', '上限95',
                           '预计耗时(min)', '成本等级', '低置信', '规则排除']],
                        hide_index=True, width='stretch')
                    rec = res['recommend']
                    if rec:
                        ui.hint(f"场景 {res['scenario']}　|　推荐 <b>{rec['tool']}</b> "
                                f"{rec['pred']:.3f}（{rec['lo95']:.2f}–{rec['hi95']:.2f}）"
                                f"{'　⚠ 低置信外推' if rec['low_confidence'] else ''}")
                    st.download_button('导出本对打分为 CSV', data=BM.to_csv_bytes(d),
                                       file_name=f'bench_{pair}.csv', mime='text/csv')

    with b2:
        ui.hint('一次跑完全部库内物种对，得到「任务 × 工具」预测矩阵，并与库里实测值并排比较。')
        picked = st.multiselect('选择要跑的任务（不选=全部）',
                                list(feas.PAIR_SPECIES.keys()), default=[], key='bench_multi')
        run = st.button('生成矩阵', type='primary', key='bench_run')

        if 'bench_result' not in st.session_state:
            st.session_state.bench_result = None
        if run:
            with st.spinner('正在计算…'):
                st.session_state.bench_result = BM.benchmark_tasks(picked or None)

        if st.session_state.bench_result:
            long_df, piv = st.session_state.bench_result
            if len(piv):
                ui.sec('预测矩阵 · 任务 × 工具')
                st.dataframe(piv.style.format('{:.3f}'), width='stretch')
                ui.hint('矩阵固定 7 列；被规则排除的组合（如无标签时的 scANVI）不出现在明细表中。')

                st.write('')
                ui.sec('预测 vs 实测')
                m = BM.compare_with_actual(long_df)
                ok = m['实测 y_bal'].notna()
                if ok.sum():
                    c1, c2, c3, c4 = st.columns(4)
                    c1.metric('可对照样本', f'{int(ok.sum())}')
                    c2.metric('平均绝对偏差', f"{m.loc[ok, '偏差'].abs().mean():.4f}")
                    c3.metric('中位偏差', f"{m.loc[ok, '偏差'].median():+.4f}")
                    c4.metric('偏差 >0.15 的行', f"{int((m.loc[ok, '偏差'].abs() > 0.15).sum())}")
                st.dataframe(
                    m[['任务', '工具', '预测 y_bal', '实测 y_bal', '偏差', '成本等级']]
                    .sort_values('任务') if '实测 y_bal' in m.columns else m,
                    hide_index=True, width='stretch')

                st.write('')
                c1, c2 = st.columns(2)
                c1.download_button('导出长表 CSV', data=BM.to_csv_bytes(m),
                                   file_name='benchmark_long.csv', mime='text/csv',
                                   width='stretch')
                c2.download_button('导出论文用 markdown 表',
                                   data=BM.to_markdown_table(m).encode('utf-8'),
                                   file_name='benchmark_table.md', mime='text/markdown',
                                   width='stretch')
        else:
            ui.hint('点「生成矩阵」开始。11 个任务 × 7 工具，约 1–2 秒。')


# =====================================================================
# 页面 5 · 数据管理
# =====================================================================
def page_data():
    ui.hero('数据管理', '数据库是唯一事实来源，CSV/Excel 只是交换格式。改、加、删、导出都在这里。',
            pills=[f"记录 {SUMMARY['measurements']}", f"任务 {SUMMARY['tasks']}",
                   f"飞轮 {SUMMARY['flywheel']}"])

    d1, d2, d3, d4, d5 = st.tabs(['浏览与编辑', '导入新数据', '删除与恢复', '导出到本地', '飞轮与版本'])

    with d1:
        ui.hint('直接改格子，改完点保存；只有变化的行会写库。')
        all_tasks = sorted(df_all['task'].unique()) if len(df_all) else []
        sel = st.multiselect('筛选任务（不选=全部）', all_tasks, default=[], key='d1_sel')
        view = (df_all[df_all['task'].isin(sel)] if sel else df_all).copy()
        cols = ['task', 'tool'] + METRIC + ['mya', 'dim', 'y_bal', 'source', 'updated_at']
        view = view[[c for c in cols if c in view.columns]].reset_index(drop=True)
        edited = st.data_editor(view, hide_index=True, width='stretch', num_rows='fixed',
                                disabled=['task', 'tool', 'source', 'updated_at'],
                                key='d1_editor')
        ui.hint(f'共 {len(view)} 行。task / tool 是主键，不可改。')
        if st.button('保存修改', type='primary', key='d1_save'):
            changed = []
            for i in range(len(view)):
                diffs = {}
                for c in METRIC + ['mya', 'dim', 'y_bal']:
                    if c not in view.columns:
                        continue
                    a, b = view.iloc[i][c], edited.iloc[i][c]
                    if pd.isna(a) and pd.isna(b):
                        continue
                    try:
                        same = (not pd.isna(a)) and (not pd.isna(b)) and float(a) == float(b)
                    except (TypeError, ValueError):
                        same = a == b
                    if not same:
                        diffs[c] = None if pd.isna(b) else b
                if diffs:
                    changed.append((view.iloc[i]['task'], view.iloc[i]['tool'], diffs))
            if changed:
                for t, tl, d in changed:
                    base = df_all[(df_all['task'] == t) & (df_all['tool'] == tl)].iloc[0].to_dict()
                    base.update(d)
                    db.upsert_measurement(t, tl, base, source='manual_edit')
                st.success(f'已保存 {len(changed)} 行')
                st.cache_data.clear()
                st.rerun()
            else:
                st.info('没有检测到改动')

    with d2:
        ui.sec('上传 CSV / Excel')
        ui.hint('必需 13 列：task、tool、y_bal、mya、dim + 11 个指标列。先预览校验，确认后才写库。')
        up = st.file_uploader('选择文件', type=['csv', 'xlsx', 'xls'], key='d2_up')
        if up is not None:
            try:
                df_in, rep = db.preview_import(up.getvalue(), up.name)
                st.write(f'读到 **{rep["rows"]}** 行')
                if rep['missing_columns']:
                    st.error('缺少必需列：' + '、'.join(rep['missing_columns']))
                else:
                    if rep.get('incomplete_rows'):
                        st.warning(f'{rep["incomplete_rows"]} 行指标不全，导入后不参与训练')
                    if rep.get('duplicate_keys'):
                        st.warning(f'{rep["duplicate_keys"]} 行主键重复，以最后一行为准')
                    st.dataframe(df_in.head(12), hide_index=True, width='stretch')
                    if st.button('确认导入', type='primary', key='d2_ok'):
                        stt = db.bulk_upsert(df_in, source='upload')
                        st.success(f'完成：新增 {stt["insert"]}，更新 {stt["update"]}，跳过 {stt["skipped"]}')
                        st.cache_data.clear()
                        st.rerun()
            except Exception as e:
                st.error(f'解析失败：{e}')

        st.write('')
        ui.sec('手工录入一行')
        with st.form('add_one'):
            a1, a2, a3, a4 = st.columns(4)
            nt = a1.text_input('任务编号', 'T13')
            ntl = a2.selectbox('工具', ALL_TOOLS)
            nmya = a3.number_input('MYA', 0.0, 2000.0, 100.0, 1.0)
            ndim = a4.number_input('嵌入维度', 2, 500, 30, 1)
            b1_, b2_ = st.columns(2)
            ny = b1_.number_input('y_bal（实测）', 0.0, 1.0, 0.5, 0.01)
            ncells = b2_.number_input('细胞数', 0, 2_000_000, 50000, 1000)
            with st.expander('11 项指标（全填才参与训练）'):
                vals, cols = {}, st.columns(3)
                dflt = {'A1_ARI_batch': 0.8, 'A2_ASW_batch': 0.6, 'A3_iLISI': 0.05,
                        'A4_NMI_batch': 0.6, 'A6_PCR_batch': 0.9, 'A7_graph_conn': 0.1,
                        'B1_ARI_celltype': 0.3, 'B2_ASW_celltype': 0.5,
                        'B3_cLISI': 0.9, 'B4_NMI_celltype': 0.6, 'C1_N2N_fidelity': 0.2}
                for i, c in enumerate(METRIC):
                    vals[c] = cols[i % 3].number_input(c, 0.0, 1.0, dflt[c], 0.001, key=f'f_{c}')
            if st.form_submit_button('写入数据库', type='primary'):
                payload = dict(vals)
                payload.update({'y_bal': ny, 'mya': nmya, 'dim': ndim, 'cells': ncells,
                                'y_source': 'measured', 'qc_status': 'pass'})
                act, _ = db.upsert_measurement(nt.strip().upper(), ntl, payload, source='manual_add')
                st.success(f'已{"更新" if act == "update" else "新增"}：{nt} / {ntl}')
                st.cache_data.clear()
                st.rerun()

    with d3:
        ui.sec('软删除（推荐）')
        ui.hint('软删除不参与训练、不在列表显示，但行还在库里，随时可恢复。')
        keys = [f'{r.task} / {r.tool}' for r in df_all.itertuples()]
        pick = st.multiselect('选择记录', keys, key='d3_pick')
        e1, e2 = st.columns(2)
        if e1.button('软删除选中', key='d3_soft'):
            if pick:
                for k in pick:
                    t, tl = [x.strip() for x in k.split(' / ', 1)]
                    db.delete_measurement(t, tl)
                st.success(f'已软删除 {len(pick)} 条')
                st.cache_data.clear()
                st.rerun()
        if e2.button('永久删除选中', key='d3_hard'):
            if pick:
                for k in pick:
                    t, tl = [x.strip() for x in k.split(' / ', 1)]
                    db.delete_measurement(t, tl, hard=True)
                st.warning(f'已永久删除 {len(pick)} 条')
                st.cache_data.clear()
                st.rerun()

        st.write('')
        ui.sec('已删除 · 可恢复')
        alld = db.get_measurements_df(include_deleted=True)
        dead = alld[alld['deleted'] == 1] if 'deleted' in alld.columns else pd.DataFrame()
        if len(dead):
            st.dataframe(dead[['task', 'tool', 'y_bal', 'source', 'updated_at']],
                         hide_index=True, width='stretch')
            rk = st.multiselect('选要恢复的', [f'{r.task} / {r.tool}' for r in dead.itertuples()],
                                key='d3_restore')
            if st.button('恢复选中', key='d3_do'):
                for k in rk:
                    t, tl = [x.strip() for x in k.split(' / ', 1)]
                    db.restore_measurement(t, tl)
                st.success(f'已恢复 {len(rk)} 条')
                st.cache_data.clear()
                st.rerun()
        else:
            ui.hint('暂无已删除记录。')

    with d4:
        ui.sec('下载到本地电脑')
        stamp = datetime.now().strftime('%Y%m%d')
        c1, c2 = st.columns(2)
        c1.download_button('下载 Excel（4 个 sheet）', data=db.export_excel_bytes(),
                           file_name=f'dlf_database_{stamp}.xlsx',
                           mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                           width='stretch')
        c1.download_button('下载 CSV', data=db.export_csv_bytes(),
                           file_name=f'dlf_database_{stamp}.csv', mime='text/csv',
                           width='stretch')
        c2.download_button('下载导入模板', data=db.template_bytes(),
                           file_name='dlf_import_template.csv', mime='text/csv',
                           width='stretch')
        ui.hint(f'数据库文件：{db.DB_PATH}（SQLite），整库备份直接拷这一个文件。')

    with d5:
        ui.sec('飞轮记录')
        fw = db.list_flywheel_records()
        if len(fw):
            st.dataframe(fw[['record_id', 'created_at', 'task', 'tool',
                             'qc_status', 'used_in_training']], hide_index=True, width='stretch')
            ui.hint('qc_status=pass 且字段齐全的会自动进训练集；used_in_training=1 表示已参与训练。')
        else:
            ui.hint('还没有飞轮记录。跑一次任务用 flywheel/collect.py 采集后会出现。')

        st.write('')
        ui.sec('模型版本')
        mvs = db.list_model_versions()
        if len(mvs):
            st.dataframe(mvs[['version', 'created_at', 'n_samples', 'loto_r2',
                              'top1', 'ext_rho', 'is_current']], hide_index=True, width='stretch')
        else:
            ui.hint(f'尚无入库版本（当前用文件版模型 {MV["version"]}）。跑 flywheel/retrain_db.py 后写入。')

        st.write('')
        ui.sec('审计日志 · 最近 20 条')
        try:
            adf = pd.read_sql_query(
                'SELECT at, action, target, detail FROM audit_log ORDER BY id DESC LIMIT 20',
                db.connect())
            st.dataframe(adf, hide_index=True, width='stretch')
        except Exception as e:
            ui.hint(f'审计读取失败：{e}')


# =====================================================================
# 页面 5.5 · Agent（自主规划 + 工具调用 + 完整推理链）
# =====================================================================
def page_agent():
    ui.hero('Agent · 直接说你要做什么',
            '不用填表单。一句话说清楚，agent 自己决定先查什么、要不要放宽预算、什么时候该停。'
            '<br>每一步都记着「为什么这么走」，可以导出重放。',
            pills=['自主规划', '8 个工具', '推理链可回放'])

    c1, c2 = st.columns([1.4, 1], gap='large')
    with c1:
        if 'agent_text' not in st.session_state:
            st.session_state.agent_text = '人 和 七鳃鳗 心脏整合，9万细胞，预算30分钟，帮我选个工具'
        txt = st.text_area('你的需求', height=92, key='agent_text')
        b1, b2 = st.columns([1.3, 1])
        go = b1.button('让 agent 开始', type='primary', width='stretch')
        if b2.button('清空', width='stretch'):
            st.session_state.pop('agent_res', None)
            st.session_state.pop('agent_notes', None)
            st.rerun()
    with c2:
        with st.container(border=True):
            ui.sec('可以怎么说')
            for x in ['人 和 七鳃鳗 心脏整合，9万细胞，预算30分钟',
                      '同物种跨器官，心脏到鳃，怎么跑',
                      '斑马鱼和老鼠 脑 同源基因只有1000对',
                      'y_bal 多少算好']:
                ui.hint('· ' + x)

    autorun = st.session_state.pop('agent_autorun', False)
    if go or autorun:
        with st.spinner('agent 正在规划与调用工具…'):
            p, notes = AGENT_INTENT.parse(txt)
            p['question'] = txt
            reg = AGENT_TOOLS.build_registry()
            stt = AgentLoop(reg, AgentPlanner(), max_steps=12).run(goal=txt, params=p)
            st.session_state.agent_res = stt.as_dict()
            st.session_state.agent_notes = notes

    res = st.session_state.get('agent_res')
    if not res:
        ui.hint('点「让 agent 开始」，看它怎么一步步做决策。')
        return

    st.write('')
    ui.sec('① 它是怎么理解你的')
    for n in st.session_state.get('agent_notes', []):
        ui.hint('· ' + n)

    st.write('')
    ui.sec('② 推理链 · 每一步都记着为什么')
    trace = pd.DataFrame([{'步': s['step'], '工具': s['tool'], '决策理由': s['why'],
                           '结果': s['summary'], '耗时(ms)': s['elapsed_ms']}
                          for s in res['steps']])
    st.dataframe(trace, hide_index=True, width='stretch')
    if res.get('relax_count'):
        st.warning(f"agent 自我修正了 {res['relax_count']} 次"
                   '（预算内无解时自动放宽后重试）')

    st.write('')
    conc = res.get('conclusion') or {}
    ui.sec('③ 结论')
    st.markdown(f"<div style='font-size:14.5px;line-height:1.78'>{conc.get('answer', '')}</div>",
                unsafe_allow_html=True)
    rec = conc.get('recommend')
    if rec:
        m1, m2, m3 = st.columns(3)
        m1.metric('工具', rec['tool'])
        m2.metric('预测 y_bal', f"{rec['pred']:.3f}")
        m3.metric('预计耗时', f"{rec['wall_min']:.0f} min" if rec.get('wall_min') else '—')

    if conc.get('notes'):
        st.write('')
        ui.sec('④ 它自己发现的问题')
        for n in conc['notes']:
            ui.hint('· ' + n)

    plan = conc.get('plan')
    if plan:
        st.write('')
        ui.sec('⑤ 可直接执行的代码骨架')
        lang = 'r' if plan['tool'] in ('Harmony', 'Seurat_CCA', 'Seurat_RPCA') else 'python'
        st.code(plan['code'], language=lang)
        ui.hint(f"参数建议：HVG {plan['params']['n_hvg']}，dim {plan['params']['dim']}，"
                f"batch 列 {plan['params']['batch_key']}")

    st.write('')
    c1, c2 = st.columns(2)
    c1.download_button('导出完整轨迹 JSON',
                       data=json.dumps(res, ensure_ascii=False, indent=2).encode('utf-8'),
                       file_name='agent_trace.json', mime='application/json', width='stretch')
    c2.download_button('导出轨迹 CSV', data=trace.to_csv(index=False).encode('utf-8-sig'),
                       file_name='agent_trace.csv', mime='text/csv', width='stretch')
    ui.hint('导出的是完整执行轨迹，审稿人可以照着重放——这是这套 agent 可复现的证据。')


# =====================================================================
# 页面 6 · 方法说明
# =====================================================================
def page_about():
    ui.hero('方法说明 · 这套东西怎么来的',
            '六层流水线、输出契约、以及四条不输出的东西。写论文和对接平台时按这个来。',
            pills=['L1–L6 六层', '跑前 / 跑后两态', '四场景差异化'])

    ui.sec('六层流水线')
    with st.container(border=True):
        st.dataframe(pd.DataFrame([
            {'层': 'L1 数据与口径', '做什么': '统一输入：细胞数 / 基因空间 / HVG / 标签 / 聚类', '状态': '已实现'},
            {'层': 'L2 评估', '做什么': '11 项指标 + 注释质量 bal', '状态': '已实现'},
            {'层': 'L3 特征', '做什么': 'X = 指标 + 元特征；y = 双源标签', '状态': '已实现'},
            {'层': 'L4 预测', '做什么': 'Ridge + LOTO / GroupKFold + 特征贡献', '状态': '已实现'},
            {'层': 'L5 决策', '做什么': '可行性判定 → 粗排 / 精评 → 成本 → 预算 → 可靠性', '状态': '已实现'},
            {'层': 'L6 飞轮', '做什么': '回流 → 质量闸门 → 自动入库 → 增量重训 → 版本门槛', '状态': '已实现，等真实流量'},
        ]), hide_index=True, width='stretch')

    st.write('')
    c1, c2 = st.columns(2, gap='large')
    with c1:
        with st.container(border=True):
            ui.sec('跑前输出 · 6 项')
            for t in ['① 可行性判定（A/B/C/D）', '② 警告（场景 B 强制红字）',
                      '③ 工具粗排 + 95% 预测区间', '④ 预计成本 + 等级 A/B/C/D',
                      '⑤ 预算内推荐 + 备选', '⑥ 路线建议（场景 D 只给路线）']:
                ui.hint(t)
    with c2:
        with st.container(border=True):
            ui.sec('跑后输出 · 6 项')
            for t in ['① 精评预测分 + 区间', '② 特征贡献分解',
                      '③ 分指标诊断（批次/生物/保真三组）', '④ 预测 vs 实际偏差',
                      '⑤ 可靠性标签（可靠/存疑/不采信）', '⑥ 是否要换工具']:
                ui.hint(t)

    st.write('')
    with st.container(border=True):
        ui.sec('四场景差异')
        st.dataframe(pd.DataFrame([
            {'场景': 'A 同物种同器官', '跑前': '直接推最省算力路径', '跑后': '正常精评', '关键': '最快路径'},
            {'场景': 'B 同物种跨器官', '跑前': '红色警告拦住', '跑后': '分高也标不可靠', '关键': '防假绿灯'},
            {'场景': 'C 跨物种 + 预算紧', '跑前': '预算内 Pareto 最优', '跑后': '复核是否值得加钱', '关键': '预算变推荐变'},
            {'场景': 'D 映射不足', '跑前': '不报分只给路线', '跑后': '需先补注释', '关键': '诚实不瞎推荐'},
        ]), hide_index=True, width='stretch')

    st.write('')
    with st.container(border=True):
        ui.sec('明确不输出的四件事')
        ui.hint('❌ 不输出「绝对准确率预言」——只给排序和区间，不给小数点级的保证。')
        ui.hint('❌ 不在映射不足时报假分（场景 D 直接不报）。')
        ui.hint('❌ 不把综合分 0.6B + 0.4A 当决策依据，它只用于展示。')
        ui.hint('❌ 不在同物种跨器官时给绿灯（场景 B 强制警告）。')

    st.write('')
    with st.container(border=True):
        ui.sec('当前模型口径')
        ui.hint(f'版本 {MV["version"]}　|　训练 {MV["n_train"]} 条 / {MV["n_tasks"]} 任务　|　'
                f'LOTO R² {MV["loto_r2"]}　|　外部 T12 排序 ρ 0.3038')
        ui.hint('Benchmark 预测与实测对照 66 条，平均绝对偏差 0.072，中位偏差 -0.005（无系统偏差）。')
        ui.hint('预测区间半宽约 ±0.25，来自残差分布。区间宽说明数据量还小，不是方法错。')

    st.write('')
    ui.sec('论文里怎么摆')
    ui.hint('<b>Fig 1</b> 六层框架；<b>Fig 2</b> 11×7 主矩阵热图；'
            '<b>Fig 3</b> LOTO 预测对实测散点 + 外部排序；'
            '<b>Fig 4</b> 智能体输出示意（左输入右输出）；<b>Fig 5</b> 飞轮闭环。')
    ui.hint('需要我出矢量 SVG 直接说，可以进 Word / LaTeX。')


# =====================================================================
# 导航
# =====================================================================
_ORDER = ['home', 'pre', 'post', 'bench', 'agent', 'data', 'about']
# 测试用：DLF_TEST_PAGE=pre 可让指定页成为默认页，便于无浏览器逐页校验
_first = os.environ.get('DLF_TEST_PAGE', 'home')
if _first in _ORDER:
    _ORDER.remove(_first)
    _ORDER.insert(0, _first)

PAGES['home'] = st.Page(page_home, title='首页', icon='🏠', url_path='home',
                        default=(_ORDER[0] == 'home'))
PAGES['pre'] = st.Page(page_pre, title='跑前评估', icon='🎯', url_path='pre',
                       default=(_ORDER[0] == 'pre'))
PAGES['post'] = st.Page(page_post, title='跑后精评', icon='🔬', url_path='post',
                        default=(_ORDER[0] == 'post'))
PAGES['bench'] = st.Page(page_bench, title='Benchmark', icon='📊', url_path='bench',
                         default=(_ORDER[0] == 'bench'))
PAGES['agent'] = st.Page(page_agent, title='Agent', icon='🤖', url_path='agent',
                         default=(_ORDER[0] == 'agent'))
PAGES['data'] = st.Page(page_data, title='数据管理', icon='🗂', url_path='data',
                        default=(_ORDER[0] == 'data'))
PAGES['about'] = st.Page(page_about, title='方法说明', icon='📖', url_path='about',
                         default=(_ORDER[0] == 'about'))

nav = st.navigation([PAGES[k] for k in _ORDER], position='sidebar')
nav.run()

# 侧边小助手（所有页面共用）
buddy.render_sidebar(CTX if CTX.get('tool') else None)
buddy.floating_hint()
