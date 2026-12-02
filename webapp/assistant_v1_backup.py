#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""侧边卡通小助手「小胞」

职责：
  1. 画一个可爱的细胞精灵（内联 SVG，无外部资源依赖）
  2. 侧边栏对话界面：推荐问题 + 聊天记录 + 输入框
  3. 接知识库 kb_entries 做检索式问答，能结合当前页面的结果上下文
"""

import streamlit as st

import kb_entries as kb

BUDDY_NAME = '小胞'

# 细胞精灵：粉渐层身体 + 大眼 + 腮红 + 头顶小芽
CARTOON_SVG = """
<svg viewBox="0 0 140 140" xmlns="http://www.w3.org/2000/svg" width="100%" height="100%">
  <defs>
    <radialGradient id="buddyBody" cx="34%" cy="28%" r="78%">
      <stop offset="0%" stop-color="#FFEDF4"/>
      <stop offset="62%" stop-color="#FFCEDF"/>
      <stop offset="100%" stop-color="#F9AECB"/>
    </radialGradient>
    <radialGradient id="buddyGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#FFD9E8" stop-opacity="0.55"/>
      <stop offset="100%" stop-color="#FFD9E8" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <ellipse cx="70" cy="74" rx="60" ry="56" fill="url(#buddyGlow)"/>
  <path d="M70 30 C70 20 77 15 82 11" stroke="#F3A5C3" stroke-width="4.5"
        fill="none" stroke-linecap="round"/>
  <circle cx="84" cy="9.5" r="6.5" fill="#FFE1EE" stroke="#F3A5C3" stroke-width="3"/>
  <ellipse cx="70" cy="78" rx="45" ry="43" fill="url(#buddyBody)"
           stroke="#F2A2C1" stroke-width="3"/>
  <ellipse cx="54" cy="70" rx="7.6" ry="8.8" fill="#2F3542"/>
  <ellipse cx="86" cy="70" rx="7.6" ry="8.8" fill="#2F3542"/>
  <circle cx="56.8" cy="66.6" r="2.9" fill="#FFFFFF"/>
  <circle cx="88.8" cy="66.6" r="2.9" fill="#FFFFFF"/>
  <ellipse cx="40" cy="86" rx="7.8" ry="4.8" fill="#FF9CBD" opacity="0.55"/>
  <ellipse cx="100" cy="86" rx="7.8" ry="4.8" fill="#FF9CBD" opacity="0.55"/>
  <path d="M62 90 Q70 98 78 90" stroke="#C06C8C" stroke-width="3"
        fill="none" stroke-linecap="round"/>
  <ellipse cx="25" cy="94" rx="7.5" ry="5.6" fill="#FFD8E6" stroke="#F2A2C1"
           stroke-width="2.5" transform="rotate(-22 25 94)"/>
  <ellipse cx="115" cy="94" rx="7.5" ry="5.6" fill="#FFD8E6" stroke="#F2A2C1"
           stroke-width="2.5" transform="rotate(22 115 94)"/>
</svg>
"""

BUDDY_CSS = """
<style>
@keyframes buddyFloat { 0%,100%{transform:translateY(0) rotate(-1deg)}
                        50%{transform:translateY(-7px) rotate(1deg)} }
.buddy-wrap { text-align:center; padding: 4px 0 2px; }
.buddy-face { width: 118px; height: 118px; margin: 0 auto;
              animation: buddyFloat 3.4s ease-in-out infinite; }
.buddy-name { font-size: 15px; font-weight: 800; color: #A8456A; margin-top: 2px; }
.buddy-tag  { font-size: 11.8px; color: #6C7791; margin-top: 1px; }
.buddy-bubble {
  background: #FFF7FA; border: 1px solid #F7D3E2; border-radius: 14px;
  padding: 9px 12px; font-size: 12.8px; color: #3A4658; line-height: 1.6;
  margin: 10px 0 6px;
}
.chat-me {
  background: #EAF3FF; border: 1px solid #CFE3F8; border-radius: 12px;
  padding: 8px 11px; font-size: 12.8px; color: #2A3547; margin: 6px 0;
}
.chat-buddy {
  background: #FFF7FA; border: 1px solid #F7D9E5; border-radius: 12px;
  padding: 9px 11px; font-size: 12.8px; color: #2A3547; line-height: 1.62;
  margin: 6px 0;
}
.chat-buddy b { color: #A8456A; }
</style>
"""


def _bubble(role, text):
    cls = 'chat-me' if role == 'me' else 'chat-buddy'
    safe = (text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                .replace('\n', '<br>'))
    safe = safe.replace('**', '')
    return f'<div class="{cls}">{safe}</div>'


def answer_with_context(query, ctx=None):
    """知识库回答；命中指标/工具时附带当前结果上下文。"""
    res = kb.answer(query)
    text = res['text']

    if ctx and res['found']:
        cat = res['entries'][0].get('cat') if res['entries'] else ''
        if cat in ('解读', '边界') and ctx.get('tool'):
            text += (f"\n\n放到你这次的情况：推荐 {ctx['tool']}，预测 y_bal "
                     f"{ctx.get('pred', 0):.2f}，场景 {ctx.get('scenario', '—')}。")
    if not res['found'] and ctx and ctx.get('tool'):
        text += (f"\n\n顺带说一句你当前这一次：工具 {ctx['tool']}，"
                 f"预测 {ctx.get('pred', 0):.2f}，场景 {ctx.get('scenario', '—')}。"
                 '如果对这条结果有疑问，可以直接问我「这个分数为什么这么高」或者'
                 '「能不能信」。')
    return text


def render_sidebar(ctx=None):
    """在侧边栏渲染小助手。ctx 为当前结果上下文，可为 None。"""
    st.markdown(BUDDY_CSS, unsafe_allow_html=True)

    with st.sidebar:
        st.markdown(
            f'<div class="buddy-wrap"><div class="buddy-face">{CARTOON_SVG}</div>'
            f'<div class="buddy-name">{BUDDY_NAME}</div>'
            f'<div class="buddy-tag">有不懂的问我</div></div>',
            unsafe_allow_html=True)

        if ctx and ctx.get('tool'):
            st.markdown(
                f'<div class="buddy-bubble">你现在看的是 <b>{ctx.get("scenario", "—")}</b> 场景，'
                f'推荐 <b>{ctx["tool"]}</b>，预测 {ctx.get("pred", 0):.2f}。'
                f'对这个结果有疑问吗？</div>',
                unsafe_allow_html=True)
        else:
            st.markdown(
                '<div class="buddy-bubble">我能解释指标含义、工具原理、'
                '怎么看结果，也能教你怎么用这个网站。</div>',
                unsafe_allow_html=True)

        if 'chat' not in st.session_state:
            st.session_state.chat = []
        if 'pending_q' not in st.session_state:
            st.session_state.pending_q = None

        # 推荐问题（对话为空时展示，省地方）
        if not st.session_state.chat:
            st.markdown('<div class="buddy-tag" style="margin:6px 0 4px">'
                        '可以这样问我</div>', unsafe_allow_html=True)
            for i, q in enumerate(kb.suggest_questions(4)):
                if st.button(q, key=f'sug_{i}', width='stretch'):
                    st.session_state.pending_q = q
                    st.rerun()

        # 处理推荐问题点击
        if st.session_state.pending_q:
            q = st.session_state.pending_q
            st.session_state.pending_q = None
            st.session_state.chat.append(('me', q))
            st.session_state.chat.append(('buddy', answer_with_context(q, ctx)))

        # 历史
        for role, text in st.session_state.chat[-8:]:
            st.markdown(_bubble(role, text), unsafe_allow_html=True)

        # 输入
        q_in = st.text_input('问我点什么', key='chat_in',
                            placeholder='比如：A1 是什么指标？',
                            label_visibility='collapsed')
        c1, c2 = st.columns([1, 1])
        if c1.button('发送', key='chat_send', width='stretch', type='primary'):
            if q_in.strip():
                st.session_state.chat.append(('me', q_in.strip()))
                st.session_state.chat.append(
                    ('buddy', answer_with_context(q_in.strip(), ctx)))
                st.session_state.chat_in = ''
                st.rerun()
        if c2.button('清空', key='chat_clear', width='stretch'):
            st.session_state.chat = []
            st.rerun()

        st.markdown('<div class="buddy-tag" style="margin-top:8px;opacity:.85">'
                    '知识库还在补：指标公式和工具细节你发我，我就填进去。</div>',
                    unsafe_allow_html=True)


def floating_hint():
    """右下角小形象 + 提示气泡（纯装饰，不拦截鼠标）。"""
    st.markdown(f"""
<style>
@keyframes hintIn {{ 0%{{opacity:0;transform:translateY(10px)}}
                    100%{{opacity:1;transform:translateY(0)}} }}
.corner-buddy {{
  position: fixed; right: 20px; bottom: 84px; z-index: 9990;
  width: 84px; opacity: .96; pointer-events: none;
  animation: hintIn .8s ease-out both;
}}
.corner-buddy svg {{ width: 84px; height: 84px;
                     animation: buddyFloat 4s ease-in-out infinite; }}
.corner-tip {{
  position: fixed; right: 108px; bottom: 112px; z-index: 9990;
  background: #FFF7FA; border: 1px solid #F5D2E1; color: #8A3F5E;
  padding: 6px 11px; border-radius: 12px; font-size: 12px; font-weight: 700;
  white-space: nowrap; pointer-events: none;
  animation: hintIn 1s ease-out both;
}}
</style>
<div class="corner-tip">有问题？看左边 {BUDDY_NAME} 👈</div>
<div class="corner-buddy">{CARTOON_SVG}</div>
""", unsafe_allow_html=True)
