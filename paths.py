#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一路径解析。

所有模块都从这里取路径，代码里不再出现任何绝对路径。
这样项目整体搬到任何目录（本地、容器、Streamlit Cloud）都能直接跑。

用法：
    from paths import PROJECT_ROOT, MODEL_PKL, DB_PATH
或（在子目录里）：
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from paths import ...
"""
import os

# 项目根：本文件所在目录
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))

DLFKIT_DIR = os.path.join(PROJECT_ROOT, 'dlfkit')
MODEL_DIR = os.path.join(PROJECT_ROOT, 'model')
DATA_DIR = os.path.join(PROJECT_ROOT, 'data')
SCRIPTS_DIR = os.path.join(PROJECT_ROOT, 'scripts')
AGENT_DIR = os.path.join(PROJECT_ROOT, 'agent')
WEBAPP_DIR = os.path.join(PROJECT_ROOT, 'webapp')
FLYWHEEL_DIR = os.path.join(PROJECT_ROOT, 'flywheel')

# 关键资产
DB_PATH = os.path.join(DATA_DIR, 'dlf.db')
MODEL_PKL = os.path.join(MODEL_DIR, 'dlf_model_final.pkl')
FEATURES_CSV = os.path.join(MODEL_DIR, 'dlf_features.csv')

# 用于让各模块能 import 到 dlfkit 里的模块
IMPORT_PATHS = [DLFKIT_DIR, SCRIPTS_DIR, AGENT_DIR, PROJECT_ROOT]


def setup_sys_path():
    """把项目内部目录加入 sys.path，可重复调用。"""
    import sys
    for p in IMPORT_PATHS:
        if p not in sys.path:
            sys.path.insert(0, p)


def ensure_dirs():
    """确保运行期目录存在（首次部署时用）。"""
    for d in (DATA_DIR, MODEL_DIR):
        os.makedirs(d, exist_ok=True)


def check_assets():
    """检查关键资产是否齐全，返回缺失列表。"""
    missing = []
    for p in (DB_PATH, MODEL_PKL, FEATURES_CSV):
        if not os.path.exists(p):
            missing.append(p)
    return missing
