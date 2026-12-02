#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一视觉层：配色 / 圆角 / 动效 / 小组件

动效清单（都是纯 CSS，不依赖 JS，保证 Streamlit 里稳定）：
  bgShift     背景渐变缓慢流动
  fadeUp      首屏与卡片进场（上浮 + 淡入）
  popIn       指标数字弹入
  breathe     卡片 hover 抬升
  buddyFloat  小助手浮动呼吸
  buddyBlink  眨眼
"""

import streamlit as st

CSS = """
<style>
html, body, [class*="css"] {
  font-family: "Noto Sans CJK SC","PingFang SC","Microsoft YaHei",system-ui,sans-serif;
}

/* ---------- 背景：缓慢流动的渐变 ---------- */
.stApp {
  background:
    radial-gradient(circle at 8% 6%, #FFF1F7 0%, rgba(255,241,247,0) 42%),
    radial-gradient(circle at 92% 12%, #EFF7FF 0%, rgba(239,247,255,0) 40%),
    radial-gradient(circle at 50% 100%, #F6F1FF 0%, rgba(246,241,255,0) 45%),
    #FCFDFF;
  background-size: 180% 180%;
  animation: bgShift 24s ease-in-out infinite;
}
@keyframes bgShift {
  0%   { background-position: 0% 50%; }
  50%  { background-position: 100% 45%; }
  100% { background-position: 0% 50%; }
}

.block-container { padding-top: 1.1rem; padding-bottom: 3rem; max-width: 1440px; }
#MainMenu, footer, header { visibility: hidden; }

/* ---------- 进场动画 ---------- */
@keyframes fadeUp {
  from { opacity: 0; transform: translateY(14px); }
  to   { opacity: 1; transform: translateY(0); }
}
@keyframes popIn {
  0%   { opacity: 0; transform: scale(.86); }
  70%  { opacity: 1; transform: scale(1.04); }
  100% { opacity: 1; transform: scale(1); }
}
.hero { animation: fadeUp .55s cubic-bezier(.22,.9,.3,1) both; }
div[data-testid="stMetric"] { animation: popIn .6s cubic-bezier(.2,.9,.3,1.15) both; }
div[data-testid="stVerticalBlockBorderWrapper"] { animation: fadeUp .5s ease-out both; }

/* ---------- 顶部区 ---------- */
.hero {
  background:
    radial-gradient(circle at 88% 18%, #FFF0F6 0%, rgba(255,240,246,0) 55%),
    linear-gradient(135deg,#FFFFFF 0%,#FEF7FB 52%,#F2F8FF 100%);
  border: 1.5px solid #F6DDE9; border-radius: 26px;
  padding: 26px 30px 22px; position: relative; overflow: hidden;
}
.hero::after {
  content: "🧬"; position: absolute; right: 26px; top: 18px;
  font-size: 48px; opacity: .13; transform: rotate(-12deg);
}
@keyframes floatGene {
  0%,100% { transform: rotate(-12deg) translateY(0); }
  50%     { transform: rotate(-7deg) translateY(-8px); }
}
.hero::after { animation: floatGene 6s ease-in-out infinite; }
.hero h1 { margin: 0 0 8px; font-size: 28px; font-weight: 800;
           letter-spacing: .3px; color: #1E293B; }
.hero p  { margin: 0; font-size: 14.5px; line-height: 1.62; color: #47566B; }
.pill {
  display: inline-block; margin: 13px 8px 0 0; padding: 5px 13px;
  border-radius: 999px; background: #FFFDFE;
  border: 1px solid #F2E2EC; font-size: 12.5px; color: #35425A; font-weight: 600;
}

/* ---------- 小节标题 ---------- */
.sec {
  font-size: 12.5px; font-weight: 800; color: #33405A;
  letter-spacing: 1.3px; margin: 0 0 8px; text-transform: uppercase;
}
.sec::before { content: "✿ "; color: #E88FAF; }
.hint { font-size: 12.7px; color: #55627A; line-height: 1.65; }
.hint b { color: #2A3547; }

/* ---------- 徽章 ---------- */
.badge { display: inline-block; padding: 6px 15px; border-radius: 999px;
         font-size: 13px; font-weight: 700; }
.b-ok   { background:#DFF4EC; color:#1F6B5C; border:1px solid #BFE7DB; }
.b-warn { background:#FFF3CE; color:#7A5A12; border:1px solid #F2E0AA; }
.b-bad  { background:#FFDCE6; color:#9B3A58; border:1px solid #F5C6D4; }
.b-info { background:#DCEBF9; color:#255E86; border:1px solid #BFD9EF; }

/* ---------- 指标卡 ---------- */
div[data-testid="stMetric"] {
  background: #FFFEFE; border: 1.5px solid #F1E6EE; border-radius: 18px;
  padding: 13px 16px; transition: transform .25s, box-shadow .25s;
}
div[data-testid="stMetric"]:hover {
  transform: translateY(-2px); box-shadow: 0 8px 20px rgba(168,69,106,.09);
}
div[data-testid="stMetricLabel"] p {
  font-size: 12.5px !important; color: #55627A !important; font-weight: 600 !important;
}
div[data-testid="stMetricValue"] {
  font-size: 21px !important; color: #A8456A !important; font-weight: 700 !important;
}

/* ---------- 容器卡片 + hover ---------- */
div[data-testid="stVerticalBlockBorderWrapper"] {
  border-radius: 20px !important; border: 1.5px solid #EDE7F2 !important;
  background: #FFFFFF !important;
  transition: transform .25s ease, box-shadow .25s ease, border-color .25s ease;
}
div[data-testid="stVerticalBlockBorderWrapper"]:hover {
  transform: translateY(-2px);
  box-shadow: 0 8px 22px rgba(150,120,170,.10);
  border-color: #F3DCE9 !important;
}

/* ---------- 页签 ---------- */
.stTabs [data-baseweb="tab-list"] { gap: 4px; border-bottom: 1px solid #E8ECF3; }
.stTabs [data-baseweb="tab"] {
  height: 42px; padding: 0 18px; border-radius: 14px 14px 0 0;
  font-weight: 700; color: #55627A; transition: background .2s, color .2s;
}
.stTabs [aria-selected="true"] {
  background: linear-gradient(180deg,#FFF3F8,#FFFBFD); color: #A8456A;
}

/* ---------- 按钮 ---------- */
div.stButton > button {
  border-radius: 14px; border: 1px solid #DEE4EE; font-weight: 600;
  padding: .5rem .7rem; background: #FFFFFF; color: #35425A;
  transition: all .2s ease;
}
div.stButton > button:hover {
  border-color: #E3A3BF; color: #A8466A; background: #FFF7FA;
  transform: translateY(-1px);
}
div.stButton > button[kind="primary"] {
  background: linear-gradient(135deg,#F7A8C4,#EF8DAF); color: #FFFFFF; border: none;
  box-shadow: 0 4px 12px rgba(239,141,175,.28);
}
div.stButton > button[kind="primary"]:hover {
  background: linear-gradient(135deg,#F295B6,#E87DA2);
  box-shadow: 0 6px 16px rgba(232,125,162,.34);
}
div.stDownloadButton > button { border-radius: 14px; font-weight: 600; }

/* ---------- 页面跳转链接 (st.page_link) ---------- */
a[data-testid="stPageLink-NavLink"] {
  display: block; background: #FFFFFF; border: 1.5px solid #EDE7F2;
  border-radius: 16px; padding: 12px 14px !important;
  transition: all .22s ease;
}
a[data-testid="stPageLink-NavLink"]:hover {
  border-color: #F3D2E2; background: #FFF9FC;
  transform: translateY(-2px); box-shadow: 0 8px 20px rgba(168,69,106,.10);
}

/* ---------- 表格 ---------- */
div[data-testid="stDataFrame"], div[data-testid="stDataEditor"] {
  border: 1px solid #E6EAF2; border-radius: 12px;
}

/* ---------- 侧边栏 ---------- */
section[data-testid="stSidebar"] {
  background: linear-gradient(180deg,#FFFCFE 0%,#FBFAFF 100%);
  border-right: 1px solid #F0EAF4;
}
</style>
"""


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def hero(title, subtitle, pills=None):
    p = ''.join(f'<span class="pill">{x}</span>' for x in (pills or []))
    st.markdown(f'<div class="hero"><h1>{title}</h1><p>{subtitle}</p>'
                f'<div>{p}</div></div>', unsafe_allow_html=True)
    st.write('')


def sec(text):
    st.markdown(f'<div class="sec">{text}</div>', unsafe_allow_html=True)


def hint(text):
    st.markdown(f'<div class="hint">{text}</div>', unsafe_allow_html=True)


def badge(text, cls='b-info'):
    return f'<span class="badge {cls}">{text}</span>'


SCEN_CLS = {'A': 'b-ok', 'B': 'b-bad', 'C': 'b-info', 'D': 'b-warn'}
SCEN_NAME = {'A': '同物种同器官', 'B': '同物种跨器官',
             'C': '跨物种（映射充足）', 'D': '映射不足'}
