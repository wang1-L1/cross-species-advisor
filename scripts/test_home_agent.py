#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AppTest 校验：首页新增 agent 入口 + agent 页 autorun 路径"""
import os
import sys

APP = '/work/user25208-2508/agent_deploy_20261201/webapp/app_v4.py'
from streamlit.testing.v1 import AppTest


def check(name, fn):
    try:
        fn()
        print(f'[PASS] {name}')
        return True
    except Exception as e:
        import traceback
        print(f'[FAIL] {name}: {type(e).__name__}: {e}')
        traceback.print_exc()
        return False


ok = True


def t_home():
    os.environ['DLF_TEST_PAGE'] = 'home'
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    assert not at.exception, at.exception
    # 首页应有 agent 输入框与按钮
    keys = [w.key for w in at.text_input]
    assert 'home_agent_q' in keys, f'text_input keys={keys}'
    btn_keys = [b.key for b in at.button]
    assert 'home_go' in btn_keys, f'button keys={btn_keys}'
    print('   text_input:', keys)
    print('   button:', btn_keys)
    print('   dataframe:', len(at.dataframe), 'metric:', len(at.metric))


def t_agent_autorun():
    os.environ['DLF_TEST_PAGE'] = 'agent'
    at = AppTest.from_file(APP, default_timeout=180)
    at.session_state['agent_text'] = '人 和 七鳃鳗 心脏整合，9万细胞，预算30分钟'
    at.session_state['agent_autorun'] = True
    at.run()
    assert not at.exception, at.exception
    assert len(at.dataframe) >= 1, f'期望推理链表，实际 dataframe={len(at.dataframe)}'
    print('   dataframe:', len(at.dataframe), 'metric:', len(at.metric))
    for m in at.metric:
        print('   metric:', m.label, '=', m.value)


ok &= check('首页 · agent 入口存在', t_home)
ok &= check('Agent 页 · 从首页 autorun 直跑', t_agent_autorun)

os.environ.pop('DLF_TEST_PAGE', None)
print('RESULT:', 'ALL PASS' if ok else 'HAS FAILURE')
sys.exit(0 if ok else 1)
