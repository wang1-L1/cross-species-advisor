#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Agent 骨架：工具注册表 + 状态 + 主循环

判定一个系统是不是 agent，看三条：
  1. 自主决策：下一步做什么由 planner 根据当前状态决定，不是写死的顺序
  2. 工具调用：能调用外部函数并把真实结果读回来
  3. 自我修正：拿到结果后能改计划（放宽预算、换路、提前终止）

本模块只提供骨架与协议；具体工具在 tools_dlf.py，规划逻辑在 planner.py。

设计约束（为了论文可复现）：
  - 不使用随机性，同一输入必然得到同一条执行轨迹
  - 每一步都记录 tool / args / 结果摘要 / 耗时 / 决策理由，可完整回放
  - 有最大步数上限，防止死循环
"""

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional
import time


# ---------------------------------------------------------------- 工具注册表
@dataclass
class ToolSpec:
    name: str
    desc: str
    params: Dict[str, str]
    fn: Callable
    cost: str = 'fast'          # fast / slow，planner 可据此选择


class ToolRegistry:
    """工具注册表：agent 只能调用这里登记过的能力。"""

    def __init__(self):
        self._tools: Dict[str, ToolSpec] = {}

    def register(self, name: str, desc: str, params: Optional[Dict[str, str]] = None,
                 cost: str = 'fast'):
        def deco(fn: Callable) -> Callable:
            self._tools[name] = ToolSpec(name=name, desc=desc,
                                         params=params or {}, fn=fn, cost=cost)
            return fn
        return deco

    def has(self, name: str) -> bool:
        return name in self._tools

    def call(self, name: str, **kwargs) -> Dict[str, Any]:
        if name not in self._tools:
            return {'ok': False, 'error': f'未注册的工具：{name}'}
        t0 = time.time()
        try:
            out = self._tools[name].fn(**kwargs)
            if not isinstance(out, dict):
                out = {'value': out}
            out.setdefault('ok', True)
        except Exception as e:
            out = {'ok': False, 'error': f'{type(e).__name__}: {e}'}
        out['_elapsed_ms'] = round((time.time() - t0) * 1000, 1)
        return out

    def catalog(self) -> List[Dict[str, Any]]:
        return [{'name': s.name, 'desc': s.desc, 'params': s.params, 'cost': s.cost}
                for s in self._tools.values()]

    def names(self) -> List[str]:
        return list(self._tools.keys())


# ---------------------------------------------------------------- 执行轨迹
@dataclass
class Step:
    n: int
    tool: str
    args: Dict[str, Any]
    why: str
    ok: bool
    summary: str
    elapsed_ms: float

    def as_dict(self):
        return {'step': self.n, 'tool': self.tool, 'args': self.args, 'why': self.why,
                'ok': self.ok, 'summary': self.summary, 'elapsed_ms': self.elapsed_ms}


# ---------------------------------------------------------------- 状态
@dataclass
class AgentState:
    goal: str = ''
    params: Dict[str, Any] = field(default_factory=dict)
    scenario: Optional[str] = None
    steps: List[Step] = field(default_factory=list)
    evidence: Dict[str, Any] = field(default_factory=dict)   # 各工具产出的关键结果
    notes: List[str] = field(default_factory=list)           # 反思过程中发现的事项
    conclusion: Optional[Dict[str, Any]] = None
    status: str = 'running'                                   # running/done/failed
    relax_count: int = 0                                      # 预算放宽次数

    # 便捷访问
    def log(self, tool: str, args: Dict[str, Any], why: str, result: Dict[str, Any]):
        summary = _summarize(result)
        self.steps.append(Step(n=len(self.steps) + 1, tool=tool, args=args, why=why,
                               ok=bool(result.get('ok', True)), summary=summary,
                               elapsed_ms=result.get('_elapsed_ms', 0.0)))
        return self.steps[-1]

    def note(self, text: str):
        if text not in self.notes:
            self.notes.append(text)

    def done(self, conclusion: Dict[str, Any]):
        self.conclusion = conclusion
        self.status = 'done'

    def fail(self, reason: str):
        self.note(reason)
        self.conclusion = {'error': reason}
        self.status = 'failed'

    def as_dict(self):
        return {'goal': self.goal, 'params': self.params, 'scenario': self.scenario,
                'steps': [s.as_dict() for s in self.steps], 'notes': self.notes,
                'conclusion': self.conclusion, 'status': self.status,
                'relax_count': self.relax_count}


def _summarize(result: Dict[str, Any], limit: int = 160) -> str:
    """把工具结果压成一句人话，供轨迹展示。"""
    if not result.get('ok', True):
        return '失败：' + str(result.get('error', ''))[:limit]
    for key in ('summary', 'message', 'text'):
        if isinstance(result.get(key), str) and result[key]:
            return result[key][:limit]
    keys = [k for k in result.keys() if not k.startswith('_')]
    return '返回字段：' + ', '.join(keys[:8])


# ---------------------------------------------------------------- 主循环
class Loop:
    """plan → act → observe → reflect，直到 planner 判定可以收尾。

    planner.next(state) 返回：
       {'tool': name, 'args': {...}, 'why': '...'}   继续执行
       {'done': True, 'conclusion': {...}}            收尾
       {'abort': '原因'}                              放弃
    planner.reflect(state, result) 无返回值，直接改 state。
    """

    def __init__(self, registry: ToolRegistry, planner, max_steps: int = 12):
        self.registry = registry
        self.planner = planner
        self.max_steps = max_steps

    def run(self, goal: str, params: Dict[str, Any]) -> AgentState:
        st = AgentState(goal=goal, params=dict(params or {}))
        self.planner.init(st)

        while st.status == 'running':
            if len(st.steps) >= self.max_steps:
                st.fail(f'超过最大步数 {self.max_steps}，主动停止以免死循环')
                break

            decision = self.planner.next(st)
            if not isinstance(decision, dict):
                st.fail('planner 返回格式不合法')
                break
            if decision.get('done'):
                st.done(decision.get('conclusion') or {})
                break
            if decision.get('abort'):
                st.fail(decision['abort'])
                break

            tool = decision.get('tool')
            args = decision.get('args') or {}
            why = decision.get('why', '')
            result = self.registry.call(tool, **args)
            st.log(tool, args, why, result)
            self.planner.reflect(st, result)

        return st
