"""Structured resume editor model with DOCX and PDF export.

The builder only ever contains text the user typed or that was parsed from
their own uploaded resume. It never generates achievements, experience or
skills. Job-based optimization is limited to *reordering* existing skills so
the ones a job asks for come first.
"""
import io
import re
from xml.sax.saxutils import escape

from docx import Document
from docx.shared import Pt, RGBColor

TEMPLATES = {
    "Classic": {"docx_font": "Times New Roman", "pdf_font": "Times-Roman", "pdf_bold": "Times-Bold",
                "accent": (0x11, 0x18, 0x27)},
    "Modern": {"docx_font": "Calibri", "pdf_font": "Helvetica", "pdf_bold": "Helvetica-Bold",
               "accent": (0x43, 0x38, 0xCA)},
}
SECTION_TITLES = [("education", "Education"), ("experience", "Experience"), ("projects", "Projects")]
LIST_SECTIONS = [("certifications", "Certifications"), ("achievements", "Achievements")]
_BULLET_PREFIX = " \t-•*▪◦"


def empty_resume():
    return {"name": "", "email": "", "phone": "", "linkedin": "", "github": "", "location": "",
            "summary": "", "education": [], "experience": [], "projects": [],
            "skills": [], "certifications": [], "achievements": []}


def parse_entries(text):
    """Editor text -> entries. Blank lines separate entries; the first line of
    an entry is its heading and following lines are bullets."""
    entries = []
    for block in re.split(r"\n\s*\n", (text or "").strip()):
        lines = [l.strip(_BULLET_PREFIX) for l in block.splitlines() if l.strip(_BULLET_PREFIX)]
        if lines:
            entries.append({"heading": lines[0], "bullets": lines[1:]})
    return entries


def entries_to_text(entries):
    return "\n\n".join("\n".join([e["heading"]] + [f"- {b}" for b in e["bullets"]]) for e in entries)


def split_lines(text):
    return [l.strip(_BULLET_PREFIX) for l in (text or "").splitlines() if l.strip(_BULLET_PREFIX)]


def from_parsed(resume):
    """Pre-fill the editor from an uploaded resume (nothing is invented)."""
    doc = empty_resume()
    sections = resume.get("sections") or {}
    doc.update({k: resume.get(k) or "" for k in ("name", "email", "phone", "linkedin", "github")})
    doc["summary"] = sections.get("summary") or sections.get("objective") or ""
    doc["education"] = [{"heading": l, "bullets": []} for l in split_lines(sections.get("education", ""))]
    exp_lines = split_lines(sections.get("experience", ""))
    doc["experience"] = [{"heading": exp_lines[0], "bullets": exp_lines[1:]}] if exp_lines else []
    doc["projects"] = [{"heading": p, "bullets": []} for p in resume.get("projects") or []]
    doc["skills"] = list(resume.get("skills") or [])
    doc["certifications"] = list(resume.get("certifications") or [])
    doc["achievements"] = list(resume.get("achievements") or [])
    return doc


def reorder_skills_for_job(skills, matched_skills):
    """Put skills the job asks for first. Only reorders - never adds."""
    matched = [s for s in skills if s in set(matched_skills)]
    return matched + [s for s in skills if s not in set(matched_skills)]


def optimization_hints(doc, analysis):
    """Honest, job-specific editing hints from an existing analysis."""
    hints = []
    if not analysis:
        return ["Analyze your resume against a job description first to get job-specific hints."]
    for gap in analysis.get("skill_gap_priority", [])[:5]:
        hints.append(f"The job mentions {gap['skill']} ({gap['priority']} priority). Add it only if you "
                     "genuinely have experience with it, ideally with a project or course as evidence.")
    if analysis.get("matched_skills"):
        hints.append("Matched skills are listed first when you use 'Put job-relevant skills first'.")
    if not (doc.get("summary") or "").strip():
        hints.append("Add a short summary that reflects your real background and the kind of role you want.")
    return hints


def validate(doc):
    """Warnings (not errors) shown before export."""
    warnings = []
    if not doc.get("name", "").strip():
        warnings.append("Add your name.")
    if not doc.get("email", "").strip():
        warnings.append("Add an email address so recruiters can reach you.")
    if not doc.get("phone", "").strip():
        warnings.append("Add a phone number.")
    if not (doc.get("experience") or doc.get("projects")):
        warnings.append("Add at least one experience or project entry.")
    if not doc.get("skills"):
        warnings.append("List the skills you genuinely have.")
    if len(doc.get("summary", "")) > 700:
        warnings.append("The summary is long; 2-4 sentences reads best.")
    return warnings


def _contact_line(doc):
    return "  |  ".join(v for v in (doc.get("email"), doc.get("phone"), doc.get("location"),
                                    doc.get("linkedin"), doc.get("github")) if v)


def _template(name):
    return TEMPLATES.get(name, TEMPLATES["Classic"])


def to_html(doc, template="Classic"):
    """Escaped HTML preview of the resume (for the on-screen live preview)."""
    t = _template(template)
    accent = "#%02X%02X%02X" % t["accent"]
    out = [f'<div class="rl-paper{" serif" if template == "Classic" else ""}" style="--rl-paper-accent:{accent}">',
           f'<h1>{escape(doc.get("name") or "Your Name")}</h1>']
    if _contact_line(doc):
        out.append(f'<div class="contact">{escape(_contact_line(doc))}</div>')
    if doc.get("summary", "").strip():
        out.append(f'<h2>Summary</h2><p>{escape(doc["summary"].strip())}</p>')
    if doc.get("skills"):
        out.append(f'<h2>Skills</h2><p>{escape(", ".join(doc["skills"]))}</p>')
    for key, title_text in SECTION_TITLES:
        if doc.get(key):
            out.append(f"<h2>{title_text}</h2>")
            for entry in doc[key]:
                out.append(f'<p><b>{escape(entry["heading"])}</b></p>')
                if entry["bullets"]:
                    out.append("<ul>" + "".join(f"<li>{escape(b)}</li>" for b in entry["bullets"]) + "</ul>")
    for key, title_text in LIST_SECTIONS:
        if doc.get(key):
            out.append(f"<h2>{title_text}</h2><ul>" + "".join(f"<li>{escape(i)}</li>" for i in doc[key]) + "</ul>")
    out.append("</div>")
    return "".join(out)


def to_docx(doc, template="Classic"):
    t = _template(template)
    d = Document()
    normal = d.styles["Normal"]
    normal.font.name, normal.font.size = t["docx_font"], Pt(10.5)
    color = RGBColor(*t["accent"])

    def heading(text):
        p = d.add_paragraph()
        run = p.add_run(text.upper())
        run.bold, run.font.size, run.font.color.rgb = True, Pt(11), color

    title = d.add_paragraph()
    run = title.add_run(doc.get("name") or "Your Name")
    run.bold, run.font.size, run.font.color.rgb = True, Pt(20), color
    if _contact_line(doc):
        d.add_paragraph(_contact_line(doc))
    if doc.get("summary", "").strip():
        heading("Summary")
        d.add_paragraph(doc["summary"].strip())
    if doc.get("skills"):
        heading("Skills")
        d.add_paragraph(", ".join(doc["skills"]))
    for key, title_text in SECTION_TITLES:
        if doc.get(key):
            heading(title_text)
            for entry in doc[key]:
                d.add_paragraph().add_run(entry["heading"]).bold = True
                for bullet in entry["bullets"]:
                    d.add_paragraph(bullet, style="List Bullet")
    for key, title_text in LIST_SECTIONS:
        if doc.get(key):
            heading(title_text)
            for item in doc[key]:
                d.add_paragraph(item, style="List Bullet")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def to_pdf(doc, template="Classic"):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

    t = _template(template)
    accent = colors.Color(*(c / 255 for c in t["accent"]))
    body = ParagraphStyle("body", fontName=t["pdf_font"], fontSize=10, leading=13)
    bold = ParagraphStyle("bold", parent=body, fontName=t["pdf_bold"])
    h = ParagraphStyle("h", parent=body, fontName=t["pdf_bold"], fontSize=11, textColor=accent, spaceBefore=8, spaceAfter=3)
    title = ParagraphStyle("title", parent=body, fontName=t["pdf_bold"], fontSize=19, leading=23, textColor=accent)

    def bullets(items):
        return ListFlowable([ListItem(Paragraph(escape(i), body), leftIndent=12) for i in items],
                            bulletType="bullet", start="•", leftIndent=12)

    story = [Paragraph(escape(doc.get("name") or "Your Name"), title)]
    if _contact_line(doc):
        story.append(Paragraph(escape(_contact_line(doc)), body))
    if doc.get("summary", "").strip():
        story += [Paragraph("SUMMARY", h), Paragraph(escape(doc["summary"].strip()), body)]
    if doc.get("skills"):
        story += [Paragraph("SKILLS", h), Paragraph(escape(", ".join(doc["skills"])), body)]
    for key, title_text in SECTION_TITLES:
        if doc.get(key):
            story.append(Paragraph(title_text.upper(), h))
            for entry in doc[key]:
                story.append(Paragraph(escape(entry["heading"]), bold))
                if entry["bullets"]:
                    story.append(bullets(entry["bullets"]))
                story.append(Spacer(1, 2 * mm))
    for key, title_text in LIST_SECTIONS:
        if doc.get(key):
            story += [Paragraph(title_text.upper(), h), bullets(doc[key])]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                      topMargin=16 * mm, bottomMargin=16 * mm,
                      title=f"{doc.get('name') or 'Resume'}").build(story)
    return buf.getvalue()
