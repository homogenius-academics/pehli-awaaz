"""Mobile-first styling and small UI helpers (read-back voice, chips, cards)."""

from __future__ import annotations

import html
import json

import streamlit as st
import streamlit.components.v1 as components

CSS = """
<style>
:root { --ss-red:#C62828; --ss-amber:#E65100; --ss-green:#2E7D32; --ss-blue:#1565C0; }
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDecoration"] {visibility:hidden; height:0;}
header[data-testid="stHeader"] {display:none;}
[data-testid="InputInstructions"] {display:none;}  /* "Press Ctrl+Enter…" means nothing on a phone */
[data-testid="stHeaderActionElements"], .stMarkdown h1 a, .stMarkdown h2 a, .stMarkdown h3 a, .stMarkdown h4 a {display:none !important;}
.block-container {max-width: 520px; padding: 0.8rem 0.9rem 5rem 0.9rem;}
h1, h2, h3 {letter-spacing: -0.01em;}
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {
    width: 100%; min-height: 3.1rem; font-size: 1.02rem; font-weight: 600; border-radius: 14px;
}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
    background: var(--ss-red); border-color: var(--ss-red);
}
textarea, input {font-size: 1.02rem !important;}
[data-testid="stAudioInput"] {border: 2px dashed #ef9a9a; border-radius: 16px; padding: 6px;}
.ss-top {display:flex; justify-content:space-between; align-items:center; gap:8px; background:#1b1b1b; color:#fff;
    border-radius: 14px; padding: 10px 14px; margin-bottom: 10px;}
.ss-top b {font-size: 1.05rem;} .ss-top small {opacity: .8;}
.ss-top.case {display:block;} .ss-top.case b {font-size:.98rem; word-break:break-all;}
.ss-top .ss-chip {color:#fff; background:rgba(255,255,255,.12); border-color:rgba(255,255,255,.3);}
.ss-top .ss-chip.red {background:rgba(239,83,80,.45);} .ss-top .ss-chip.amber {background:rgba(255,152,0,.4);}
.ss-top .ss-chip.green {background:rgba(102,187,106,.35);}
.ss-card {border:1px solid rgba(128,128,128,.35); border-radius:14px; padding:12px 14px; margin:8px 0;}
.ss-card.alert {border-color:#ef9a9a; background:rgba(198,40,40,.06);}
.ss-card.ok {border-color:#a5d6a7; background:rgba(46,125,50,.06);}
.ss-card.info {border-color:#90caf9; background:rgba(21,101,192,.06);}
.ss-chip {display:inline-block; padding:3px 10px; margin:3px 4px 0 0; border-radius:999px; font-size:.86rem;
    background:rgba(128,128,128,.15); border:1px solid rgba(128,128,128,.25);}
.ss-chip.red {background:rgba(198,40,40,.12); border-color:rgba(198,40,40,.35);}
.ss-chip.green {background:rgba(46,125,50,.12); border-color:rgba(46,125,50,.35);}
.ss-chip.amber {background:rgba(230,81,0,.12); border-color:rgba(230,81,0,.35);}
.ss-chip.blue {background:rgba(21,101,192,.12); border-color:rgba(21,101,192,.35);}
.ss-muted {opacity:.72; font-size:.88rem;}
.ss-step {font-size:.8rem; text-transform:uppercase; letter-spacing:.06em; opacity:.7; margin-top:6px;}
.ss-big {font-size:1.6rem; font-weight:700;}
div[role="radiogroup"] {gap: .25rem; flex-wrap: wrap;}
@media (max-width: 640px) {
  .block-container {padding-left: .6rem; padding-right: .6rem;}
  h1 {font-size: 1.6rem;} h2 {font-size: 1.3rem;} h3 {font-size: 1.12rem;}
}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def chip(text: str, tone: str = "") -> str:
    return f'<span class="ss-chip {tone}">{html.escape(str(text))}</span>'


def card(body_html: str, tone: str = "") -> None:
    st.markdown(f'<div class="ss-card {tone}">{body_html}</div>', unsafe_allow_html=True)


def speak_button(text: str, lang: str = "hi-IN", label: str = "🔊 Read back aloud", height: int = 58) -> None:
    """Browser text-to-speech (no keys, works offline on most phones).

    The click happens inside the component, so mobile browsers allow audio.
    """
    payload = json.dumps(text)
    lang_js = json.dumps(lang)
    components.html(
        f"""
        <button id="spk" style="width:100%;min-height:48px;border-radius:14px;border:1px solid #888;
            background:#fff8e1;font-size:16px;font-weight:600;cursor:pointer">{html.escape(label)}</button>
        <script>
        const text = {payload}; const lang = {lang_js};
        document.getElementById('spk').addEventListener('click', () => {{
            if (!('speechSynthesis' in window)) {{ alert('Speech not supported in this browser'); return; }}
            window.speechSynthesis.cancel();
            const u = new SpeechSynthesisUtterance(text);
            u.lang = lang; u.rate = 0.92;
            const v = window.speechSynthesis.getVoices().find(v => v.lang && v.lang.startsWith(lang.split('-')[0]));
            if (v) u.voice = v;
            window.speechSynthesis.speak(u);
        }});
        </script>
        """,
        height=height,
    )


def countdown_text(deadline_iso: str, now) -> tuple[str, str]:
    from datetime import datetime
    deadline = datetime.fromisoformat(deadline_iso)
    left = deadline - now
    hours = left.total_seconds() / 3600
    if hours <= 0:
        return "Form I overdue", "red"
    h, m = int(hours), int((hours - int(hours)) * 60)
    tone = "green" if hours > 24 else ("amber" if hours > 6 else "red")
    return f"Form I due in {h}h {m:02d}m", tone
