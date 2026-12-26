"""HTML building blocks for the ResumeLens design system.

Each function returns an HTML string for ``st.markdown(..., unsafe_allow_html=True)``.
Resume text is untrusted input, so every dynamic value is escaped here -
callers never need to (and must not) pre-escape.
"""
import math
from html import escape

ICONS = {
    "file": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
    "chat": '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/><path d="M9 11h6M9 14h3"/>',
    "grid": '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
    "edit": '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
    "target": '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4"/><circle cx="12" cy="12" r=".8"/>',
    "route": '<circle cx="6" cy="18" r="2"/><circle cx="18" cy="6" r="2"/><path d="M8 18h6a3 3 0 0 0 0-6h-4a3 3 0 0 1 0-6h6"/>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    "users": '<circle cx="9" cy="8" r="3"/><path d="M3 19a6 6 0 0 1 12 0"/><circle cx="17" cy="9" r="2.4"/><path d="M16 14.2A5 5 0 0 1 21 19"/>',
    "compare": '<path d="M7 4v13M7 17l-3-3M7 17l3-3M17 20V7M17 7l-3 3M17 7l3 3"/>',
    "chart": '<path d="M4 20V4M4 20h16"/><path d="M8 16v-5M12 16V8M16 16v-3"/>',
    "clock": '<circle cx="12" cy="12" r="8"/><path d="M12 7v5l3 2"/>',
    "logo": '<circle cx="10.5" cy="10.5" r="5.5"/><path d="M15 15l5 5"/><path d="M8 10.5h5M8 8.2h3"/>',
}


def stretch_for(widget):
    """Keyword argument that makes ``widget`` fill its container. Newer Streamlit
    replaced ``use_container_width=True`` with ``width="stretch"``; use whichever
    the installed version accepts."""
    import inspect
    try:
        accepts_width = "width" in inspect.signature(widget).parameters
    except (TypeError, ValueError):
        accepts_width = False
    return {"width": "stretch"} if accepts_width else {"use_container_width": True}


def stretch():
    """``**stretch()`` for any button or download button."""
    import streamlit as st
    return stretch_for(st.button)


def e(value):
    """Escape any value for safe inclusion in HTML."""
    return escape(str(value), quote=True)


def icon(name):
    return f'<span class="rl-icon"><svg viewBox="0 0 24 24" aria-hidden="true">{ICONS[name]}</svg></span>'


def html(markup):
    """Render trusted (already-escaped) markup. Streamlit is imported here so
    the rest of this module (pure string building) works without it."""
    import streamlit as st
    st.markdown(markup, unsafe_allow_html=True)


def tone_for(value):
    """good/warn/bad class for a 0-100 score."""
    if value is None:
        return ""
    return "good" if value >= 75 else ("warn" if value >= 50 else "bad")


def delta_tone(metric, difference):
    """Chip colour for a metric change: green = better, red = worse. For skill
    gaps a decrease is the improvement."""
    if difference == 0:
        return ""
    improved = difference < 0 if metric.startswith("Skill Gaps") else difference > 0
    return "good" if improved else "bad"


def header_html(title, subtitle="", eyebrow=""):
    eyebrow_html = f'<div class="rl-eyebrow">{e(eyebrow)}</div>' if eyebrow else ""
    sub_html = f'<p class="rl-sub">{e(subtitle)}</p>' if subtitle else ""
    return f'<div class="rl-header">{eyebrow_html}<h1 class="rl-title">{e(title)}</h1>{sub_html}</div>'


def page_header(title, subtitle="", eyebrow=""):
    html(header_html(title, subtitle, eyebrow))


def section_title(text):
    html(f'<div class="rl-section-title">{e(text)}</div>')


def empty_state_html(message_html):
    """``message_html`` is trusted markup written by the app (not user text)."""
    return f'<div class="rl-empty">{message_html}</div>'


def empty_state(message_html):
    html(empty_state_html(message_html))


def kpi_html(label, value, hint="", suffix="", animate=True):
    """One KPI tile. Integer values count up from 0 (CSS only); anything else
    (e.g. an em dash for "no data yet") is shown as-is."""
    if animate and isinstance(value, int) and not isinstance(value, bool):
        shown = (f'<span class="rl-count" style="--rl-target:{value};--rl-suffix:\'{e(suffix)}\'" '
                 f'aria-label="{value}{e(suffix)}"></span>')
    else:
        shown = e(value) + e(suffix)
    hint_html = f'<div class="rl-kpi-hint">{e(hint)}</div>' if hint else ""
    return (f'<div class="rl-kpi"><div class="rl-kpi-label">{e(label)}</div>'
            f'<div class="rl-kpi-value">{shown}</div>{hint_html}</div>')


def kpi_row(items):
    """``items``: dicts with label, value and optional hint/suffix."""
    html('<div class="rl-kpis">' + "".join(kpi_html(**item) for item in items) + "</div>")


def chip(text, tone=""):
    return f'<span class="rl-chip {e(tone)}">{e(text)}</span>'


def chips(items, tone="", empty="None"):
    items = list(items)
    if not items:
        return f'<span class="rl-chip">{e(empty)}</span>'
    return '<div class="rl-chips">' + "".join(chip(i, tone) for i in items) + "</div>"


def score_ring(value, label, size=132):
    """Animated circular score (0-100). ``None`` renders an em dash."""
    r, circ = 52, 2 * math.pi * 52
    if value is None:
        arc, text = "", "—"
    else:
        value = max(0, min(100, value))
        colour = {"good": "#34D399", "warn": "#FBBF24", "bad": "#F87171"}[tone_for(value)]
        offset = circ * (1 - value / 100)
        arc = (f'<circle class="arc" cx="65" cy="65" r="{r}" fill="none" stroke="{colour}" stroke-width="10" '
               f'stroke-dasharray="{circ:.1f}" stroke-dashoffset="{offset:.1f}" transform="rotate(-90 65 65)" '
               f'style="--rl-circ:{circ:.1f}"/>')
        text = f"{value:g}"
    return (f'<div class="rl-ring"><svg width="{size}" height="{size}" viewBox="0 0 130 130" role="img" '
            f'aria-label="{e(label)} {e(text)}"><circle class="track" cx="65" cy="65" r="{r}" fill="none" stroke-width="10"/>'
            f'{arc}<text class="rl-ring-value" x="65" y="72" text-anchor="middle">{e(text)}</text></svg>'
            f'<div class="rl-ring-label">{e(label)}</div></div>')


def bar(label, value, note="", tone=None):
    """Horizontal progress bar. ``value`` None shows 'N/A' with an empty bar."""
    if value is None:
        pct, shown, tone = 0, "N/A", ""
    else:
        pct = max(0, min(100, value))
        shown = f"{value:g}%"
        tone = tone_for(pct) if tone is None else tone
    note_html = f'<div class="rl-bar-note">{e(note)}</div>' if note else ""
    return (f'<div class="rl-bar-row"><div class="rl-bar-top"><span>{e(label)}</span><span>{e(shown)}</span></div>'
            f'<div class="rl-bar-track"><div class="rl-bar-fill {e(tone)}" style="width:{pct}%"></div></div>{note_html}</div>')


def bars(items):
    """``items``: (label, value[, note]) tuples."""
    return "".join(bar(*i) for i in items)


RADAR_LABELS = ["Contact", "Sections", "Skills", "Keywords", "Quality"]
RADAR_MARGIN = 95        # viewBox padding left/right of the plot, so edge labels never clip
_CHAR_WIDTH = 6.4        # generous estimate of an 11px label's average character width


def radar_label_extents(labels, values, size=300):
    """Estimated (left, right) x-extents of each radar label, used to test clipping."""
    n, c, radius = len(labels), size / 2, size / 2 - 52
    out = []
    for i, (label, value) in enumerate(zip(labels, values)):
        x = c + radius * 1.2 * math.cos(-math.pi / 2 + 2 * math.pi * i / n)
        width = _CHAR_WIDTH * len(f"{label} · {value:g}")
        out.append((x - width, x) if x < c - 8 else ((x - width / 2, x + width / 2) if abs(x - c) < 8 else (x, x + width)))
    return out


def radar(labels, values, size=300):
    """Radar chart (0-100 per axis) as inline SVG."""
    n, c, radius = len(labels), size / 2, size / 2 - 52
    def point(i, frac):
        angle = -math.pi / 2 + 2 * math.pi * i / n
        return c + radius * frac * math.cos(angle), c + radius * frac * math.sin(angle)
    grid = "".join(
        '<polygon class="grid" points="' + " ".join("%.1f,%.1f" % point(i, f) for i in range(n)) + '"/>'
        for f in (.25, .5, .75, 1))
    axes = "".join('<line class="axis" x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>' % (c, c, *point(i, 1)) for i in range(n))
    pts = [point(i, max(0, min(100, v)) / 100) for i, v in enumerate(values)]
    shape = '<polygon class="shape" points="' + " ".join("%.1f,%.1f" % p for p in pts) + '"/>'
    dots = "".join('<circle class="dot" cx="%.1f" cy="%.1f" r="3.5"/>' % p for p in pts)
    texts = ""
    for i, label in enumerate(labels):
        x, y = point(i, 1.2)
        anchor = "middle" if abs(x - c) < 8 else ("start" if x > c else "end")
        texts += f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}">{e(label)} · {values[i]:g}</text>'
    # generous side margins so labels at the left/right edges are never clipped
    return (f'<svg class="rl-radar" width="100%" viewBox="{-RADAR_MARGIN} -6 {size + 2 * RADAR_MARGIN} {size + 12}" role="img" aria-label="Radar chart">'
            f'{grid}{axes}{shape}{dots}{texts}</svg>')


def timeline(items):
    """``items``: dicts with title, meta, detail."""
    if not items:
        return ""
    rows = "".join(
        f'<div class="rl-tl-item"><div class="rl-tl-title">{e(i["title"])}</div>'
        f'<div class="rl-tl-meta">{e(i.get("meta", ""))}</div>'
        f'<div class="rl-tl-detail">{e(i.get("detail", ""))}</div></div>' for i in items)
    return f'<div class="rl-timeline">{rows}</div>'


def bullet_list(items, tone=""):
    """Styled list; ``tone`` colours the markers (good / warn / bad)."""
    if not items:
        return ""
    return f'<ul class="rl-list {e(tone)}">' + "".join(f"<li>{e(i)}</li>" for i in items) + "</ul>"


def panel(inner_html, title=""):
    """Glass panel around already-built (escaped) markup."""
    title_html = f'<div class="rl-section-title" style="margin-top:0">{e(title)}</div>' if title else ""
    return f'<div class="rl-panel">{title_html}{inner_html}</div>'


def fields(pairs):
    """Label/value rows; missing values show a muted 'Not detected'."""
    rows = "".join(
        f'<div class="rl-field"><span>{e(k)}</span><b>{e(v) if v not in (None, "") else "Not detected"}</b></div>'
        for k, v in pairs)
    return f'<div class="rl-fields">{rows}</div>'


def quote(text, label=""):
    label_html = f"<small>{e(label)}</small>" if label else ""
    return f'<div class="rl-quote">{label_html}{e(text)}</div>'


def callout(title, body):
    return f'<div class="rl-callout"><b>{e(title)}</b><br>{e(body)}</div>'


def confusion_matrix(cm):
    """2x2 matrix [[TN, FP], [FN, TP]] as a heat-tinted grid."""
    (tn, fp), (fn, tp) = cm
    return ('<div class="rl-cm"><div class="hd"></div><div class="hd">Predicted: no fit</div><div class="hd">Predicted: fit</div>'
            f'<div class="hd">Actual: no fit</div><div class="cell ok">{tn}</div><div class="cell no">{fp}</div>'
            f'<div class="hd">Actual: fit</div><div class="cell no">{fn}</div><div class="cell ok">{tp}</div></div>')


def feature_card(icon_name, title, description):
    return f'<div class="rl-card">{icon(icon_name)}<h4>{e(title)}</h4><p>{e(description)}</p></div>'


def text_preview(text, limit=3500):
    """Scrollable extracted-text preview (escaped, truncated)."""
    shown = text[:limit] + ("\n…" if len(text) > limit else "")
    return f'<div class="rl-textpreview">{e(shown)}</div>'


def brand():
    return (f'<div class="rl-brand"><span class="rl-icon"><svg viewBox="0 0 24 24" aria-hidden="true">{ICONS["logo"]}</svg></span>'
            '<div><div class="rl-brand-name">ResumeLens</div><div class="rl-brand-sub">AI resume intelligence</div></div></div>')


def hero_copy():
    return ('<div class="rl-hero-copy"><span class="rl-pill"><i></i>AI resume intelligence</span>'
            '<h1 class="rl-h1">See your resume the way <em>recruiters and ATS software</em> do.</h1>'
            '<p class="rl-lead">Upload a resume, compare it with a job description, and get scores you can '
            'actually explain - plus an assistant that answers questions using only what your resume says.</p></div>')


def hero_visual(ats=None, skills=None):
    """Animated resume-scanner illustration. Chips show real values when an
    analysis exists, otherwise neutral sample labels."""
    skills = list(skills or ["python", "sql", "machine learning"])[:3]
    while len(skills) < 3:
        skills.append(["python", "sql", "machine learning"][len(skills)])
    ats_text = f"ATS {ats}/100" if ats is not None else "ATS score"
    lines = "".join(f'<div class="ln{" hl" if i in (3, 7) else ""}" style="width:{w}%"></div>'
                    for i, w in enumerate([100, 88, 94, 62, 100, 80, 92, 54, 96, 70, 84]))
    return ('<div class="rl-visual"><div class="rl-doc"><div class="ln h"></div>' + lines + '<div class="beam"></div></div>'
            f'<div class="rl-float" style="top:14%;left:2%"><span class="dot"></span>{e(skills[0])}</div>'
            f'<div class="rl-float" style="top:46%;right:0;animation-delay:-1.6s"><span class="dot" style="background:#22D3EE"></span>{e(ats_text)}</div>'
            f'<div class="rl-float" style="bottom:10%;left:6%;animation-delay:-3s"><span class="dot" style="background:#A78BFA"></span>{e(skills[1])}</div>'
            f'<div class="rl-float" style="top:4%;right:12%;animation-delay:-2.2s"><span class="dot" style="background:#FBBF24"></span>{e(skills[2])}</div></div>')


def assistant_card(question_chips):
    return ('<div class="rl-ai-card"><span class="rl-pill"><i></i>Signature feature</span>'
            '<h3>Talk to Your Resume AI<span class="rl-typing"><i></i><i></i><i></i></span></h3>'
            '<p>Ask what your strongest skills are, what to fix, or whether you fit a job. Every answer is built from '
            'your resume and its analysis, quotes the lines it used, and says so when something is not there.</p>'
            + chips(question_chips, "accent") + '</div>')


def footer():
    return ('<div class="rl-footer"><span><b>ResumeLens</b> · AI resume intelligence</span>'
            '<span>Scores are application-defined heuristics, not official ATS scores. The assistant is '
            'retrieval-based, not a generative model. Resumes are processed in memory and never stored.</span></div>')
