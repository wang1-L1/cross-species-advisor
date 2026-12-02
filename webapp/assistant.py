#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""侧边卡通小助手「小胞」（动态版）

动画：
  buddyFloat    整体上下浮动（外层容器）
  buddyBreathe  身体呼吸缩放（内层 group）
  buddyBlink    眨眼（眼睛 group 纵向压缩）
  buddySway     头顶触角左右摆
  buddyWave     小手轻微摆动
全部纯 CSS，transform-box: fill-box 保证在 SVG 里以自身为原点，不跑偏。
"""

import streamlit as st

import kb_entries as kb

BUDDY_NAME = '小胞'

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

  <g class="buddy-antenna">
    <path d="M70 30 C70 20 77 15 82 11" stroke="#F3A5C3" stroke-width="4.5"
          fill="none" stroke-linecap="round"/>
    <circle cx="84" cy="9.5" r="6.5" fill="#FFE1EE" stroke="#F3A5C3" stroke-width="3"/>
  </g>

  <g class="buddy-body">
    <ellipse cx="70" cy="78" rx="45" ry="43" fill="url(#buddyBody)"
             stroke="#F2A2C1" stroke-width="3"/>
    <g class="buddy-eyes">
      <ellipse cx="54" cy="70" rx="7.6" ry="8.8" fill="#2F3542"/>
      <ellipse cx="86" cy="70" rx="7.6" ry="8.8" fill="#2F3542"/>
      <circle cx="56.8" cy="66.6" r="2.9" fill="#FFFFFF"/>
      <circle cx="88.8" cy="66.6" r="2.9" fill="#FFFFFF"/>
    </g>
    <ellipse cx="40" cy="86" rx="7.8" ry="4.8" fill="#FF9CBD" opacity="0.55"/>
    <ellipse cx="100" cy="86" rx="7.8" ry="4.8" fill="#FF9CBD" opacity="0.55"/>
    <path d="M62 90 Q70 98 78 90" stroke="#C06C8C" stroke-width="3"
          fill="none" stroke-linecap="round"/>
  </g>

  <g class="buddy-hands">
    <ellipse cx="25" cy="94" rx="7.5" ry="5.6" fill="#FFD8E6" stroke="#F2A2C1"
             stroke-width="2.5" transform="rotate(-22 25 94)"/>
    <ellipse cx="115" cy="94" rx="7.5" ry="5.6" fill="#FFD8E6" stroke="#F2A2C1"
             stroke-width="2.5" transform="rotate(22 115 94)"/>
  </g>
</svg>
"""

BUDDY_CSS = """
<style>
/* ---- 整体浮动 ---- */
@keyframes buddyFloat {
  0%,100% { transform: translateY(0) rotate(-1deg); }
  50%     { transform: translateY(-7px) rotate(1deg); }
}
/* ---- 身体呼吸 ---- */
@keyframes buddyBreathe {
  0%,100% { transform: scale(1, 1); }
  50%     { transform: scale(1.035, 1.02); }
}
/* ---- 眨眼 ---- */
@keyframes buddyBlink {
  0%, 92%, 100% { transform: scaleY(1); }
  94.5%         { transform: scaleY(0.1); }
  97%           { transform: scaleY(1); }
}
/* ---- 触角摆动 ---- */
@keyframes buddySway {
  0%,100% { transform: rotate(-6deg); }
  50%     { transform: rotate(7deg); }
}
/* ---- 小手轻摆 ---- */
@keyframes buddyWave {
  0%,100% { transform: rotate(0deg); }
  50%     { transform: rotate(3.5deg); }
}

.buddy-face { width: 118px; height: 118px; margin: 0 auto;
              animation: buddyFloat 3.6s ease-in-out infinite; }
.buddy-face .buddy-body {
  transform-box: fill-box; transform-origin: center 62%;
  animation: buddyBreathe 3.8s ease-in-out infinite;
}
.buddy-face .buddy-eyes {
  transform-box: fill-box; transform-origin: center;
  animation: buddyBlink 5.4s ease-in-out infinite;
}
.buddy-face .buddy-antenna {
  transform-box: fill-box; transform-origin: 50% 100%;
  animation: buddySway 4.2s ease-in-out infinite;
}
.buddy-face .buddy-hands {
  transform-box: fill-box; transform-origin: center;
  animation: buddyWave 3s ease-in-out infinite;
}
/* 鼠标移上去，眨得更勤、晃得更快，像在回应你 */
.buddy-face:hover .buddy-eyes { animation-duration: 1.6s; }
.buddy-face:hover .buddy-hands { animation-duration: 1s; }

.buddy-wrap { text-align: center; padding: 4px 0 2px; }
.buddy-name { font-size: 15px; font-weight: 800; color: #A8456A; margin-top: 2px; }
.buddy-tag  { font-size: 11.8px; color: #6C7791; margin-top: 1px; }
.buddy-bubble {
  background: #FFF7FA; border: 1px solid #F7D3E2; border-radius: 14px;
  padding: 9px 12px; font-size: 12.8px; color: #3A4658; line-height: 1.6;
  margin: 10px 0 6px;
  animation: bubbleIn .5s ease-out both;
}
@keyframes bubbleIn {
  from { opacity: 0; transform: translateY(6px) scale(.97); }
  to   { opacity: 1; transform: translateY(0) scale(1); }
}
.chat-me {
  background: #EAF3FF; border: 1px solid #CFE3F8; border-radius: 12px;
  padding: 8px 11px; font-size: 12.8px; color: #2A3547; margin: 6px 0;
  animation: bubbleIn .35s ease-out both;
}
.chat-buddy {
  background: #FFF7FA; border: 1px solid #F7D9E5; border-radius: 12px;
  padding: 9px 11px; font-size: 12.8px; color: #2A3547; line-height: 1.62;
  margin: 6px 0;
  animation: bubbleIn .45s ease-out both;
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
                 '有疑问可以直接问我「这个分数为什么这么高」或「能不能信」。')
    return text


def render_sidebar(ctx=None):
    st.markdown(BUDDY_CSS, unsafe_allow_html=True)
    with st.sidebar:
        st.markdown(
            f'<div class="buddy-wrap"><div class="buddy-face">{CARTOON_SVG}</div>'
            f'<div class="buddy-name">{BUDDY_NAME}</div>'
            f'<div class="buddy-tag">有不懂的问我</div></div>',
            unsafe_allow_html=True)

        if ctx and ctx.get('tool'):
            st.markdown(
                f'<div class="buddy-bubble">你现在看的是 <b>{ctx.get("scenario", "—")}</b>，'
                f'推荐 <b>{ctx["tool"]}</b>，预测 {ctx.get("pred", 0):.2f}。'
                f'对这个结果有疑问吗？</div>', unsafe_allow_html=True)
        else:
            st.markdown(
                '<div class="buddy-bubble">我能解释指标含义、工具原理、'
                '怎么看结果，也能教你怎么用这个网站。</div>', unsafe_allow_html=True)

        if 'chat' not in st.session_state:
            st.session_state.chat = []
        if 'pending_q' not in st.session_state:
            st.session_state.pending_q = None

        if not st.session_state.chat:
            st.markdown('<div class="buddy-tag" style="margin:6px 0 4px">可以这样问我</div>',
                        unsafe_allow_html=True)
            for i, q in enumerate(kb.suggest_questions(4)):
                if st.button(q, key=f'sug_{i}', width='stretch'):
                    st.session_state.pending_q = q
                    st.rerun()

        if st.session_state.pending_q:
            q = st.session_state.pending_q
            st.session_state.pending_q = None
            st.session_state.chat.append(('me', q))
            st.session_state.chat.append(('buddy', answer_with_context(q, ctx)))

        for role, text in st.session_state.chat[-8:]:
            st.markdown(_bubble(role, text), unsafe_allow_html=True)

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
    """右下角小形象 + 提示气泡（不拦鼠标）。"""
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
