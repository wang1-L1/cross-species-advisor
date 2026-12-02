#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""根目录入口。

有些平台（Hugging Face Spaces、部分云托管）要求入口文件在仓库根目录。
这个文件负责转到真正的应用 webapp/app_v4.py，不做别的事。

用法：
    streamlit run app.py
"""
import os
import runpy

_HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(_HERE)
runpy.run_path(os.path.join(_HERE, 'webapp', 'app_v4.py'), run_name='__main__')
