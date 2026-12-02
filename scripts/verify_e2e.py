#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""端到端回归验证：A/B/C/D 四场景 + 跑后精评 + 飞轮闭环

设计原则：验证「行为契约」而不是「具体数值」——
具体分数会随模型版本变，但场景判定、警告触发、边界拒答这些契约必须稳定。
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ADVISOR = os.path.join(HERE, 'advisor.py')
FLY = '/work/user25208-2508/agent_deploy_20261201/flywheel'
OUT = '/work/user25208-2508/agent_deploy_20261201/outputs'
os.makedirs(OUT, exist_ok=True)

results = []


def sh(cmd):
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=HERE)
    return p.returncode, p.stdout, p.stderr


def check(name, cond, detail=''):
    results.append({'name': name, 'pass': bool(cond), 'detail': detail})
    print('%s %s%s' % ('✅' if cond else '❌', name, ('  — ' + detail) if detail else ''))
    return cond


def advisor_json(*args):
    cmd = 'python3 %s %s --json' % (ADVISOR, ' '.join(args))
    rc, out, err = sh(cmd)
    if rc != 0:
        raise RuntimeError('advisor 失败: %s\n%s' % (cmd, err))
    return json.loads(out)


print('=' * 70)
print('A 场景：同物种同器官')
print('=' * 70)
a = advisor_json('pre', '--same-species', '--organ-ref heart', '--organ-query heart')
check('A: 判定为场景 A', a['feasibility']['scenario'] == 'A', a['feasibility']['scenario'])
check('A: 给出「无需整合」',
      any(r['tool'] == '无需整合' for r in a['pre_run_ranking']))
check('A: 无红色警告',
      not [w for w in a['warnings'] if w['level'] == 'red'])

print()
print('=' * 70)
print('B 场景：同物种跨器官（最容易说错的一档）')
print('=' * 70)
b = advisor_json('pre', '--same-species', '--organ-ref gill', '--organ-query body')
check('B: 判定为场景 B', b['feasibility']['scenario'] == 'B', b['feasibility']['scenario'])
red = [w for w in b['warnings'] if w['level'] == 'red']
check('B: 触发红色警告', len(red) >= 1, '%d 条' % len(red))
msg = ' '.join(w['text'] for w in b['warnings'])
check('B: 警告说「迁移崩塌」而不是「标签虚高」', '迁移崩塌' in msg and '这不是「标签迁移虚高」' in msg)
check('B: 排除 scANVI（无目标标签时）', 'scANVI' in b['excluded'])
check('B: feasibility=doubtful', b['feasibility']['status'] == 'doubtful',
      b['feasibility']['status'])

print()
print('=' * 70)
print('C 场景：跨物种 + 预算约束')
print('=' * 70)
c = advisor_json('pre', '--pair pair06', '--budget 30')
check('C: 判定为场景 C', c['feasibility']['scenario'] == 'C', c['feasibility']['scenario'])
check('C: 给出推荐工具', (c.get('recommendation') or {}).get('tool') is not None,
      str((c.get('recommendation') or {}).get('tool')))
costs = {x['tool']: x for x in c['cost']}
rec = (c.get('recommendation') or {}).get('tool')
check('C: 推荐项在预算内',
      rec in costs and (costs[rec].get('wall_min') or 0) <= 30,
      '%s %.1f min' % (rec, (costs.get(rec, {}).get('wall_min') or 0)))
check('C: 输出成本分级', all('grade' in x for x in c['cost']))
check('C: 模型版本随输出', c['model_version']['n_train'] > 0,
      '%s / n=%d' % (c['model_version']['version'], c['model_version']['n_train']))
check('C: 有外推提醒', any('外推' in w['text'] for w in c['warnings']))

print()
print('=' * 70)
print('D 场景：全新物种，映射不足')
print('=' * 70)
d = advisor_json('pre', '--mya 800', '--o2o 1500', '--query Some_sp')
check('D: 判定为场景 D', d['feasibility']['scenario'] == 'D', d['feasibility']['scenario'])
check('D: status=not_recommended', d['feasibility']['status'] == 'not_recommended',
      d['feasibility']['status'])
check('D: 排除全部表达矩阵类工具',
      all(t in d['excluded'] for t in ['Harmony', 'Seurat_CCA', 'Seurat_RPCA', 'scVI']),
      ','.join(d['excluded']))
check('D: 给出补映射路线', bool(d.get('route_advice')))

print()
print('=' * 70)
print('跑后精评')
print('=' * 70)
p = advisor_json('post', '--task T01', '--tool Harmony')
pr = p['post_run']
check('post: 有预测分', isinstance(pr['pred_y_bal'], float), str(pr['pred_y_bal']))
check('post: 有 80% 区间', 'lo80' in pr['interval'] and 'hi80' in pr['interval'])
check('post: 特征贡献非空', len(pr['feature_contrib']) > 0,
      ','.join(c['feature'] for c in pr['feature_contrib'][:3]))
check('post: 分指标诊断覆盖三组',
      all(len(pr['metric_diagnosis'][g]) > 0 for g in ['batch', 'bio', 'fidelity']))
check('post: 有偏差复核', pr['deviation'] is not None,
      str(pr['deviation']))
check('post: 标注贡献来源版本', 'contrib_source' in pr and pr['contrib_source'])

print()
print('=' * 70)
print('飞轮闭环（采集 → 闸门 → 重训）')
print('=' * 70)
rc, out, err = sh('cd %s && python3 qc_gate.py' % FLY)
check('flywheel: 闸门可执行', rc == 0, err.strip()[:80])
def parse_first_json(s):
    """qc_gate 会先打 JSON 再打文本，只取第一段完整 JSON。"""
    i = s.find('{')
    if i < 0:
        return {}
    obj, _ = json.JSONDecoder().raw_decode(s[i:])
    return obj


try:
    qc = parse_first_json(out)
except Exception:
    qc = {}
check('flywheel: 有 pass 记录', qc.get('pass', 0) >= 1, 'pass=%s' % qc.get('pass'))
check('flywheel: 拦下违规记录', qc.get('fail', 0) >= 1, 'fail=%s' % qc.get('fail'))

rc, out, err = sh('cd %s && python3 retrain.py --force --dry-run' % FLY)
check('flywheel: 重训可执行', rc == 0, err.strip()[:80])
check('flywheel: 门槛给出结论', '"passed"' in out,
      'passed=true' if '"passed": true' in out else 'passed=false')

print()
print('=' * 70)
n_pass = sum(1 for r in results if r['pass'])
print('结果：%d/%d 项通过' % (n_pass, len(results)))
print('=' * 70)

report = ['# 端到端回归验证报告', '',
          '日期：2026-12-01　｜　模型：%s' % c['model_version']['version'], '',
          '| 检查项 | 结果 | 详情 |', '|---|---|---|']
for r in results:
    report.append('| %s | %s | %s |' % (r['name'], 'PASS' if r['pass'] else 'FAIL', r['detail']))
report.append('')
report.append('**合计：%d/%d 通过**' % (n_pass, len(results)))
if n_pass < len(results):
    report.append('')
    report.append('未通过项：' + ', '.join(r['name'] for r in results if not r['pass']))

with open(os.path.join(OUT, 'verify_report.md'), 'w') as f:
    f.write('\n'.join(report) + '\n')
print('\n报告已写入 %s/verify_report.md' % OUT)

sys.exit(0 if n_pass == len(results) else 1)
