#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""小助手知识库

两层：
  ENTRIES      —— 内置条目（我能确认的：网站用法、解读规则、指标通用定义、工具通用原理）
  kb_user.json —— 用户补充条目（公式原文、精确口径、工具细节），优先于内置

条目字段：
  id        唯一标识
  cat       分类：使用 / 指标 / 工具 / 解读 / 边界
  kw        关键词（中文可整词，检索用子串匹配）
  title     标题
  body      正文（可直接展示）
  formula   公式（没有就留空，界面显示「待补充」）
  status    ready = 已确认；todo = 等用户补
"""

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
USER_KB = os.path.join(HERE, 'kb_user.json')

ENTRIES = [
    # ---------------- 使用 ----------------
    {'id': 'use-start', 'cat': '使用', 'status': 'ready',
     'kw': ['怎么用', '怎么使用', '如何使用', '开始', '上手', '不会用', '用法'],
     'title': '这个网站怎么用',
     'body': ('四个页签，按顺序走就行。\n'
              '① 任务评估：选物种对或自己填参数，看推荐用哪个工具、预计多久。\n'
              '② 跑后精评：跑完拿到 11 项指标后，贴进来预测下游迁移效果。\n'
              '③ 数据管理：改数据、导数据、删数据、导出到本地。\n'
              '④ 框架说明：这套东西是怎么设计的。\n'
              '不知道填什么的，先点「快捷场景」那几个按钮，它会自动把参数填好。')},
    {'id': 'use-where-result', 'cat': '使用', 'status': 'ready',
     'kw': ['在哪看结果', '结果在哪', '输出在哪', '推荐结果'],
     'title': '结果在哪看',
     'body': ('点「任务评估」后，右边那块就是结果：先是可行性判定（A/B/C/D 四种场景），'
              '下面三个数字是推荐工具、预测 y_bal、预计耗时。'
              '再往下是工具粗排表和成本预估表。')},

    # ---------------- 解读 ----------------
    {'id': 'read-ybal', 'cat': '解读', 'status': 'ready',
     'kw': ['y_bal', 'ybal', '预测分', '分数', '多少算好', '指标值'],
     'title': 'y_bal 是什么，多少算好',
     'body': ('y_bal 是「注释质量平衡分」，把 11 项指标综合成一个 0 到 1 的数，'
              '衡量跨物种整合之后，细胞标签还能不能对得上。\n'
              '经验区间：0.75 以上算好，0.5 到 0.75 是中等，0.3 以下基本不可用。\n'
              '注意这是综合分，不代表每项指标都好，要看好坏还是得看 11 项明细。')},
    {'id': 'read-diff', 'cat': '解读', 'status': 'ready',
     'kw': ['差距', '差多少', '两个工具', '谁更好', '排序', '比较'],
     'title': '两个工具差 0.1 算不算有差别',
     'body': ('不算。这套线性模型的分辨率有限，预测差距小于 0.16 的时候，'
              '不能当成「A 比 B 好」的证据，只能说「看不出来」。\n'
              '想确认的话，去数据管理里查这两个任务在相似物种对上的实测值，'
              '实测比预测可信。')},
    {'id': 'read-lowconf', 'cat': '解读', 'status': 'ready',
     'kw': ['低置信', '置信', '不可靠', '为什么没推荐', '灰的'],
     'title': '为什么有些工具被标成低置信',
     'body': ('低置信表示这个工具在你的参数组合下，训练数据里没有足够相似的样本，'
              '模型是在外推。这时候预测值只能当参考，不能当结论。\n'
              '界面会优先推荐高置信的工具；如果低置信的分数更高，会单独列出来提示你。')},
    {'id': 'read-scen', 'cat': '解读', 'status': 'ready',
     'kw': ['场景', 'A', 'B', 'C', 'D', '可行性', '判定', '为啥不推荐', '不给绿灯'],
     'title': 'A/B/C/D 四种场景分别是什么意思',
     'body': ('A 同物种同器官：不需要跨样本整合，直接 QC 聚类。\n'
              'B 同物种跨器官：13 项指标会虚高，但真实迁移会崩，所以不给绿灯。\n'
              'C 跨物种且映射充足：正常推荐，这是本系统的主战场。\n'
              'D 映射不足（同源 1:1 基因对少于 2000）：不报分，只给补数据的路线。')},
    {'id': 'read-bad', 'cat': '解读', 'status': 'ready',
     'kw': ['为什么分数低', '效果差', '不好', '偏低', '崩塌', '虚高'],
     'title': '为什么跑出来分数很低',
     'body': ('先分两种情况。\n'
              '一是批次没消干净：看 A1 ARI 和 A2 ASW，如果这两个很差，说明两个物种的样本还混在一起。\n'
              '二是生物信号丢了：看 B1 ARI 和 B3 cLISI，如果这两个差，说明细胞类型被搅乱了。\n'
              '还有一种常见情况是同物种跨器官，分数看着高但迁移是假的，这种要看实测下游表现。')},

    # ---------------- 边界 ----------------
    {'id': 'edge-abs', 'cat': '边界', 'status': 'ready',
     'kw': ['准不准', '能不能信', '绝对分', '外推', '推广', 'R2', '负的'],
     'title': '这个预测到底能信到什么程度',
     'body': ('只能信排序，不能信绝对分。\n'
              '外部验证集上 R² 是负的，说明跨到全新物种对时，具体数值不可外推。\n'
              '但排序一致性还行（ρ 大约 0.3），所以「这几个工具里哪个更好」可以信，'
              '「它能到 0.82」不能信。\n'
              '所有预测都配了区间，请当区间用，不要当单点。')},
    {'id': 'edge-mya', 'cat': '边界', 'status': 'ready',
     'kw': ['近缘', 'MYA', '进化距离', '低估', 'SATURN'],
     'title': '近缘物种有什么坑',
     'body': ('进化距离小于 200 MYA 的时候，线性通道会系统性低估 SATURN。\n'
              '原因是近缘物种的基因对应关系好，SATURN 这类基于基因映射的方法优势明显，'
              '但训练样本里这种情况少，模型学不到。\n'
              '建议：近缘任务先去数据管理里查相似物种对的实测值，别只看预测。')},

    # ---------------- 指标（通用定义；精确公式待补） ----------------
    {'id': 'm-A1', 'cat': '指标', 'status': 'ready',
     'kw': ['A1', 'ARI', 'ARI_batch', '批次ARI'],
     'title': 'A1 · 批次 ARI',
     'body': ('调整兰德指数，看聚类结果和真实批次标签有多一致。'
              '这里方向是越低越好——越低说明聚类没被批次主导。'),
     'formula': ''},
    {'id': 'm-A2', 'cat': '指标', 'status': 'ready',
     'kw': ['A2', 'ASW_batch', '批次轮廓', 'ASW'],
     'title': 'A2 · 批次 ASW',
     'body': ('轮廓系数，衡量批次之间在嵌入空间里分得开不开。'
              '方向越低越好，低了说明批次混在一起了。'),
     'formula': ''},
    {'id': 'm-A3', 'cat': '指标', 'status': 'ready',
     'kw': ['A3', 'iLISI', '逆辛普森', '批次混合'],
     'title': 'A3 · iLISI',
     'body': ('逆 Simpson 指数，在局部邻域里数不同批次的分布。'
              '方向越高越好，高了说明局部混得均匀。'),
     'formula': ''},
    {'id': 'm-A4', 'cat': '指标', 'status': 'ready',
     'kw': ['A4', 'NMI_batch', '批次NMI'],
     'title': 'A4 · 批次 NMI',
     'body': ('归一化互信息，衡量聚类和批次标签的共享信息量。'
              '方向越低越好。'),
     'formula': ''},
    {'id': 'm-A6', 'cat': '指标', 'status': 'ready',
     'kw': ['A6', 'PCR', 'PCR_batch', '主成分回归'],
     'title': 'A6 · PCR 批次',
     'body': ('用主成分回归看批次标签能被 PC 解释多少。'
              '方向越低越好，高了说明 PC 里还残留批次效应。'),
     'formula': ''},
    {'id': 'm-A7', 'cat': '指标', 'status': 'ready',
     'kw': ['A7', 'graph_conn', '连通性', 'kNN'],
     'title': 'A7 · 图连通性',
     'body': ('在 kNN 图里数跨批次的边占多少。'
              '方向越高越好，高了说明两个批次的细胞在图上连起来了。'),
     'formula': ''},
    {'id': 'm-B1', 'cat': '指标', 'status': 'ready',
     'kw': ['B1', 'ARI_celltype', '细胞类型ARI'],
     'title': 'B1 · 细胞类型 ARI',
     'body': ('聚类结果和真实细胞类型标签的一致性。'
              '方向越高越好，这是最能反映「生物信号有没有保住」的指标之一。'),
     'formula': ''},
    {'id': 'm-B2', 'cat': '指标', 'status': 'ready',
     'kw': ['B2', 'ASW_celltype', '细胞类型轮廓'],
     'title': 'B2 · 细胞类型 ASW',
     'body': ('同一细胞类型的细胞在嵌入空间里聚不聚得紧。'
              '方向越高越好。'),
     'formula': ''},
    {'id': 'm-B3', 'cat': '指标', 'status': 'ready',
     'kw': ['B3', 'cLISI', '细胞类型LISI'],
     'title': 'B3 · cLISI',
     'body': ('局部邻域里的细胞类型纯度。注意方向和 iLISI 相反：'
              '越低越好，低了说明邻居都是同类细胞，没有被别的类型污染。'),
     'formula': ''},
    {'id': 'm-B4', 'cat': '指标', 'status': 'ready',
     'kw': ['B4', 'NMI_celltype', '细胞类型NMI'],
     'title': 'B4 · 细胞类型 NMI',
     'body': ('聚类和细胞类型标签的归一化互信息。方向越高越好。'),
     'formula': ''},
    {'id': 'm-C1', 'cat': '指标', 'status': 'ready',
     'kw': ['C1', 'N2N', 'fidelity', '保真', '邻域保真'],
     'title': 'C1 · 邻域保真度 N2N',
     'body': ('整合前后，每个细胞的邻居还剩下多少是原来那批。'
              '方向越高越好，高了说明局部结构没被整合搅乱。'),
     'formula': ''},

    # ---------------- 工具（通用原理；细节待补） ----------------
    {'id': 't-harmony', 'cat': '工具', 'status': 'ready',
     'kw': ['Harmony', '哈蒙尼'],
     'title': 'Harmony 是什么原理',
     'body': ('在 PCA 空间里做迭代聚类，每一轮把细胞往它所属的多批次簇中心拉，'
              '直到批次标签在簇里分布均匀。速度快、内存小，是性价比最高的一档。'
              '它主要消批次，不改基因表达，所以下游做 DE 分析要小心。'),
     'formula': ''},
    {'id': 't-cca', 'cat': '工具', 'status': 'ready',
     'kw': ['Seurat_CCA', 'CCA', '典型相关'],
     'title': 'Seurat CCA 原理',
     'body': ('找两个物种之间相关性最高的基因线性组合（典型相关向量），'
              '在这个共同空间里对齐。对共享结构强、细胞类型接近的数据效果好，'
              '但细胞数一大就吃内存，速度慢。'),
     'formula': ''},
    {'id': 't-rpca', 'cat': '工具', 'status': 'ready',
     'kw': ['Seurat_RPCA', 'RPCA', '互近邻'],
     'title': 'Seurat RPCA 原理',
     'body': ('先各自降维，再用互近邻（MNN）找锚点对齐。'
              '比 CCA 省内存、扩展性好，代价是对齐精度略低，'
              '适合细胞数大、两物种差异也大的场景。'),
     'formula': ''},
    {'id': 't-scvi', 'cat': '工具', 'status': 'ready',
     'kw': ['scVI', '变分', 'VAE', '深度学习'],
     'title': 'scVI 原理',
     'body': ('变分自编码器，把表达量建成负二项分布，用批次作为条件变量学隐空间。'
              '非线性、能处理复杂批次结构，但要 GPU，训练时间以小时计。'),
     'formula': ''},
    {'id': 't-scanvi', 'cat': '工具', 'status': 'ready',
     'kw': ['scANVI', '半监督', '带标签'],
     'title': 'scANVI 原理',
     'body': ('在 scVI 基础上加了细胞类型标签做半监督训练。'
              '目标侧有部分标签时效果通常比 scVI 好，没标签就用不了。'),
     'formula': ''},
    {'id': 't-samap', 'cat': '工具', 'status': 'ready',
     'kw': ['SAMap', '同源映射', '基因映射'],
     'title': 'SAMap 原理',
     'body': ('先用 BLAST 算两物种基因的相似度，建同源映射，'
              '再做带映射约束的联合嵌入。强依赖同源基因对的质量和数量，'
              '映射不足时结果不可靠。'),
     'formula': ''},
    {'id': 't-saturn', 'cat': '工具', 'status': 'ready',
     'kw': ['SATURN', '宏基因', 'macrogene', '蛋白语言模型'],
     'title': 'SATURN 原理',
     'body': ('用蛋白语言模型把两物种的基因压成一套「宏基因」表示，'
              '把不同物种的基因放进同一个语义空间，再做整合。'
              '近缘物种表现好，但吃内存、要 GPU，跑一次成本高。'),
     'formula': ''},

    # ---------------- 数据管理 ----------------
    {'id': 'data-how', 'cat': '使用', 'status': 'ready',
     'kw': ['导入', '上传', '加数据', '补数据', '新增数据', 'Excel'],
     'title': '怎么把自己的数据加进去',
     'body': ('去数据管理页签 → 导入新数据。\n'
              '整批的话上传 CSV 或 Excel，必需 13 列：task、tool、y_bal、mya、dim，'
              '外加 11 个指标列。传上去先预览校验，缺列会提示，确认后才写库。\n'
              '只有一两条就用手工录入那栏填。\n'
              '不知道列名对不对，先在「导出到本地」下个模板照着填。')},
    {'id': 'data-del', 'cat': '使用', 'status': 'ready',
     'kw': ['删除', '删掉', '删数据', '恢复', '删错了'],
     'title': '删掉的数据还能找回吗',
     'body': ('能。默认的「软删除」只是把它藏起来、不参与训练，行还在库里。'
              '到删除与恢复页签下方会列出已删除的记录，勾上点恢复就回来了。\n'
              '只有你明确点了「永久删除」才真的没了。')},
    {'id': 'data-train', 'cat': '使用', 'status': 'ready',
     'kw': ['什么时候重训', '重训', '模型更新', '加数据后'],
     'title': '加了数据模型会自己更新吗',
     'body': ('不会自动更新。加数据只是进库，要让模型学到得跑重训。\n'
              '在终端执行 flywheel/retrain_db.py，它会把库里合资格的数据一起训练，'
              '再和当前版本比三条门槛（top-1、R²、外部排序）。\n'
              '没通过就保留旧模型，通过了才换新版本。'),
     'formula': ''},
]


def _norm(s):
    return str(s or '').strip().lower()


def all_entries():
    """内置 + 用户补充（用户条目同 id 时覆盖内置）。"""
    entries = {e['id']: dict(e) for e in ENTRIES}
    if os.path.exists(USER_KB):
        try:
            for e in json.load(open(USER_KB, encoding='utf-8')):
                if e.get('id'):
                    entries[e['id']] = {**entries.get(e['id'], {}), **e}
        except Exception:
            pass
    return list(entries.values())


def search(query, top_k=2, cat=None):
    """子串 + 关键词打分检索。返回 [(score, entry), ...]。"""
    q = _norm(query)
    if not q:
        return []
    hits = []
    for e in all_entries():
        if cat and e.get('cat') != cat:
            continue
        score = 0
        title = _norm(e.get('title'))
        body = _norm(e.get('body'))
        if q in title:
            score += 6
        for kw in e.get('kw', []):
            k = _norm(kw)
            if k and k in q:
                # 关键词越长越具体，权重越高："能不能信"(6) 应胜过 "分数"(4)
                score += 2 + min(len(k), 8)
            elif q in k and len(q) >= 2:
                score += 2
        if q in body:
            score += 1
        if score:
            hits.append((score, e))
    hits.sort(key=lambda x: -x[0])
    return hits[:top_k]


def answer(query):
    """单轮问答：命中就回条目，没命中给引导。"""
    hits = search(query, top_k=2)
    if not hits:
        return {
            'found': False,
            'text': ('这个我还没学到。你可以换个说法，或者问我这些：\n'
                     '「y_bal 多少算好」「两个工具差 0.1 算不算有差别」\n'
                     '「这个网站怎么用」「怎么把我的数据加进去」\n'
                     '「为什么分数低」「删掉的数据还能找回吗」'),
            'entries': [],
        }
    best = hits[0][1]
    text = f"**{best['title']}**\n\n{best['body']}"
    if best.get('formula'):
        text += f"\n\n公式：{best['formula']}"
    elif best.get('cat') in ('指标', '工具'):
        text += '\n\n（详细公式还在补，你把文档发我我就填进去）'
    return {'found': True, 'text': text, 'entries': [h[1] for h in hits]}


def suggest_questions(n=4):
    """给助手面板的推荐问题。"""
    pool = ['这个网站怎么用', 'y_bal 多少算好', '两个工具差 0.1 算不算有差别',
            '为什么分数低', '怎么把我的数据加进去', '删掉的数据还能找回吗',
            '这个预测到底能信到什么程度', '近缘物种有什么坑']
    return pool[:n]


if __name__ == '__main__':
    for q in ['y_bal 多少算好', 'A1 是什么', 'SATURN', '怎么加数据', '火星']:
        r = answer(q)
        print('Q:', q, '→', ('命中 ' + r['entries'][0]['title']) if r['found'] else '未命中')
    print('条目总数:', len(all_entries()))
