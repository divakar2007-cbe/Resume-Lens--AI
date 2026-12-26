"""ResumeLens design system: deep-navy surfaces, one indigo-violet accent.

Everything is plain CSS injected once per run - no external fonts, scripts or
network requests, so it works offline and on locked-down Windows machines.
Motion is restrained and switched off for users who prefer reduced motion.
"""
import streamlit as st

CSS = """
<style>
:root {
  --rl-bg: #0A0F1E;  --rl-surface: #101831;  --rl-surface-2: #161F3D;
  --rl-border: rgba(148, 163, 255, .16);  --rl-border-strong: rgba(148, 163, 255, .32);
  --rl-text: #E6EAF7;  --rl-muted: #98A2C3;  --rl-faint: #6B7499;
  --rl-accent: #6366F1;  --rl-accent-2: #8B5CF6;  --rl-cyan: #22D3EE;
  --rl-good: #34D399;  --rl-warn: #FBBF24;  --rl-bad: #F87171;
  --rl-radius: 14px;
  --rl-font: Inter, "Segoe UI Variable", "Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif;
}

/* ---------- page frame ---------- */
.stApp {
  background:
    radial-gradient(1100px 560px at 85% -8%, rgba(99, 102, 241, .20), transparent 62%),
    radial-gradient(800px 480px at -8% 6%, rgba(139, 92, 246, .13), transparent 58%),
    var(--rl-bg);
  color: var(--rl-text);
  font-family: var(--rl-font);
}
html, body, [class*="st-"], button, input, textarea { font-family: var(--rl-font); }
/* Streamlit renders its built-in icons as Material Symbols ligature text.
   Keep those glyphs on their icon font instead of the app-wide text font. */
[data-testid="stIconMaterial"] {
  font-family: "Material Symbols Rounded" !important;
  font-feature-settings: "liga";
  -webkit-font-feature-settings: "liga";
  font-weight: normal;
  font-style: normal;
  letter-spacing: normal;
  text-transform: none;
  white-space: nowrap;
  word-wrap: normal;
  direction: ltr;
  line-height: 1;
}
#MainMenu, footer { visibility: hidden; }
header[data-testid="stHeader"] { background: transparent; }
[data-testid="stMainBlockContainer"], .block-container { padding-top: 2.2rem; max-width: 1180px; }
h1, h2, h3, h4 { color: var(--rl-text); letter-spacing: -0.015em; font-weight: 650; }
h2 { font-size: 1.35rem; margin-top: 1.4rem; }
h3 { font-size: 1.1rem; }
p, li, label, .stMarkdown { color: var(--rl-text); }
.stCaption, [data-testid="stCaptionContainer"] { color: var(--rl-muted); }
a { color: #A5B4FC; }
hr { border-color: var(--rl-border); }

/* ---------- sidebar ---------- */
[data-testid="stSidebar"] { background: linear-gradient(180deg, #0D1429 0%, #0A0F1E 100%); border-right: 1px solid var(--rl-border); }
[data-testid="stSidebar"] .stButton > button {
  justify-content: flex-start; text-align: left; background: transparent; border: 1px solid transparent;
  color: var(--rl-muted); padding: .42rem .75rem; font-weight: 500; border-radius: 10px; box-shadow: none;
}
[data-testid="stSidebar"] .stButton > button:hover { background: rgba(99, 102, 241, .10); color: var(--rl-text); border-color: transparent; transform: none; }
[data-testid="stSidebar"] .stButton > button[kind="primary"],
[data-testid="stSidebar"] .stButton > button[data-testid="stBaseButton-primary"] {
  background: rgba(99, 102, 241, .18); color: #fff; border: 1px solid rgba(129, 140, 248, .45); box-shadow: none;
}
.rl-navlabel { font-size: .68rem; letter-spacing: .14em; text-transform: uppercase; color: var(--rl-faint); margin: 1.1rem 0 .25rem .35rem; }
.rl-brand { display: flex; align-items: center; gap: .6rem; padding: .2rem .2rem .6rem .2rem; }
.rl-brand-name { font-weight: 700; font-size: 1.08rem; letter-spacing: -0.01em; }
.rl-brand-sub { font-size: .72rem; color: var(--rl-muted); margin-top: -2px; }

/* ---------- buttons ---------- */
.stButton > button, .stDownloadButton > button {
  border-radius: 10px; border: 1px solid var(--rl-border-strong); background: rgba(255,255,255,.035);
  color: var(--rl-text); font-weight: 550; transition: transform .15s ease, box-shadow .15s ease, border-color .15s ease, background .15s ease;
}
.stButton > button:hover, .stDownloadButton > button:hover {
  border-color: rgba(165, 180, 252, .7); background: rgba(99, 102, 241, .12); transform: translateY(-1px);
  box-shadow: 0 6px 18px rgba(79, 70, 229, .22); color: #fff;
}
.stButton > button[kind="primary"], .stButton > button[data-testid="stBaseButton-primary"],
.stDownloadButton > button[kind="primary"] {
  background: linear-gradient(135deg, var(--rl-accent), var(--rl-accent-2)); border: 0; color: #fff;
  box-shadow: 0 8px 24px rgba(99, 102, 241, .35);
}
.stButton > button[kind="primary"]:hover, .stButton > button[data-testid="stBaseButton-primary"]:hover {
  filter: brightness(1.08); box-shadow: 0 10px 30px rgba(99, 102, 241, .5); background: linear-gradient(135deg, var(--rl-accent), var(--rl-accent-2));
}
.stButton > button:disabled { opacity: .45; transform: none; box-shadow: none; }

/* ---------- inputs ---------- */
[data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div {
  background: var(--rl-surface) !important; border-color: var(--rl-border) !important; border-radius: 10px !important;
}
[data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within, [data-baseweb="select"] > div:focus-within {
  border-color: rgba(129, 140, 248, .8) !important; box-shadow: 0 0 0 3px rgba(99, 102, 241, .22);
}
[data-testid="stFileUploaderDropzone"] {
  background: linear-gradient(180deg, rgba(99,102,241,.07), rgba(99,102,241,.02));
  border: 1.5px dashed var(--rl-border-strong); border-radius: var(--rl-radius); padding: 1.6rem 1rem; transition: border-color .2s ease, background .2s ease;
}
[data-testid="stFileUploaderDropzone"]:hover { border-color: rgba(165, 180, 252, .85); background: rgba(99, 102, 241, .10); }

/* ---------- native widgets restyled ---------- */
[data-testid="stMetric"] { background: var(--rl-surface); border: 1px solid var(--rl-border); border-radius: var(--rl-radius); padding: .9rem 1rem; }
[data-testid="stMetricLabel"] { color: var(--rl-muted); }
[data-testid="stExpander"] { border: 1px solid var(--rl-border); border-radius: var(--rl-radius); background: rgba(16, 24, 49, .55); }
[data-testid="stExpander"] summary { font-weight: 550; }
button[data-baseweb="tab"] { color: var(--rl-muted); font-weight: 550; }
button[data-baseweb="tab"][aria-selected="true"] { color: #fff; }
[data-baseweb="tab-highlight"] { background: linear-gradient(90deg, var(--rl-accent), var(--rl-accent-2)) !important; height: 2px !important; }
[data-baseweb="tab-border"] { background: var(--rl-border) !important; }
[data-testid="stChatMessage"] { background: var(--rl-surface); border: 1px solid var(--rl-border); border-radius: var(--rl-radius); padding: .8rem 1rem; }
[data-testid="stChatInput"] { border-radius: 14px; }
[data-testid="stProgress"] > div > div > div > div { background: linear-gradient(90deg, var(--rl-accent), var(--rl-cyan)); }
[data-testid="stAlert"] { border-radius: 12px; }

/* ---------- motion ---------- */
@keyframes rlFadeUp { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
@keyframes rlFloat { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-7px); } }
@keyframes rlScan { 0% { top: 6%; opacity: 0; } 12% { opacity: 1; } 88% { opacity: 1; } 100% { top: 92%; opacity: 0; } }
@keyframes rlPulse { 0%, 100% { opacity: .35; transform: scale(.85); } 50% { opacity: 1; transform: scale(1); } }
@keyframes rlRing { from { stroke-dashoffset: var(--rl-circ); } }
@keyframes rlGrow { from { width: 0; } }
@keyframes rlCount { from { --rl-n: 0; } }
@property --rl-n { syntax: '<integer>'; initial-value: 0; inherits: false; }
[data-testid="stElementContainer"] { animation: rlFadeUp .42s ease both; }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }

/* ---------- layout primitives ---------- */
.block-container, [data-testid="stMainBlockContainer"] { min-width: 0; }
.block-container > div, [data-testid="stVerticalBlock"], [data-testid="stColumn"] {
  min-width: 0;
  overflow-wrap: anywhere;
}
[data-testid="stColumn"] p, [data-testid="stColumn"] li, [data-testid="stColumn"] label,
[data-testid="stColumn"] h1, [data-testid="stColumn"] h2, [data-testid="stColumn"] h3,
[data-testid="stColumn"] h4 { overflow-wrap: anywhere; }

/* Keep form labels, tables and chat messages inside their containers at
   narrow widths instead of allowing Streamlit's horizontal content to clip. */
@media (max-width: 760px) {
  [data-testid="stMainBlockContainer"], .block-container { padding-left: 1rem; padding-right: 1rem; }
  [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
  [data-testid="stColumn"] { width: 100% !important; flex: 1 1 100% !important; }
  [data-testid="stDataFrame"], [data-testid="stTable"], .stDataFrame, .stTable {
    max-width: 100%;
    overflow-x: auto;
  }
  [data-testid="stChatMessage"] { max-width: 100%; }
  [data-testid="stChatInput"] { width: 100%; }
  .rl-h1 { font-size: 2rem; }
  .rl-visual { height: 320px; }
  .rl-doc { width: 220px; height: 300px; }
  .rl-card { min-height: 0; }
  .rl-field { align-items: flex-start; }
  .rl-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
.rl-header { margin: 0 0 1.3rem 0; padding-bottom: 1rem; border-bottom: 1px solid var(--rl-border); }
.rl-eyebrow { font-size: .72rem; letter-spacing: .16em; text-transform: uppercase; color: #A5B4FC; font-weight: 650; margin-bottom: .35rem; }
.rl-title { font-size: 1.85rem; line-height: 1.15; font-weight: 700; letter-spacing: -0.02em; margin: 0; }
.rl-sub { color: var(--rl-muted); margin: .45rem 0 0 0; font-size: 1.0rem; max-width: 62ch; }
.rl-card { background: var(--rl-surface); border: 1px solid var(--rl-border); border-radius: var(--rl-radius); padding: 1.1rem 1.2rem; min-height: 158px; transition: border-color .2s ease, transform .2s ease, box-shadow .2s ease; }
.rl-card:hover { border-color: var(--rl-border-strong); transform: translateY(-2px); box-shadow: 0 12px 30px rgba(2, 6, 23, .35); }
.rl-card h4 { margin: .55rem 0 .25rem 0; font-size: 1.0rem; }
.rl-card p { color: var(--rl-muted); font-size: .9rem; margin: 0; line-height: 1.45; }
.rl-icon { width: 38px; height: 38px; border-radius: 10px; display: grid; place-items: center; background: linear-gradient(135deg, rgba(99,102,241,.28), rgba(139,92,246,.18)); border: 1px solid var(--rl-border-strong); }
.rl-icon svg { width: 20px; height: 20px; stroke: #C7D2FE; fill: none; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
.rl-panel { background: rgba(16, 24, 49, .7); border: 1px solid var(--rl-border); border-radius: var(--rl-radius); padding: 1rem 1.2rem; backdrop-filter: blur(8px); }
.rl-section-title { font-size: .78rem; letter-spacing: .12em; text-transform: uppercase; color: var(--rl-muted); font-weight: 650; margin: 1.4rem 0 .6rem 0; }
.rl-empty { border: 1px dashed var(--rl-border-strong); border-radius: var(--rl-radius); padding: 1.4rem; color: var(--rl-muted); background: rgba(16, 24, 49, .45); }

/* ---------- KPI ---------- */
.rl-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: .8rem; }
.rl-kpi { background: var(--rl-surface); border: 1px solid var(--rl-border); border-radius: var(--rl-radius); padding: .95rem 1.1rem; }
.rl-kpi-label { color: var(--rl-muted); font-size: .78rem; letter-spacing: .04em; }
.rl-kpi-value { font-size: 1.9rem; font-weight: 700; letter-spacing: -0.02em; margin-top: .15rem; line-height: 1.1; }
.rl-kpi-hint { color: var(--rl-faint); font-size: .75rem; margin-top: .25rem; }
.rl-count { --rl-n: var(--rl-target); animation: rlCount 1.3s cubic-bezier(.2,.7,.2,1) both; counter-reset: rln var(--rl-n); }
.rl-count::after { content: counter(rln) var(--rl-suffix, ""); }

/* ---------- chips ---------- */
.rl-chips { display: flex; flex-wrap: wrap; gap: .4rem; }
.rl-chip { display: inline-block; padding: .22rem .65rem; border-radius: 999px; font-size: .8rem; font-weight: 550; border: 1px solid var(--rl-border-strong); background: rgba(255,255,255,.04); color: var(--rl-text); transition: transform .15s ease, background .15s ease; }
.rl-chip:hover { transform: translateY(-1px); background: rgba(99, 102, 241, .16); }
.rl-chip.good { border-color: rgba(52, 211, 153, .45); background: rgba(52, 211, 153, .10); color: #A7F3D0; }
.rl-chip.warn { border-color: rgba(251, 191, 36, .45); background: rgba(251, 191, 36, .09); color: #FDE68A; }
.rl-chip.bad { border-color: rgba(248, 113, 113, .45); background: rgba(248, 113, 113, .09); color: #FECACA; }
.rl-chip.accent { border-color: rgba(129, 140, 248, .6); background: rgba(99, 102, 241, .16); color: #C7D2FE; }

/* ---------- bars & rings ---------- */
.rl-bar-row { margin: .55rem 0; }
.rl-bar-top { display: flex; justify-content: space-between; font-size: .86rem; margin-bottom: .28rem; }
.rl-bar-top span:last-child { color: var(--rl-muted); font-variant-numeric: tabular-nums; }
.rl-bar-track { height: 8px; border-radius: 999px; background: rgba(148, 163, 255, .12); overflow: hidden; }
.rl-bar-fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, var(--rl-accent), var(--rl-accent-2)); animation: rlGrow .9s cubic-bezier(.2,.7,.2,1) both; }
.rl-bar-fill.good { background: linear-gradient(90deg, #10B981, #34D399); }
.rl-bar-fill.warn { background: linear-gradient(90deg, #F59E0B, #FBBF24); }
.rl-bar-fill.bad { background: linear-gradient(90deg, #EF4444, #F87171); }
.rl-bar-note { color: var(--rl-faint); font-size: .75rem; margin-top: .2rem; }
.rl-ring { display: inline-flex; flex-direction: column; align-items: center; gap: .35rem; }
.rl-ring svg { overflow: visible; }
.rl-ring .track { stroke: rgba(148, 163, 255, .14); }
.rl-ring .arc { stroke-linecap: round; animation: rlRing 1.2s cubic-bezier(.2,.7,.2,1) both; filter: drop-shadow(0 0 6px rgba(99, 102, 241, .45)); }
.rl-ring-label { font-size: .85rem; color: var(--rl-muted); text-align: center; }
.rl-ring-value { font-size: 1.7rem; font-weight: 700; fill: var(--rl-text); }

/* ---------- radar ---------- */
.rl-radar text { fill: var(--rl-muted); font-size: 11px; }
.rl-radar .grid { fill: none; stroke: rgba(148, 163, 255, .16); }
.rl-radar .axis { stroke: rgba(148, 163, 255, .12); }
.rl-radar .shape { fill: rgba(99, 102, 241, .28); stroke: #818CF8; stroke-width: 2; animation: rlFadeUp .9s ease both; }
.rl-radar circle.dot { fill: #C7D2FE; }

/* ---------- lists & fields ---------- */
.rl-list { list-style: none; margin: 0; padding: 0; }
.rl-list li { position: relative; padding: .28rem 0 .28rem 1.15rem; color: var(--rl-text); font-size: .9rem; line-height: 1.45; }
.rl-list li::before { content: ""; position: absolute; left: 0; top: .78rem; width: 7px; height: 7px; border-radius: 50%; background: var(--rl-accent); }
.rl-list.good li::before { background: var(--rl-good); } .rl-list.warn li::before { background: var(--rl-warn); } .rl-list.bad li::before { background: var(--rl-bad); }
.rl-fields { display: grid; gap: .1rem; }
.rl-field { display: flex; justify-content: space-between; gap: 1rem; padding: .42rem 0; border-bottom: 1px solid rgba(148, 163, 255, .08); font-size: .9rem; }
.rl-field span { color: var(--rl-muted); } .rl-field b { font-weight: 550; text-align: right; word-break: break-word; }

/* ---------- ranking rows ---------- */
.rl-rank { display: grid; grid-template-columns: 44px minmax(150px, 1.2fr) 2fr minmax(120px, .8fr); gap: 1rem; align-items: center; background: var(--rl-surface); border: 1px solid var(--rl-border); border-radius: var(--rl-radius); padding: .8rem 1rem; margin-bottom: .55rem; transition: border-color .2s ease, transform .2s ease; }
.rl-rank:hover { border-color: var(--rl-border-strong); transform: translateX(2px); }
.rl-rank.top { border-color: rgba(129, 140, 248, .55); background: linear-gradient(90deg, rgba(99, 102, 241, .14), var(--rl-surface) 60%); }
.rl-rank .n { width: 34px; height: 34px; border-radius: 10px; display: grid; place-items: center; font-weight: 700; background: rgba(99, 102, 241, .18); color: #C7D2FE; }
.rl-rank .who b { display: block; } .rl-rank .who span { color: var(--rl-muted); font-size: .8rem; }
.rl-rank .rl-bar-row { margin: .15rem 0; } .rl-rank .meta { color: var(--rl-muted); font-size: .8rem; text-align: right; }
@media (max-width: 760px) { .rl-rank { grid-template-columns: 36px 1fr; } .rl-rank .meta { text-align: left; } }

/* ---------- timeline & quotes ---------- */
.rl-timeline { position: relative; margin: .3rem 0 0 .35rem; padding-left: 1.3rem; border-left: 1px solid var(--rl-border-strong); }
.rl-tl-item { position: relative; padding: 0 0 1rem 0; }
.rl-tl-item::before { content: ""; position: absolute; left: -1.62rem; top: .3rem; width: 11px; height: 11px; border-radius: 50%; background: linear-gradient(135deg, var(--rl-accent), var(--rl-accent-2)); box-shadow: 0 0 0 4px rgba(99, 102, 241, .18); }
.rl-tl-title { font-weight: 600; }
.rl-tl-meta { color: var(--rl-faint); font-size: .76rem; }
.rl-tl-detail { color: var(--rl-muted); font-size: .86rem; margin-top: .15rem; }
.rl-quote { border-left: 3px solid var(--rl-accent); background: rgba(99, 102, 241, .08); padding: .55rem .8rem; border-radius: 0 10px 10px 0; margin: .5rem 0; font-size: .88rem; }
.rl-quote small { display: block; color: var(--rl-faint); letter-spacing: .08em; text-transform: uppercase; font-size: .66rem; margin-bottom: .15rem; }
.rl-callout { border: 1px solid var(--rl-border-strong); border-radius: var(--rl-radius); padding: .9rem 1.1rem; background: rgba(99, 102, 241, .08); }
.rl-callout b { color: #C7D2FE; }

/* ---------- hero ---------- */
.rl-hero-copy { padding: 1.2rem 0 1.1rem 0; }
.rl-pill { display: inline-flex; align-items: center; gap: .5rem; font-size: .78rem; font-weight: 600; color: #C7D2FE; padding: .3rem .8rem; border-radius: 999px; border: 1px solid rgba(129, 140, 248, .45); background: rgba(99, 102, 241, .12); }
.rl-pill i { width: 7px; height: 7px; border-radius: 50%; background: var(--rl-cyan); box-shadow: 0 0 10px var(--rl-cyan); animation: rlPulse 2s ease-in-out infinite; }
.rl-h1 { font-size: clamp(2.2rem, 4.2vw, 3.35rem); line-height: 1.04; font-weight: 750; letter-spacing: -0.035em; margin: 1rem 0 .9rem 0; }
.rl-h1 em { font-style: normal; background: linear-gradient(120deg, #A5B4FC, #C4B5FD 45%, #67E8F9); -webkit-background-clip: text; background-clip: text; color: transparent; }
.rl-lead { color: var(--rl-muted); font-size: 1.08rem; line-height: 1.55; max-width: 52ch; }
.rl-visual { position: relative; height: 380px; display: grid; place-items: center; }
.rl-doc { position: relative; width: 250px; height: 330px; border-radius: 16px; background: linear-gradient(180deg, #17214A, #111A3A); border: 1px solid var(--rl-border-strong); box-shadow: 0 30px 70px rgba(2, 6, 23, .6), 0 0 0 1px rgba(99, 102, 241, .1); padding: 22px 20px; overflow: hidden; animation: rlFloat 6s ease-in-out infinite; }
.rl-doc .ln { height: 7px; border-radius: 4px; background: rgba(165, 180, 252, .22); margin-bottom: 11px; }
.rl-doc .ln.h { height: 11px; width: 55%; background: rgba(199, 210, 254, .55); margin-bottom: 15px; }
.rl-doc .ln.hl { background: linear-gradient(90deg, rgba(99, 102, 241, .75), rgba(34, 211, 238, .55)); }
.rl-doc .beam { position: absolute; left: 0; right: 0; height: 46px; top: 6%; background: linear-gradient(180deg, transparent, rgba(34, 211, 238, .25), transparent); border-bottom: 1.5px solid rgba(103, 232, 249, .8); animation: rlScan 4.2s ease-in-out infinite; }
.rl-float { position: absolute; padding: .38rem .8rem; border-radius: 12px; font-size: .8rem; font-weight: 600; background: rgba(16, 24, 49, .88); border: 1px solid var(--rl-border-strong); backdrop-filter: blur(8px); box-shadow: 0 12px 30px rgba(2, 6, 23, .5); animation: rlFloat 5s ease-in-out infinite; transition: transform .2s ease, border-color .2s ease; }
.rl-float:hover { border-color: #A5B4FC; transform: scale(1.06); }
.rl-float .dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-right: .45rem; background: var(--rl-good); }
.rl-float.b { background: rgba(16, 24, 49, .88); }
.rl-ai-card { position: relative; overflow: hidden; border-radius: 18px; padding: 1.4rem 1.6rem; border: 1px solid rgba(129, 140, 248, .5); background: linear-gradient(135deg, rgba(99, 102, 241, .22), rgba(139, 92, 246, .12) 55%, rgba(34, 211, 238, .08)); }
.rl-ai-card::after { content: ""; position: absolute; right: -60px; top: -60px; width: 220px; height: 220px; border-radius: 50%; background: radial-gradient(circle, rgba(139, 92, 246, .45), transparent 65%); pointer-events: none; }
.rl-ai-card h3 { margin: .2rem 0 .3rem 0; font-size: 1.35rem; }
.rl-ai-card p { color: #C7CFEA; margin: 0 0 .8rem 0; max-width: 60ch; }
.rl-typing { display: inline-flex; gap: 4px; margin-left: .5rem; vertical-align: middle; }
.rl-typing i { width: 6px; height: 6px; border-radius: 50%; background: #A5B4FC; animation: rlPulse 1.3s ease-in-out infinite; }
.rl-typing i:nth-child(2) { animation-delay: .18s; } .rl-typing i:nth-child(3) { animation-delay: .36s; }
.rl-footer { margin-top: 3rem; padding-top: 1.2rem; border-top: 1px solid var(--rl-border); color: var(--rl-faint); font-size: .8rem; display: flex; justify-content: space-between; gap: 1rem; flex-wrap: wrap; }

/* ---------- resume paper / preview ---------- */
.rl-paper { background: #F8FAFC; color: #0F172A; border-radius: 8px; padding: 26px 30px; box-shadow: 0 18px 45px rgba(2, 6, 23, .5); font-size: 12.5px; line-height: 1.5; max-height: 620px; overflow: auto; }
.rl-paper h1 { font-size: 22px; margin: 0; color: var(--rl-paper-accent, #0F172A); }
.rl-paper .contact { color: #475569; margin: 3px 0 10px 0; }
.rl-paper h2 { font-size: 11.5px; letter-spacing: .12em; text-transform: uppercase; color: var(--rl-paper-accent, #0F172A); border-bottom: 1px solid #CBD5E1; padding-bottom: 2px; margin: 12px 0 5px 0; }
.rl-paper p, .rl-paper li { color: #0F172A; margin: 0 0 3px 0; }
.rl-paper ul { margin: 2px 0 6px 18px; padding: 0; }
.rl-paper.serif { font-family: Georgia, "Times New Roman", serif; }
.rl-textpreview { background: var(--rl-surface); border: 1px solid var(--rl-border); border-radius: 12px; padding: .9rem 1rem; max-height: 280px; overflow: auto; white-space: pre-wrap; font-family: ui-monospace, "Cascadia Mono", Consolas, monospace; font-size: .78rem; color: var(--rl-muted); }

/* ---------- confusion matrix ---------- */
.rl-cm { display: grid; grid-template-columns: 90px 1fr 1fr; gap: 6px; max-width: 420px; font-size: .85rem; }
.rl-cm div { padding: .9rem .5rem; text-align: center; border-radius: 10px; }
.rl-cm .hd { color: var(--rl-muted); background: transparent; padding: .4rem; }
.rl-cm .cell { font-size: 1.5rem; font-weight: 700; border: 1px solid var(--rl-border); }
.rl-cm .ok { background: rgba(52, 211, 153, .16); color: #A7F3D0; }
.rl-cm .no { background: rgba(248, 113, 113, .12); color: #FECACA; }
</style>
"""

LIGHT_CSS = """
<style>
:root {
  --rl-bg: #F4F6FB;
  --rl-surface: #FFFFFF;
  --rl-surface-2: #EEF2F8;
  --rl-border: rgba(67, 82, 120, .16);
  --rl-border-strong: rgba(67, 82, 120, .28);
  --rl-text: #182036;
  --rl-muted: #63708A;
  --rl-faint: #8993A8;
}
.stApp {
  background:
    radial-gradient(1100px 560px at 85% -8%, rgba(99, 102, 241, .10), transparent 62%),
    radial-gradient(800px 480px at -8% 6%, rgba(139, 92, 246, .07), transparent 58%),
    var(--rl-bg);
}
[data-testid="stSidebar"] { background: linear-gradient(180deg, #FFFFFF 0%, #F4F6FB 100%); }
[data-testid="stSidebar"] .stButton > button[kind="primary"] { color: #30398F; }
[data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div { color: var(--rl-text) !important; }
[data-testid="stMetric"], [data-testid="stExpander"], .rl-card, .rl-kpi, .rl-panel,
.rl-rank, [data-testid="stChatMessage"] { box-shadow: 0 8px 24px rgba(43, 52, 84, .07); }
.rl-card:hover, .rl-rank:hover { box-shadow: 0 12px 30px rgba(43, 52, 84, .12); }
.rl-doc { background: linear-gradient(180deg, #EEF2FF, #E8ECF7); box-shadow: 0 30px 70px rgba(43, 52, 84, .18); }
.rl-float { background: rgba(255, 255, 255, .94); box-shadow: 0 12px 30px rgba(43, 52, 84, .14); }
.rl-paper { box-shadow: 0 18px 45px rgba(43, 52, 84, .15); }
.rl-textpreview { background: #FFFFFF; }
.rl-callout b { color: #4F46E5; }
</style>
"""


def apply_theme():
    """Inject the design system. Safe to call on every run."""
    query_theme = st.query_params.get("theme")
    theme = st.session_state.get("theme")
    if theme not in {"dark", "light"}:
        theme = "light" if query_theme == "light" else "dark"
        st.session_state["theme"] = theme
    st.markdown(CSS, unsafe_allow_html=True)
    if theme == "light":
        st.markdown(LIGHT_CSS, unsafe_allow_html=True)
