#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""规划器：agent 的大脑

它不是按固定顺序跑流水线，而是每一步看当前状态再决定下一步。具体体现在：

  1. 场景 D（映射不足）→ 跳过打分，只查邻近实测 + 给路线，因为报分就是误导
  2. 场景 A（同物种同器官）→ 直接收尾，不做无意义的工具排序
  3. 预算内无解 → 自己把预算放宽 1.5 倍重试，最多两次，并在推理链里记账
  4. 得到推荐后 → 主动去库里找同任务/邻近实测来校正预测
  5. 用户问的是概念 → 只查知识库，不浪费算力调模型
  6. 用户要执行方案 → 才生成代码骨架

判断依据全部来自 AgentState.evidence，同一输入必得同一条轨迹（可复现）。
"""

from typing import Any, Dict


class Planner:
    MAX_RELAX = 2
    RELAX_FACTOR = 1.5

    # ------------------------------------------------------------ 初始化
    def init(self, st):
        p = st.params
        p.setdefault('budget_min', None)
        p.setdefault('cells', 50000)
        p.setdefault('same_species', False)
        p.setdefault('organ_ok', True)
        p.setdefault('n_map', None)
        p.setdefault('has_labels', False)
        p.setdefault('mya', 0.0)
        p.setdefault('task', None)

        # 意图判定：有指标=跑后；只问了句话、且没有任何选型线索=概念问答；
        # 任何选型线索（物种对/距离/映射/log 方案/同物种/跨器官）都按跑前处理
        has_selection = bool(
            p.get('task') or p.get('mya') or p.get('n_map')
            or p.get('want_plan') or p.get('same_species')
            or (p.get('organ_ok') is False)
        )
        if p.get('metrics'):
            intent = 'post'
        elif p.get('question') and not has_selection:
            intent = 'explain'
        else:
            intent = 'pre'
        st.evidence['intent'] = intent
        st.evidence['budget_orig'] = p.get('budget_min')

    # ------------------------------------------------------------ 决策
    def next(self, st) -> Dict[str, Any]:
        ev, p = st.evidence, st.params

        # ---- 意图：问概念，只查知识库
        if ev['intent'] == 'explain':
            if 'kb' not in ev:
                return {'tool': 'search_kb', 'args': {'query': p.get('question', '')},
                        'why': '用户问的是概念，先查知识库，不必调模型打分'}
            return {'done': True, 'conclusion': self._kb_conclusion(st)}

        # ---- 第一步永远是判场景：场景决定后面走哪条路
        if 'feas' not in ev:
            return {'tool': 'check_feasibility',
                    'args': {'same_species': p['same_species'], 'organ_ok': p['organ_ok'],
                             'n_map': p['n_map'], 'has_labels': p['has_labels'],
                             'budget_min': p['budget_min'],
                             'organ_ref': p.get('organ_ref', 'heart'),
                             'organ_query': p.get('organ_query', 'heart')},
                    'why': '先判场景 A/B/C/D——场景决定要不要打分、能不能给推荐'}

        scen = ev['feas'].get('scenario')
        st.scenario = scen

        # ---- 场景 A：不需要整合
        if scen == 'A':
            return {'done': True, 'conclusion': self._conclusion_A(st)}

        # ---- 场景 D：映射不足，不报分
        if scen == 'D':
            if 'measured' not in ev:
                return {'tool': 'query_measured', 'args': {'mya': p['mya']},
                        'why': '映射不足按规则不报分，但可以先查邻近物种的实测值作参考'}
            return {'done': True, 'conclusion': self._conclusion_D(st)}

        # ---- 场景 B / C：打分
        if 'score' not in ev:
            return {'tool': 'score_tools',
                    'args': {'mya': p['mya'], 'same_species': p['same_species'],
                             'organ_ok': p['organ_ok'], 'n_map': p['n_map'],
                             'cells': p['cells'], 'budget_min': p['budget_min'],
                             'has_labels': p['has_labels']},
                    'why': (f'场景 {scen}，可以对 7 个工具做量化排序'
                            if scen == 'C' else '场景 B 仍需打分，但结论会标不可信')}

        score = ev['score']
        rec = score.get('recommend')

        # ---- 自我修正：预算内无解 → 放宽预算重试
        if (not rec) and p.get('budget_min') and st.relax_count < self.MAX_RELAX:
            new_budget = round(float(p['budget_min']) * self.RELAX_FACTOR)
            st.relax_count += 1
            st.note(f'预算 {p["budget_min"]:.0f} 分钟内无可用工具，'
                    f'自动放宽到 {new_budget} 分钟重试（第 {st.relax_count} 次）')
            p['budget_min'] = new_budget
            ev.pop('score', None)
            return {'tool': 'score_tools',
                    'args': {'mya': p['mya'], 'same_species': p['same_species'],
                             'organ_ok': p['organ_ok'], 'n_map': p['n_map'],
                             'cells': p['cells'], 'budget_min': new_budget,
                             'has_labels': p['has_labels']},
                    'why': f'预算内没有可用工具，放宽到 {new_budget} 分钟重新评估'}

        # ---- 有推荐就查实测，用真实数据校正预测
        if 'measured' not in ev and (rec or scen == 'B'):
            return {'tool': 'query_measured',
                    'args': {'task': p.get('task'),
                             'tool': (rec or {}).get('tool'),
                             'mya': p['mya']},
                    'why': '拿到推荐后，先去库里找同任务或邻近物种的实测值，实测比预测可信'}

        # ---- 跑后：逐项诊断
        if ev['intent'] == 'post' and 'diag' not in ev:
            return {'tool': 'diagnose_metrics', 'args': {'metrics': p['metrics']},
                    'why': '用户提供了实测指标，逐项诊断找出偏低的维度'}

        # ---- 要执行方案才生成代码（B 场景除外：还没排除风险，不该给执行方案）
        if p.get('want_plan') and 'plan' not in ev:
            if st.scenario == 'B':
                st.note('你要求执行方案，但当前是同物种跨器官（场景 B），'
                        '在没做小规模验证之前不建议直接给全量执行方案，先确认风险。')
            else:
                target = (rec or {}).get('tool') or p.get('force_tool') or 'Harmony'
                return {'tool': 'make_execution_plan',
                        'args': {'tool': target, 'cells': p['cells']},
                        'why': f'用户要可直接执行的方案，为 {target} 生成参数与代码骨架'}

        # ---- 收尾
        return {'done': True, 'conclusion': self._conclusion(st)}

    # ------------------------------------------------------------ 观察
    def reflect(self, st, result):
        ev = st.evidence
        tool = st.steps[-1].tool if st.steps else ''
        if not result.get('ok', True):
            st.note(f'{tool} 执行失败：{result.get("error", "")[:120]}')
            # 失败不中断，planner 下一轮会跳过该分支继续
            ev.setdefault('_failed', []).append(tool)
            return
        key = {'check_feasibility': 'feas', 'score_tools': 'score',
               'query_measured': 'measured', 'diagnose_metrics': 'diag',
               'search_kb': 'kb', 'make_execution_plan': 'plan',
               'record_decision': 'record'}.get(tool)
        if key:
            ev[key] = result

        # 反思：最高分不等于推荐时，把原因记下来，结论里要解释
        if tool == 'score_tools':
            rows = result.get('tools') or []
            scored = [r for r in rows if r.get('预测 y_bal') is not None
                      and not r.get('规则排除')]
            if scored:
                top = max(scored, key=lambda r: r['预测 y_bal'])
                rec = result.get('recommend')
                if rec and top['工具'] != rec['tool']:
                    st.note(f'最高分是 {top["工具"]}（{top["预测 y_bal"]:.3f}），'
                            f'但推荐 {rec["tool"]}（{rec["pred"]:.3f}）——'
                            '因为最高分那个工具处于低置信外推，不作为首选')
                elif not rec:
                    st.note(f'最高分 {top["工具"]}（{top["预测 y_bal"]:.3f}），'
                            '按场景规则不给推荐')

    # ------------------------------------------------------------ 结论生成
    def _base(self, st):
        ev = st.evidence
        return {'scenario': st.scenario,
                'feasibility': ev.get('feas', {}),
                'warnings': ev.get('feas', {}).get('warnings', []),
                'score': ev.get('score'),
                'measured': ev.get('measured'),
                'diagnosis': ev.get('diag'),
                'plan': ev.get('plan'),
                'relax_count': st.relax_count,
                'notes': st.notes,
                'steps': len(st.steps)}

    def _conclusion_A(self, st):
        c = self._base(st)
        c['recommend'] = None
        c['answer'] = ('同物种同器官，不需要跨样本整合。直接做 QC、标准化、聚类、注释即可；'
                       '两个样本细胞数要均衡，避免一侧主导。')
        return c

    def _conclusion_D(self, st):
        c = self._base(st)
        c['recommend'] = None
        m = st.evidence.get('measured') or {}
        c['answer'] = ('同源 1:1 基因对不足 2000，按规则不报分——报出来的分会误导你。'
                       '先补同源映射（OrthoFinder 或双向 BLAST + RBH，约 2–6 小时），'
                       '补到 2000 以上再回来评估。'
                       + (f' 参考：{m.get("summary", "")}' if m.get('found') else ''))
        return c

    def _conclusion(self, st):
        ev, p = st.evidence, st.params
        c = self._base(st)
        score = ev.get('score') or {}
        rec = score.get('recommend')

        if st.scenario == 'B' and rec:
            # B 场景引擎已不给推荐，这里兜底
            rec = None

        c['recommend'] = rec
        lines = []

        if rec:
            lines.append(f"建议用 {rec['tool']}：预测 y_bal {rec['pred']:.3f}"
                         f"（95% 区间 {rec['lo95']:.2f}–{rec['hi95']:.2f}）"
                         f"，预计 {rec['wall_min']:.0f} 分钟，成本等级 {rec['grade']}。")
        elif st.scenario == 'B':
            lines.append('场景 B（同物种跨器官）：不给推荐。13 项指标会虚高到 0.56 左右，'
                         '但真实下游标签迁移只有 0.26 上下。'
                         '注意：库里的 y_bal 是 11 项指标的综合分，在这种场景下它本身就会被抬高——'
                         '「指标看起来不错」恰恰是这里最危险的地方。')
        else:
            lines.append('当前条件下没有可推荐的工具。')

        m = ev.get('measured') or {}
        if m.get('found'):
            lines.append(f"库里对照：{m.get('summary', '')}。")
            if rec:
                gap = abs(float(m.get('y_bal') or 0) - rec['pred'])
                if gap > 0.15:
                    lines.append(f'注意预测与实测差 {gap:.2f}，超过 0.15 的分辨率，'
                                 '以实测为准。')

        if st.relax_count:
            lines.append(f'（原始预算 {ev.get("budget_orig")} 分钟内无解，'
                         f'已自动放宽 {st.relax_count} 次到 {p.get("budget_min")} 分钟。）')

        d = ev.get('diag') or {}
        if d.get('weak'):
            lines.append('指标偏低项：' + '、'.join(d['weak'][:5])
                         + '。批次组偏低说明没混匀，生物组偏低说明信号被搅乱。')

        if ev.get('plan'):
            lines.append(f"执行方案已生成：HVG {ev['plan']['params']['n_hvg']}，"
                         f"dim {ev['plan']['params']['dim']}，代码骨架见下。")

        c['answer'] = ' '.join(lines)
        return c

    def _kb_conclusion(self, st):
        kb = st.evidence.get('kb') or {}
        return {'scenario': None, 'recommend': None,
                'answer': kb.get('text', '知识库里没有找到相关内容。'),
                'kb_title': kb.get('title', ''),
                'found': kb.get('found', False),
                'notes': st.notes, 'steps': len(st.steps)}
