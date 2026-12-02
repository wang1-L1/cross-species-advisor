#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 app.py 的 <style> 块替换为马卡龙配色（浅粉 + 浅蓝）。

只换样式，不动任何逻辑。若已有备份则先备份。
"""
import re
import shutil
import os

APP = '/work/user25208-2508/agent_deploy_20261201/webapp/app.py'
BAK = APP + '.before_macaron'

NEW_CSS = """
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
"""

src = open(APP).read()
if not os.path.exists(BAK):
    shutil.copyfile(APP, BAK)

new_block = '<style>' + NEW_CSS + '</style>'
out, n = re.subn(r'<style>.*?</style>', lambda m: new_block, src, count=1, flags=re.S)
if n != 1:
    raise SystemExit('未找到 <style> 块，替换失败（n=%d）' % n)

open(APP, 'w').write(out)
print('已替换样式块，长度 %d -> %d' % (len(src), len(out)))
print('备份：', BAK)
