#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自然语言 → 结构化参数（规则解析，不依赖 LLM）

为什么不接大模型：这一步只做信息抽取，规则足够、确定性强、可复现。
论文里也好写——不引入外部模型的不确定性，审稿人不会问「prompt 变了结果变不变」。

对外只暴露 parse(text) -> (params, 说明列表)
说明列表会展示给用户，告诉他 agent 把你这句话理解成了什么，方便纠正。
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEPLOY = ROOT
sys.path.insert(0, f'{DEPLOY}/scripts')
sys.path.insert(0, f'{ROOT}/dlfkit')      # feasibility / dlf_predict 在 dlfkit 里

import feasibility as feas   # noqa: E402

ORGANS = {
    'heart': ['心脏', '心'], 'gill': ['鳃', '鱼鳃'], 'body': ['身体', '躯干'],
    'brain': ['脑'], 'liver': ['肝'], 'kidney': ['肾'], 'muscle': ['肌肉'],
    'skin': ['皮肤'], 'blood': ['血'], 'intestine': ['肠'], 'lung': ['肺'],
    'embryo': ['胚胎'], 'testis': ['睾丸'], 'ovary': ['卵巢'],
}


def _find_organ(text):
    for eng, cn in ORGANS.items():
        for w in cn:
            if w in text:
                return eng
        if eng in text.lower():
            return eng
    return None


def _find_budget(text):
    """返回分钟数；识别「30分钟」「半小时」「2小时」「1.5h」。"""
    if '不限' in text or '没有预算' in text or '不限时间' in text:
        return None, '预算：不限制'
    m = re.search(r'(\d+(?:\.\d+)?)\s*(分钟|min|mins|小时|h|hour)', text.lower())
    if m:
        v = float(m.group(1))
        if '小时' in m.group(2) or m.group(2) in ('h', 'hour'):
            return v * 60, f'预算：{v * 60:.0f} 分钟（识别自「{m.group(0)}」）'
        return v, f'预算：{v:.0f} 分钟'
    if '半小时' in text:
        return 30, '预算：30 分钟（识别自「半小时」）'
    return None, '预算：未提及，按不限制处理'


def _find_cells(text):
    m = re.search(r'(\d+(?:\.\d+)?)\s*万', text)
    if m:
        return int(float(m.group(1)) * 10000), f'细胞数：{int(float(m.group(1)) * 10000):,}'
    m = re.search(r'(\d{3,})\s*(个)?细胞', text)
    if m:
        return int(m.group(1)), f'细胞数：{int(m.group(1)):,}'
    return None, '细胞数：未提及，按 50000 估'


def _find_nmap(text):
    m = re.search(r'(?:同源|映射|1:1)[^\d]{0,6}(\d{3,})', text)
    if m:
        return int(m.group(1)), f'同源基因对：{int(m.group(1)):,}'
    m = re.search(r'(\d{3,})\s*(?:对|个)?(?:同源|基因)', text)
    if m:
        return int(m.group(1)), f'同源基因对：{int(m.group(1)):,}'
    if '映射不足' in text or '没有映射' in text:
        return 1200, '同源基因对：按「映射不足」取 1200'
    return None, '同源基因对：未提及'


def _find_pair(text):
    """在库内 11 个物种对里找匹配。

    PAIR_SPECIES 存的是拉丁学名（Homo_sapiens / Lethenteron_reissneri），
    中文名在第 4 列（「人-七鳃鳗 心脏」），所以两条都要认。
    返回 (pair, mya, 说明)。
    """
    low = text.lower()
    best = None   # (命中长度, pair, mya, 说明)

    for pair, spec in feas.PAIR_SPECIES.items():
        # ---- 中文别名
        label = str(spec[3]) if len(spec) > 3 else ''
        cn_part = label.split(' ')[0] if label else ''
        parts = [x for x in cn_part.split('-') if x]
        if len(parts) == 2 and all(x in text for x in parts):
            score = len(parts[0]) + len(parts[1])
            if best is None or score > best[0]:
                best = (score, pair, spec[2],
                        f'物种对：命中库内 {pair}（{label}，{spec[2]} MYA）')
            continue

        # ---- 拉丁学名（整名或属名前 4 字母）
        s1, s2 = str(spec[0]).lower(), str(spec[1]).lower()
        g1, g2 = s1.split('_')[0], s2.split('_')[0]
        if (s1 in low or (len(g1) >= 4 and g1[:4] in low)) and \
           (s2 in low or (len(g2) >= 4 and g2[:4] in low)):
            score = len(s1) + len(s2)
            if best is None or score > best[0]:
                best = (score, pair, spec[2],
                        f'物种对：命中库内 {pair}（{spec[0]} vs {spec[1]}，{spec[2]} MYA）')

    if best:
        return best[1], best[2], best[3]

    nums = re.findall(r'(\d{2,4})\s*(?:百万年|mya|MYA)', text)
    if nums:
        return None, float(nums[0]), f'进化距离：{float(nums[0])} MYA（识别自「{nums[0]}」）'
    return None, None, '物种对：未在库内找到，按自定义处理'


def parse(text):
    """返回 (params, notes)。notes 用于告诉用户解析结果。"""
    text = str(text or '')
    notes, p = [], {}

    pair, mya, note = _find_pair(text)
    notes.append(note)
    if pair:
        p['task'] = pair
    if mya is not None:
        p['mya'] = float(mya)

    budget, note = _find_budget(text)
    notes.append(note)
    if budget is not None:
        p['budget_min'] = float(budget)

    cells, note = _find_cells(text)
    notes.append(note)
    p['cells'] = int(cells) if cells else 50000

    nmap, note = _find_nmap(text)
    if nmap is None and pair:
        nmap = feas.mapping_count(pair)
        note = f'同源基因对：按库内 {pair} 取 {nmap:,}'
    notes.append(note)
    if nmap is not None:
        p['n_map'] = int(nmap)

    organ = _find_organ(text)
    if organ:
        p['organ_ref'] = organ
        p['organ_query'] = organ
        notes.append(f'器官：{organ}')
    else:
        p['organ_ref'] = p['organ_query'] = 'heart'

    # 同物种 / 跨器官
    same = any(k in text for k in ['同物种', '同一物种', '同一个物种'])
    diff_organ = any(k in text for k in ['跨器官', '不同器官', '换个器官'])
    p['same_species'] = same
    p['organ_ok'] = not diff_organ
    if same:
        notes.append('判断为同物种' + ('、跨器官' if diff_organ else '、同器官'))
    elif diff_organ:
        notes.append('判断为跨器官')

    p['has_labels'] = any(k in text for k in ['有标签', '已有注释', '有注释', '带标签'])
    if p['has_labels']:
        notes.append('目标侧有标签，scANVI 可用')

    if any(k in text for k in ['怎么跑', '代码', '脚本', '执行方案', '怎么写', '给出命令']):
        p['want_plan'] = True
        notes.append('需要可执行方案（会生成代码骨架）')

    return p, notes


if __name__ == '__main__':
    tests = [
        '人 和 七鳃鳗 心脏整合，9万细胞，预算30分钟，帮我选个工具',
        '我要做同物种跨器官，心脏到鳃，预算不限，怎么跑',
        '斑马鱼和老鼠 脑 同源基因只有1000对 能做什么',
        'y_bal 多少算好',
    ]
    for t in tests:
        p, n = parse(t)
        print('Q:', t)
        print('  参数:', {k: v for k, v in p.items()})
        for x in n:
            print('   -', x)
        print()
