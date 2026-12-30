# -*- coding: utf-8 -*-
"""把两份评审报告 md 转为 docx（标题/段落/表格/代码块/列表）。"""
import os
import re
import docx
from docx.shared import Pt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ["新增区分性题库N01-N14_答案与评分.md", "评测手册23题_数据复算对照与评分.md"]


def add_md(doc, md):
    lines = md.split("\n")
    i = 0
    while i < len(lines):
        ln = lines[i].rstrip()
        if not ln.strip():
            i += 1
            continue
        if ln.startswith("```"):
            i += 1
            code = []
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i]); i += 1
            p = doc.add_paragraph()
            r = p.add_run("\n".join(code))
            r.font.name = "Consolas"; r.font.size = Pt(8.5)
            i += 1
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", ln)
        if m:
            lvl = len(m.group(1))
            doc.add_heading(m.group(2).strip(), level=min(lvl, 4))
            i += 1
            continue
        if ln.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:\-|]+\|$", lines[i + 1].strip()):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                if not re.match(r"^\|[\s:\-|]+\|$", lines[i].strip()):
                    rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            ncol = max(len(r) for r in rows)
            t = doc.add_table(rows=len(rows), cols=ncol)
            t.style = "Table Grid"
            for ri, row in enumerate(rows):
                for ci in range(ncol):
                    t.cell(ri, ci).text = row[ci] if ci < len(row) else ""
            continue
        if re.match(r"^[-*]\s+", ln):
            doc.add_paragraph(re.sub(r"^[-*]\s+", "", ln), style="List Bullet")
            i += 1
            continue
        if re.match(r"^\d+\.\s+", ln):
            doc.add_paragraph(ln, style="List Number")
            i += 1
            continue
        doc.add_paragraph(ln)
        i += 1


for fn in FILES:
    src = os.path.join(ROOT, fn)
    doc = docx.Document()
    add_md(doc, open(src, encoding="utf-8").read())
    out = src.replace(".md", ".docx")
    doc.save(out)
    print("saved", os.path.basename(out))
